"""Every worked example from the assignment guide, plus edge cases."""

import cv2
import numpy as np
import pytest

from app.services.cost import CostInput, calculate_costs
from app.services.masks import Shape, build_masks
from app.services.measurement import (
    CalibrationError,
    MeasureInput,
    assumed_scale,
    measure_regions,
    pillar_perimeter,
    scale_from_calibration,
)
from app.services.quantity import calculate_quantity
from app.utils.geometry import InvalidPolygon, clean_polygon, fit_quad


def rect(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def line_cal(px, ft, basis="known"):
    return {"mode": "line", "points": [[0, 0], [px, 0]], "length_ft": ft, "basis": basis, "label": "Door width"}


# --- Guide section 12 and 17.5: quantities


def test_paint_guide_example():
    q = calculate_quantity("paint", 500, unit="litre", coverage=100, coats=2, wastage_pct=10)
    assert (q.base, q.wastage, q.final) == (10, 1, 11)


def test_paint_validation_example():
    assert calculate_quantity("paint", 200, unit="litre", coverage=100, coats=2, wastage_pct=10).final == 4.4


def test_tiles_round_up():
    q = calculate_quantity("tile", 100, wastage_pct=10, tile_width_ft=2, tile_height_ft=2)
    assert (q.base, q.final, q.unit, q.billable) == (25, 28, "tiles", 112)


def test_tiles_exact_count_not_rounded_up_by_float_noise():
    assert calculate_quantity("tile", 100, wastage_pct=10, tile_width_ft=1, tile_height_ft=1).final == 110


def test_stone_cladding():
    assert calculate_quantity("area", 150, wastage_pct=10).final == 165


def test_railing_length():
    assert calculate_quantity("length", 25, unit="running ft").final == 25


@pytest.mark.parametrize(
    "kwargs", [{"measure": -1}, {"coverage": 0}, {"wastage_pct": -5}, {"wastage_pct": 101}, {"coats": 0}]
)
def test_quantity_rejects_bad_input(kwargs):
    args = {"measure": 10, **kwargs}
    with pytest.raises(ValueError):
        calculate_quantity("paint", args.pop("measure"), **args)


# --- Guide section 13 and 17.6: costs


def item(**kw):
    base = dict(
        region_id="r",
        region_code="R1",
        region_name="Wall",
        region_type="main_wall",
        material_id="m",
        material_name="M",
        category="Paint",
        calc_type="paint",
        unit="litre",
        measure=500,
        coverage=100,
        coats=2,
        wastage_pct=10,
        material_rate=350,
        labour_rate=20,
    )
    return CostInput(**{**base, **kw})


def test_paint_cost_example():
    r = calculate_costs([item()])
    assert (r["material_cost"], r["labour_cost"], r["grand_total"]) == (3850, 10000, 13850)


def test_cost_validation_example():
    r = calculate_costs(
        [
            item(
                calc_type="area",
                unit="unit",
                measure=100,
                coverage=10,
                coats=1,
                wastage_pct=0,
                material_rate=200,
                labour_rate=30,
            )
        ]
    )
    assert r["lines"][0]["quantity"]["final"] == 10
    assert (r["material_cost"], r["labour_cost"], r["grand_total"]) == (2000, 3000, 5000)


def test_category_totals_and_grand_total():
    stone = item(
        category="Stone Cladding",
        calc_type="area",
        unit="sq ft",
        measure=150,
        coverage=1,
        coats=1,
        material_rate=180,
        labour_rate=50,
    )
    r = calculate_costs([item(), stone, item(measure=100)])
    cats = {c["category"]: c for c in r["categories"]}
    assert cats["Stone Cladding"]["total_cost"] == 37200
    assert cats["Paint"]["total_cost"] == 13850 + 770 + 2000
    assert r["grand_total"] == sum(c["total_cost"] for c in r["categories"])


# --- Guide section 11 and 17.4: areas


def test_net_wall_area_guide_example():
    """20 x 10 ft wall, 20 sq ft window, 21 sq ft door = 159 sq ft."""
    scale = scale_from_calibration(line_cal(120, 3), 1200, 900)  # 0.025 ft per px
    assert scale.feet_per_pixel() == pytest.approx(0.025)
    r = measure_regions(
        [
            MeasureInput(Shape("w", "main_wall", rect(100, 100, 800, 400)), manual={"width_ft": 20, "height_ft": 10}),
            MeasureInput(Shape("a", "window", rect(200, 150, 200, 160)), manual={"width_ft": 5, "height_ft": 4}),
            MeasureInput(Shape("d", "door", rect(600, 220, 120, 280)), manual={"width_ft": 3, "height_ft": 7}),
        ],
        scale,
        1200,
        900,
    )
    assert r[0]["gross_area"] == 200
    assert r[0]["openings_area"] == pytest.approx(41)
    assert r[0]["net_area"] == pytest.approx(159)
    assert r[0]["method"] == "manual_correction"


def test_net_wall_area_from_pixels():
    scale = scale_from_calibration(line_cal(120, 3), 1200, 900)
    r = measure_regions(
        [
            MeasureInput(Shape("w", "main_wall", rect(100, 100, 800, 400))),
            MeasureInput(Shape("a", "window", rect(200, 150, 200, 160))),
        ],
        scale,
        1200,
        900,
    )
    assert r[0]["net_area"] == pytest.approx(200 - 20, rel=0.01)
    assert r[0]["method"] == "reference_estimate"


def test_overlapping_surfaces_not_counted_twice():
    scale = scale_from_calibration(line_cal(100, 10), 1000, 1000)
    r = measure_regions(
        [
            MeasureInput(Shape("w", "main_wall", rect(0, 0, 600, 600))),
            MeasureInput(Shape("b", "balcony", rect(100, 100, 200, 100))),
            MeasureInput(Shape("a", "window", rect(150, 120, 50, 50))),
        ],
        scale,
        1000,
        1000,
    )
    by = {x["region_id"]: x for x in r}
    total = by["w"]["net_area"] + by["b"]["net_area"] + by["a"]["net_area"]
    assert total == pytest.approx(3600, rel=0.01)


def test_wall_behind_railing_is_still_counted():
    scale = scale_from_calibration(line_cal(100, 10), 1000, 1000)
    r = measure_regions(
        [
            MeasureInput(Shape("w", "main_wall", rect(0, 0, 400, 400))),
            MeasureInput(Shape("r", "railing", rect(50, 100, 120, 30))),
        ],
        scale,
        1000,
        1000,
    )
    assert r[0]["net_area"] == pytest.approx(1600, rel=0.01)
    assert r[1]["length_ft"] == pytest.approx(12, rel=0.01)


def test_pillar_guide_example():
    assert pillar_perimeter(1.5, 1.5, 4) * 10 == 60
    scale = scale_from_calibration(line_cal(100, 10), 1000, 1000)
    dims = {"width_ft": 1.5, "height_ft": 10, "depth_ft": 1.5, "exposed_sides": 4}
    p = MeasureInput(Shape("p", "pillar", rect(10, 10, 15, 100)), manual=dims)
    assert measure_regions([p], scale, 1000, 1000)[0]["net_area"] == 60
    p.manual["exposed_sides"] = 3
    assert measure_regions([p], scale, 1000, 1000)[0]["net_area"] == 45


def test_balcony_and_multi_side_railing():
    scale = scale_from_calibration(line_cal(100, 10), 1000, 1000)
    b = MeasureInput(Shape("b", "balcony", rect(0, 0, 100, 40)), manual={"width_ft": 12, "height_ft": 4})
    rail = MeasureInput(Shape("r", "railing", rect(0, 100, 100, 30)), manual={"width_ft": 12, "depth_ft": 3})
    r = measure_regions([b, rail], scale, 1000, 1000)
    assert r[0]["net_area"] == 48
    assert r[1]["length_ft"] == 18


def test_perspective_correction_recovers_true_area():
    """Project a known 30 x 20 ft wall with a 5 x 4 ft window through a slanted view and measure it back."""
    wall_ft = np.array([[0, 0], [30, 0], [30, 20], [0, 20]], np.float32)
    wall_px = np.array([[100, 100], [900, 220], [900, 640], [100, 780]], np.float32)
    h = cv2.getPerspectiveTransform(wall_ft, wall_px)
    win = cv2.perspectiveTransform(np.array([[[20, 6]], [[25, 6]], [[25, 10]], [[20, 10]]], np.float32), h)
    cal = {"mode": "plane", "points": wall_px.tolist(), "width_ft": 30, "height_ft": 20, "basis": "known"}
    r = measure_regions(
        [
            MeasureInput(Shape("w", "main_wall", wall_px.tolist())),
            MeasureInput(Shape("a", "window", win.reshape(-1, 2).tolist())),
        ],
        scale_from_calibration(cal, 1000, 900),
        1000,
        900,
    )
    assert r[0]["gross_area"] == pytest.approx(600, rel=0.02)
    assert r[1]["net_area"] == pytest.approx(20, rel=0.05)


def test_steep_perspective_refused():
    cal = {
        "mode": "plane",
        "points": [[400, 300], [600, 100], [600, 700], [400, 420]],
        "width_ft": 10,
        "height_ft": 10,
        "basis": "known",
    }
    with pytest.raises(CalibrationError):
        scale_from_calibration(cal, 1000, 900)


def test_assumption_order_and_labels():
    d = {"door": 7, "window": 4, "storey": 10}
    door = Shape("d", "door", rect(0, 0, 40, 140))
    wall = Shape("w", "main_wall", rect(0, 0, 400, 400))
    assert assumed_scale([door, wall], 1, 900, d).feet_per_pixel() == pytest.approx(0.05)
    s = assumed_scale([wall], 2, 900, d)
    assert s.feet_per_pixel() == pytest.approx(20 / 400)
    assert s.method == "assumption_estimate" and "Assumed" in s.note


# --- Geometry


@pytest.mark.parametrize(
    "poly",
    [
        [],
        [[0, 0], [5, 5]],
        [[0, 0], [100, 100], [100, 0], [0, 100]],
        [[0, 0], [2, 0], [2, 2]],
        [[0, 0], [float("nan"), 5], [50, 50]],
    ],
)
def test_invalid_polygons(poly):
    with pytest.raises(InvalidPolygon):
        clean_polygon(poly, 200, 200)


def test_polygon_clamped_to_image():
    assert clean_polygon([[-50, -50], [500, 0], [500, 500]], 200, 100)[1] == [200, 0]


def test_masks_exclude_windows():
    m = build_masks(
        [Shape("w", "main_wall", rect(0, 0, 100, 100)), Shape("a", "window", rect(20, 20, 20, 20))], 120, 120
    )
    assert not (m.owned["w"] & m.owned["a"]).any()


def test_fit_quad_orders_corners():
    q = fit_quad([[900, 220], [100, 100], [100, 780], [900, 640]])
    assert q.tolist() == [[100, 100], [900, 220], [900, 640], [100, 780]]
    assert fit_quad([[0, 0], [100, 0], [100, 30], [30, 30], [30, 100], [0, 100]]) is None


def test_fit_quad_keeps_sloping_bands_upright():
    # A long balcony edge rising to the right: its whole left side is lower than its right side
    rising = [[600, 600], [1020, 480], [1020, 550], [600, 660]]
    falling = [[890, 229], [1095, 320], [1097, 366], [890, 281]]
    assert fit_quad(rising).tolist() == rising
    assert fit_quad(falling).tolist() == falling


def test_one_typed_side_keeps_the_outline_shape():
    triangle = [[100, 100], [300, 100], [100, 300]]  # half of its 200 x 200 px box
    scale = scale_from_calibration(line_cal(200, 10), 400, 400)

    def gross(**dims):
        shape = Shape("w", "main_wall", triangle)
        return measure_regions([MeasureInput(shape, manual=dims)], scale, 400, 400)[0]["gross_area"]

    assert gross() == pytest.approx(50, rel=0.02)
    assert gross(width_ft=20) == pytest.approx(100, rel=0.02)  # twice as wide, still a triangle
    assert gross(width_ft=20, height_ft=10) == 200  # both sides typed: a full rectangle


@pytest.mark.parametrize("order", [(0, 1, 2, 3), (1, 2, 3, 0), (3, 2, 1, 0), (0, 2, 1, 3)])
def test_corners_can_be_marked_in_any_order(order):
    corners = [[200, 300], [600, 320], [600, 500], [200, 520]]
    cal = {"mode": "plane", "points": [corners[i] for i in order], "width_ft": 20, "height_ft": 10, "basis": "known"}
    ft = scale_from_calibration(cal, 1200, 900).to_feet(corners)
    assert np.allclose(ft, [[0, 0], [20, 0], [20, 10], [0, 10]], atol=0.01)


def test_crossed_outline_is_named_as_such():
    with pytest.raises(InvalidPolygon, match="crosses over itself"):
        clean_polygon([[100, 700], [400, 1000], [400, 700], [100, 1000]], 1600, 1200)
