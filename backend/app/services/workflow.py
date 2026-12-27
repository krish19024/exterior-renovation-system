"""Glue between stored projects and the pure services (measurement, cost, rendering)."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Assignment, Design, Estimate, Material, Project, Region
from app.services import images
from app.services.ai_redesign import build_prompt, redesign
from app.services.cost import CostInput, calculate_costs
from app.services.limits import drawing
from app.services.masks import OPENINGS, REGION_TYPES, Shape, build_masks
from app.services.measurement import (
    METHOD_LABELS,
    MeasureInput,
    Scale,
    assumed_scale,
    measure_regions,
    scale_from_calibration,
    summarise,
)
from app.services.renderer import Finish, render_overlay
from app.utils.geometry import polygon_mask

SNAPSHOT_FIELDS = (
    "category",
    "calc_type",
    "unit",
    "texture",
    "color",
    "coverage",
    "coats",
    "tile_width_ft",
    "tile_height_ft",
    "material_rate",
    "labour_rate",
    "wastage_pct",
)


MAX_DESIGNS = 12


class WorkflowError(ValueError):
    pass


def shapes_of(project: Project) -> list[Shape]:
    return [Shape(r.id, r.type, r.polygon) for r in project.regions]


def scale_of(project: Project) -> Scale:
    if project.calibration:
        return scale_from_calibration(project.calibration, project.image_width, project.image_height)
    s = get_settings()
    return assumed_scale(
        shapes_of(project),
        project.storeys,
        project.image_height or 1000,
        {"door": s.default_door_height_ft, "window": s.default_window_height_ft, "storey": s.default_storey_height_ft},
    )


def measurements(project: Project) -> dict:
    if not project.regions:
        return {"regions": [], "summary": summarise([]), "scale": None}
    scale = scale_of(project)
    rows = measure_regions(
        [
            MeasureInput(Shape(r.id, r.type, r.polygon), f"R{r.number}", r.name, r.measurement or {}, r.confirmed)
            for r in project.regions
        ],
        scale,
        project.image_width,
        project.image_height,
    )
    return {
        "regions": rows,
        "summary": summarise(rows),
        "scale": {
            "feet_per_pixel": round(scale.feet_per_pixel(), 6),
            "method": scale.method,
            "method_label": METHOD_LABELS[scale.method],
            "note": scale.note,
            "perspective_corrected": scale.perspective,
        },
    }


def check_compatible(region_type: str, calc_type: str) -> None:
    label = REGION_TYPES[region_type].lower()
    if region_type in OPENINGS:
        raise WorkflowError(f"A {label} is kept as it is, so it cannot take a material.")
    if region_type == "railing" and calc_type != "length":
        raise WorkflowError("Railings need a railing material, priced per running foot.")
    if region_type != "railing" and calc_type == "length":
        raise WorkflowError(f"A railing cannot cover a {label}. Mark a separate railing region for it.")


def edited_rates(design: Design) -> dict[str, SimpleNamespace]:
    """Rates the user replaced with a contractor's. The same material keeps them on every other section too."""
    order = {r.id: r.number for r in design.project.regions}
    edited = sorted((a for a in design.assignments if a.rates_edited), key=lambda a: -order.get(a.region_id, 0))
    return {a.material_id: SimpleNamespace(**{f: getattr(a, f) for f in SNAPSHOT_FIELDS}) for a in edited}


def assign_material(
    db: Session,
    design: Design,
    region: Region,
    material: Material,
    color: str | None,
    rates: SimpleNamespace | None = None,
) -> Assignment:
    check_compatible(region.type, material.calc_type)
    source = rates or edited_rates(design).get(material.id, material)
    a = db.scalar(select(Assignment).filter_by(design_id=design.id, region_id=region.id))
    if a is None:
        a = Assignment(design_id=design.id, region_id=region.id, project_id=design.project_id)
        db.add(a)
    if a.material_id != material.id:
        # Snapshot: later catalogue edits never change an estimate that was already saved
        for f in SNAPSHOT_FIELDS:
            setattr(a, f, getattr(source, f))
        a.material_id, a.material_name = material.id, material.name
        a.color, a.rates_edited = material.color, source is not material
    if color:
        a.color = color
    return a


def cost_input(row: dict, rates, material_id: str, material_name: str, assignment_id: str | None = None) -> CostInput:
    """One measured section with one material. `rates` is a catalogue material or a saved choice."""
    return CostInput(
        region_id=row["region_id"],
        region_code=row["code"],
        region_name=row["name"],
        region_type=row["type"],
        material_id=material_id,
        material_name=material_name,
        category=rates.category,
        calc_type=rates.calc_type,
        unit=rates.unit,
        measure=row["length_ft"] if rates.calc_type == "length" else row["net_area"],
        coverage=rates.coverage,
        coats=rates.coats,
        wastage_pct=rates.wastage_pct,
        material_rate=rates.material_rate,
        labour_rate=rates.labour_rate,
        tile_width_ft=rates.tile_width_ft,
        tile_height_ft=rates.tile_height_ft,
        color=rates.color,
        assignment_id=assignment_id,
        method=row["method"],
        method_label=row["method_label"],
    )


def price_table(project: Project, design: Design, materials: list[Material]) -> dict:
    """What every material would cost on every section, and what the design costs now. Nothing is saved."""
    rows = {r["region_id"]: r for r in measurements(project)["regions"] if r["type"] not in OPENINGS}
    edited = edited_rates(design)
    table = {
        region_id: {
            m.id: calculate_costs([cost_input(row, edited.get(m.id, m), m.id, m.name)])["grand_total"]
            for m in materials
            if (m.calc_type == "length") == (row["type"] == "railing")
        }
        for region_id, row in rows.items()
    }
    lines = calculate_costs(
        [cost_input(rows[a.region_id], a, a.material_id, a.material_name) for a in design.assignments]
    )
    return {
        "design_id": design.id,
        "sections": table,
        "chosen": {x["region_id"]: x["total_cost"] for x in lines["lines"]},
        "measures": {
            i: {"area": r["net_area"], "length": r["length_ft"] if r["type"] == "railing" else None}
            for i, r in rows.items()
        },
        "total": lines["grand_total"],
    }


def signature(project: Project, design: Design) -> str:
    """Changes whenever the picture would change, but not when only prices change."""
    data = {
        "image": project.working_path,
        "calibration": project.calibration,
        "storeys": project.storeys,
        "regions": [[r.id, r.type, r.polygon] for r in project.regions],
        "materials": sorted(
            [a.region_id, a.texture, a.color, a.tile_width_ft, a.tile_height_ft] for a in design.assignments
        ),
    }
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def photo_of(project: Project) -> np.ndarray:
    if not project.working_path:
        raise WorkflowError("Upload a photo first.")
    path = get_settings().uploads_dir / project.working_path
    if not path.exists():
        raise WorkflowError("The photo file for this project is missing. Upload it again.")
    return images.load_rgb(path)


def _finishes(design: Design) -> dict[str, Finish]:
    if not design.assignments:
        raise WorkflowError("Choose at least one material first.")
    return {a.region_id: Finish(a.texture, a.color, a.tile_width_ft, a.tile_height_ft) for a in design.assignments}


def _stamp(design: Design) -> str:
    return f"{design.id}_{datetime.now(UTC):%H%M%S%f}"


def _keep(db: Session, folder: Path, new: str | None, old: str | None) -> None:
    """Commit a new picture and drop the old one. If the project was deleted meanwhile, the new one goes too."""
    try:
        db.commit()
    except Exception:
        images.remove(folder, new)
        raise
    images.remove(folder, old)


def render_design(db: Session, project: Project, design: Design, mode: str) -> None:
    folder = get_settings().generated_dir
    photo, finishes, sig = photo_of(project), _finishes(design), signature(project, design)
    current = design.overlay_path and design.overlay_signature == sig and (folder / design.overlay_path).exists()
    old = name = None
    if current:
        overlay = images.load_rgb(folder / design.overlay_path)
    else:
        with drawing:
            overlay = render_overlay(photo, shapes_of(project), finishes, scale_of(project))
        old, name = design.overlay_path, f"{_stamp(design)}_overlay.jpg"
        images.save_rgb(overlay, folder / name)
        design.overlay_path, design.overlay_signature = name, sig
    design.shown = "overlay"
    design.rendered_at = datetime.now(UTC).replace(tzinfo=None)
    # Commit now: a failed or slow AI call must not lose the overlay or hold a database lock
    _keep(db, folder, name, old)

    if mode == "ai":
        masks = build_masks(shapes_of(project), project.image_width, project.image_height)
        mask = np.zeros((project.image_height, project.image_width), bool)
        for a in design.assignments:
            mask |= masks.owned[a.region_id]
        prompt = build_prompt([(a.region.name, a.material_name, a.color) for a in design.assignments])
        result = redesign(photo, overlay, mask, prompt)
        old, name = design.ai_path, f"{_stamp(design)}_ai.jpg"
        images.save_rgb(result, folder / name)
        design.ai_path, design.ai_signature, design.shown = name, sig, "ai"
        _keep(db, folder, name, old)


def shown_image(design: Design) -> str | None:
    return design.ai_path if design.shown == "ai" and design.ai_path else design.overlay_path


def is_stale(project: Project, design: Design) -> bool:
    if not shown_image(design):
        return False
    used = design.ai_signature if design.shown == "ai" and design.ai_path else design.overlay_signature
    return used != signature(project, design)


def refresh_estimates(db: Session, project: Project) -> None:
    """Call after a change to sections, sizes, materials or rates, so that no saved total is out of date."""
    db.expire_all()
    saved = [d for d in project.designs if d.estimate]
    if not saved:
        return
    m = measurements(project)
    for d in saved:
        if d.assignments:
            estimate_design(db, project, d, m)
        else:
            d.estimate = None
    db.commit()


def estimate_design(db: Session, project: Project, design: Design, measured: dict | None = None) -> dict:
    """Calculate, save and return the estimate. The screen and the PDF both come through here."""
    m = measured or measurements(project)
    by_region = {r["region_id"]: r for r in m["regions"]}
    order = {r.id: r.number for r in project.regions}
    items = [
        cost_input(by_region[a.region_id], a, a.material_id, a.material_name, a.id)
        for a in sorted(design.assignments, key=lambda a: order[a.region_id])
    ]
    result = calculate_costs(items)
    covered = {i.region_id for i in items}
    warnings = [
        f"{r['name']} has no visible area left after openings and overlaps are removed."
        for r in m["regions"]
        if r["region_id"] in covered and r["net_area"] <= 0
    ]
    if any(x["method"] == "assumption_estimate" for x in result["lines"]):
        warnings.append("Some sizes rest on standard assumptions. Give one real measurement for a better estimate.")
    if (
        any(x["method"] in ("assumption_estimate", "reference_estimate") for x in result["lines"])
        and not m["scale"]["perspective_corrected"]
    ):
        warnings.append(
            "One scale is used for the whole photo. Sections nearer the camera than the reference come out too large, "
            "and farther ones too small. Type their real size if you know it."
        )
    result |= {
        "design_id": design.id,
        "design_name": design.name,
        "measurements": m,
        "total_area": round(sum(x["measure"] for x in result["lines"] if x["measure_unit"] == "sq ft"), 2),
        "total_length": round(sum(x["measure"] for x in result["lines"] if x["measure_unit"] == "running ft"), 2),
        "cladding_area": round(
            sum(x["measure"] for x in result["lines"] if x["category"] in ("Stone Cladding", "Tiles", "Panels")), 2
        ),
        "regions_without_material": [
            r["name"] for r in m["regions"] if r["region_id"] not in covered and r["type"] not in OPENINGS
        ],
        "warnings": warnings,
        "currency": "INR",
    }
    e = design.estimate or Estimate(project_id=project.id, design_id=design.id)
    for f in ("total_area", "total_length", "material_cost", "labour_cost", "grand_total"):
        setattr(e, f, result[f])
    e.breakdown = result
    design.estimate = e
    db.commit()
    return result


def store_mask(project: Project, region: Region) -> None:
    """White = inside the region, black = background."""
    folder = get_settings().generated_dir
    folder.mkdir(parents=True, exist_ok=True)
    region.mask_path = f"mask_{region.id}.png"
    mask = polygon_mask(region.polygon, project.image_width, project.image_height)
    Image.fromarray(mask).save(folder / region.mask_path)


def delete_design_files(design: Design) -> None:
    images.remove(get_settings().generated_dir, design.overlay_path, design.ai_path)


def depth_path(project: Project) -> Path:
    """Named after the photo, so a new photo never shows the depth of the old one."""
    return get_settings().generated_dir / f"depth_{Path(project.working_path).stem}.png"


def delete_project_files(project: Project) -> None:
    s = get_settings()
    images.remove(s.uploads_dir, project.original_path, project.working_path)
    if project.working_path:
        depth_path(project).unlink(missing_ok=True)
    for r in project.regions:
        images.remove(s.generated_dir, r.mask_path)
    for d in project.designs:
        delete_design_files(d)
    if s.reports_dir.exists():
        for f in s.reports_dir.glob(f"{project.id}_*.pdf"):
            f.unlink(missing_ok=True)
