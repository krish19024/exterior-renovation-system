import re

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import Project, User
from app.routes.common import assignment_out, find_design, find_region, project_out, with_photo
from app.routes.materials import visible
from app.schemas.api import AssignmentIn, AssignmentUpdate, CalcIn, EstimateIn, MeasurementsIn
from app.services import workflow
from app.services.auth import current_user
from app.services.cost import CostInput, calculate_costs
from app.services.limits import MINUTE, drawing, render_turn, throttle
from app.services.measurement import CalibrationError, scale_from_calibration
from app.services.report import build_report

router = APIRouter(prefix="/api/projects/{project_id}")
calculator = APIRouter(prefix="/api/estimation", tags=["Estimation"])


# --- Material assignments


@router.get("/assignments", tags=["Assignments"])
def list_assignments(design_id: str | None = None, project: Project = Depends(with_photo)):
    return [assignment_out(a) for a in find_design(project, design_id).assignments]


@router.post("/assignments", status_code=201, tags=["Assignments"], summary="Apply a material to regions")
def assign(
    body: AssignmentIn,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    design = find_design(project, body.design_id)
    material = visible(db, user, body.material_id)
    regions = [find_region(project, i) for i in dict.fromkeys(body.region_ids)]
    for r in regions:
        workflow.check_compatible(r.type, material.calc_type)
    for r in regions:
        workflow.assign_material(db, design, r, material, body.color)
    db.commit()
    workflow.refresh_estimates(db, project)
    return project_out(project)


def _assignment(project: Project, assignment_id: str):
    for d in project.designs:
        for a in d.assignments:
            if a.id == assignment_id:
                return a
    raise HTTPException(404, "This material choice was not found.")


@router.put("/assignments/{assignment_id}", tags=["Assignments"], summary="Edit rates, coverage, coats or colour")
def update_assignment(
    assignment_id: str,
    body: AssignmentUpdate,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    a = _assignment(project, assignment_id)
    changes = body.model_dump(exclude_none=True, exclude={"reset_rates"})
    if body.reset_rates:
        m = visible(db, user, a.material_id)
        for f in (
            "material_rate",
            "labour_rate",
            "coverage",
            "coats",
            "wastage_pct",
            "tile_width_ft",
            "tile_height_ft",
        ):
            setattr(a, f, getattr(m, f))
        a.rates_edited = False
    for k, v in changes.items():
        setattr(a, k, v)
    if changes.keys() - {"color"}:
        a.rates_edited = True
    db.commit()
    workflow.refresh_estimates(db, project)
    return project_out(project)


@router.delete("/assignments/{assignment_id}", tags=["Assignments"])
def delete_assignment(assignment_id: str, project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    db.delete(_assignment(project, assignment_id))
    db.commit()
    workflow.refresh_estimates(db, project)
    return project_out(project)


# --- Measurements


@router.get("/measurements", tags=["Measurements"])
def get_measurements(project: Project = Depends(with_photo)):
    return {**workflow.measurements(project), "calibration": project.calibration, "storeys": project.storeys}


@router.post("/measurements", tags=["Measurements"], summary="Set the photo scale and region dimensions")
def save_measurements(body: MeasurementsIn, project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    if body.clear_calibration:
        project.calibration = None
    if body.calibration:
        cal = body.calibration.model_dump(exclude_none=True)
        if any(not (0 <= x <= project.image_width and 0 <= y <= project.image_height) for x, y in cal["points"]):
            raise CalibrationError("Mark the reference inside the photo.")
        scale_from_calibration(cal, project.image_width, project.image_height)  # raises if unusable
        project.calibration = cal
    if body.storeys:
        project.storeys = body.storeys
    for dims in body.regions:
        region = find_region(project, dims.region_id)
        values = dims.model_dump(exclude_none=True, exclude={"region_id"})
        region.measurement = {} if set(values) == {"on_site"} else values
    db.commit()
    workflow.refresh_estimates(db, project)
    return get_measurements(project)


# --- Quantities and costs


@router.get("/estimation", tags=["Estimation"])
@router.post("/estimation", tags=["Estimation"], summary="Calculate and save quantities and costs")
def estimate(
    body: EstimateIn | None = None,
    design_id: str | None = None,
    project: Project = Depends(with_photo),
    db: Session = Depends(get_db),
):
    wanted = body.design_id if body and body.design_id else design_id
    return workflow.estimate_design(db, project, find_design(project, wanted))


@calculator.post("/calculate", summary="Stateless calculator: measurements and rates in, costs out")
def calculate(body: CalcIn, _: User = Depends(current_user)):
    items = [
        CostInput(region_id=str(n), region_code=f"R{n}", region_type="other", material_id=str(n), **i.model_dump())
        for n, i in enumerate(body.items, 1)
    ]
    return calculate_costs(items)


# --- Report


@router.get(
    "/report",
    tags=["Report"],
    summary="Download the PDF report",
    response_class=FileResponse,
    dependencies=[throttle("report", 10, MINUTE), render_turn],
)
def report(design_id: str | None = None, project: Project = Depends(with_photo), db: Session = Depends(get_db)):
    design = find_design(project, design_id)
    if not design.assignments:
        raise HTTPException(409, "Choose materials before creating the report.")
    # Bring the picture up to date so the report never shows an outdated design
    if not workflow.shown_image(design) or workflow.is_stale(project, design):
        workflow.render_design(db, project, design, "overlay")
    estimate_data = workflow.estimate_design(db, project, design)
    s = get_settings()
    s.reports_dir.mkdir(parents=True, exist_ok=True)
    path = s.reports_dir / f"{project.id}_{design.id}.pdf"
    with drawing:
        pdf = build_report(
            app_name=s.app_name,
            project=project,
            design=design,
            estimate=estimate_data,
            original=s.uploads_dir / project.working_path,
            redesigned=s.generated_dir / workflow.shown_image(design),
        )
    path.write_bytes(pdf)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", project.name).strip("-").lower() or "project"
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=f"{slug}-renovation-report.pdf",
        headers={"Cache-Control": "no-store"},
    )
