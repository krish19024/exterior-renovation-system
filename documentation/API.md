# API summary

Base URL: `http://127.0.0.1:8000`. Request and response schemas are at `/docs` while the server runs. The containers switch that page off. Set `API_DOCS=true` to show it.

The browser gets a session cookie from `/api/auth/guest`, `/register` or `/login`. Project routes need it. Another user's project returns 404.

Errors return `{"detail": "message"}`. Photo errors return `{"detail": {"code", "message", "hint"}}`. Outlines use photo pixels: `[[x, y], ...]`.

## Session

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/auth/guest` | Start working without an account |
| `POST` | `/api/auth/register` | Create an account. A guest keeps their projects |
| `POST` | `/api/auth/login` | Sign in. Projects made as a guest move into the account |
| `POST` | `/api/auth/logout` | Sign out |
| `GET` | `/api/auth/me` | Current user, or null |
| `PUT` | `/api/auth/password` | Change the password. Other devices are signed out |
| `POST` | `/api/auth/logout-others` | Sign out on every other device |
| `POST` | `/api/auth/delete-account` | Delete the user and everything they stored |

## Projects and photo

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/projects` | Your projects |
| `POST` | `/api/projects` | Create a project |
| `POST` | `/api/projects/upload` | Validate and store a house photo |
| `GET` | `/api/projects/{id}` | One project with sections and designs |
| `PUT` | `/api/projects/{id}` | Change name, notes, floors or active design |
| `DELETE` | `/api/projects/{id}` | Delete the project and its files |
| `GET` | `/api/projects/{id}/image` | The photo, only for its owner |
| `POST` | `/api/projects/sample` | Open the finished sample house |
| `GET` | `/api/projects/{id}/depth` | Relative depth as a PNG, for the 3D view |

## Sections

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/projects/{id}/regions` | List Regions |
| `POST` | `/api/projects/{id}/regions` | Add one or more outlines |
| `POST` | `/api/projects/{id}/regions/detect` | Suggest regions with the pretrained models |
| `POST` | `/api/projects/{id}/regions/segment-point` | Turn a click into an outline (not saved) |
| `POST` | `/api/projects/{id}/regions/confirm` | Confirm all regions |
| `PUT` | `/api/projects/{id}/regions/{region_id}` | Update Region |
| `DELETE` | `/api/projects/{id}/regions/{region_id}` | Delete Region |
| `GET` | `/api/projects/{id}/regions/{region_id}/mask` | Black and white mask of one region |

## Materials

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/materials` | Catalogue and your own materials. Filter with `?category=` |
| `POST` | `/api/materials` | Add your own material |
| `GET` | `/api/materials/textures/{kind}` | Texture preview, needs a session |
| `GET` | `/api/materials/{material_id}` | Get Material |
| `PUT` | `/api/materials/{material_id}` | Edit your own material. Saved estimates keep their old rates |
| `DELETE` | `/api/materials/{material_id}` | Delete Material |

## Designs and preview

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/projects/{id}/designs` | Create Design |
| `PUT` | `/api/projects/{id}/designs/{design_id}` | Update Design |
| `DELETE` | `/api/projects/{id}/designs/{design_id}` | Delete Design |
| `GET` | `/api/projects/{id}/designs/{design_id}/image` | Design Image |
| `POST` | `/api/projects/{id}/assistant` | Describe a look or a budget, get a design |
| `GET` | `/api/projects/{id}/prices` | What every material costs on every section |
| `POST` | `/api/projects/{id}/redesign` | Render the redesigned house |
| `GET` | `/api/projects/{id}/assignments` | List Assignments |
| `POST` | `/api/projects/{id}/assignments` | Apply a material to regions |
| `PUT` | `/api/projects/{id}/assignments/{assignment_id}` | Edit rates, coverage, coats or colour |
| `DELETE` | `/api/projects/{id}/assignments/{assignment_id}` | Delete Assignment |

## Measurements, costs and report

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/projects/{id}/measurements` | Get Measurements |
| `POST` | `/api/projects/{id}/measurements` | Set the photo scale and region dimensions |
| `POST` | `/api/projects/{id}/estimation` | Calculate and save quantities and costs |
| `GET` | `/api/projects/{id}/estimation` | Estimate |
| `GET` | `/api/projects/{id}/report` | Download the PDF report |
| `POST` | `/api/estimation/calculate` | Stateless calculator: measurements and rates in, costs out |

## Server

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Server check |
| `GET` | `/api/capabilities` | What this server can do |

## Example

```http
POST /api/estimation/calculate
Content-Type: application/json
{"items": [{"calc_type": "paint", "unit": "litre", "measure": 200, "coverage": 100, "coats": 2,
            "wastage_pct": 10, "material_rate": 350, "labour_rate": 20}]}
```

The reply includes `"quantity": {"final": 4.4, "unit": "litre", ...}`, `"material_cost": 1540.0`, `"labour_cost": 4000.0` and `"grand_total": 5540.0`. This route also needs a session cookie.
