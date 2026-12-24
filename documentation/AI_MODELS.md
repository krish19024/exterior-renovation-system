# AI models

The local models run on the server's CPU through ONNX Runtime. Photos do not leave the server.

| Job | Model | Source | Licence |
| --- | --- | --- | --- |
| Windows, doors, balconies, pillars | SegFormer-B0 trained on CMP Facades | [Xpitfire/segformer-finetuned-segments-cmp-facade](https://huggingface.co/Xpitfire/segformer-finetuned-segments-cmp-facade) | MIT, as stated by its publisher |
| House outline, sky, trees | SegFormer-B0 trained on ADE20K | [Xenova/segformer-b0-finetuned-ade-512-512](https://huggingface.co/Xenova/segformer-b0-finetuned-ade-512-512), converted from NVIDIA's model | [NVIDIA Source Code License for SegFormer](https://github.com/NVlabs/SegFormer/blob/master/LICENSE): **research or evaluation only** |
| Magic select | SlimSAM | [Xenova/slimsam-77-uniform](https://huggingface.co/Xenova/slimsam-77-uniform) | Apache-2.0 |

**Commercial use:** replace the ADE20K model first, and check what the facade model was trained from.

The facade model is in the repository because no ONNX version was published. `backend/tools/convert_facade_model.py` rebuilds it. The other files are downloaded on first use. Every file is checked against a fixed SHA-256 before loading.

## How detection works

1. The building model separates the house from sky, trees and ground.
2. The facade model runs over the house and finds openings, balconies and pillars.
3. Results outside the house are dropped. Small or ragged shapes are removed, and openings are squared off.
4. SlimSAM tightens the edges.
5. Shapes become editable outlines. The user corrects and confirms them.

## Optional AI version

Set `IMAGE_PROVIDER` to `openai` or `stability` in `backend/.env` and add that provider's key. The server sends the photo, a mask and a prompt built from the chosen materials, only when the user presses **Generate AI version**.

The reply is pasted back only inside the selected sections. The rest of the house stays the original photo. If the provider fails, the overlay preview remains.

This path was tested with simulated replies, not a live service.
