# Limitations

## Measurements

- Sizes come from one photograph, not a survey. Without a real measurement they rest on a standard door, window or floor height.
- One scale covers the whole photo unless four corners are used. Sections nearer the camera come out too large and farther ones too small. In the sample project the pillar stands in front of the reference door and is measured as 13.5 ft high, which is probably too tall. Typing the real height fixes it.
- Four-corner correction is valid only for surfaces in that plane.
- Hidden sides, the back of the house and areas behind trees or vehicles are not counted.
- Accuracy has not been tested against houses measured on site.

## AI detection

- The facade model learned mostly from European buildings. It misses or mislabels parts of Indian houses. In our samples it marked a door as a window.
- Parapets, gates and railings are not detected. Users add them with magic select or by drawing.
- Roof edges are placed along the skyline by geometry.
- The confidence value comes from the model. It is not a measure of accuracy.

## Previews

- Previews are conceptual. Real shade, texture size and joints will differ.
- The overlay keeps the photo's shadows, so strong old patterns can show through faintly.
- Areas seen through a new railing are filled with nearby colours, not the real view.
- The optional AI version was tested with simulated provider replies only. Live quality, speed and price are unknown.

## Costs

- Rates are samples, not verified market prices.
- Scaffolding, surface repair, demolition, transport and taxes are excluded.
- The report is not a quotation, tender or engineering document. Heavy cladding and new railings need a qualified professional.

## Software

- Built for a prototype: SQLite, local files and rendering inside the request. Many users at once would need PostgreSQL, object storage and a job queue.
- The PDF prints English, Hindi, Marathi and Gujarati names and notes. Letters of other scripts, such as Tamil or Bengali, and emoji are left out.
- There is no password reset, email verification or login rate limit.
- Guest projects belong to one browser. Clearing its cookies loses access unless an account was created.
- The building model is licensed for research and evaluation only. See [AI_MODELS.md](AI_MODELS.md) before any commercial use.
