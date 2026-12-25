# Facade Planner

AI-based exterior renovation: upload one photo of a house, try new materials on it, and get approximate areas, quantities and costs in a PDF.

![Before and after comparison in the app](documentation/screenshots/06-preview.png)

## 1. Introduction

Homeowners usually choose exterior paint, stone or railings from small samples. They cannot see the result on their own house, and they do not know how much material to buy. Facade Planner answers three questions from a single photo:

1. How will my house look?
2. How much material do I need?
3. What could it cost?

It is a planning tool. Previews are conceptual and costs are advisory. It does not produce contractor quotations or engineering documents.

## 2. Features

| Step | What the user can do |
| --- | --- |
| Dashboard | Create, open, edit and delete projects. Work as a guest or keep projects in an account. Guest projects move into it when signing in |
| Photo | Drag and drop JPG or PNG, see upload and quality status, replace the photo |
| Sections | Let AI suggest walls, windows, doors, balconies, pillars and roof edges. Correct them: draw, box, magic select, move points, change type, delete, undo |
| Materials | 17 catalogue materials in 7 categories, colours, lifespan and care advice, custom materials, several designs per house |
| Preview | Before and after slider or side by side, comparison of designs, optional AI version |
| Estimate | Set the scale from one known length or four corners, type real sizes, change rates, coverage, coats, wastage and tile size. Totals update at once |
| Report | On-screen summary and a PDF with photos, areas, quantities, costs, assumptions and limits |

Every size is labelled **User measured**, **Manual correction**, **Reference-based estimate** or **Assumption-based estimate**.

### Screenshots

| | |
| --- | --- |
| ![Dashboard](documentation/screenshots/01-dashboard.png)<br>Dashboard | ![Photo upload](documentation/screenshots/02-upload.png)<br>Photo upload and quality check |
| ![AI sections](documentation/screenshots/03-ai-sections.png)<br>Sections suggested by AI | ![Editing sections](documentation/screenshots/04-edit-sections.png)<br>Correcting a section |
| ![Materials](documentation/screenshots/05-materials.png)<br>Choosing materials | ![Comparing designs](documentation/screenshots/10-compare-designs.png)<br>Comparing two designs |
| ![Estimate](documentation/screenshots/07-estimate.png)<br>Areas, quantities and costs | ![Report](documentation/screenshots/08-report.png)<br>Report summary |
| ![Material catalogue](documentation/screenshots/11-catalogue.png)<br>Material catalogue | ![PDF report](documentation/screenshots/12-pdf-report.png)<br>Pages of the downloaded PDF |

The app also works on phones: [phone screenshot](documentation/screenshots/09-phone.png).

## 3. Technology stack

| Part | Tools |
| --- | --- |
| Frontend | React 19, Vite, Tailwind CSS 4, Konva, Axios, react-dropzone |
| Backend | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| Image work | OpenCV, Pillow, NumPy |
| AI | SegFormer-B0 (two models) and SlimSAM on ONNX Runtime, CPU only. Optional OpenAI or Stability image editing |
| Report | ReportLab |
| Checks | pytest, Ruff, ESLint, Playwright |

## 4. System architecture

![Architecture](documentation/architecture.png)

One rule shapes the design: **AI suggests outlines and pictures, plain Python does all the arithmetic.** Module details are in [ARCHITECTURE.md](documentation/ARCHITECTURE.md).

## 5. Project workflow

<img src="documentation/user_workflow.png" alt="User workflow" width="360">

Upload, identify sections, select materials, preview, areas, quantities, costs, PDF. See [USER_WORKFLOW.md](documentation/USER_WORKFLOW.md).

## 6. Installation and running

You need Python 3.11 or newer and Node.js 20.19 or newer. No API key is needed.

**Windows (PowerShell)**

```powershell
cd frontend
npm ci
npm run build
cd ..\backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

**macOS or Linux**

```bash
cd frontend && npm ci && npm run build
cd ../backend && python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m uvicorn app.main:app --port 8000
```

Open <http://127.0.0.1:8000>. Try it with a photo from [`sample_data/`](sample_data).

The first AI detection downloads about 55 MB of model files, once. To fetch them ahead of time, run `python -m app.scripts.download_models` from `backend/` with the same Python.

### Using the app

1. **Create a project.** Select **Create new project** and give it a name. No account is needed.
2. **Upload a photo.** Use a clear, straight view of the front in daylight. To try the app, use `sample_data/house_gujarat_parapet.jpg`.
3. **Mark the sections.** Select **Find sections with AI**, then check every outline. Delete wrong ones. Add missing ones with **Magic select** (one click), **Draw** (click around the edge) or **Box** (drag). Mark windows and doors too, so they are left out of the wall area.
4. **Choose materials.** Select a section, then **Apply** on a material. Shift-click selects several sections.
5. **Preview.** Drag the slider to compare before and after. **Copy to new design** lets you try other materials and compare the results.
6. **Estimate.** Select **Add one real measurement**, click both ends of something you can measure, such as a door, and enter its length in feet. Replace the sample rates with local ones.
7. **Download the PDF** from the report page.

Changes are saved automatically. Guest projects stay in the same browser. Create an account to open them on another device.

### Development and settings

**Live reload:** keep the backend running, then run `npm run dev` in `frontend/` and open <http://localhost:5173>.

**Settings:** copy `backend/.env.example` to `backend/.env`. All settings are optional. `.env` is ignored by Git.

**Putting it online:** build the frontend, run the backend behind HTTPS, set `COOKIE_SECURE=true`, and keep `backend/uploads`, `backend/generated` and the database on a persistent disk. No public deployment is included.

## 7. API documentation

Interactive docs are at <http://127.0.0.1:8000/docs> while the server runs. A summary is in [API.md](documentation/API.md).

## 8. Area estimation methodology

A known length in the photo gives the scale: `feet per pixel = real length / pixel length`. Net wall area is the outlined area minus windows, doors and overlapping sections. Each pixel belongs to one section only, so nothing is painted or counted twice. For photos taken at an angle, marking four corners of a known rectangle corrects the perspective.

## 9. Quantity and cost methodology

| Material | Quantity |
| --- | --- |
| Paint | area x coats / coverage, plus wastage |
| Tiles | area / tile area, plus wastage, rounded up to whole tiles |
| Stone, panels, texture | area, plus wastage |
| Railing | running length, plus any wastage |

`Material cost = required quantity x material rate`. `Labour cost = net area or length x labour rate`. Formulas and worked examples for sections 8 and 9 are in [ESTIMATION.md](documentation/ESTIMATION.md).

## 10. AI integration

- **Detection:** a building model finds the outline of the house. A facade model finds windows, doors, balconies and pillars.
- **Magic select:** SlimSAM turns one click into an outline.
- **Preview:** textures are laid over the photo in perspective, keeping its light and shadows. This is image processing, not generative AI.
- **AI version (optional):** with a key, the photo and a mask go to OpenAI or Stability. The result is used only inside the selected sections.

The AI version was tested against simulated provider replies, **not a live paid service**. Models, sources and licences are in [AI_MODELS.md](documentation/AI_MODELS.md).

## 11. Assumptions and limitations

One photo cannot show depth, hidden sides or exact sizes. Detection makes mistakes, so users review every outline. Rates are samples, not market quotes. The full list is in [LIMITATIONS.md](documentation/LIMITATIONS.md).

## 12. Future improvements

- Several photos of one house, for real depth and all sides
- A segmentation model trained on Indian houses, with parapets, gates and railings
- City-wise supplier rates with dates and sources
- A background queue for AI images
- Sharing a project with a contractor

## Repository guide

| Path | Contents |
| --- | --- |
| `frontend/` | React app and browser test |
| `backend/` | API, calculations, rendering, AI, tests |
| `sample_data/` | Four sample photos and one finished example: two redesigns, estimate, PDF |
| `documentation/` | Diagrams, method, limitations, API, testing, [demo script](documentation/DEMO_SCRIPT.md), screenshots |

Tests and results: [TESTING.md](documentation/TESTING.md).
