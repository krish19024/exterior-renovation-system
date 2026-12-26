import asyncio
import io
from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool
from PIL import Image
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Material, User
from app.routes.common import one_at_a_time
from app.schemas.api import MaterialIn
from app.services.auth import current_user
from app.services.limits import MAX_MATERIALS, MINUTE, throttle
from app.services.textures import swatch

router = APIRouter(prefix="/api/materials", tags=["Materials"])
_UNITS = {"paint": "litre", "tile": "tiles", "area": "sq ft", "length": "running ft"}
_SURFACES = ["main_wall", "balcony", "pillar", "parapet", "gate", "roof_edge"]


def material_out(m: Material) -> dict:
    out = {c.name: getattr(m, c.name) for c in m.__table__.columns if c.name not in ("owner_id", "sort")}
    query = f"color={m.color[1:]}&w={m.tile_width_ft or 2}&h={m.tile_height_ft or 1}"
    return {
        **out,
        "custom": m.owner_id is not None,
        "rate_unit": "sq ft" if m.calc_type == "tile" else m.unit,
        "texture_url": f"/api/materials/textures/{m.texture}?{query}",
    }


def visible(db: Session, user: User, material_id: str) -> Material:
    m = db.get(Material, material_id)
    if m is None or m.owner_id not in (None, user.id):
        raise HTTPException(404, "This material was not found.")
    return m


def _own(db: Session, user: User, material_id: str) -> Material:
    m = visible(db, user, material_id)
    if m.owner_id is None:
        raise HTTPException(403, "Catalogue materials are shared. Edit the rate in your estimate, or add your own.")
    return m


@router.get("")
def list_materials(category: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    q = select(Material).where(or_(Material.owner_id.is_(None), Material.owner_id == user.id))
    if category:
        q = q.where(Material.category == category)
    return [material_out(m) for m in db.scalars(q.order_by(Material.sort, Material.name))]


# Textures are drawn one after another. Waiting here is free: it holds no thread and no database connection
_one_texture = asyncio.Semaphore(1)


@lru_cache(maxsize=256)
def _swatch(kind: str, color: str, w: float, h: float) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(swatch(kind, color, w, h)).save(buf, "JPEG", quality=88)
    return buf.getvalue()


@router.get(
    "/textures/{kind}",
    summary="Texture preview",
    response_class=Response,
    dependencies=[throttle("texture", 240, MINUTE)],
)
async def texture(
    kind: str,
    color: str = Query("e8dfcf", pattern="^[0-9a-fA-F]{6}$"),
    w: float = Query(2, gt=0.1, le=16),
    h: float = Query(1, gt=0.1, le=16),
    db: Session = Depends(get_db),
):
    db.rollback()  # gives the connection back before waiting
    async with _one_texture:
        picture = await run_in_threadpool(_swatch, kind, f"#{color}", w, h)
    return Response(picture, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/{material_id}")
def get_material(material_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return material_out(visible(db, user, material_id))


def _fill(m: Material, body: MaterialIn) -> None:
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    m.unit = _UNITS[body.calc_type]
    m.palette = [body.color]
    m.suitable_for = ["railing"] if body.calc_type == "length" else _SURFACES


@router.post("", status_code=201, summary="Add your own material")
def create_material(body: MaterialIn, db: Session = Depends(get_db), user: User = Depends(current_user)):
    with one_at_a_time(user.id):
        if db.scalar(select(func.count()).select_from(Material).filter_by(owner_id=user.id)) >= MAX_MATERIALS:
            raise HTTPException(409, f"You can keep {MAX_MATERIALS} materials of your own. Delete one first.")
        m = Material(owner_id=user.id)
        _fill(m, body)
        db.add(m)
        db.commit()
    return material_out(m)


@router.put("/{material_id}", summary="Edit your own material. Saved estimates keep their old rates")
def update_material(
    material_id: str, body: MaterialIn, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    m = _own(db, user, material_id)
    _fill(m, body)
    db.commit()
    return material_out(m)


@router.delete("/{material_id}", status_code=204)
def delete_material(material_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.delete(_own(db, user, material_id))
    db.commit()
