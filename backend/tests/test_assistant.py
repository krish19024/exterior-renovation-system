"""The design assistant: reading a request, the exact search, the budget and what it does to a project."""

import itertools
import random
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.scripts.evaluate import score_reader
from app.services import llm_reader
from app.services.ai_models import MODELS
from app.services.brief import Brief, Want, merge, read_locally
from app.services.planner import Option, best_within, search

needs_text_model = pytest.mark.skipif(
    not (MODELS["text"].path.exists() and MODELS["text_tokenizer"].path.exists()), reason="text model not downloaded"
)


def brief(text: str) -> Brief:
    return read_locally(text, by_meaning=False)[0]


# --- Reading


@pytest.mark.parametrize(
    ("text", "amount"),
    [
        ("under ₹80,000", 80000),
        ("Rs. 1,25,000 max", 125000),
        ("80k", 80000),
        ("1.2 lakh", 120000),
        ("1 lakh 20 thousand", 120000),
        ("60 hazar tak", 60000),
        ("fifty thousand", 50000),
        ("two and a half lakh", 250000),
        ("from 90,000 to 70,000", 70000),
        ("a 2 floor house with 3 pillars", None),
        ("1200 sq ft of wall", None),
    ],
)
def test_reads_the_budget(text, amount):
    assert brief(text).budget == amount


def test_reads_limits_and_wishes():
    b = brief("No tiles or brick, slate on the pillar and gate, white walls, leave the railing as it is")
    assert b.avoid == ["tile", "brick"]
    assert b.keep_parts == ["railing"]
    assert Want(material="slate", part="pillar") in b.wants and Want(material="slate", part="gate") in b.wants
    assert Want(colour="white", part="main_wall") in b.wants


def test_follow_up_changes_only_what_it_mentions():
    first = brief("modern, under 80000, wood near the front door")
    second = merge(first, brief("no wood, slate on the pillar"))
    assert (second.look, second.budget, second.avoid) == ("modern", 80000, ["wood"])
    assert second.wants == [Want(material="slate", part="pillar")]
    assert merge(first, brief("make it cheaper")).budget is None


@needs_text_model
def test_matches_a_style_by_meaning():
    assert read_locally("like a resort in Goa")[0].look == "coastal"
    assert read_locally("please repaint my house")[0].look is None


@needs_text_model
@pytest.mark.parametrize(("name", "at_least"), [("requests_dev", 40), ("requests_test_1", 38), ("requests_test_2", 35)])
def test_reader_does_not_get_worse(name, at_least):
    assert score_reader(f"{name}.jsonl")["all_right"] >= at_least


# --- Search


def test_search_finds_the_same_best_design_as_trying_everything():
    rng = random.Random(7)
    for _ in range(150):
        parts = [
            [Option(rng.randint(0, 100), rng.randint(0, 40000), grants=rng.choice([0, 0, 1, 2])) for _ in range(n)]
            for n in (rng.randint(1, 5) for _ in range(rng.randint(1, 5)))
        ]
        weights, wishes = [rng.randint(1, 1000) for _ in parts], rng.choice([0, 1, 3])
        plans = search(parts, weights, wishes)
        for budget in (None, 0, 20000, 60000):
            best = None
            for picks in itertools.product(*parts):
                granted = 0
                for o in picks:
                    granted |= o.grants
                if granted & wishes == wishes and (budget is None or sum(o.cost for o in picks) <= budget):
                    score = sum(w * o.fit for w, o in zip(weights, picks, strict=True))
                    best = score if best is None else max(best, score)
            found = best_within(plans, budget)
            assert (found.score if found else None) == best


# --- In a project


@pytest.fixture
def sample(client):
    r = client.post("/api/projects/sample")
    assert r.status_code == 201, r.text
    return r.json()


def ask(client, project, message, **kw):
    return client.post(f"/api/projects/{project['id']}/assistant", json={"message": message, **kw})


def materials_of(project, design_id):
    names = {r["id"]: r["name"] for r in project["regions"]}
    design = next(d for d in project["designs"] if d["id"] == design_id)
    return {names[a["region_id"]]: a for a in design["assignments"]}


@pytest.mark.parametrize("budget", [15000, 30000, 45000, 60000, 75000, 200000])
def test_never_passes_the_budget_and_matches_the_estimate(client, sample, budget):
    r = ask(client, sample, f"modern, under {budget}")
    assert r.status_code == 201, r.text
    answer = r.json()["answer"]
    assert 0 < answer["total"] <= budget
    saved = client.get(f"/api/projects/{sample['id']}/estimation", params={"design_id": answer["design_id"]}).json()
    assert saved["grand_total"] == pytest.approx(answer["total"], abs=0.001)
    assert sum(c["cost"] for c in answer["choices"]) == pytest.approx(answer["total"], abs=0.01)


def test_respects_refusals_and_parts_to_keep(client, sample):
    base = sample["designs"][0]["id"]
    r = ask(client, sample, "traditional, no brick, keep the pillar", design_id=base).json()
    before, after = materials_of(sample, base), materials_of(r["project"], r["answer"]["design_id"])
    assert after["Corner pillar"]["material_id"] == before["Corner pillar"]["material_id"]
    assert not any("brick" in a["material_id"] for a in after.values())
    assert "No brick" in r["answer"]["understood"] and "Pillar stays as it is" in r["answer"]["understood"]


def test_small_edit_changes_only_the_part_named(client, sample):
    base = sample["designs"][0]["id"]
    r = ask(client, sample, "slate on the pillar", design_id=base).json()
    before, after = materials_of(sample, base), materials_of(r["project"], r["answer"]["design_id"])
    changed = {k for k in before if before[k]["material_id"] != after[k]["material_id"]}
    assert changed == {"Corner pillar"} and after["Corner pillar"]["material_id"] == "stone-slate"
    assert len(r["project"]["designs"]) == 3  # the open design itself is untouched


def test_follow_up_rewrites_the_suggestion(client, sample):
    first = ask(client, sample, "modern under 80000").json()
    again = ask(
        client,
        sample,
        "make it cheaper",
        previous=first["answer"]["brief"],
        design_id=first["answer"]["design_id"],
        replace=True,
    ).json()
    assert again["answer"]["design_id"] == first["answer"]["design_id"]
    assert again["answer"]["total"] <= first["answer"]["total"] * 0.8
    assert again["answer"]["notes"][0].startswith("You did not give a number")
    assert len(again["project"]["designs"]) == len(first["project"]["designs"])


def test_uses_the_contractors_rate(client, sample):
    base = sample["designs"][0]
    glass = next(a for a in base["assignments"] if a["material_id"] == "railing-glass")
    client.put(f"/api/projects/{sample['id']}/assignments/{glass['id']}", json={"material_rate": 1000})
    prices = client.get(f"/api/projects/{sample['id']}/prices", params={"design_id": base["id"]}).json()
    r = ask(client, sample, "modern", design_id=base["id"]).json()
    rails = [a for a in materials_of(r["project"], r["answer"]["design_id"]).values() if a["calc_type"] == "length"]
    assert {(a["material_id"], a["material_rate"], a["rates_edited"]) for a in rails} == {("railing-glass", 1000, True)}
    choice = next(c for c in r["answer"]["choices"] if c["part"] == "Railings")
    assert choice["cost"] == pytest.approx(sum(prices["sections"][i]["railing-glass"] for i in choice["region_ids"]))


@pytest.mark.parametrize(
    ("message", "part_of_answer"),
    [
        ("asdf qwer", "could not find a look"),
        ("modern under 300", "Nothing fits in ₹300"),
        ("modern look, budget ₹50", "Nothing fits in ₹50"),
        ("stone on the balcony", "no balcony marked"),
    ],
)
def test_says_why_it_cannot(client, sample, message, part_of_answer):
    r = ask(client, sample, message)
    assert r.status_code == 422 and part_of_answer in r.json()["detail"]
    assert len(client.get(f"/api/projects/{sample['id']}").json()["designs"]) == 2


def test_other_people_cannot_use_it(server, sample):
    from fastapi.testclient import TestClient

    from app.main import app

    stranger = TestClient(app)
    stranger.post("/api/auth/guest")
    assert ask(stranger, sample, "modern").status_code == 404
    for path in ("prices", "depth"):
        assert stranger.get(f"/api/projects/{sample['id']}/{path}").status_code == 404


def test_prices_match_the_estimate(client, sample):
    prices = client.get(f"/api/projects/{sample['id']}/prices").json()
    estimate = client.get(f"/api/projects/{sample['id']}/estimation").json()
    assert prices["total"] == estimate["grand_total"]
    for line in estimate["lines"]:
        assert prices["sections"][line["region_id"]][line["material_id"]] == line["total_cost"]


# --- The optional Claude reader. No network: the client is replaced


@pytest.fixture
def claude(monkeypatch):
    sent = {}

    def use(**answer):
        def parse(**request):
            sent.update(request)
            return SimpleNamespace(**answer)

        client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
        monkeypatch.setattr(llm_reader.anthropic, "Anthropic", lambda **_: client)
        monkeypatch.setattr(get_settings(), "assistant_provider", "claude")
        return sent

    return use


def test_claude_reads_only_the_sentence(client, sample, claude):
    sent = claude(stop_reason="end_turn", parsed_output=Brief(look="coastal", budget=70000))
    answer = ask(client, sample, "jaise samundar ke paas, 70 hazar").json()["answer"]
    assert answer["how"]["reader"] == "claude" and answer["understood"] == ["Coastal look", "At most ₹70,000"]
    assert sent["messages"] == [{"role": "user", "content": "<request>jaise samundar ke paas, 70 hazar</request>"}]
    assert "₹" not in sent["system"] and sample["id"] not in str(sent)


@pytest.mark.parametrize("reason", ["refusal", "max_tokens", "schema_enforcement_failed"])
def test_falls_back_to_the_local_reader(client, sample, claude, reason):
    claude(stop_reason=reason, parsed_output=None)
    answer = ask(client, sample, "modern under 80000").json()["answer"]
    assert answer["how"]["reader"] == "local" and reason in answer["how"]["fallback"]
    assert answer["total"] <= 80000
