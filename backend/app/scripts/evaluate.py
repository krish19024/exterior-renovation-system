"""Measures the AI parts against data checked by hand and writes app/data/evaluation.json.

Run: python -m app.scripts.evaluate          (everything, about two minutes)
     python -m app.scripts.evaluate --dev    (only the request reader, on the development set, with its mistakes)
"""

import argparse
import itertools
import json
import random
import statistics
import time
from datetime import date
from unittest import mock

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.config import APP_DIR, BACKEND_DIR
from app.services import depth, sample, segmentation
from app.services.ai_models import ModelUnavailable
from app.services.brief import Brief, read_locally
from app.services.planner import Option, best_within, search
from app.utils.geometry import polygon_mask

DATA = BACKEND_DIR / "evaluation"
PHOTOS = BACKEND_DIR.parent / "sample_data"
# Each unseen set was run once on requests the reader had never met. These numbers stay as they were that day; the
# mistakes were fixed afterwards, so a new run of the same sets no longer counts as unseen.
FIRST_RUNS = [
    {"set": "requests_test_1.jsonl", "date": "2026-12-25", "requests": 40, "all_right": 29, "budget": 39, "look": 34},
    {"set": "requests_test_2.jsonl", "date": "2026-12-25", "requests": 40, "all_right": 30, "budget": 40, "look": 35},
]


# --- Request reader ----------------------------------------------------------------------------------------------


def _rows(name: str) -> list[dict]:
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines() if line.strip()]


def fields(brief: Brief) -> dict:
    return {
        "look": brief.look,
        "budget": brief.budget,
        "cheaper": brief.cheaper,
        "avoid": set(brief.avoid),
        "only_materials": set(brief.only_materials),
        "only_parts": set(brief.only_parts),
        "keep_parts": set(brief.keep_parts),
        "wants": {(w.material, w.colour, w.part) for w in brief.wants},
    }


def expected(row: dict) -> dict:
    return {
        "look": row.get("look"),
        "budget": row.get("budget"),
        "cheaper": row.get("cheaper", False),
        **{k: set(row.get(k, [])) for k in ("avoid", "only_materials", "only_parts", "keep_parts")},
        "wants": {tuple(w) for w in row.get("wants", [])},
    }


def score_reader(name: str, read=lambda text: read_locally(text)[0]) -> dict:
    """Requests where a field is exactly right, and requests where every field is right at once."""
    rows, right, all_right, wrong = _rows(name), {}, 0, []
    for row in rows:
        want, got = expected(row), fields(read(row["text"]))
        ok = {k: want[k] == got[k] for k in want}
        for k, v in ok.items():
            right[k] = right.get(k, 0) + v
        all_right += all(ok.values())
        if not all(ok.values()):
            wrong.append({"text": row["text"], **{k: [want[k], got[k]] for k, v in ok.items() if not v}})
    return {"requests": len(rows), "all_right": all_right, "by_field": right, "wrong": wrong}


# --- Budget search -----------------------------------------------------------------------------------------------


def score_search(rounds: int = 500) -> dict:
    """Compare with trying every combination, on random houses and budgets."""
    rng, checks, same, over = random.Random(11), 0, 0, 0
    for _ in range(rounds):
        parts = [
            [Option(rng.randint(0, 100), rng.randint(0, 40000)) for _ in range(rng.randint(2, 5))]
            for _ in range(rng.randint(2, 6))
        ]
        weights = [rng.randint(1, 1000) for _ in parts]
        plans, budget = search(parts, weights), rng.randint(0, 160000)
        affordable = [
            sum(w * o.fit for w, o in zip(weights, picks, strict=True))
            for picks in itertools.product(*parts)
            if sum(o.cost for o in picks) <= budget
        ]
        found = best_within(plans, budget)
        checks += 1
        same += (found.score if found else None) == (max(affordable) if affordable else None)
        over += bool(found and found.cost > budget)
    big = [[Option(rng.randint(0, 100), rng.randint(0, 4_000_000)) for _ in range(7)] for _ in range(8)]
    started = time.perf_counter()
    search(big, [500] * 8)
    return {
        "checks": checks,
        "same_as_brute_force": same,
        "over_budget": over,
        "combinations": 7**8,
        "ms": round((time.perf_counter() - started) * 1000, 1),
    }


# --- Sections ----------------------------------------------------------------------------------------------------


def _photo(name: str) -> np.ndarray:
    img = ImageOps.exif_transpose(Image.open(PHOTOS / name)).convert("RGB")
    img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    return np.asarray(img)


def _houses() -> dict[str, tuple[np.ndarray, list[dict]]]:
    """Photo and hand-marked outlines, in pixels of the working image."""
    houses = {}
    for name, row in json.loads((DATA / "openings.json").read_text(encoding="utf-8")).items():
        rgb = _photo(name)
        k = rgb.shape[1] / row["width"]
        houses[name] = rgb, [{**o, "polygon": [[x * k, y * k] for x, y in o["polygon"]]} for o in row["openings"]]
    rgb = np.asarray(Image.open(sample.FOLDER / "house.jpg").convert("RGB"))
    houses["house_gujarat_parapet.jpg"] = rgb, [dict(s) for s in sample.data()["sections"]]
    return houses


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.count_nonzero(a & b) / max(np.count_nonzero(a | b), 1))


def _inside(mask: np.ndarray) -> list[float]:
    """The point farthest from the edge: where a person would click."""
    y, x = np.unravel_index(np.argmax(cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)), mask.shape)
    return [float(x), float(y)]


def _without_words(*_):
    raise ModelUnavailable("Switched off to measure the detector the app used before")


def _count_openings(regions: list[dict], outlines: list[dict], w: int, h: int) -> dict:
    """An opening counts as found when a suggestion overlaps it by at least half. Each suggestion counts once."""
    kinds = ("window", "door")
    left = [(o["type"], polygon_mask(o["polygon"], w, h) > 0) for o in outlines if o["type"] in kinds]
    guesses = [(r["type"], polygon_mask(r["polygon"], w, h) > 0) for r in regions if r["type"] in kinds]
    count = {"marked": len(left), "found": 0, "suggested": len(guesses), "right_kind": 0}
    for kind, mask in guesses:
        best = max(range(len(left)), key=lambda i: _iou(left[i][1], mask), default=None)
        if best is not None and _iou(left[best][1], mask) >= 0.5:
            count["found"] += 1
            count["right_kind"] += left.pop(best)[0] == kind
    return count


def score_sections() -> dict:
    counts: dict[str, list[dict]] = {"now": [], "before": []}
    clicks: dict[str, list[float]] = {"openings": [], "surfaces": []}
    detect_s, click_s, depth_s = [], [], []
    for name, (rgb, outlines) in _houses().items():
        h, w = rgb.shape[:2]
        key = f"evaluation-{name}"
        started = time.perf_counter()
        regions = segmentation.detect_regions(key, rgb)["regions"]
        detect_s.append(time.perf_counter() - started)
        counts["now"].append(_count_openings(regions, outlines, w, h))
        with mock.patch.object(segmentation, "_by_words", _without_words):
            regions = segmentation.detect_regions(key, rgb)["regions"]
        counts["before"].append(_count_openings(regions, outlines, w, h))
        started = time.perf_counter()
        depth.estimate(rgb)
        depth_s.append(time.perf_counter() - started)

        for o in outlines:
            if o["type"] == "railing":  # see-through: a click lands on what is behind it
                continue
            mask = polygon_mask(o["polygon"], w, h) > 0
            started = time.perf_counter()
            guess = segmentation.segment_at(key, rgb, [_inside(mask)], [1])
            click_s.append(time.perf_counter() - started)
            kind = "openings" if o["type"] in ("window", "door") else "surfaces"
            clicks[kind].append(_iou(polygon_mask(guess["polygon"], w, h) > 0, mask) if guess else 0.0)
        print(name, counts["now"][-1], "before:", counts["before"][-1], f"{detect_s[-1]:.1f} s", flush=True)

    def total(rows: list[dict]) -> dict:
        return {k: sum(r[k] for r in rows) for k in rows[0]}

    def summary(scores: list[float]) -> dict:
        good = sum(s >= 0.7 for s in scores)
        return {"outlines": len(scores), "good": good, "median_overlap": round(statistics.median(scores), 2)}

    return {
        "photos": len(counts["now"]),
        "detection": {
            **total(counts["now"]),
            "model": "OWL-ViT",
            "before": {**total(counts["before"]), "model": "SegFormer-B0 trained on street fronts"},
        },
        "one_click": {k: summary(v) for k, v in clicks.items()},
        "seconds": {
            "detect": round(statistics.median(detect_s), 1),
            "click": round(statistics.median(click_s), 2),
            "depth": round(statistics.median(depth_s), 1),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dev", action="store_true")
    if parser.parse_args().dev:
        result = score_reader("requests_dev.jsonl")
        for w in result.pop("wrong"):
            print(w)
        print(result)
        return
    now = {}
    for name in ("requests_dev.jsonl", "requests_test_1.jsonl", "requests_test_2.jsonl"):
        now[name] = {k: v for k, v in score_reader(name).items() if k in ("requests", "all_right")}
    result = {
        "date": date.today().isoformat(),
        "reader": {"unseen": FIRST_RUNS, "now": now},
        "search": score_search(),
        "sections": score_sections(),
    }
    (APP_DIR / "data" / "evaluation.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
