# User workflow

<img src="user_workflow.png" alt="User workflow" width="420">

```mermaid
flowchart TD
  A([Create project]) --> B[Upload house photo]
  B --> C{Photo valid?}
  C -->|No, reason shown| B
  C -->|Yes| D[AI suggests sections]
  D --> E[Correct, draw or delete sections]
  E --> F{Sections confirmed?}
  F -->|No| E
  F -->|Yes| G[Choose a material per section]
  G --> H[Before and after preview]
  H --> I{Happy with the look?}
  I -->|Change material| G
  I -->|Try another design| G
  I -->|Yes| J[Set scale or type real sizes]
  J --> K[Net areas]
  K --> L[Quantities with wastage]
  L --> M[Material and labour cost]
  M --> N{Rates right?}
  N -->|Edit rates| L
  N -->|Yes| O([Download PDF report])
```

| Step | Saved result |
| --- | --- |
| Photo | Upright, resized working copy without location data |
| Sections | Outlines with type, source (AI, corrected or drawn) and confirmation |
| Materials | Material, colour and rates per section and design |
| Preview | One picture per design |
| Estimate | Scale, typed sizes, edited rates, totals |
| Report | PDF made from the saved estimate |

Users can go back at any time. Later results update.
