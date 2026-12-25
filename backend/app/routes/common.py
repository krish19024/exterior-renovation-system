from fastapi import Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Design, Project, Region, User
from app.schemas.api import ProjectCreate
from app.services import workflow
from app.services.auth import current_user
from app.services.masks import REGION_TYPES


def new_project(db: Session, user: User, body: ProjectCreate) -> Project:
    p = Project(user_id=user.id, **body.model_dump())
    db.add(p)
    db.flush()
    d = Design(project_id=p.id, version=1, name="Design 1")
    db.add(d)
    db.flush()
    p.active_design_id = d.id
    return p


def owned_project(project_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)) -> Project:
    """Ownership is enforced here for every project route. Other people's projects look like missing ones."""
    project = db.get(Project, project_id)
    if project is None or project.user_id != user.id:
        raise HTTPException(404, "This project was not found.")
    return project


def with_photo(project: Project = Depends(owned_project)) -> Project:
    if not project.working_path:
        raise HTTPException(409, "Upload a photo first.")
    return project


def find_region(project: Project, region_id: str) -> Region:
    region = next((r for r in project.regions if r.id == region_id), None)
    if region is None:
        raise HTTPException(404, "This region was not found in the project.")
    return region


def find_design(project: Project, design_id: str | None) -> Design:
    wanted = design_id or project.active_design_id
    design = next((d for d in project.designs if d.id == wanted), None)
    if design is None:
        raise HTTPException(404, "This design was not found in the project.")
    return design


def region_out(r: Region) -> dict:
    return {
        "id": r.id,
        "code": f"R{r.number}",
        "type": r.type,
        "type_label": REGION_TYPES[r.type],
        "name": r.name,
        "polygon": r.polygon,
        "source": r.source,
        "confidence": r.confidence,
        "confirmed": r.confirmed,
        "measurement": r.measurement or {},
    }


def assignment_out(a) -> dict:
    return {
        "id": a.id,
        "design_id": a.design_id,
        "region_id": a.region_id,
        "material_id": a.material_id,
        "material_name": a.material_name,
        "rates_edited": a.rates_edited,
        **{f: getattr(a, f) for f in workflow.SNAPSHOT_FIELDS},
    }


def design_out(project: Project, d: Design) -> dict:
    shown = workflow.shown_image(d)
    base = f"/api/projects/{project.id}/designs/{d.id}/image"
    return {
        "id": d.id,
        "version": d.version,
        "name": d.name,
        "shown": d.shown,
        "image_url": f"{base}?v={shown}" if shown else None,
        "has_ai": bool(d.ai_path),
        "stale": workflow.is_stale(project, d),
        "rendered_at": d.rendered_at,
        "assignments": [assignment_out(a) for a in d.assignments],
        "grand_total": d.estimate.grand_total if d.estimate else None,
    }


def project_status(p: Project) -> str:
    if not p.working_path:
        return "photo"
    if not p.regions or not all(r.confirmed for r in p.regions):
        return "regions"
    design = next((d for d in p.designs if d.id == p.active_design_id), None)
    if not design or not design.assignments:
        return "materials"
    if not workflow.shown_image(design):
        return "preview"
    return "estimate" if not design.estimate else "report"


def project_summary(p: Project) -> dict:
    design = next((d for d in p.designs if d.id == p.active_design_id), None)
    cover = f"/api/projects/{p.id}/image?v={p.working_path}" if p.working_path else None
    if design and workflow.shown_image(design):
        cover = design_out(p, design)["image_url"]
    return {
        "id": p.id,
        "name": p.name,
        "status": project_status(p),
        "created_at": p.created_at,
        "updated_at": p.updated_at,
        "cover_url": cover,
        "region_count": len(p.regions),
        "design_count": len(p.designs),
        "design_name": design.name if design else None,
        "grand_total": design.estimate.grand_total if design and design.estimate else None,
    }


def project_out(p: Project) -> dict:
    return {
        **project_summary(p),
        "notes": p.notes,
        "storeys": p.storeys,
        "image": {
            "url": f"/api/projects/{p.id}/image?v={p.working_path}",
            "width": p.image_width,
            "height": p.image_height,
            "quality": p.image_quality,
        }
        if p.working_path
        else None,
        "calibration": p.calibration,
        "active_design_id": p.active_design_id,
        "regions": [region_out(r) for r in p.regions],
        "designs": [design_out(p, d) for d in p.designs],
    }
