"""FastAPI entry point. Interactive API docs: /docs"""

import json
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import ObjectDeletedError, StaleDataError

from app.config import APP_DIR, get_settings
from app.database import Base, SessionLocal, engine
from app.models import Material
from app.routes import assistant, auth, estimation, materials, projects, regions
from app.services import accounts
from app.services.ai_redesign import provider
from app.services.brief import looks
from app.services.limits import every_request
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
    accounts.forget_old_guests()
    yield


app = FastAPI(
    title=f"{settings.app_name} API",
    version="1.0.0",
    description="Exterior renovation planning: photo, regions, materials, preview, areas, costs, PDF. "
    "Call `POST /api/auth/guest` first; the session cookie then authorises the other endpoints.",
    lifespan=lifespan,
    docs_url="/docs" if settings.api_docs else None,
    redoc_url="/redoc" if settings.api_docs else None,
    openapi_url="/openapi.json" if settings.api_docs else None,
    # Checked while the body arrives, before anyone is signed in. The photo upload has its own, larger limit
    max_body_size=1024 * 1024,
)


# The page loads nothing from other sites. Hugging Face may frame it, where it only shows a link to open it in a tab
_CSP = (
    "default-src 'self'; img-src 'self' blob: data:; connect-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'self' https://huggingface.co"
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if request.url.path not in ("/docs", "/redoc"):  # these two load their scripts from a public address
        response.headers["Content-Security-Policy"] = _CSP
    if request.url.scheme == "https":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    return response


@app.exception_handler(ValueError)
async def bad_value(_: Request, e: ValueError):
    """The services raise ValueError subclasses that carry messages written for the user."""
    if type(e).__module__.startswith("app."):
        return JSONResponse({"detail": str(e)}, status_code=422)
    log.error("Unhandled value error", exc_info=e)
    return JSONResponse({"detail": "Something went wrong on the server. Try again."}, status_code=500)


@app.exception_handler(IntegrityError)
async def changed_at_once(_: Request, e: IntegrityError):
    log.warning("Two changes at the same moment", exc_info=e)
    return JSONResponse({"detail": "Something else changed at the same moment. Try again."}, status_code=409)


@app.exception_handler(StaleDataError)
@app.exception_handler(ObjectDeletedError)
async def deleted_meanwhile(_: Request, e: Exception):
    log.info("Changed something that was deleted meanwhile: %s", type(e).__name__)
    return JSONResponse({"detail": "This was deleted in the meantime."}, status_code=404)


@app.exception_handler(RequestValidationError)
async def invalid_request(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    field = str(first["loc"][-1]).replace("_ft", "").replace("_pct", "").replace("_", " ")
    text = first["msg"].removeprefix("Value error, ")
    message = text if first["type"] == "value_error" else f"{field.capitalize()}: {text.lower()}"
    return JSONResponse({"detail": message}, status_code=422)


modules = (auth, assistant, projects, regions, materials, estimation)
for router in (*(m.router for m in modules), estimation.calculator, assistant.results):
    app.include_router(router, dependencies=[Depends(every_request)])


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
        # On Windows "//server/share" replaces the folder, and resolve() would call that server. Check the text first
        if path and not path.startswith("/") and "\\" not in path and ":" not in path:
            file = (settings.frontend_dist / path).resolve()
            if file.is_relative_to(settings.frontend_dist.resolve()) and file.is_file():
                return FileResponse(file)
        return FileResponse(settings.frontend_dist / "index.html", headers={"Cache-Control": "no-cache"})
