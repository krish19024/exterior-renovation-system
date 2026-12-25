"""FastAPI entry point. Interactive API docs: /docs"""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import APP_DIR, get_settings
from app.database import Base, SessionLocal, engine
from app.models import Material
from app.routes import assistant, auth, estimation, materials, projects, regions
from app.services.ai_redesign import provider
from app.services.brief import looks
from app.services.masks import REGION_TYPES

log = logging.getLogger("uvicorn.error")
settings = get_settings()


def seed_materials() -> None:
    """Load the sample catalogue. Existing projects are safe: they hold their own copy of the rates."""
    rows = json.loads((APP_DIR / "data" / "materials.json").read_text(encoding="utf-8"))
    with SessionLocal() as db:
        for i, row in enumerate(rows):
            db.merge(Material(**row, sort=i))
        db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    for folder in (settings.uploads_dir, settings.generated_dir, settings.reports_dir):
        folder.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    seed_materials()
    yield


app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description="Exterior renovation planning: photo, regions, materials, preview, areas, costs, PDF. "
    "Call `POST /api/auth/guest` first; the session cookie then authorises the other endpoints.",
    lifespan=lifespan,
)


@app.exception_handler(ValueError)
async def bad_value(_: Request, e: ValueError):
    """The services raise ValueError subclasses that carry messages written for the user."""
    if type(e) is ValueError or type(e).__module__.startswith("app."):
        return JSONResponse({"detail": str(e)}, status_code=422)
    log.error("Unhandled value error", exc_info=e)
    return JSONResponse({"detail": "Something went wrong on the server. Try again."}, status_code=500)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    field = str(first["loc"][-1]).replace("_ft", "").replace("_pct", "").replace("_", " ")
    text = first["msg"].removeprefix("Value error, ")
    message = text if first["type"] == "value_error" else f"{field.capitalize()}: {text.lower()}"
    return JSONResponse({"detail": message}, status_code=422)


for module in (auth, assistant, projects, regions, materials, estimation):
    app.include_router(module.router)
app.include_router(estimation.calculator)
app.include_router(assistant.results)


@app.get("/api/health", tags=["System"])
def health():
    return {"status": "ok"}


@app.get("/api/capabilities", tags=["System"], summary="What this server can do")
def capabilities():
    return {
        "app_name": settings.app_name,
        "ai_segmentation": settings.ai_segmentation_enabled,
        "ai_redesign": provider(),
        "assistant": settings.assistant_model if settings.assistant_provider == "claude" else "local",
        "region_types": REGION_TYPES,
        "looks": [
            {"key": k, "title": v["title"], "colors": [v["slots"][s][0][1] for s in ("main_wall", "parapet", "pillar")]}
            for k, v in looks().items()
        ],
        "upload": {
            "max_mb": settings.max_upload_mb,
            "min_width": settings.min_width,
            "min_height": settings.min_height,
        },
        "defaults": {
            "door_height_ft": settings.default_door_height_ft,
            "window_height_ft": settings.default_window_height_ft,
            "storey_height_ft": settings.default_storey_height_ft,
        },
    }


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
def unknown_api(path: str):
    raise HTTPException(404, "This API address does not exist.")


# In production the built React app is served from here, so one process runs everything
if settings.frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=settings.frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        file = (settings.frontend_dist / path).resolve()
        if path and file.is_relative_to(settings.frontend_dist.resolve()) and file.is_file():
            return FileResponse(file)
        return FileResponse(settings.frontend_dist / "index.html", headers={"Cache-Control": "no-cache"})
