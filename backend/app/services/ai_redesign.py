"""Optional photorealistic redesign through an external image service (Approach B in the guide).

The service receives the mask overlay as its starting point, so it already sees the right material in the
right place. Whatever comes back is pasted in only inside the selected regions: a model that moves a window
or invents a balcony cannot change the rest of the house.
"""

import base64
import io

import cv2
import httpx
import numpy as np
from PIL import Image

from app.config import get_settings


class RedesignFailed(RuntimeError):
    pass


def provider() -> str | None:
    s = get_settings()
    if s.image_provider == "openai" and s.openai_api_key:
        return "openai"
    if s.image_provider == "stability" and s.stability_api_key:
        return "stability"
    return None


def build_prompt(parts: list[tuple[str, str, str]]) -> str:
    """parts: (region label, material name, colour hex)"""
    applied = "; ".join(f"{material} (colour {color}) on the {region.lower()}" for region, material, color in parts)
    return (
        "Photorealistic exterior renovation of this exact residential house. The image already shows a flat mock-up "
        f"of the new materials. Make them look real and correctly lit: {applied}. "
        "Preserve the original building structure, number of floors, window positions, balcony positions, camera "
        "angle and overall geometry. Do not add new architectural elements, people, vehicles or text."
    )


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _openai(image: np.ndarray, mask: np.ndarray, prompt: str) -> np.ndarray:
    s = get_settings()
    h, w = mask.shape
    # Pad to a supported canvas instead of stretching, so geometry maps back exactly
    cw, ch = (1536, 1024) if w >= h else (1024, 1536)
    k = min(cw / w, ch / h)
    nw, nh = round(w * k), round(h * k)
    x, y = (cw - nw) // 2, (ch - nh) // 2
    canvas = Image.new("RGB", (cw, ch), (127, 127, 127))
    canvas.paste(Image.fromarray(image).resize((nw, nh), Image.Resampling.LANCZOS), (x, y))
    alpha = Image.new("L", (cw, ch), 255)  # transparent = may be edited
    alpha.paste(Image.fromarray(np.where(mask, 0, 255).astype(np.uint8)).resize((nw, nh)), (x, y))
    mask_img = canvas.convert("RGBA")
    mask_img.putalpha(alpha)
    r = httpx.post(
        "https://api.openai.com/v1/images/edits",
        headers={"Authorization": f"Bearer {s.openai_api_key}"},
        data={"model": s.openai_image_model, "prompt": prompt, "size": f"{cw}x{ch}", "n": "1"},
        files={"image": ("house.png", _png(canvas), "image/png"), "mask": ("mask.png", _png(mask_img), "image/png")},
        timeout=s.image_timeout_seconds,
    )
    r.raise_for_status()
    out = Image.open(io.BytesIO(base64.b64decode(r.json()["data"][0]["b64_json"]))).convert("RGB").resize((cw, ch))
    return np.asarray(out.crop((x, y, x + nw, y + nh)).resize((w, h), Image.Resampling.LANCZOS))


def _stability(image: np.ndarray, mask: np.ndarray, prompt: str) -> np.ndarray:
    s = get_settings()
    h, w = mask.shape
    white = Image.fromarray((mask * 255).astype(np.uint8))  # white = may be edited
    r = httpx.post(
        "https://api.stability.ai/v2beta/stable-image/edit/inpaint",
        headers={"Authorization": f"Bearer {s.stability_api_key}", "Accept": "image/*"},
        data={"prompt": prompt, "output_format": "png"},
        files={
            "image": ("house.png", _png(Image.fromarray(image)), "image/png"),
            "mask": ("mask.png", _png(white), "image/png"),
        },
        timeout=s.image_timeout_seconds,
    )
    r.raise_for_status()
    return np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB").resize((w, h), Image.Resampling.LANCZOS))


def composite(photo: np.ndarray, generated: np.ndarray, mask: np.ndarray) -> np.ndarray:
    a = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 1.5)[..., None]
    out = np.clip(photo * (1 - a) + generated * a, 0, 255).astype(np.uint8)
    keep = cv2.dilate(mask.astype(np.uint8), np.ones((9, 9), np.uint8)) == 0
    out[keep] = photo[keep]
    return out


def redesign(photo: np.ndarray, overlay: np.ndarray, mask: np.ndarray, prompt: str) -> np.ndarray:
    name = provider()
    if name is None:
        raise RedesignFailed("No image service is set up on this server. The material preview still works.")
    try:
        generated = {"openai": _openai, "stability": _stability}[name](overlay, mask, prompt)
    except httpx.TimeoutException as e:
        raise RedesignFailed("The image service took too long. Your material preview is unchanged.") from e
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        reason = {
            401: "rejected the API key",
            402: "has no credit left",
            403: "refused this request",
            429: "is busy or over its limit",
        }.get(code, f"returned an error ({code})")
        raise RedesignFailed(f"The image service {reason}. Your material preview is unchanged.") from e
    except (httpx.HTTPError, KeyError, IndexError, ValueError, OSError) as e:
        raise RedesignFailed("The image service could not be reached. Your material preview is unchanged.") from e
    return composite(photo, generated, mask)
