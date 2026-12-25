"""Request bodies. Anything out of range is refused here, before it reaches the services."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints, model_validator

RegionType = Literal["main_wall", "balcony", "pillar", "parapet", "gate", "roof_edge", "railing", "window", "door"]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Email = Annotated[
    str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
]
# Not just above zero: dividing by next to nothing gives a quantity without end
Feet = Annotated[float, Field(ge=0.01, le=500, allow_inf_nan=False)]
Rate = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
Coverage = Annotated[float, Field(ge=0.01, le=10_000, allow_inf_nan=False)]
Percent = Annotated[float, Field(ge=0, le=100, allow_inf_nan=False)]
Coats = Annotated[int, Field(ge=1, le=6)]
Point = Annotated[list[Annotated[float, Field(allow_inf_nan=False)]], Field(min_length=2, max_length=2)]
Outline = Annotated[list[Point], Field(max_length=400)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _uncommon(password: str) -> str:
    from app.services.accounts import is_common  # here, because the services import the models

    if is_common(password):
        raise ValueError("Many people use this password, so it is easy to guess. Choose another one.")
    return password


NewPassword = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_uncommon)]


class Register(Body):
    name: Name
    email: Email
    password: NewPassword


class Login(Body):
    email: Email
    password: Annotated[str, Field(max_length=128)]


class PasswordChange(Body):
    current: Annotated[str, Field(max_length=128)]
    new: NewPassword


class AccountDelete(Body):
    password: Annotated[str, Field(max_length=128)] = ""  # guests have none


class ProjectCreate(Body):
    name: Name
    notes: Annotated[str, Field(max_length=2000)] = ""
    storeys: Annotated[int, Field(ge=1, le=6)] = 1


class ProjectUpdate(Body):
    name: Name | None = None
    notes: Annotated[str, Field(max_length=2000)] | None = None
    storeys: Annotated[int, Field(ge=1, le=6)] | None = None
    active_design_id: str | None = None


class RegionIn(Body):
    type: RegionType
    polygon: Outline
    name: Name | None = None
    source: Literal["manual", "ai", "ai_click", "corrected"] = "manual"
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None


class RegionBatch(Body):
    regions: Annotated[list[RegionIn], Field(min_length=1, max_length=60)]
    replace_suggestions: bool = False


class RegionUpdate(Body):
    type: RegionType | None = None
    polygon: Outline | None = None
    name: Name | None = None
    confirmed: bool | None = None


class ClickSegment(Body):
    points: Annotated[list[Point], Field(min_length=1, max_length=12)]
    labels: Annotated[list[Literal[0, 1]], Field(max_length=12)]

    @model_validator(mode="after")
    def _match(self):
        if len(self.points) != len(self.labels) or 1 not in self.labels:
            raise ValueError("Give one label per point, with at least one point inside the region.")
        return self


class DesignCreate(Body):
    name: Name | None = None
    copy_from: str | None = None


class DesignUpdate(Body):
    name: Name | None = None
    shown: Literal["overlay", "ai"] | None = None


class AssignmentIn(Body):
    design_id: str
    region_ids: Annotated[list[str], Field(min_length=1, max_length=60)]
    material_id: str
    color: Color | None = None


class AssignmentUpdate(Body):
    material_rate: Rate | None = None
    labour_rate: Rate | None = None
    coverage: Coverage | None = None
    coats: Coats | None = None
    wastage_pct: Percent | None = None
    tile_width_ft: Feet | None = None
    tile_height_ft: Feet | None = None
    color: Color | None = None
    reset_rates: bool = False


class RedesignIn(Body):
    design_id: str
    mode: Literal["overlay", "ai"] = "overlay"


class Calibration(Body):
    """line: a marked edge of known length. plane: 4 corners of a flat rectangle of known width and height."""

    mode: Literal["line", "plane"]
    points: Annotated[list[Point], Field(max_length=4)]
    length_ft: Feet | None = None
    width_ft: Feet | None = None
    height_ft: Feet | None = None
    basis: Literal["known", "assumed"] = "known"
    label: Annotated[str, Field(max_length=60)] = "Reference"

    @model_validator(mode="after")
    def _complete(self):
        if self.mode == "line" and (len(self.points) != 2 or not self.length_ft):
            raise ValueError("A reference line needs 2 points and a length.")
        if self.mode == "plane" and (len(self.points) != 4 or not self.width_ft or not self.height_ft):
            raise ValueError("A reference rectangle needs 4 corners, a width and a height.")
        return self


class RegionDimensions(Body):
    region_id: str
    width_ft: Feet | None = None
    height_ft: Feet | None = None
    depth_ft: Feet | None = None
    length_ft: Feet | None = None
    area_ft: Annotated[float, Field(ge=0.01, le=50_000, allow_inf_nan=False)] | None = None
    exposed_sides: Annotated[int, Field(ge=1, le=4)] | None = None
    on_site: bool = False


class MeasurementsIn(Body):
    calibration: Calibration | None = None
    clear_calibration: bool = False
    storeys: Annotated[int, Field(ge=1, le=6)] | None = None
    regions: Annotated[list[RegionDimensions], Field(max_length=60)] = []


class EstimateIn(Body):
    design_id: str | None = None


class MaterialIn(Body):
    name: Name
    category: Literal["Paint", "Stone Cladding", "Tiles", "Texture Finish", "Glass Railing", "Metal Railing", "Panels"]
    description: Annotated[str, Field(max_length=500)] = ""
    calc_type: Literal["paint", "tile", "area", "length"]
    coverage: Coverage = 1
    coats: Coats = 1
    tile_width_ft: Feet | None = None
    tile_height_ft: Feet | None = None
    material_rate: Rate
    labour_rate: Rate
    wastage_pct: Percent = 10
    texture: Literal[
        "flat",
        "ledgestone",
        "rubble",
        "tile",
        "brick",
        "stucco",
        "groove",
        "concrete",
        "wood",
        "louvre",
        "acp",
        "glass",
        "metal_bars",
        "metal_rails",
    ] = "flat"
    color: Color = "#e8dfcf"

    @model_validator(mode="after")
    def _consistent(self):
        if self.calc_type == "tile" and not (self.tile_width_ft and self.tile_height_ft):
            raise ValueError("Tiles need a width and a height.")
        if (self.calc_type == "length") != self.category.endswith("Railing"):
            raise ValueError("Railings are priced per running foot; other materials are not.")
        if (self.calc_type == "length") != (self.texture in ("glass", "metal_bars", "metal_rails")):
            raise ValueError("Pick a texture that matches the material category.")
        return self


class CalcItem(Body):
    region_name: Name = "Section"
    material_name: Name = "Material"
    category: Name = "Other"
    calc_type: Literal["paint", "tile", "area", "length"]
    unit: Annotated[str, Field(max_length=20)] = "sq ft"
    measure: Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
    coverage: Coverage = 1
    coats: Coats = 1
    wastage_pct: Percent = 0
    material_rate: Rate
    labour_rate: Rate = 0
    tile_width_ft: Feet | None = None
    tile_height_ft: Feet | None = None


class CalcIn(Body):
    items: Annotated[list[CalcItem], Field(min_length=1, max_length=100)]
