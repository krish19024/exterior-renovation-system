"""Database entities. Everything a user owns hangs off Project.user_id."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, event
from sqlalchemy.orm import Mapped, Session, mapped_column, relationship

from app.database import Base


def _id() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    name: Mapped[str] = mapped_column(String(80), default="Guest")
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str] = mapped_column(Text, default="")
    storeys: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)

    original_path: Mapped[str | None] = mapped_column(String(255))  # uploads made before only the clean copy was kept
    working_path: Mapped[str | None] = mapped_column(String(255))  # upright, resized, metadata stripped
    image_width: Mapped[int | None] = mapped_column(Integer)
    image_height: Mapped[int | None] = mapped_column(Integer)
    image_quality: Mapped[dict | None] = mapped_column(JSON)
    calibration: Mapped[dict | None] = mapped_column(JSON)
    active_design_id: Mapped[str | None] = mapped_column(String(32))

    regions: Mapped[list["Region"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Region.number"
    )
    designs: Mapped[list["Design"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Design.version"
    )


class Region(Base):
    __tablename__ = "regions"
    __table_args__ = (UniqueConstraint("project_id", "number"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(80))
    polygon: Mapped[list] = mapped_column(JSON)  # [[x, y], ...] in working-image pixels
    mask_path: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(12), default="manual")  # manual | ai | ai_click | corrected
    confidence: Mapped[float | None] = mapped_column(Float)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    measurement: Mapped[dict] = mapped_column(JSON, default=dict)  # user-entered dimensions only

    project: Mapped[Project] = relationship(back_populates="regions")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="region", cascade="all, delete-orphan")


class Material(Base):
    __tablename__ = "materials"
    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=_id)
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(Text, default="")
    calc_type: Mapped[str] = mapped_column(String(10))  # paint | tile | area | length
    unit: Mapped[str] = mapped_column(String(20))
    coverage: Mapped[float] = mapped_column(Float, default=1)
    coats: Mapped[int] = mapped_column(Integer, default=1)
    tile_width_ft: Mapped[float | None] = mapped_column(Float)
    tile_height_ft: Mapped[float | None] = mapped_column(Float)
    material_rate: Mapped[float] = mapped_column(Float)
    labour_rate: Mapped[float] = mapped_column(Float)
    wastage_pct: Mapped[float] = mapped_column(Float, default=10)
    texture: Mapped[str] = mapped_column(String(30), default="flat")
    color: Mapped[str] = mapped_column(String(7), default="#e8dfcf")
    palette: Mapped[list] = mapped_column(JSON, default=list)
    suitable_for: Mapped[list] = mapped_column(JSON, default=list)
    lifespan: Mapped[str] = mapped_column(String(40), default="")
    maintenance: Mapped[str] = mapped_column(Text, default="")
    advice: Mapped[str] = mapped_column(Text, default="")
    sort: Mapped[int] = mapped_column(Integer, default=1000)


class Design(Base):
    __tablename__ = "designs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(80))
    overlay_path: Mapped[str | None] = mapped_column(String(255))
    ai_path: Mapped[str | None] = mapped_column(String(255))
    shown: Mapped[str] = mapped_column(String(10), default="overlay")  # overlay | ai
    overlay_signature: Mapped[str | None] = mapped_column(String(64))
    ai_signature: Mapped[str | None] = mapped_column(String(64))
    rendered_at: Mapped[datetime | None] = mapped_column(DateTime)

    project: Mapped[Project] = relationship(back_populates="designs")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="design", cascade="all, delete-orphan")
    estimate: Mapped["Estimate | None"] = relationship(cascade="all, delete-orphan", uselist=False)


class Assignment(Base):
    """One material on one region in one design, with a snapshot of the rates at selection time."""

    __tablename__ = "assignments"
    __table_args__ = (UniqueConstraint("design_id", "region_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    design_id: Mapped[str] = mapped_column(ForeignKey("designs.id", ondelete="CASCADE"), index=True)
    region_id: Mapped[str] = mapped_column(ForeignKey("regions.id", ondelete="CASCADE"), index=True)
    # Deliberately not a foreign key: deleting a custom material must not break a saved estimate
    material_id: Mapped[str] = mapped_column(String(40))
    material_name: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(30))
    calc_type: Mapped[str] = mapped_column(String(10))
    unit: Mapped[str] = mapped_column(String(20))
    texture: Mapped[str] = mapped_column(String(30))
    color: Mapped[str] = mapped_column(String(7))
    coverage: Mapped[float] = mapped_column(Float)
    coats: Mapped[int] = mapped_column(Integer)
    tile_width_ft: Mapped[float | None] = mapped_column(Float)
    tile_height_ft: Mapped[float | None] = mapped_column(Float)
    material_rate: Mapped[float] = mapped_column(Float)
    labour_rate: Mapped[float] = mapped_column(Float)
    wastage_pct: Mapped[float] = mapped_column(Float)
    rates_edited: Mapped[bool] = mapped_column(Boolean, default=False)

    design: Mapped[Design] = relationship(back_populates="assignments")
    region: Mapped[Region] = relationship(back_populates="assignments")


class Estimate(Base):
    __tablename__ = "estimates"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    design_id: Mapped[str] = mapped_column(ForeignKey("designs.id", ondelete="CASCADE"), unique=True)
    total_area: Mapped[float] = mapped_column(Float)
    total_length: Mapped[float] = mapped_column(Float)
    material_cost: Mapped[float] = mapped_column(Float)
    labour_cost: Mapped[float] = mapped_column(Float)
    grand_total: Mapped[float] = mapped_column(Float)
    breakdown: Mapped[dict] = mapped_column(JSON)
    calculated_at: Mapped[datetime] = mapped_column(DateTime, default=_now, onupdate=_now)


@event.listens_for(Session, "before_flush")
def _touch_project(session: Session, *_) -> None:
    """A change to a section, material or design also counts as a change to its project."""
    changed = [
        o for o in (*session.new, *session.deleted, *session.dirty) if isinstance(o, (Region, Assignment, Design))
    ]
    ids = {o.project_id for o in changed if o not in session.dirty or session.is_modified(o)}
    for p in [o for o in session.identity_map.values() if isinstance(o, Project)]:
        if p.id in ids and p not in session.deleted:
            p.updated_at = _now()
