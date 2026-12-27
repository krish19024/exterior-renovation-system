from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Project, Region
from app.routes.common import changing, find_region, project_out, region_out, with_photo
from app.schemas.api import ClickSegment, RegionBatch, RegionUpdate
from app.services import images, segmentation, workflow
from app.services.ai_models import ModelUnavailable
from app.services.limits import MINUTE, ai_turn, throttle
from app.services.masks import REGION_TYPES
from app.utils.geometry import InvalidPolygon, clean_polygon

router = APIRouter(prefix="/api/projects/{project_id}/regions", tags=["Regions"])
MAX_REGIONS = 60
_NO_AI = "AI detection is not available right now. You can still draw every region by hand."


def _photo(project: Project):
    path = get_settings().uploads_dir / project.working_path
    if not path.exists():
        raise HTTPException(410, "The photo file is missing. Upload it again.")
    return images.load_rgb(path)


def _polygon(points, project: Project):
    try:
        return clean_polygon(points, project.image_width, project.image_height)
    except InvalidPolygon as e:
        raise HTTPException(422, str(e)) from e


def _free_name(project: Project, type_: str) -> str:
    """Window, Window 2, Window 3... skipping names already in use."""
    label, used = REGION_TYPES[type_], {r.name for r in project.regions}
    return next(n for n in (label, *(f"{label} {i}" for i in range(2, 200))) if n not in used)


def _add(db: Session, project: Project, type_: str, polygon, name=None, source="manual", confidence=None) -> Region:
    number = max((r.number for r in project.regions), default=0) + 1
    region = Region(
        project_id=project.id,
        number=number,
        type=type_,
        polygon=polygon,
        name=name or _free_name(project, type_),
        source=source,
        confidence=confidence,
        measurement={},
    )
    project.regions.append(region)
    db.flush()
    workflow.store_mask(project, region)
    return region


@router.get("")
def list_regions(project: Project = Depends(with_photo)):
    return [region_out(r) for r in project.regions]


@router.post("", status_code=201, summary="Add one or more outlines")
def add_regions(body: RegionBatch, project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    clean = [(r, _polygon(r.polygon, project)) for r in body.regions]
    with changing(db, project):
        if len(project.regions) + len(body.regions) > MAX_REGIONS:
            raise HTTPException(409, f"A project can hold {MAX_REGIONS} regions. Delete some first.")
        for r, polygon in clean:
            _add(db, project, r.type, polygon, r.name, r.source, r.confidence)
        db.commit()
        workflow.refresh_estimates(db, project)
    return project_out(project)


@router.post(
    "/detect",
    summary="Suggest regions with the pretrained models",
    dependencies=[throttle("detect", 10, 10 * MINUTE), ai_turn],
)
def detect(project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    """Replaces earlier unconfirmed AI suggestions. Regions the user drew, edited or confirmed are kept."""
    project_id, photo = project.id, project.working_path
    rgb = _photo(project)
    try:
        found = segmentation.detect_regions(photo, rgb)
    except ModelUnavailable as e:
        raise HTTPException(503, _NO_AI) from e
    # People keep working while the models look, so continue with the project as it is now
    db.expire_all()
    project = db.scalar(select(Project).filter_by(id=project_id))
    if project is None or project.working_path != photo:
        raise HTTPException(409, "The photo was changed during the search. Search again.")
    with changing(db, project):
        for r in [r for r in project.regions if r.source == "ai" and not r.confirmed]:
            images.remove(get_settings().generated_dir, r.mask_path)
            project.regions.remove(r)
        db.flush()
        kept_wall = any(r.type == "main_wall" for r in project.regions)
        added = 0
        for item in found["regions"][: MAX_REGIONS - len(project.regions)]:
            if item["type"] == "main_wall" and kept_wall:
                continue
            try:
                polygon = clean_polygon(item["polygon"], project.image_width, project.image_height)
            except InvalidPolygon:
                continue
            _add(db, project, item["type"], polygon, source="ai", confidence=item["confidence"])
            added += 1
        db.commit()
        workflow.refresh_estimates(db, project)
    return {**project_out(project), "detected": added, "notes": found["notes"]}


@router.post(
    "/segment-point",
    summary="Turn a click into an outline (not saved)",
    dependencies=[throttle("click", 60, MINUTE), ai_turn],
)
def segment_point(body: ClickSegment, project: Project = Depends(with_photo)):
    for x, y in body.points:
        if not (0 <= x <= project.image_width and 0 <= y <= project.image_height):
            raise HTTPException(422, "Click inside the photo.")
    try:
        result = segmentation.segment_at(project.working_path, _photo(project), body.points, body.labels)
    except ModelUnavailable as e:
        raise HTTPException(503, _NO_AI) from e
    if result is None:
        raise HTTPException(422, "No clear edge was found there. Try another spot or draw the outline.")
    result["polygon"] = _polygon(result["polygon"], project)
    return result


@router.post("/confirm", summary="Confirm all regions")
def confirm_all(project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    if not any(r.type not in ("window", "door") for r in project.regions):
        raise HTTPException(409, "Mark at least one surface to renovate, such as a main wall.")
    for r in project.regions:
        r.confirmed = True
    db.commit()
    return project_out(project)


@router.put("/{region_id}")
def update_region(
    region_id: str, body: RegionUpdate, project: Project = Depends(with_photo), db: Session = Depends(get_db)
):
    r = find_region(project, region_id)
    if body.polygon is not None:
        polygon = _polygon(body.polygon, project)
        if polygon != r.polygon:
            r.polygon = polygon
            if r.source in ("ai", "ai_click"):
                r.source = "corrected"
            workflow.store_mask(project, r)
    if body.type and body.type != r.type:
        if r.name.startswith(REGION_TYPES[r.type]) and body.name is None:
            r.name = _free_name(project, body.type)
        r.type = body.type
        r.measurement = {}
        if r.source in ("ai", "ai_click"):
            r.source = "corrected"
        # A material that no longer fits (say, paint on a new railing) is removed
        for a in list(r.assignments):
            try:
                workflow.check_compatible(r.type, a.calc_type)
            except workflow.WorkflowError:
                r.assignments.remove(a)
    if body.name:
        r.name = body.name
    if body.confirmed is not None:
        r.confirmed = body.confirmed
    db.commit()
    workflow.refresh_estimates(db, project)
    return project_out(project)


@router.delete("/{region_id}")
def delete_region(region_id: str, project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    r = find_region(project, region_id)
    images.remove(get_settings().generated_dir, r.mask_path)
    project.regions.remove(r)
    db.commit()
    workflow.refresh_estimates(db, project)
    return project_out(project)


@router.get("/{region_id}/mask", summary="Black and white mask of one region")
def region_mask(region_id: str, project: Project = Depends(with_photo)):
    path = get_settings().generated_dir / (find_region(project, region_id).mask_path or "-")
    if not path.exists():
        raise HTTPException(404, "This mask was not found.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})
