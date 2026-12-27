"""The design assistant: a sentence becomes a Brief, the Brief becomes the best design inside the budget.

The language model only reads the request. Which materials are possible comes from the catalogue, every price from the
cost calculator and the choice from an exact search, so the assistant cannot invent a material or a price.
"""

import re
import time
from dataclasses import dataclass, replace
from math import prod
from types import SimpleNamespace

import numpy as np
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import Assignment, Design, Material, Project, Region, User
from app.services import llm_reader, workflow
from app.services.brief import Brief, Want, looks, merge, read_locally
from app.services.cost import calculate_costs
from app.services.masks import OPENINGS
from app.services.planner import Option, Plan, best_within, search, weights_of
from app.utils.geometry import polygon_mask

MAX_WISHES = 8
_NAMES = {
    "main_wall": ("Main wall", "Main walls"),
    "feature_wall": ("Wall by the door", "Wall by the door"),
    "pillar": ("Pillar", "Pillars"),
    "parapet": ("Upper wall", "Upper walls"),
    "balcony": ("Balcony", "Balconies"),
    "gate": ("Gate", "Gates"),
    "roof_edge": ("Roof edge", "Roof edges"),
    "railing": ("Railing", "Railings"),
}
_GROUP_NAMES = {
    "tile": "tiles",
    "brick": "brick",
    "texture": "texture finish",
    "concrete": "concrete finish",
    "rubble": "rubble stone",
    "louvre": "louvres",
    "metal": "metal",
}
_GROUPS = {
    "paint": lambda m: m.category == "Paint",
    "stone": lambda m: m.category == "Stone Cladding",
    "slate": lambda m: "slate" in m.name.lower(),
    "sandstone": lambda m: "sandstone" in m.name.lower(),
    "rubble": lambda m: m.texture == "rubble",
    "tile": lambda m: m.category == "Tiles",
    "brick": lambda m: m.texture == "brick",
    "texture": lambda m: m.category == "Texture Finish",
    "concrete": lambda m: m.texture == "concrete",
    "wood": lambda m: m.texture in ("wood", "louvre"),
    "louvre": lambda m: m.texture == "louvre",
    "metal": lambda m: m.texture == "acp" or m.category == "Metal Railing",
    "glass": lambda m: m.texture == "glass",
    "steel": lambda m: m.texture == "metal_rails",
}
_COLOURS = {
    "white": "#f7f5ef",
    "cream": "#efe3cd",
    "beige": "#d9c3a0",
    "grey": "#a3a5a2",
    "charcoal": "#3f4a4d",
    "green": "#8d9a94",
    "light blue": "#b7c9d3",
    "blue": "#5f7a86",
    "peach": "#c98f6b",
    "terracotta": "#a8523a",
    "brown": "#6e4a30",
}
_ALSO = {"blue": {"light blue"}, "cream": {"beige"}, "beige": {"cream"}}


class NoDesign(workflow.WorkflowError):
    """Nothing fits the request. The message says why and what would work."""


@dataclass
class Part:
    key: str
    regions: list[Region]
    rows: list[dict]

    @property
    def name(self) -> str:
        return _NAMES[self.key][len(self.regions) > 1]

    @property
    def size(self) -> float:
        """Visible size in sq ft. A railing counts as three feet high."""
        return sum(r["length_ft"] * 3 if r["type"] == "railing" else r["net_area"] for r in self.rows)


@dataclass
class Catalogue:
    materials: dict[str, Material]
    rates: dict[str, SimpleNamespace]  # a contractor's rate from the open design replaces the sample rate

    def cost(self, part: Part, material_id: str) -> int:
        m = self.materials[material_id]
        lines = [workflow.cost_input(row, self.rates.get(m.id, m), m.id, m.name) for row in part.rows]
        return round(calculate_costs(lines)["grand_total"] * 100)


def rupees(value: float) -> str:
    """Indian digit grouping: 1,20,000."""
    digits = f"{value:.0f}"
    head, tail = digits[:-3], digits[-3:]
    return "₹" + (re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + "," + tail if head else tail)


# --- The house ---------------------------------------------------------------------------------------------------


def _wall_by_the_door(project: Project, walls: list[Region]) -> Region | None:
    """The wall around the largest door gets its own finish, if there are other walls to contrast with."""
    doors = [r for r in project.regions if r.type == "door"]
    if len(walls) < 2 or not doors:
        return None
    k = 300 / max(project.image_width, project.image_height)
    size = round(project.image_width * k), round(project.image_height * k)

    def mask(r: Region) -> np.ndarray:
        return polygon_mask([[x * k, y * k] for x, y in r.polygon], *size) > 0

    door = max((mask(d) for d in doors), key=np.sum)
    share = {w.id: (mask(w) & door).sum() / max(door.sum(), 1) for w in walls}
    wall = max(walls, key=lambda w: share[w.id])
    return wall if share[wall.id] > 0.4 else None


def parts_of(project: Project) -> list[Part]:
    rows = {r["region_id"]: r for r in workflow.measurements(project)["regions"]}
    surfaces = [r for r in project.regions if r.type not in OPENINGS]
    feature = _wall_by_the_door(project, [r for r in surfaces if r.type == "main_wall"])
    groups: dict[str, list[Region]] = {}
    for r in surfaces:
        groups.setdefault("feature_wall" if feature and r.id == feature.id else r.type, []).append(r)
    return [Part(k, groups[k], [rows[r.id] for r in groups[k]]) for k in _NAMES if k in groups]


# --- Options -----------------------------------------------------------------------------------------------------


def _rgb(color: str) -> np.ndarray:
    return np.array([int(color[i : i + 2], 16) for i in (1, 3, 5)], float)


def _far(a: str, b: str) -> float:
    return float(np.abs(_rgb(a) - _rgb(b)).sum())


def _colour_name(color: str) -> str:
    return min(_COLOURS, key=lambda name: _far(_COLOURS[name], color))


def _is(material: Material, group: str | None) -> bool:
    return group is None or _GROUPS[group](material)


def _allowed(material: Material, brief: Brief) -> bool:
    if any(_is(material, g) for g in brief.avoid):
        return False
    return not brief.only_materials or any(_is(material, g) for g in brief.only_materials)


def _fits_part(material: Material, part: Part) -> bool:
    return (material.calc_type == "length") == (part.key == "railing")


def _grants(option: Option, want: Want, catalogue: Catalogue) -> bool:
    material = catalogue.materials.get(option.material_id)
    if material is None or not _is(material, want.material):
        return False
    return want.colour is None or _colour_name(option.color) in {want.colour} | _ALSO.get(want.colour, set())


def _from_look(part: Part, look: str, brief: Brief, catalogue: Catalogue) -> list[Option]:
    out = []
    for material_id, color, fit, *reason in looks()[look]["slots"][part.key]:
        m = catalogue.materials.get(material_id)
        if m and _allowed(m, brief):
            cost = catalogue.cost(part, m.id)
            out.append(Option(round(fit * 100), cost, m.id, color, reason[0] if reason else ""))
    return out


def _from_catalogue(part: Part, want: Want, look: str, brief: Brief, catalogue: Catalogue) -> list[Option]:
    """Every allowed material that grants the wish, in the closest colour it comes in."""
    first = looks()[look]["slots"][part.key][0][1]
    target = _COLOURS[want.colour] if want.colour else first
    wall = "main_wall" if part.key == "feature_wall" else part.key
    out = []
    for m in catalogue.materials.values():
        if not (_fits_part(m, part) and _allowed(m, brief) and _is(m, want.material)):
            continue
        shades = [*(m.palette or []), m.color]
        if m.category == "Paint" and want.colour:
            color = target  # paint can be mixed in any colour, other materials come in a few
        elif want.material and not want.colour:
            color = m.color  # "brick" means the usual brick colour
        else:
            color = min(shades, key=lambda c: _far(c, target))
        advised = wall in (m.suitable_for or [])
        closeness = max(0, 25 - round(_far(color, target) / 12))
        option = Option(35 + closeness + 25 * advised, catalogue.cost(part, m.id), m.id, color)
        if _grants(option, want, catalogue):
            out.append(option)
    return out


def _wish_text(want: Want) -> str:
    material = _GROUP_NAMES.get(want.material, want.material)
    return " ".join(w for w in (want.colour, material) if w)


def _kept(part: Part, base: Design, catalogue: Catalogue) -> tuple[Option, list[Assignment]]:
    """What the open design has on this part now. Nothing means the house stays as it is there."""
    ids = {r.id for r in part.regions}
    chosen = [a for a in base.assignments if a.region_id in ids]
    if not chosen:
        return Option(0, 0, kind="none"), []
    rows = {r["region_id"]: r for r in part.rows}
    lines = [workflow.cost_input(rows[a.region_id], a, a.material_id, a.material_name) for a in chosen]
    cost = round(calculate_costs(lines)["grand_total"] * 100)
    first = max(chosen, key=lambda a: rows[a.region_id]["net_area"])
    names = " and ".join(dict.fromkeys(a.material_name for a in chosen))
    return Option(100, cost, first.material_id, first.color, f"Kept from {base.name}.", names, "kept"), chosen


# --- The plan ----------------------------------------------------------------------------------------------------


@dataclass
class Problem:
    parts: list[Part]
    options: list[list[Option]]
    wishes: int
    notes: list[str]
    kept: dict[str, list[Assignment]]


def _targets(brief: Brief, parts: list[Part], base: Design, catalogue: Catalogue) -> set[str]:
    """The parts this request may change."""
    keys = {p.key for p in parts}
    only = set(brief.only_parts) | ({"feature_wall"} if "main_wall" in brief.only_parts else set())
    keep = set(brief.keep_parts) | ({"feature_wall"} if "main_wall" in brief.keep_parts else set())
    if only:
        return keys & only
    whole_house = brief.look or brief.budget is not None or brief.cheaper or brief.only_materials
    if not whole_house:  # a small edit: only what was named, or what is now unwanted
        named = {w.part for w in brief.wants if w.part}
        if any(w.part is None for w in brief.wants) or not (brief.wants or base.assignments):
            named = keys
        unwanted = {
            p.key
            for p in parts
            for a in _kept(p, base, catalogue)[1]
            if (m := catalogue.materials.get(a.material_id)) and any(_is(m, g) for g in brief.avoid)
        }
        return (keys & (named | unwanted)) - keep
    return keys - keep


def _problem(brief: Brief, look: str, parts: list[Part], base: Design, catalogue: Catalogue) -> Problem:
    free = _targets(brief, parts, base, catalogue)
    keys = {p.key for p in parts}
    notes, options, kept = [], [], {}
    edit = not (brief.look or brief.only_materials)
    must_change = set(brief.only_parts)
    named = {w.part: w for w in reversed(brief.wants) if w.part}
    for key, want in named.items():
        if key not in keys:
            where = "wall by the door" if key == "feature_wall" else _NAMES[key][0].lower()
            notes.append(f"This house has no {where} marked, so I left out “{_wish_text(want)}”.")
    for part in parts:
        current, chosen = _kept(part, base, catalogue)
        if part.key not in free:
            kept[part.key] = chosen
            options.append([current])
            continue
        want = named.get(part.key)
        if want is None and part.key == "feature_wall" and "main_wall" in brief.only_parts:
            want = named.get("main_wall")
        choices = _from_look(part, look, brief, catalogue)
        if want:
            match = [o for o in choices if _grants(o, want, catalogue)]
            found = match or _from_catalogue(part, want, look, brief, catalogue)
            if not found and want.material:
                loose = Want(material=want.material)
                found = _from_catalogue(part, loose, look, brief, catalogue)
                if found:
                    material = _wish_text(loose).capitalize()
                    notes.append(f"{material} does not come in {want.colour}, so I used the closest shade.")
            if not found and want.colour:
                found = _from_catalogue(part, Want(colour=want.colour), look, brief, catalogue)
            if found:
                asked = f"You asked for {_wish_text(want)} here."
                options.append([replace(o, reason=asked, kind="wish") for o in found])
                continue
            notes.append(f"Nothing in the catalogue matches “{_wish_text(want)}” for the {part.name.lower()}.")
        if not choices:
            choices = _from_catalogue(part, Want(), look, brief, catalogue)
        held = [catalogue.materials.get(a.material_id) for a in chosen]  # None: a deleted material of their own
        usable = chosen and all(m is None or _allowed(m, brief) for m in held)
        if edit and usable and part.key not in must_change:
            kept[part.key] = chosen
            choices = [current] + [replace(o, fit=o.fit * 3 // 4) for o in choices]
        elif part.key in must_change:
            choices = [o for o in choices if o.material_id != current.material_id] or choices
        if part.key not in must_change or not choices:
            choices = [*choices, Option(0, 0, kind="none")]
        options.append(choices)

    wishes = 0
    for bit, want in enumerate([w for w in brief.wants if w.part is None][:MAX_WISHES]):
        flag, hit = 1 << bit, False
        for i, part in enumerate(parts):
            if part.key not in free:
                continue
            if part.key not in named and not any(_grants(o, want, catalogue) for o in options[i]):
                options[i] = _from_catalogue(part, want, look, brief, catalogue) + options[i]
            options[i] = [
                replace(o, grants=o.grants | flag, reason=o.reason or f"You asked for {_wish_text(want)}.")
                if _grants(o, want, catalogue)
                else o
                for o in options[i]
            ]
            hit |= any(o.grants & flag for o in options[i])
        if hit:
            wishes |= flag
        else:
            notes.append(f"Nothing in the catalogue matches “{_wish_text(want)}” here.")
    return Problem(parts, options, wishes, notes, kept)


def _closest_look(base: Design) -> str | None:
    """The look that shares most materials with the open design."""
    used = {a.material_id for a in base.assignments}
    if not used:
        return None
    return max(looks(), key=lambda k: len(used & {o[0] for slot in looks()[k]["slots"].values() for o in slot}))


def _understood(brief: Brief) -> list[str]:
    out = [f"{looks()[brief.look]['title']} look"] if brief.look else []
    if brief.budget is not None:
        out.append(f"At most {rupees(brief.budget)}")
    elif brief.cheaper:
        out.append("A lower cost")
    for w in brief.wants:
        where = f" on the {_NAMES[w.part][0].lower()}" if w.part else ""
        out.append(f"{_wish_text(w)}{where}".capitalize())
    out += [f"No {_GROUP_NAMES.get(g, g)}" for g in brief.avoid]
    if brief.only_materials:
        out.append("Only " + " and ".join(_GROUP_NAMES.get(g, g) for g in brief.only_materials))
    if brief.only_parts:
        out.append("Change only the " + " and ".join(_NAMES[p][0].lower() for p in brief.only_parts))
    return out + [f"{_NAMES[p][0]} stays as it is" for p in brief.keep_parts]


def _title(brief: Brief, look: str, base: Design, project: Project, skip: str | None) -> str:
    if brief.look or not base.assignments:
        name = looks()[look]["title"]
    else:
        name = re.sub(r", changed( \d+)?$", "", base.name) + ", changed"
    used = {d.name for d in project.designs if d.id != skip}
    return next(n for n in (name, *(f"{name} {i}" for i in range(2, 99))) if n not in used)[:80]


def suggest(
    db: Session,
    user: User,
    project: Project,
    base: Design,
    message: str,
    previous: Brief | None = None,
    rewrite: Design | None = None,
) -> tuple[Design, dict]:
    """Build a design for the request. `rewrite` is an earlier suggestion that this one replaces."""
    clock = time.perf_counter()
    brief, reading = read(message)
    if brief == Brief():
        raise NoDesign(
            "I could not find a look, a material or a budget in that. Try “warm wood, under ₹80,000” or “slate on the "
            "pillar”."
        )
    if previous:
        brief = merge(previous, brief)
    read_ms = (time.perf_counter() - clock) * 1000

    clock = time.perf_counter()
    owned = or_(Material.owner_id.is_(None), Material.owner_id == user.id)
    materials = {m.id: m for m in db.scalars(select(Material).where(owned).order_by(Material.sort, Material.name))}
    catalogue = Catalogue(materials, workflow.edited_rates(base))
    parts = parts_of(project)
    if not parts:
        raise NoDesign("Mark the walls or other surfaces in Sections first.")
    base_total = sum(_kept(p, base, catalogue)[0].cost for p in parts) / 100

    notes = []
    look = brief.look or _closest_look(base)
    if look is None and brief.budget is None and not brief.cheaper:
        look = "modern"
        if not all(w.part for w in brief.wants) or not brief.wants:
            notes.append("You did not name a style, so I started from Modern.")
    problems = {k: _problem(brief, k, parts, base, catalogue) for k in ([look] if look else looks())}
    price_ms = (time.perf_counter() - clock) * 1000

    clock = time.perf_counter()
    weights = weights_of([p.size for p in parts])
    results = [(k, p, search(p.options, weights, p.wishes)) for k, p in problems.items()]
    budget = round(brief.budget * 100) if brief.budget is not None else None
    if budget is None and brief.cheaper:
        full = max(r[2][-1].cost for r in results)
        budget = round(base_total * 80 if base_total else full * 0.6) // 50000 * 50000 or None  # whole 500 rupees
        what = f"20% less than {base.name}" if base_total else "60% of the full version"
        if budget:
            notes.append(f"You did not give a number, so I aimed for {what}: {rupees(budget / 100)}.")
            brief = brief.model_copy(update={"budget": budget / 100})  # holds for the next follow-up too

    def quality(result) -> float:
        best = best_within(result[2], budget)
        return best.score / max(result[2][-1].score, 1) if best else -1

    look, problem, plans = max(results, key=quality)
    chosen, ideal = best_within(plans, budget), plans[-1]
    if len(results) > 1:
        title = looks()[look]["title"]
        notes.append(f"You did not name a style. Of the six, {title} keeps most of its look at this cost.")
    changed = chosen and any(problem.options[i][k].kind in ("look", "wish") for i, k in enumerate(chosen.picks))
    if not changed:
        raise NoDesign(_why_not(budget, plans, problem))
    search_ms = (time.perf_counter() - clock) * 1000

    title = _title(brief, look, base, project, rewrite.id if rewrite else None)
    design = _write(db, project, problem, chosen, catalogue, rewrite, title)
    answer = {
        "design_id": design.id,
        "request": message,
        "understood": _understood(brief),
        "total": chosen.cost / 100,
        "budget": budget / 100 if budget is not None else None,
        "full_total": ideal.cost / 100,
        "choices": _choices(problem, chosen, catalogue),
        "savings": _savings(problem, chosen, ideal, catalogue),
        "upgrade": _upgrade(problem, chosen, plans, budget, catalogue),
        "notes": notes + problem.notes,
        "brief": brief.model_dump(),
        "how": {
            **reading,
            "options": sum(len(o) for o in problem.options),
            "combinations": prod(len(o) for o in problem.options),
            "ms": {"read": round(read_ms, 1), "price": round(price_ms, 1), "search": round(search_ms, 1)},
        },
    }
    return design, answer


def read(message: str) -> tuple[Brief, dict]:
    """Claude if this server is set up for it, otherwise (or if it fails) the local reader."""
    if llm_reader.enabled():
        try:
            return llm_reader.read(message), {"reader": "claude", "model": llm_reader.model()}
        except llm_reader.ReaderFailed as e:
            brief, found = read_locally(message)
            return brief, {"reader": "local", "fallback": str(e), **found}
    brief, found = read_locally(message)
    return brief, {"reader": "local", **found}


def _why_not(budget: int | None, plans: list[Plan], problem: Problem) -> str:
    for plan in plans:
        picks = [problem.options[i][k] for i, k in enumerate(plan.picks)]
        if any(o.kind in ("look", "wish") for o in picks) and budget is not None and plan.cost > budget:
            names = [p.name.lower() for p, o in zip(problem.parts, picks, strict=True) if o.kind in ("look", "wish")]
            return (
                f"Nothing fits in {rupees(budget / 100)}. The smallest change that does what you asked is the "
                f"{' and '.join(names[:3])}, for {rupees(plan.cost / 100 + 0.5)}."
            )
    if problem.notes:
        return " ".join(problem.notes)
    return "That would leave the design as it is. Name a look, a material or a part to change."


def _write(
    db: Session,
    project: Project,
    problem: Problem,
    chosen: Plan,
    catalogue: Catalogue,
    rewrite: Design | None,
    name: str,
) -> Design:
    if rewrite:
        design = rewrite
        design.name = name
    else:
        if len(project.designs) >= workflow.MAX_DESIGNS:
            raise workflow.WorkflowError(f"A project can hold {workflow.MAX_DESIGNS} designs. Delete one first.")
        version = max((d.version for d in project.designs), default=0) + 1
        design = Design(project_id=project.id, version=version, name=name)
        db.add(design)
        db.flush()
    regions = {r.id: r for r in project.regions}
    columns = [c.name for c in Assignment.__table__.columns if c.name not in ("id", "design_id")]
    copies = {key: [{c: getattr(a, c) for c in columns} for a in rows] for key, rows in problem.kept.items()}
    if rewrite:
        design.assignments.clear()
        db.flush()
    for part, options, pick in zip(problem.parts, problem.options, chosen.picks, strict=True):
        option = options[pick]
        if option.kind == "kept":
            for fields in copies[part.key]:
                db.add(Assignment(design_id=design.id, **fields))
        elif option.material_id:
            m = catalogue.materials[option.material_id]
            for r in part.regions:
                rates = catalogue.rates.get(m.id)
                workflow.assign_material(db, design, regions[r.id], m, option.color, rates)
    project.active_design_id = design.id
    db.commit()
    workflow.refresh_estimates(db, project)
    return design


# --- The explanation ---------------------------------------------------------------------------------------------


def _label(option: Option, catalogue: Catalogue) -> str:
    return option.label or (catalogue.materials[option.material_id].name if option.material_id else "As it is")


def _picked(problem: Problem, plan: Plan) -> list[Option]:
    return [problem.options[i][k] for i, k in enumerate(plan.picks)]


def _choices(problem: Problem, plan: Plan, catalogue: Catalogue) -> list[dict]:
    return [
        {
            "part": part.name,
            "region_ids": [r.id for r in part.regions],
            "material": _label(o, catalogue),
            "material_id": o.material_id,
            "color": o.color,
            "cost": o.cost / 100,
            "reason": o.reason,
            "kind": o.kind,
        }
        for part, o in zip(problem.parts, _picked(problem, plan), strict=True)
    ]


def _savings(problem: Problem, plan: Plan, ideal: Plan, catalogue: Catalogue) -> list[dict]:
    """Where the budget made the design simpler than the full version of the look, largest saving first."""
    out = [
        {
            "part": part.name,
            "instead_of": _label(full, catalogue),
            "used": _label(now, catalogue),
            "saves": (full.cost - now.cost) / 100,
        }
        for part, now, full in zip(problem.parts, _picked(problem, plan), _picked(problem, ideal), strict=True)
        if now is not full and full.cost > now.cost
    ]
    return sorted(out, key=lambda s: -s["saves"])


def _upgrade(problem: Problem, plan: Plan, plans: list[Plan], budget: int | None, catalogue: Catalogue) -> dict | None:
    """The next better design just above the budget, if one part explains the difference."""
    if budget is None:
        return None
    now = _picked(problem, plan)
    for better in plans:
        if better.cost <= budget or better.cost > budget * 1.35:
            continue
        diff = [
            (part, a, b) for part, a, b in zip(problem.parts, now, _picked(problem, better), strict=True) if a is not b
        ]
        if len(diff) == 1 and diff[0][2].material_id:
            part, _, after = diff[0]
            limit = -(-better.cost // 50000) * 500  # round the new limit up to the next 500 rupees
            return {
                "part": part.name,
                "material": _label(after, catalogue),
                "extra": (better.cost - plan.cost) / 100,
                "budget": limit,
            }
    return None
