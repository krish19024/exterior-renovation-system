# Limitations

## Measurements

- Sizes come from one photograph, not a survey. Without a real measurement they rest on a standard door, window or floor height.
- One scale covers the whole photo unless four corners are used. Sections nearer the camera come out too large and farther ones too small. In the sample project the pillar stands in front of the reference door and is measured as 13.5 ft high, which is probably too tall. Typing the real height fixes it.
- Four-corner correction is valid only for surfaces in that plane.
- Hidden sides, the back of the house and areas behind trees or vehicles are not counted.
- Accuracy has not been tested against houses measured on site.

## AI detection

- On four test photos the app found 26 of 38 windows and doors and made 5 wrong guesses. Users check every outline.
- It marks one main wall. Pillars, separate walls, parapets, gates and railings are added with magic select or by drawing.
- One click works for windows and doors (29 of 38 good) but rarely for whole walls (2 of 8).
- Roof edges are placed along the skyline by geometry.
- The confidence value comes from the model. It is not a measure of accuracy.

## Design assistant

- It reads English and some common Hindi words. On 80 new requests it got every detail right in 59.
- It knows a fixed set of looks and the materials in the catalogue. Fit scores are our own judgement of taste.
- A limit covers material and labour at the rates in the app, not scaffolding or repair.

## 3D view

- It is made from one photo. It shows depth, not real distances, and turns only a few degrees.
- What the photo does not show is filled with a mirrored piece of the wall beside it. Trees and wires can still tear at the edges.

## Previews

- Previews are conceptual. Real shade, texture size and joints will differ.
- The overlay keeps the photo's shadows, so strong old patterns can show through faintly.
- Areas seen through a new railing are filled with nearby colours, not the real view.
- The optional photorealistic version was tested with simulated provider replies only. Live quality, speed and price are unknown.

## Costs

- Rates are samples, not verified market prices.
- Scaffolding, surface repair, demolition, transport and taxes are excluded.
- The report is not a quotation, tender or engineering document. Heavy cladding and new railings need a qualified professional.

## Software

- Built for a prototype: SQLite, local files and rendering inside the request. Many users at once would need PostgreSQL, object storage and a job queue.
- The PDF prints English, Hindi, Marathi and Gujarati names and notes. Letters of other scripts, such as Tamil or Bengali, and emoji are left out.
- There is no password reset by email and no email verification, because the app has no email service. Registering shows whether an email already has an account; the number of attempts is limited.
- Limits and queues are kept in memory, so the server must run as one process.
- Guest projects belong to one browser. Clearing its cookies loses access unless an account was created.
- The building model is licensed for research and evaluation only. See [AI_MODELS.md](AI_MODELS.md) before any commercial use.
