"""Rebuilds the pictures of the sample house, and the example on the first page of the app that uses the same house.

Run after changing the renderer, the calculator or the sample: python -m app.scripts.build_sample
"""

import json
from types import SimpleNamespace

from PIL import Image

from app.config import APP_DIR, BACKEND_DIR
from app.models import Material
from app.services import depth, images, sample, workflow
from app.services.cost import calculate_costs
from app.services.masks import OPENINGS, Shape
from app.services.renderer import Finish, render_overlay

FRONTEND = BACKEND_DIR.parent / "frontend"


def _catalogue() -> dict[str, dict]:
    return {m["id"]: m for m in json.loads((APP_DIR / "data" / "materials.json").read_text(encoding="utf-8"))}


def render(photo, design: dict):
    d, catalogue = sample.data(), _catalogue()
    h, w = photo.shape[:2]
    sections = [SimpleNamespace(id=s["name"], type=s["type"], polygon=s["polygon"]) for s in d["sections"]]
    house = SimpleNamespace(
        calibration=d["calibration"], storeys=d["storeys"], image_width=w, image_height=h, regions=sections
    )
    finishes = {}
    for name, (material_id, color) in design["materials"].items():
        m = catalogue[material_id]
        finishes[name] = Finish(m["texture"], color, m.get("tile_width_ft"), m.get("tile_height_ft"))
    shapes = [Shape(s.id, s.type, s.polygon) for s in sections]
    return render_overlay(photo, shapes, finishes, workflow.scale_of(house))


def story() -> dict:
    """The outlines and the bill of Design 1, from the same measuring and cost code as every project."""
    d, catalogue = sample.data(), _catalogue()
    w, h = Image.open(sample.FOLDER / "house.jpg").size
    house = SimpleNamespace(
        calibration=d["calibration"],
        storeys=d["storeys"],
        image_width=w,
        image_height=h,
        regions=[
            SimpleNamespace(id=s["name"], number=n, measurement={}, confirmed=True, **s)
            for n, s in enumerate(d["sections"], 1)
        ],
    )
    measured = {r["region_id"]: r for r in workflow.measurements(house)["regions"]}
    chosen = d["designs"][0]["materials"]
    costs = calculate_costs(
        [
            workflow.cost_input(measured[name], Material(**catalogue[m]), m, catalogue[m]["name"])
            for name, (m, _) in chosen.items()
        ]
    )
    bill: dict[str, dict] = {}
    for line in costs["lines"]:
        row = bill.setdefault(
            line["material_id"], {"name": line["material_name"], "colors": [], "measure": 0, "cost": 0}
        )
        row["unit"] = line["measure_unit"]
        row["measure"] = round(row["measure"] + line["measure"], 2)
        row["cost"] = round(row["cost"] + line["total_cost"], 2)
        color = chosen[line["region_id"]][1]
        row["colors"] += [color] * (color not in row["colors"])
    near = depth.decode((sample.FOLDER / "depth.png").read_bytes())
    sections = []
    for s in d["sections"]:
        polygon = [[round(x / w, 4), round(y / h, 4)] for x, y in s["polygon"]]
        plane = depth.plane_of(near, s["type"], polygon)
        flat = None if plane is None else [round(float(v), 4) for v in plane]
        sections.append({"type": s["type"], "polygon": polygon, "plane": flat})
    return {
        "sections": sections,
        "bill": sorted(bill.values(), key=lambda row: -row["cost"]),
        "total": costs["grand_total"],
    }


def write_story() -> None:
    pictures = FRONTEND / "public" / "story"
    pictures.mkdir(parents=True, exist_ok=True)
    for name, source in (("before.jpg", "house.jpg"), ("after.jpg", sample.data()["designs"][0]["picture"])):
        Image.open(sample.FOLDER / source).save(pictures / name, quality=82, optimize=True, progressive=True)
    data = story()
    near = depth.decode((sample.FOLDER / "depth.png").read_bytes())
    walls = [(s["type"], s["polygon"]) for s in data["sections"] if s["type"] not in OPENINGS]
    (pictures / "depth.png").write_bytes(depth.encode(depth.flatten(near, walls)))
    target = FRONTEND / "src" / "data" / "story.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    photo = images.load_rgb(sample.FOLDER / "house.jpg")
    for design in sample.data()["designs"]:
        Image.fromarray(render(photo, design)).save(sample.FOLDER / design["picture"], quality=88, optimize=True)
        print("Rendered", design["name"])
    (sample.FOLDER / "depth.png").write_bytes(depth.encode(depth.estimate(photo)))
    print("Wrote depth.png")
    if (FRONTEND / "src").exists():
        write_story()
        print("Wrote the example for the first page")


if __name__ == "__main__":
    main()
