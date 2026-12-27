# Facade Planner

Upload one photo of a house, try new materials on it, look at it in 3D, and get areas, quantities and costs in a PDF.

### [Open the live app](https://facade-planner-one.vercel.app)

No account is needed. Without a photo of your own, choose **Look around first** to open a finished example. After a quiet period the first page can take about 10 seconds to load.

| Part | Address |
| --- | --- |
| Website | <https://facade-planner-one.vercel.app> |
| Backend API | <https://krishprajapati1902--facade-planner-api.us-east.modal.run/api/health> (shows `{"status":"ok"}` when it runs) |

![The sample house with new materials, a price for each one and a box to describe a look](documentation/screenshots/03-design.png)

**Worth a look first**

- **3D from one photo.** A depth model turns the photo into a surface you can turn. Marked walls are made flat with a robust plane fit, so they do not look melted.
- **An assistant that cannot invent a price.** "Modern look under ₹80,000, keep the railing" becomes a design. A language model only reads the sentence. The catalogue decides what is possible, the estimate's own calculator prices it, and an exact search picks the best design inside the budget.
- **Measured, not claimed.** The app's *How it works* page shows what we tested and where it fails. The numbers come from [`evaluate.py`](backend/app/scripts/evaluate.py).

## 1. Introduction

Homeowners usually choose exterior paint, stone or railings from small samples. They cannot see the result on their own house, and they do not know how much material to buy. Facade Planner answers three questions from a single photo:

1. How will my house look?
2. How much material do I need?
3. What could it cost?

It is a planning tool. Previews are conceptual and costs are advisory. It does not produce contractor quotations or engineering documents.

## 2. Features

| Step | What the user can do |
| --- | --- |
| First page | Watch one house go from photo to bill, then ask for another look |
| Projects | Create, open, rename and delete. Work as a guest or keep projects in an account. Guest projects move into it when signing in |
| Account | Change the password, sign out other devices, or delete the account with everything in it |
| Photo | Drag and drop JPG or PNG, see upload and quality status, replace the photo |
| Sections | The app finds the wall, windows, doors and roof edge as soon as a photo is added. Correct them: magic select, draw, box, move points, change type, delete, undo |
| Design | 17 materials in 7 categories, each with its price for the chosen part. Describe a look or a budget. Photo or 3D view. Several designs per house, compared side by side. Optional photorealistic version |
| Cost | Set the scale from one known length or four corners, type real sizes, change rates, coverage, coats, wastage and tile size. Totals update at once |
| Report | On-screen summary and a PDF with photos, areas, quantities, costs, assumptions and limits |

In the PDF, every size is labelled **User measured**, **Manual correction**, **Reference-based estimate** or **Assumption-based estimate**.

### Screenshots

| | |
| --- | --- |
| ![First page](documentation/screenshots/01-home.png)<br>The first page, with the same house before and after | ![Sections](documentation/screenshots/02-sections.png)<br>Sections, ready to correct |
| ![3D view](documentation/screenshots/04-3d.png)<br>3D view, made from the one photo | ![Assistant](documentation/screenshots/05-assistant.png)<br>"Modern look under ₹60,000, keep the railing" |
| ![Compare](documentation/screenshots/06-compare.png)<br>Two designs side by side | ![Cost](documentation/screenshots/07-cost.png)<br>Every part with its cost |
| ![Report](documentation/screenshots/08-report.png)<br>Before and after, with the summary for a contractor | ![How it works](documentation/screenshots/09-how-it-works.png)<br>How a price is made, and what we measured |
| ![Materials](documentation/screenshots/10-materials.png)<br>Material catalogue | ![PDF report](documentation/screenshots/12-pdf-report.png)<br>Pages of the downloaded PDF |

![Phone screens](documentation/screenshots/11-phone.png)

## 3. Technology stack

| Part | Tools |
| --- | --- |
| Frontend | React 19, Vite, Tailwind CSS 4, Three.js (3D), GSAP ScrollTrigger (first page), Konva (outline editor) |
| Backend | Python 3.11+, FastAPI, SQLAlchemy, SQLite |
| Image work | OpenCV, Pillow, NumPy |
| AI | OWL-ViT, SegFormer, SlimSAM, Depth Anything V2 and MiniLM on ONNX Runtime, CPU only, no key needed. Optional: Claude reads the assistant's requests, OpenAI or Stability makes a photorealistic picture |
| Report | ReportLab |
| Checks | pytest, Ruff, ESLint, Playwright |
| Hosting | Vercel for the website, Modal for the API and the AI models |

## 4. System architecture

![Architecture](documentation/architecture.png)

One rule shapes the design: **AI finds, reads and suggests. Plain Python does all the arithmetic.** Module details are in [ARCHITECTURE.md](documentation/ARCHITECTURE.md).

## 5. Project workflow

<img src="documentation/user_workflow.png" alt="User workflow" width="360">

Upload, check sections, choose materials or describe a look, view in 3D, compare, measure, cost, PDF. See [USER_WORKFLOW.md](documentation/USER_WORKFLOW.md).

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
.venv\Scripts\python -m app.scripts.download_models
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

**macOS or Linux**

```bash
cd frontend && npm ci && npm run build
cd ../backend && python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.scripts.download_models
.venv/bin/python -m uvicorn app.main:app --port 8000
```

Open <http://127.0.0.1:8000>. To see everything without a photo of your own, use **Look around first** on the first page. It opens a house that is already marked, designed and costed.

`download_models` fetches about 260 MB, once, and checks every file. Without it the first use of each AI feature waits for its model. The app needs about 0.6 GB of memory at rest and up to 3 GB while it looks for windows.

### Using the app

1. **Choose a photo.** Use a clear view of the front in daylight, or `sample_data/house_gujarat_parapet.jpg`. No account is needed.
2. **Check the sections.** The app looks for walls, windows and doors by itself. Delete wrong ones. Add missing ones with **Magic select** (one click), **Draw** (click around the edge) or **Box** (drag). Marked windows and doors are left out of the wall area.
3. **Design.** Click a part and choose a material, or type a look and a limit such as `modern look under ₹80,000`. Switch to **3D** and drag. Use **+** for a second design and **Compare designs** to see both.
4. **Cost.** Select **Measure one thing**, click both ends of something you can measure, such as a door, and enter its length in feet. Open a part to type real sizes and local rates.
5. **Report.** Drag the line between before and after, then download the PDF.

Changes are saved automatically. Guest projects stay in the same browser. Create an account to open them on another device.

### Development and settings

**Live reload:** keep the backend running, then run `npm run dev` in `frontend/` and open <http://localhost:5173>.

**Settings:** copy `backend/.env.example` to `backend/.env`. All settings are optional. `.env` is ignored by Git.

**Claude as the reader (optional, paid):** set `ASSISTANT_PROVIDER=claude`, then sign in:

```bash
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

**Measure again:** `python -m app.scripts.evaluate` from `backend/` repeats the tests behind the numbers in section 10.

**Putting it online:** the live app runs its website on Vercel, which passes every `/api` request on to the backend on Modal. To run everything in one container instead, use the included `Dockerfile`. Steps for Hugging Face Spaces and other hosts are in [DEPLOYMENT.md](documentation/DEPLOYMENT.md).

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

| What the user sees | How it works |
| --- | --- |
| Windows and doors are found | OWL-ViT looks for things by their name, on the whole house and on two overlapping halves. SlimSAM then draws the exact edge |
| One click selects a part | SlimSAM |
| A sentence becomes a design | A local reader finds the budget, the look and the wishes. MiniLM matches words it does not know by meaning. The rest is ordinary code: catalogue, calculator, exact search |
| The photo turns in 3D | Depth Anything V2, then a plane fit for each marked wall |
| Materials on the photo | Textures in perspective that keep the photo's light and shadow. Image processing, not generative AI |

**What we measured** on 25 December 2026:

| Test | Result |
| --- | --- |
| Windows and doors found, 38 marked by hand on 4 photos | 26 found, 5 wrong guesses. The model we used before found 11 with 18 wrong guesses |
| One click on a window or door | 29 of 38 outlines good |
| One click on a wall | 2 of 8 good, so walls are better drawn |
| 80 requests the reader had never seen, all details right | 59 of 80. The budget was right in 79 |
| Search against trying every combination, 500 cases | 500 the same, none over budget |

The detector was chosen with these same 4 photos, so expect somewhat less on others. After those first runs we improved the reader, so its present score on the same requests is higher and says less.

The paid services (Claude, OpenAI, Stability) were tested with simulated replies, **not against the live services**. Models, sources and licences are in [AI_MODELS.md](documentation/AI_MODELS.md).

## 11. Assumptions and limitations

One photo cannot show depth, hidden sides or exact sizes. Detection makes mistakes, so users review every outline. Rates are samples, not market quotes. The full list is in [LIMITATIONS.md](documentation/LIMITATIONS.md).

## 12. Future improvements

- Several photos of one house, for real depth and all sides
- A detector trained on Indian houses, with parapets, gates and railings
- City-wise supplier rates with dates and sources
- A background queue for AI images
- Sharing a project with a contractor

## Repository guide

| Path | Contents |
| --- | --- |
| `frontend/` | React app and browser test |
| `backend/` | API, calculations, rendering, AI, tests |
| `sample_data/` | Four sample photos and one finished example: two redesigns, estimate, PDF |
| `deploy/` | Files for Modal, where the live backend runs, and for a Hugging Face Space |
| `documentation/` | Diagrams, method, limitations, API, testing, [demo script](documentation/DEMO_SCRIPT.md), screenshots |

## Tests

216 backend tests pass, and so does a browser test with 23 steps, from the first page to the downloaded PDF. The version of 26 December, with 22 steps, also passed on the live app. Details and what was not tested: [TESTING.md](documentation/TESTING.md).
