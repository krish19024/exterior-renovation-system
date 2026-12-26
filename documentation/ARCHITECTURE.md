# System architecture

![Architecture](architecture.png)

```mermaid
flowchart TB
  user([Homeowner]) --> ui
  subgraph browser[Browser]
    ui[React app] --> canvas[Konva editor<br/>outlines and scale marks]
    ui --> three[Three.js<br/>3D view]
    ui --> client[Axios client]
  end
  client -->|HTTP, session cookie| api
  subgraph server[FastAPI backend]
    api[Routers<br/>validation and ownership] --> flow[Workflow service]
    api --> ask[Design assistant]
    ask --> brief[Reader<br/>words to a brief]
    ask --> plan[Planner<br/>exact search in a budget]
    flow --> images[Photo checks]
    flow --> seg[Segmentation]
    api --> depth[Depth and planes]
    flow --> masks[Pixel ownership masks]
    masks --> render[Overlay renderer]
    masks --> measure[Measurement]
    measure --> qty[Quantity] --> cost[Cost]
    cost -->|every price| plan
    cost --> report[PDF report]
    render --> report
    flow --> redesign[Photorealistic version, optional]
  end
  seg --> onnx[(ONNX models<br/>local, CPU)]
  depth --> onnx
  brief --> onnx
  brief -.->|optional, the sentence only| claude[[Claude]]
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
| `services/assistant.py`, `brief.py`, `llm_reader.py`, `planner.py` | Reads a request, prices the options, finds the best design inside the budget |
| `services/embeddings.py` | Meaning of short texts, for looks the reader does not know by name |
| `services/depth.py` | Depth map, flat walls, storage as PNG |
| `services/sample.py` | Opens the finished sample house |
| `scripts/evaluate.py`, `scripts/build_sample.py` | Measures quality. Builds the sample and the first page's figures with the app's own calculator |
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
- **The assistant cannot invent a price.** A language model may read the sentence. It never sees a price and never chooses a material.
- **The AI search does not block the user.** It runs beside other changes, and its result is added to what the user did meanwhile. If the photo was replaced, the result is dropped.
- **Models take turns and hand back their memory**, so the server stays small.
- **3D is loaded only when it is needed.** Without WebGL the photo view stays.
- **Stale previews are detected.** Each picture stores a signature of its sections and materials. If those change, the app renders it again or says it is out of date.
- **Photos are private.** Images are served through routes that check the owner. Another user gets "not found". API keys stay on the server.
- **One visitor cannot block the rest.** Request size, sign-in attempts, uploads, AI requests, pictures, reports and stored projects are limited. When the AI queue or the picture queue is full, the server says so at once. Photos are unpacked one at a time, because a small file can hold a very large picture. Changes to the same project wait for each other, so two open tabs cannot create the same section number.
- **Safe fallbacks.** Without models, users draw by hand. Without an image key, or if the provider fails, the overlay preview still works.
