# System architecture

![Architecture](architecture.png)

```mermaid
flowchart TB
  user([Homeowner]) --> ui
  subgraph browser[Browser]
    ui[React app<br/>six guided steps] --> canvas[Konva editor<br/>outlines and scale marks]
    ui --> client[Axios client]
  end
  client -->|HTTP, session cookie| api
  subgraph server[FastAPI backend]
    api[Routers<br/>validation and ownership] --> flow[Workflow service]
    flow --> images[Photo checks]
    flow --> seg[Segmentation]
    flow --> masks[Pixel ownership masks]
    masks --> render[Overlay renderer]
    masks --> measure[Measurement]
    measure --> qty[Quantity] --> cost[Cost]
    cost --> report[PDF report]
    render --> report
    flow --> redesign[AI redesign, optional]
    masks --> redesign
  end
  seg --> onnx[(ONNX models<br/>local, CPU)]
  redesign -.->|only when the user asks| provider[[OpenAI or Stability]]
  flow --> db[(SQLite)]
  images --> files[(Private files)]
  render --> files
```

## Backend modules (`backend/app`)

| Module | Responsibility |
| --- | --- |
| `routes/` | Routes: input validation, ownership, HTTP errors |
| `services/images.py` | File checks, rotation, resize, metadata removal, quality warnings |
| `services/ai_models.py`, `segmentation.py` | Model download with checksum, detection, click to outline |
| `services/masks.py` | Gives each pixel to one section. Priority: pillar, window and door, roof edge, parapet, balcony, gate, main wall |
| `services/measurement.py` | Photo scale, perspective correction, net areas |
| `services/quantity.py`, `cost.py` | Pure functions. No database, no AI |
| `services/textures.py`, `renderer.py` | Material textures and overlay preview |
| `services/ai_redesign.py` | Optional image provider. Output is kept inside the masks |
| `services/report.py` | PDF, built from the saved estimate without recalculating |
| `services/workflow.py` | Connects the services to stored projects |

## Data model

```mermaid
erDiagram
  USER ||--o{ PROJECT : owns
  USER ||--o{ MATERIAL : "adds custom"
  PROJECT ||--o{ REGION : has
  PROJECT ||--o{ DESIGN : has
  DESIGN ||--o{ ASSIGNMENT : contains
  REGION ||--o{ ASSIGNMENT : receives
  MATERIAL ||--o{ ASSIGNMENT : "copied into"
```

## Decisions

- **Rates are copied into each assignment.** Changing a catalogue price never changes a saved estimate.
- **One estimate function** feeds the screen, the saved total and the PDF, so they cannot disagree.
- **Stale previews are detected.** Each picture stores a signature of its sections and materials. If those change, the app renders it again or says it is out of date.
- **Photos are private.** Images are served through routes that check the owner. Another user gets "not found". API keys stay on the server.
- **Safe fallbacks.** Without models, users draw by hand. Without an image key, or if the provider fails, the overlay preview still works.
