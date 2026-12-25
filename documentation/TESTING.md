# Testing

## Summary

All automated checks pass. The complete workflow, from a new project to the downloaded PDF, runs without browser errors. No known defects are open. What was not tested is listed at the end.

Results from 25 December 2026 on Windows 11, Python 3.12, Node 24 and Microsoft Edge.

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `cd backend`, then `.venv\Scripts\python -m pytest -n 4` | 91 passed in about 65 s |
| Python lint | `.venv\Scripts\ruff check app tests` | No issues |
| Frontend lint | `cd frontend`, then `npm run lint` | No issues |
| Production build | `npm run build` | Builds |
| Full workflow in a browser | `npm run e2e`, with the app running | 13 of 13 steps, no browser errors |

Install the test tools first: `.venv\Scripts\python -m pip install -r requirements-dev.txt`.

## What is covered

- **Calculations:** scale, net area, overlaps, pillars, railings, perspective, paint, tiles, cladding and cost. Includes every worked example from the assignment guide.
- **Uploads:** JPG and PNG accepted. Wrong type, damaged, small and oversized files refused with a reason. Location data removed.
- **Sections and materials:** add, move, relabel, delete, invalid outlines, manual drawing without AI, separate designs, saved rates.
- **Preview:** pixels outside the chosen sections stay identical. An AI reply cannot change the rest of the house.
- **Report:** PDF totals match the app.
- **Privacy:** one user cannot open another user's project or images.
- **Screen position:** changing a rate keeps the page where it is.
- **Production setup:** a clean copy, built with the steps of the Dockerfile and run with secure cookies, passes the same browser workflow. This was done on Windows. The *Container* workflow on GitHub repeats it in a real Linux container on every push.
- **AI models:** the real models run on sample photos, including one with no building.

## Checked with one-off browser scripts

Odd photo formats, invalid input, keyboard and touch use, undo, replacing photos, design versions, session loss, sign in and out, and 420 malformed API requests (none caused a server error). The AI version was run against a local fake provider.

Each screen at 1440 px and 390 px wide, all four drawing tools, both scale methods, custom materials, guest to account, a stranger opening a private link, and every page of the PDF.

## Not tested

- A live OpenAI or Stability request
- Areas compared with a site survey
- Safari and Firefox
- Many users at the same time beyond a small concurrency test
