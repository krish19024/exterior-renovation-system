import json
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import AfterValidator, Field, StringConstraints
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import APP_DIR
from app.database import get_db
from app.models import Material, Project, User
from app.routes.common import changing, find_design, new_project, one_at_a_time, project_out, with_photo
from app.schemas.api import Body, ProjectCreate
from app.services import assistant, depth, limits, llm_reader, sample, workflow
from app.services.ai_models import ModelUnavailable
from app.services.auth import current_user
from app.services.brief import Brief
from app.services.limits import HOUR, MINUTE, ai_turn, disk_space, throttle
from app.services.masks import OPENINGS

router = APIRouter(prefix="/api/projects", tags=["Design assistant"])
results = APIRouter(prefix="/api", tags=["System"])


def _reasonable(brief: Brief) -> Brief:
    """The browser sends the last brief back, so it is checked like any other input."""
    if brief.budget is not None and not 0 <= brief.budget <= 1e12:
        raise ValueError("Give a budget between 0 and 1,00,000 crore rupees.")
    if any(len(v) > 40 for v in brief.model_dump().values() if isinstance(v, list)):
        raise ValueError("That is too many wishes at once.")
    return brief


class AssistantIn(Body):
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=300)]
    design_id: str | None = Field(None, description="The open design. Parts that should stay are copied from it")
    previous: Annotated[Brief, AfterValidator(_reasonable)] | None = Field(
        None, description="The brief of the last answer, for follow-ups such as 'cheaper'"
    )
    replace: bool = Field(False, description="Rewrite the open design instead of adding a new one")


@router.post(
    "/{project_id}/assistant",
    status_code=201,
    summary="Describe a look or a budget, get a design",
    dependencies=[throttle("ask", 20, MINUTE), ai_turn],
)
def ask(
    body: AssistantIn,
    request: Request,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if llm_reader.enabled():
        limits.check_paid(request, user, 100)
    with changing(db, project):
        base = find_design(project, body.design_id)
        rewrite = base if body.replace else None
        _, answer = assistant.suggest(db, user, project, base, body.message, body.previous, rewrite)
    db.refresh(project)
    return {"project": project_out(project), "answer": answer}


@router.get("/{project_id}/prices", summary="What every material costs on every section. Nothing is saved")
def prices(
    design_id: str | None = None,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    materials = db.scalars(select(Material).where(or_(Material.owner_id.is_(None), Material.owner_id == user.id)))
    return workflow.price_table(project, find_design(project, design_id), list(materials))


@router.get(
    "/{project_id}/depth",
    summary="Relative depth of the photo, for the 3D view",
    response_class=Response,
    dependencies=[throttle("depth", 30, MINUTE), ai_turn],
)
def depth_map(project: Project = Depends(with_photo)):
    """PNG. Red is the high byte and green the low byte of the value: 0 is far, 65532 is near. Marked walls are flat."""
    try:
        near = depth.cached_map(lambda: workflow.photo_of(project), workflow.depth_path(project))
    except ModelUnavailable as e:
        raise HTTPException(503, "The 3D view is not available on this server.") from e
    w, h = project.image_width, project.image_height
    walls = [(r.type, [[x / w, y / h] for x, y in r.polygon]) for r in project.regions if r.type not in OPENINGS]
    png = depth.encode(depth.flatten(near, walls))
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.post(
    "/sample",
    status_code=201,
    summary="Open the sample house, already marked, designed and costed",
    dependencies=[throttle("sample", 30, HOUR), disk_space],
)
def open_sample(db: Session = Depends(get_db), user: User = Depends(current_user)):
    name = sample.data()["name"]
    with one_at_a_time(user.id):
        project = db.scalar(select(Project).filter_by(user_id=user.id, name=name).order_by(Project.created_at.desc()))
        if project is None or not project.regions:
            project = new_project(db, user, ProjectCreate(name=name))
            sample.fill(db, project)
            db.refresh(project)
    return project_out(project)


@lru_cache(maxsize=1)
def _evaluation() -> dict | None:
    path = APP_DIR / "data" / "evaluation.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


@results.get("/evaluation", summary="Measured results of the AI parts")
def evaluation():
    if _evaluation() is None:
        raise HTTPException(404, "No evaluation has been run on this server.")
    return _evaluation()
