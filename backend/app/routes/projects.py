from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Design, Project, User
from app.routes.common import (
    changing,
    find_design,
    new_project,
    one_at_a_time,
    owned_project,
    project_out,
    project_summary,
    with_photo,
)
from app.schemas.api import DesignCreate, DesignUpdate, ProjectCreate, ProjectUpdate, RedesignIn
from app.services import images, workflow
from app.services.ai_redesign import RedesignFailed, provider
from app.services.auth import current_user
from app.services.limits import HOUR, MINUTE, ai_turn, check_paid, disk_space, render_turn, throttle
from app.services.segmentation import MIN_BUILDING_SHARE, building_share

router = APIRouter(prefix="/api/projects", tags=["Projects"])
_PRIVATE = {"Cache-Control": "private, max-age=86400"}


def _file(folder: Path, name: str | None) -> FileResponse:
    if not name or not (folder / name).exists():
        raise HTTPException(404, "This image was not found.")
    return FileResponse(folder / name, headers=_PRIVATE)


@router.get("")
def list_projects(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Project).filter_by(user_id=user.id).order_by(Project.updated_at.desc()))
    return [project_summary(p) for p in rows]


@router.post("", status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    with one_at_a_time(user.id):
        p = new_project(db, user, body)
        db.commit()
    db.refresh(p)
    return project_out(p)


@router.post(
    "/upload",
    status_code=201,
    summary="Validate and store a house photo",
    # The largest photo, and 1 MB for the rest of the form
    max_body_size=(get_settings().max_upload_mb + 1) * 1024 * 1024,
    dependencies=[throttle("upload", 30, HOUR), disk_space, ai_turn],
)
def upload(
    file: UploadFile | None = File(None),
    project_id: str | None = Form(None),
    name: str | None = Form(None, max_length=80),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Adds the photo to `project_id`, or creates a new project. Replacing a photo clears its regions."""
    if file is None or not file.filename:
        raise HTTPException(400, {"code": "missing", "message": "No photo was sent.", "hint": "Choose a JPG or PNG."})
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(limit + 1)
    project = owned_project(project_id, db, user) if project_id else None
    # The slow part comes first, so that nobody waits for the database in the meantime
    folder, key = get_settings().uploads_dir, project.id if project else uuid4().hex
    db.rollback()
    try:
        info = images.validate_and_store(data, key)
    except images.ImageRejected as e:
        raise HTTPException(422, {"code": e.code, "message": str(e), "hint": e.hint}) from e
    try:
        share = building_share(images.load_rgb(folder / info["working_path"]))
        if share is not None and share < MIN_BUILDING_SHARE:
            info["quality"]["warnings"].insert(
                0, "No building structure could be identified confidently. Please check this is an exterior photo."
            )
        info["quality"]["building_share"] = round(share, 2) if share is not None else None

        with changing(db, project) if project else one_at_a_time(user.id):
            if project is None:
                name = (name or "").strip() or "My house"
                project = new_project(db, user, ProjectCreate(name=name), key)
            workflow.delete_project_files(project)
            project.regions.clear()
            project.calibration = None
            for d in project.designs:
                d.overlay_path = d.ai_path = d.overlay_signature = d.ai_signature = None
                d.shown, d.estimate = "overlay", None
            project.original_path, project.working_path = None, info["working_path"]
            project.image_width, project.image_height = info["width"], info["height"]
            project.image_quality = info["quality"]
            db.commit()
    except Exception:
        images.remove(folder, info["working_path"])
        raise
    db.refresh(project)
    return {**project_out(project), "message": "Image uploaded successfully."}


@router.get("/{project_id}")
def get_project(project: Project = Depends(owned_project)):
    return project_out(project)


@router.put("/{project_id}")
def update_project(body: ProjectUpdate, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    if body.active_design_id:
        find_design(project, body.active_design_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(project, k, v)
    db.commit()
    if body.storeys:  # the assumed scale can rest on the number of floors
        workflow.refresh_estimates(db, project)
    return project_out(project)


@router.delete("/{project_id}", status_code=204)
def delete_project(project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    workflow.delete_project_files(project)
    db.delete(project)
    db.commit()


@router.get("/{project_id}/image", summary="The photo, only for its owner")
def get_image(project: Project = Depends(with_photo)):
    return _file(get_settings().uploads_dir, project.working_path)


# --- Design versions


@router.post("/{project_id}/designs", status_code=201, tags=["Designs"])
def create_design(body: DesignCreate, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    with changing(db, project):
        if len(project.designs) >= workflow.MAX_DESIGNS:
            raise HTTPException(409, f"A project can hold {workflow.MAX_DESIGNS} designs. Delete one first.")
        version = max((d.version for d in project.designs), default=0) + 1
        d = Design(project_id=project.id, version=version, name=body.name or f"Design {version}")
        db.add(d)
        db.flush()
        if body.copy_from:
            for a in find_design(project, body.copy_from).assignments:
                fields = {c.name: getattr(a, c.name) for c in a.__table__.columns if c.name not in ("id", "design_id")}
                db.add(type(a)(design_id=d.id, **fields))
        project.active_design_id = d.id
        db.commit()
    db.refresh(project)
    return project_out(project)


@router.put("/{project_id}/designs/{design_id}", tags=["Designs"])
def update_design(
    design_id: str, body: DesignUpdate, project: Project = Depends(owned_project), db: Session = Depends(get_db)
):
    d = find_design(project, design_id)
    if body.shown == "ai" and not d.ai_path:
        raise HTTPException(409, "This design has no AI version yet.")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(d, k, v)
    db.commit()
    return project_out(project)


@router.delete("/{project_id}/designs/{design_id}", tags=["Designs"])
def delete_design(design_id: str, project: Project = Depends(owned_project), db: Session = Depends(get_db)):
    d = find_design(project, design_id)
    if len(project.designs) == 1:
        raise HTTPException(409, "A project needs at least one design.")
    workflow.delete_design_files(d)
    project.designs.remove(d)
    if project.active_design_id == d.id:
        project.active_design_id = project.designs[0].id
    db.commit()
    return project_out(project)


@router.get("/{project_id}/designs/{design_id}/image", tags=["Designs"])
def design_image(design_id: str, project: Project = Depends(owned_project)):
    return _file(get_settings().generated_dir, workflow.shown_image(find_design(project, design_id)))


@router.post(
    "/{project_id}/redesign",
    tags=["Designs"],
    summary="Render the redesigned house",
    dependencies=[throttle("render", 60, MINUTE), render_turn],
)
def redesign(
    body: RedesignIn,
    request: Request,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if body.mode == "ai" and provider():
        check_paid(request, user, 20)
    try:
        workflow.render_design(db, project, find_design(project, body.design_id), body.mode)
    except RedesignFailed as e:
        raise HTTPException(502, str(e)) from e
    return project_out(project)
