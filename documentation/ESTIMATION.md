# Area, quantity and cost method

All arithmetic is ordinary Python in `backend/app/services/measurement.py`, `quantity.py` and `cost.py`. No AI is involved. The examples below are automated tests.

## 1. Photo scale

The app uses the first of these that is available:

| Source | Label |
| --- | --- |
| Size typed by the user and ticked "Measured on site" | User measured |
| Size typed by the user | Manual correction |
| A known length, or four corners of a known rectangle, marked in the photo | Reference-based estimate |
| Standard door 7 ft, else window 4 ft, else 10 ft per floor | Assumption-based estimate |

`feet per pixel = real length / pixel length`. A 3 ft door 120 px wide gives 0.025 ft per pixel.

**Four corners**, marked in any order, give a perspective transform. Each pixel's real area is then calculated separately, so the far end of a wall is not undercounted. It is valid for surfaces in the same plane as the rectangle.

## 2. Areas

`net area = gross area - openings - overlapping sections + side faces`

- Wall 20 x 10 ft, window 5 x 4 ft, door 3 x 7 ft: 200 - 20 - 21 = **159 sq ft**
- Pillar: `exposed perimeter x height`. 1.5 x 1.5 ft, 10 ft high, four sides: **60 sq ft**. Unless entered, depth equals width and three sides are exposed.
- Balcony: front face, plus two side faces when a depth is entered.
- Railing: running length, not area. A depth adds two returns.
- Typing one side stretches the marked outline. Typing both sides makes a full rectangle.

## 3. Quantities

| Material | Formula | Example |
| --- | --- | --- |
| Paint | area x coats / coverage + wastage | 200 sq ft, 2 coats, 100 sq ft per litre, 10% = 4.4 litres |
| Tiles | area / tile area + wastage, rounded up | 100 sq ft, 2 x 2 ft tile, 10% = 28 tiles |
| Cladding, panels, texture | area / coverage + wastage. Coverage is 1 unless changed | 150 sq ft, 10% = 165 sq ft |

## 4. Costs

- `material cost = required quantity x material rate`
- `labour cost = net area or railing length x labour rate`. Wastage does not add labour.
- Tiles are charged per sq ft for whole tiles.
- The grand total is the sum of the category totals.

Catalogue rates are sample values for demonstration. Users can change every rate, coverage, coat count, wastage and tile size. Scaffolding, repairs, demolition, transport and taxes are not included.
