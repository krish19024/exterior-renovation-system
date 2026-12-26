# AI models

The local models run on the server's CPU through ONNX Runtime. Photos do not leave the server.

| Job | Model | Source | Licence |
| --- | --- | --- | --- |
| Windows and doors, found by name | OWL-ViT base, patch 32 | [Xenova/owlvit-base-patch32](https://huggingface.co/Xenova/owlvit-base-patch32) | Apache-2.0 |
| House outline, sky, trees | SegFormer-B0 trained on ADE20K | [Xenova/segformer-b0-finetuned-ade-512-512](https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512), converted from NVIDIA's model | [NVIDIA Source Code License for SegFormer](https://github.com/NVlabs/SegFormer/blob/master/LICENSE): **research or evaluation only** |
| Exact edges, magic select | SlimSAM | [Xenova/slimsam-77-uniform](https://huggingface.co/Xenova/slimsam-77-uniform) | Apache-2.0 |
| Depth for the 3D view | Depth Anything V2 Small | [onnx-community/depth-anything-v2-small](https://huggingface.co/onnx-community/depth-anything-v2-small) | Apache-2.0 |
| Matching unknown words to a look | all-MiniLM-L6-v2 | [Xenova/all-MiniLM-L6-v2](https://huggingface.co/Xenova/all-MiniLM-L6-v2) | Apache-2.0 |
| Spare detector, if OWL-ViT is missing | SegFormer-B0 trained on CMP Facades | [Xpitfire/segformer-finetuned-segments-cmp-facade](https://huggingface.co/Xpitfire/segformer-finetuned-segments-cmp-facade) | MIT, as stated by its publisher |

**Commercial use:** replace the ADE20K model first, and check what the facade model was trained from.

The facade model is in the repository because no ONNX version was published. `backend/tools/convert_facade_model.py` rebuilds it. The other files are downloaded on first use. Every file is checked against a fixed SHA-256 before loading.

**Memory:** ONNX Runtime keeps the largest amount of memory a model ever used, which added up to 6.4 GB. The app hands it back after each run and lets models take turns: 0.6 GB at rest, 3 GB at the peak, the same speed.

## How detection works

1. The building model separates the house from sky, trees and ground.
2. OWL-ViT looks for "window", "door" and a few other words on the whole house and on two overlapping halves, because small windows get lost in one view.
3. Boxes outside the house, very large ones and doubles are dropped.
4. SlimSAM turns each box into an exact shape. The roof edge follows the skyline by geometry.
5. The user corrects and confirms.

### Why OWL-ViT

We marked 38 windows and doors by hand on the four sample photos and compared:

| Detector | Found | Suggested | Time for one photo |
| --- | --- | --- | --- |
| Facade model (used before) | 11 | 29 | not timed |
| Grounding DINO | 22 | 26 | 16 to 17 s |
| OWLv2 | 15 | 72 | 7 to 8 s |
| OWL-ViT, whole photo | 19 to 20 | 29 | 1.1 s |
| **OWL-ViT, house and halves, full pipeline** | **26** | **31** | 7 s with exact edges |

The choice was made on the same photos, so this is not an independent test.

## The 3D view

Depth Anything V2 says which parts are nearer, not how far away they are. The view is a relief for looking, not for measuring. No size or cost uses it.

Raw depth makes walls look like soft plaster. For every marked wall the app fits a plane in inverse depth, where a flat wall is exactly a plane. A wall that does not fit (too few points close to the plane) keeps its own shape. When the house turns, a gap opens behind near things. It is filled with a mirrored piece of the wall behind. Photos with many trees turn less, because leaves tear.

## The design assistant

1. **Read.** `brief.py` finds the budget, the look, wishes ("stone on the pillar"), and what to keep or avoid. MiniLM matches words it does not know to one of the looks by meaning. If nothing is close enough it asks instead of guessing.
2. **Offer.** Each part gets options from the catalogue. Each has a fit from 0 to 100 and an exact cost from the same calculator as the estimate.
3. **Choose.** `planner.py` finds the best total fit under the limit. The result is exact: it equals trying every combination in 500 of 500 random cases. 5.8 million combinations take about 1 ms.
4. **Explain.** The answer shows what each part costs, why it was chosen and what did not fit.

First run on requests it had never seen: 29 of 40 and 30 of 40 completely right, with the budget right in 39 and 40. After fixes the same sets give 38 and 35, and the 40 requests used for development give 40.

### Claude as the reader (optional)

With `ASSISTANT_PROVIDER=claude`, step 1 is done by Claude Opus 5.6 with a fixed answer format. Only the typed sentence is sent, never the photo. Prices and choices stay on this server. If the service fails, the local reader takes over. This path was tested with simulated replies, not the live service.

## Optional photorealistic version

Set `IMAGE_PROVIDER` to `openai` or `stability` in `backend/.env` and add that provider's key. The server sends the photo, a mask and a prompt built from the chosen materials, only when the user presses **Make it photorealistic**.

The reply is pasted back only inside the selected sections. The rest of the house stays the original photo. If the provider fails, the overlay preview remains.

This path was tested with simulated replies, not a live service.
