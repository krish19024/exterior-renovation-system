"""Material quantity calculator. Pure functions: no database, no image, no UI.

paint   quantity = area x coats / coverage
tile    quantity = area / tile face area, rounded up to whole tiles after wastage
area    quantity = area x coats / coverage
length  quantity = running length
Wastage is then added as a percentage of the base quantity.
"""

import math
from dataclasses import dataclass

CALC_TYPES = ("paint", "tile", "area", "length")


class QuantityError(ValueError):
    """The message can be shown to the user."""


@dataclass(frozen=True)
class Quantity:
    base: float
    wastage: float
    final: float
    unit: str
    billable: float  # what the material rate multiplies (sq ft for tiles, otherwise the final quantity)
    formula: str


def _n(v: float) -> str:
    return f"{v:,.2f}".rstrip("0").rstrip(".")


def calculate_quantity(
    calc_type: str,
    measure: float,
    *,
    unit: str = "sq ft",
    coverage: float = 1,
    wastage_pct: float = 0,
    coats: int = 1,
    tile_width_ft: float | None = None,
    tile_height_ft: float | None = None,
) -> Quantity:
    if calc_type not in CALC_TYPES:
        raise QuantityError(f"Unknown calculation type: {calc_type}")
    if measure < 0 or not math.isfinite(measure):
        raise QuantityError("Area or length cannot be negative.")
    if coverage <= 0:
        raise QuantityError("Coverage must be more than zero.")
    if not 0 <= wastage_pct <= 100:
        raise QuantityError("Wastage must be between 0 and 100 percent.")
    if coats < 1:
        raise QuantityError("At least one coat is needed.")

    factor = 1 + wastage_pct / 100
    if calc_type == "tile":
        if not tile_width_ft or not tile_height_ft or tile_width_ft <= 0 or tile_height_ft <= 0:
            raise QuantityError("Tile width and height must be more than zero.")
        face = tile_width_ft * tile_height_ft
        base = measure / face
        final = math.ceil(round(base * factor, 6))  # round() removes float noise before the ceiling
        return Quantity(
            round(base, 2),
            round(final - base, 2),
            final,
            "tiles",
            round(final * face, 2),
            f"{_n(measure)} sq ft / {_n(face)} sq ft per tile + {_n(wastage_pct)}% = {final} tiles",
        )
    if calc_type == "length":
        base = measure
        text = f"{_n(measure)} running ft"
    else:
        base = measure * coats / coverage
        text = f"{_n(measure)} sq ft"
        if coats > 1:
            text += f" x {coats} coats"
        if coverage != 1:
            text += f" / {_n(coverage)} sq ft per {unit}"
    final = round(base * factor, 2)
    return Quantity(
        round(base, 2),
        round(final - base, 2),
        final,
        unit,
        final,
        f"{text} + {_n(wastage_pct)}% = {_n(final)} {unit}",
    )
