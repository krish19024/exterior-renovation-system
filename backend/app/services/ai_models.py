"""Pretrained ONNX models, run locally on CPU. No GPU, no API key, no photo leaves the server."""

import hashlib
import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx
import onnxruntime as ort

from app.config import APP_DIR, get_settings

log = logging.getLogger(__name__)
_HF = "https://huggingface.co"


@dataclass(frozen=True)
class ModelFile:
    filename: str
    sha256: str
    url: str | None = None  # None = bundled with the source code

    @property
    def path(self) -> Path:
        if self.url is None:
            return APP_DIR / "assets" / "models" / self.filename
        return get_settings().models_dir / self.filename


MODELS = {
    # SegFormer-B0 trained on CMP Facades (MIT). Converted from PyTorch, see documentation/AI_MODELS.md
    "facade": ModelFile("facade_b0.onnx", "6b7d1f7cda70ec2affea479b3730b6ba5cdc3099ac30ea9d6dfc958f8856fbcc"),
    # SegFormer-B0 trained on ADE20K: finds the building outline, sky and trees
    "scene": ModelFile(
        "ade_b0.onnx",
        "3e5c18a4be395f16646438d54c42377ddc202edfa33d5eced0c9506de75c44c2",
        f"{_HF}/Xenova/segformer-b0-finetuned-ade-512-512/resolve/main/onnx/model.onnx",
    ),
    # SlimSAM (Apache-2.0): Segment Anything, compressed. Turns one click into an outline
    "sam_encoder": ModelFile(
        "slimsam_encoder.onnx",
        "9f8433273a6750b587779baa0cf5508111001bf7e7acfcf585d370139fd366d0",
        f"{_HF}/Xenova/slimsam-77-uniform/resolve/main/onnx/vision_encoder.onnx",
    ),
    "sam_decoder": ModelFile(
        "slimsam_decoder.onnx",
        "f4514391764fbd56e08e119060d874ecd7d52994bfb1968af159e12d4943b5bb",
        f"{_HF}/Xenova/slimsam-77-uniform/resolve/main/onnx/prompt_encoder_mask_decoder.onnx",
    ),
    # OWL-ViT (Apache-2.0): finds the thing a word names, so it is not limited to European street fronts
    "words": ModelFile(
        "owlvit_base_patch32.onnx",
        "06af49bd5db977936bcddad2b45d0031072673517579d15b8cb42bf015a94156",
        f"{_HF}/Xenova/owlvit-base-patch32/resolve/main/onnx/model_quantized.onnx",
    ),
    # Depth Anything V2 Small (Apache-2.0): relative depth from one photo, for the 3D view
    "depth": ModelFile(
        "depth_anything_v2_small.onnx",
        "fcf51f1b230362b28690bb9d1809bf0431f29cad20534e3f589bd7285547f20d",
        f"{_HF}/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx",
    ),
    # all-MiniLM-L6-v2 (Apache-2.0): turns a sentence into a vector, so the assistant can match a style by meaning
    "text": ModelFile(
        "minilm_l6_v2.onnx",
        "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
        f"{_HF}/Xenova/all-MiniLM-L6-v2/resolve/main/onnx/model_quantized.onnx",
    ),
    "text_tokenizer": ModelFile(
        "minilm_tokenizer.json",
        "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
        f"{_HF}/Xenova/all-MiniLM-L6-v2/resolve/main/tokenizer.json",
    ),
}


class ModelUnavailable(RuntimeError):
    pass


class Model:
    """A loaded model that hands its working memory back after each run.

    onnxruntime keeps the largest amount it ever used, which added up to 6.4 GB over all models. Now it is
    about 0.6 GB between runs. Runs take turns, so two users at once do not double the peak of 3 GB.
    """

    _turn = threading.Lock()

    def __init__(self, path: Path):
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4  # leave cores free for other users
        opts.enable_mem_pattern = False
        self._session = ort.InferenceSession(path, opts, providers=["CPUExecutionProvider"])
        self.first_input = self._session.get_inputs()[0].name

    def run(self, outputs: list[str] | None, inputs: dict) -> list:
        after = ort.RunOptions()
        after.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")
        with Model._turn:
            return self._session.run(outputs, inputs, after)


_sessions: dict[str, Model] = {}
_lock = threading.Lock()


def _digest(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def fetch(name: str) -> Path:
    """Return the model path, downloading it once if needed. The checksum is always enforced."""
    model = MODELS[name]
    path = model.path
    if path.exists():
        if _digest(path) == model.sha256:
            return path
        if model.url is None:
            raise ModelUnavailable(f"{model.filename} is damaged. Restore it from the repository.")
        path.unlink()
    if model.url is None:
        raise ModelUnavailable(f"{model.filename} is missing. Restore it from the repository.")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    log.info("Downloading %s", model.filename)
    try:
        with httpx.stream("GET", model.url, follow_redirects=True, timeout=60) as r:
            r.raise_for_status()
            with partial.open("wb") as f:
                for chunk in r.iter_bytes():
                    f.write(chunk)
    except (httpx.HTTPError, OSError) as e:
        partial.unlink(missing_ok=True)
        raise ModelUnavailable(f"Could not download {model.filename}") from e
    if _digest(partial) != model.sha256:
        partial.unlink()
        raise ModelUnavailable(f"{model.filename} failed its checksum")
    partial.replace(path)
    return path


def session(name: str) -> Model:
    if not get_settings().ai_segmentation_enabled:
        raise ModelUnavailable("AI detection is switched off on this server")
    with _lock:
        if name not in _sessions:
            _sessions[name] = Model(fetch(name))
        return _sessions[name]
