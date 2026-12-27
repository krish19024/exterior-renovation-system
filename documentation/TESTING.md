# Testing

## Summary

All automated checks pass. The complete workflow, from a new project to the downloaded PDF, runs without browser errors. No known defects are open. What was not tested is listed at the end.

Results from 27 December 2026 on Windows 11, Python 3.12, Node 24 and Microsoft Edge.

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `cd backend`, then `.venv\Scripts\python -m pytest -n 3` | 216 passed in about 2 minutes |
| Python lint | `.venv\Scripts\ruff check app tests tools` | No issues |
| Frontend lint | `cd frontend`, then `npm run lint` | No issues |
| Production build | `npm run build` | Builds |
| Full workflow in a browser | `npm run e2e`, with the app running | 23 of 23 steps, no browser errors |

Install the test tools first: `.venv\Scripts\python -m pip install -r requirements-dev.txt`.

## What is covered

- **Calculations:** scale, net area, overlaps, pillars, railings, perspective, paint, tiles, cladding and cost. Includes every worked example from the assignment guide.
- **Uploads:** JPG and PNG accepted. Wrong type, damaged, small and oversized files refused with a reason. Location data removed.
- **Sections and materials:** add, move, relabel, delete, invalid outlines, manual drawing without AI, separate designs, saved rates.
- **Saved totals:** the total in the project list follows every change of material, rate, size, section or floors.
- **Undo:** taking back a change of section type also brings back its material, rates and typed size.
- **Preview:** pixels outside the chosen sections stay identical. An AI reply cannot change the rest of the house.
- **Report:** PDF totals match the app.
- **Privacy:** one user cannot open another user's project or images.
- **Accounts:** new password, signing out other devices, deleting an account with its files, and expiry of unused guests.
- **Limits:** sign-in attempts, request size, uploads, AI queue, projects and materials.
- **Changes at the same moment:** sections, designs and accounts keep unique numbers and emails, and limits still hold.
- **Screen position:** changing a rate keeps the page where it is.
- **Production setup:** a clean copy, built with the steps of the Dockerfile and run with secure cookies, passes the same browser workflow. This was done on Windows. The *Container* workflow on GitHub repeats it in a real Linux container on every push.
- **AI models:** the real models run on sample photos, including one with no building.
- **Working during the search:** a new name or a wall drawn while the models look is kept. Sections found on an old photo are not put on a new one.
- **Design assistant:** budgets, looks, wishes, follow-ups and refusals. The search is compared with trying every combination. Prices equal the estimate.
- **3D:** plane fitting, and the depth map survives being saved and read.
- **First page:** its bill equals the calculator.

## Measured quality

`python -m app.scripts.evaluate` writes `backend/app/data/evaluation.json`, and the *How it works* page shows it. Results are in [AI_MODELS.md](AI_MODELS.md).

## Checked with one-off browser scripts

New design, 25 December 2026: every screen at 1440 px and 390 px and the main ones at 1366 px, without errors. Keyboard focus on the first page, the version for people who switch off animation, and 3D on all four sample photos.

Earlier version of the app:

Odd photo formats, invalid input, keyboard and touch use, undo, replacing photos, design versions, session loss, sign in and out, and about 1,600 malformed API requests, repeated on 26 December 2026 (no crash; without an image service, a request for an AI picture gets the intended 502). The AI version was run against a local fake provider.

Each screen at 1440 px and 390 px wide, all four drawing tools, both scale methods, custom materials, guest to account, a stranger opening a private link, and every page of the PDF.

## Not tested

- A live Claude, OpenAI or Stability request
- Areas compared with a site survey
- Safari and Firefox
- Many users at the same time beyond a small concurrency test
