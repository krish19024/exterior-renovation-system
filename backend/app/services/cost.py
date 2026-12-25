"""Cost calculator. The same function feeds the API, the screen and the PDF, so totals always match."""

from collections import OrderedDict
from dataclasses import asdict, dataclass

from app.services.quantity import QuantityError, calculate_quantity


@dataclass(frozen=True)
class CostInput:
    region_id: str
    region_code: str
    region_name: str
    region_type: str
    material_id: str
    material_name: str
    category: str
    calc_type: str
    unit: str
    measure: float  # sq ft, or running ft for railings
    coverage: float
    coats: int
    wastage_pct: float
    material_rate: float
    labour_rate: float
    tile_width_ft: float | None = None
    tile_height_ft: float | None = None
    color: str | None = None
    assignment_id: str | None = None
    method: str | None = None
    method_label: str | None = None


def calculate_costs(items: list[CostInput]) -> dict:
    lines = []
    categories: OrderedDict[str, dict] = OrderedDict()
    for item in items:
        if item.material_rate < 0 or item.labour_rate < 0:
            raise QuantityError("Rates cannot be negative.")
        q = calculate_quantity(
            item.calc_type,
            item.measure,
            unit=item.unit,
            coverage=item.coverage,
            wastage_pct=item.wastage_pct,
            coats=item.coats,
            tile_width_ft=item.tile_width_ft,
            tile_height_ft=item.tile_height_ft,
        )
        material_cost = round(q.billable * item.material_rate, 2)
        # Labour is charged on the surface actually covered, not on wasted material
        labour_cost = round(item.measure * item.labour_rate, 2)
        measure_unit = "running ft" if item.calc_type == "length" else "sq ft"
        lines.append(
            {
                **asdict(item),
                "measure": round(item.measure, 2),
                "measure_unit": measure_unit,
                "rate_unit": "sq ft" if item.calc_type == "tile" else item.unit,
                "quantity": asdict(q),
                "material_cost": material_cost,
                "labour_cost": labour_cost,
                "total_cost": round(material_cost + labour_cost, 2),
            }
        )
        c = categories.setdefault(
            item.category, {"category": item.category, "material_cost": 0.0, "labour_cost": 0.0, "total_cost": 0.0}
        )
        c["material_cost"] = round(c["material_cost"] + material_cost, 2)
        c["labour_cost"] = round(c["labour_cost"] + labour_cost, 2)
        c["total_cost"] = round(c["material_cost"] + c["labour_cost"], 2)

    material_total = round(sum(x["material_cost"] for x in lines), 2)
    labour_total = round(sum(x["labour_cost"] for x in lines), 2)
    return {
        "lines": lines,
        "categories": list(categories.values()),
        "material_cost": material_total,
        "labour_cost": labour_total,
        "grand_total": round(material_total + labour_total, 2),
    }
