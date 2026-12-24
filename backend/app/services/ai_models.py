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
}


class ModelUnavailable(RuntimeError):
    pass


_sessions: dict[str, ort.InferenceSession] = {}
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


def session(name: str) -> ort.InferenceSession:
    if not get_settings().ai_segmentation_enabled:
        raise ModelUnavailable("AI detection is switched off on this server")
    with _lock:
        if name not in _sessions:
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4  # leave cores free for other users
            _sessions[name] = ort.InferenceSession(fetch(name), opts, providers=["CPUExecutionProvider"])
        return _sessions[name]
