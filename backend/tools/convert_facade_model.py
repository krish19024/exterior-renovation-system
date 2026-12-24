"""Rebuild app/assets/models/facade_b0.onnx from the published PyTorch weights. Not needed to run the app.

Use a separate environment:  pip install torch onnx onnxruntime "transformers<5"
Download config.json and pytorch_model.bin from
https://huggingface.co/Xpitfire/segformer-finetuned-segments-cmp-facade into one folder, then:
    python convert_facade_model.py <folder> facade_b0.onnx
"""

import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from transformers import SegformerConfig, SegformerForSemanticSegmentation

folder, target = Path(sys.argv[1]), sys.argv[2]
raw = json.loads((folder / "config.json").read_text())
raw["id2label"] = {int(k): v for k, v in raw["id2label"].items()}
skip = {"architectures", "torch_dtype", "transformers_version", "_name_or_path"}
model = SegformerForSemanticSegmentation(SegformerConfig(**{k: v for k, v in raw.items() if k not in skip}))
# strict=True matters: transformers 5 renamed layers, and a loose load silently leaves random weights
model.load_state_dict(torch.load(folder / "pytorch_model.bin", weights_only=True, map_location="cpu"), strict=True)


class Logits(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.model = model

    def forward(self, x):
        return self.model(pixel_values=x).logits


wrapped, x = Logits().eval(), torch.randn(1, 3, 512, 512)
torch.onnx.export(
    wrapped, x, target, input_names=["pixel_values"], output_names=["logits"], opset_version=17, dynamo=False
)
wrapped.eval()  # the exporter can leave the model in training mode
with torch.no_grad():
    expected = wrapped(x).numpy()
actual = ort.InferenceSession(target).run(None, {"pixel_values": x.numpy()})[0]
print("largest difference from PyTorch:", np.abs(actual - expected).max())
