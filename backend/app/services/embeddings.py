"""Sentence embeddings (all-MiniLM-L6-v2, run locally): texts with a similar meaning get similar vectors."""

from functools import lru_cache

import numpy as np
from tokenizers import CompiledTokenizer, Padding, Tokenizer

from app.services.ai_models import fetch, session


@lru_cache(maxsize=1)
def _tokenizer() -> CompiledTokenizer:
    return Tokenizer.from_file(str(fetch("text_tokenizer"))).compile()  # cuts texts at 128 tokens


def embed(texts: list[str]) -> np.ndarray:
    """One unit vector per text, so a dot product is the cosine similarity. Raises ModelUnavailable."""
    model = session("text")
    batch = _tokenizer().encode_batch(texts, padding=Padding())
    mask = np.array([e.attention_mask for e in batch], np.int64)
    out = model.run(
        None,
        {
            "input_ids": np.array([e.ids for e in batch], np.int64),
            "attention_mask": mask,
            "token_type_ids": np.zeros_like(mask),
        },
    )[0]
    pooled = (out * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
    return pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
