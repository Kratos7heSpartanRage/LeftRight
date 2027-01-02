"""CPU MiniLM sentence embeddings through ONNX Runtime (no PyTorch)."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import numpy.typing as npt

MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
# local file name -> (path in the model repository, SHA-256)
MODEL_FILES = {
    "model.onnx": (
        "onnx/model_quint8_avx2.onnx",
        "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
    ),
    "tokenizer.json": (
        "tokenizer.json",
        "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    ),
}
Vectors = npt.NDArray[np.float32]

# Raw cosine that corresponds to the contract's 0.70 minimum. See docs/DEPLOYMENT.md, section 5.
COSINE_AT_MINIMUM = 0.35
_CURVE = ((0.0, COSINE_AT_MINIMUM, 0.60), (0.0, 0.70, 1.0))
# Money as people type it: "₹10 lakh", "10 lakh rupees", "Rs. 5,00,000", "50k", "1.5 cr".
_MONEY = (
    r"(?:(?:₹|\brs\.?|\binr)\s*\d[\d,.]*(?:\s*(?:lakhs?|lacs?|crores?|cr|k|thousand)\b)?"
    r"|\b\d[\d,.]*\s*(?:lakhs?|lacs?|crores?|cr|k|thousand|rupees|rs|inr)\b)"
    r"(?:\s*(?:rupees|rs|inr)\b)?"
)
_NOISE = re.compile(
    rf"\bin india\b|[,.;]?\s*(?:with (?:a )?)?\bbudget\b[^.,;\n\d₹]{{0,20}}?{_MONEY}[^.;\n]*"
    rf"|[,.;]?\s*(?:with (?:a )?)?{_MONEY}(?:\s*budget\b)?",
    re.IGNORECASE,
)


def calibrated_fit(cosine: float) -> float:
    """Map MiniLM cosine onto the 0-1 brand-fit scale shared by the contracts and fallbacks."""
    return round(float(np.interp(cosine, *_CURVE)), 4)


def product_text(brief: str) -> str:
    """Drop the budget and country, which carry no topic but pull every score together."""
    return " ".join(_NOISE.sub(" ", brief).split()).strip(" .,") or brief


class MiniLMEmbedder:
    def __init__(self, model_dir: Path, threads: int = 1) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        for name, (_, sha256) in MODEL_FILES.items():
            if hashlib.sha256((model_dir / name).read_bytes()).hexdigest() != sha256:
                raise ValueError(f"{name} does not match its pinned checksum")
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        self._tokenizer.enable_truncation(128)
        self._tokenizer.enable_padding(pad_id=1, pad_token="<pad>")  # noqa: S106
        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        self._session = ort.InferenceSession(
            str(model_dir / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts: Sequence[str], batch: int = 64) -> Vectors:
        """Mean-pooled, L2-normalized vectors, one row per text."""
        out = []
        for i in range(0, len(texts), batch):
            encoded = self._tokenizer.encode_batch(list(texts[i : i + batch]))
            ids = np.array([e.ids for e in encoded], dtype=np.int64)
            mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            hidden = self._session.run(
                None,
                {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)},
            )[0]
            pooled = (hidden * mask[..., None]).sum(1) / mask.sum(1, keepdims=True)
            out.append(pooled / np.linalg.norm(pooled, axis=1, keepdims=True))
        return np.vstack(out).astype(np.float32)
