"""The sample house: a finished project that anyone can open without a photo of their own."""

import json
import shutil

from sqlalchemy.orm import Session

from app.config import APP_DIR, get_settings
from app.models import Design, Material, Project, Region
from app.services import images, workflow

FOLDER = APP_DIR / "assets" / "sample"


def data() -> dict:
    return json.loads((FOLDER / "sample.json").read_text(encoding="utf-8"))


def fill(db: Session, project: Project) -> None:
    """Turn a new, empty project into the sample house. The pictures are already rendered, so it opens at once."""
    d = data()
    info = images.validate_and_store((FOLDER / "house.jpg").read_bytes(), project.id)
    project.original_path, project.working_path = info["original_path"], info["working_path"]
    project.image_width, project.image_height = info["width"], info["height"]
    project.image_quality = {**info["quality"], "warnings": []}
    project.calibration, project.storeys = d["calibration"], d["storeys"]
    for n, s in enumerate(d["sections"], 1):
        section = Region(
            project_id=project.id, number=n, type=s["type"], name=s["name"], polygon=s["polygon"], confirmed=True
        )
        section.measurement = {}
        project.regions.append(section)
    db.flush()
    for section in project.regions:
        workflow.store_mask(project, section)
    shutil.copyfile(FOLDER / "depth.png", workflow.depth_path(project))

    by_name = {r.name: r for r in project.regions}
    for version, row in enumerate(d["designs"], 1):
        design = next((x for x in project.designs if x.version == version), None)
        if design is None:
            design = Design(project_id=project.id, version=version, name=row["name"])
            db.add(design)
        design.name = row["name"]
        db.flush()
        for name, (material_id, color) in row["materials"].items():
            workflow.assign_material(db, design, by_name[name], db.get(Material, material_id), color)
        db.flush()
        db.refresh(design)
        design.overlay_path = f"{design.id}_sample.jpg"
        shutil.copyfile(FOLDER / row["picture"], get_settings().generated_dir / design.overlay_path)
    db.commit()
    db.expire_all()
    for design in project.designs:
        design.overlay_signature = workflow.signature(project, design)
        workflow.estimate_design(db, project, design)
