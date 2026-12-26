# User workflow

<img src="user_workflow.png" alt="User workflow" width="420">

```mermaid
flowchart TD
  A([Choose a photo]) --> C{Photo valid?}
  C -->|No, reason shown| A
  C -->|Yes| D[AI finds sections by itself]
  D --> E[Check, draw or delete sections]
  E --> G{How to design?}
  G -->|By hand| H[Pick a material for each part]
  G -->|In words| I[Describe a look or a budget]
  I --> J[Assistant proposes a design inside the limit]
  H --> K[See it on the photo and in 3D]
  J --> K
  K -->|Change something| G
  K -->|Try another design| L[Compare designs] --> M
  K -->|Happy| M[Measure one thing or type real sizes]
  M --> N[Areas, quantities with wastage, costs]
  N -->|Edit rates| N
  N --> O([Download the PDF report])
```

| Step | Saved result |
| --- | --- |
| Photo | Upright, resized working copy without location data |
| Sections | Outlines with type, source (AI, corrected or drawn) and confirmation |
| Design | Material, colour and rates per section, and one picture per design |
| Cost | Scale, typed sizes, edited rates, totals |
| Report | PDF made from the saved estimate |

Users can go back at any time. Later results update.
