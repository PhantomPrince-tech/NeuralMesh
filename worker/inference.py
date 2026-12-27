"""Real local CPU AI inference using ONNX Runtime and DistilBERT SST-2 (INT8 quantized)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Optional

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_DIR = PROJECT_ROOT / "models"
DEFAULT_MODEL_NAME = "Xenova/distilbert-base-uncased-finetuned-sst-2-english (INT8 ONNX)"


class ModelUnavailableError(RuntimeError):
    """Raised when required ONNX model files or runtime dependencies are missing."""


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=-1, keepdims=True)


class SentimentInferenceEngine:
    """Thread-safe local CPU sentiment classifier backed by ONNX Runtime."""

    def __init__(
        self,
        model_dir: Optional[Path] = None,
        ort_threads: int = 1,
        max_length: int = 256,
    ) -> None:
        self.model_dir = Path(model_dir) if model_dir else DEFAULT_MODEL_DIR
        self.ort_threads = max(1, int(ort_threads))
        self.max_length = max(32, min(512, int(max_length)))
        self.model_name = DEFAULT_MODEL_NAME
        self._session = None
        self._tokenizer = None
        self._id2label: dict[int, str] = {0: "NEGATIVE", 1: "POSITIVE"}
        self._input_names: set[str] = set()
        self._ready = False

    @property
    def is_ready(self) -> bool:
        return self._ready

    def load(self) -> None:
        model_path = self.model_dir / "model_quantized.onnx"
        tokenizer_path = self.model_dir / "tokenizer.json"
        config_path = self.model_dir / "config.json"

        missing: list[str] = []
        if not model_path.exists():
            missing.append(str(model_path))
        if not tokenizer_path.exists():
            missing.append(str(tokenizer_path))

        if missing:
            raise ModelUnavailableError(
                "Required AI model files are missing:\n  - "
                + "\n  - ".join(missing)
                + "\nRun `setup.bat` or `python scripts/download_model.py` to download and cache the model locally."
            )

        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ModelUnavailableError(
                "Missing dependency 'onnxruntime'. Install it with: pip install onnxruntime"
            ) from exc

        try:
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ModelUnavailableError(
                "Missing dependency 'tokenizers'. Install it with: pip install tokenizers"
            ) from exc

        if config_path.exists():
            try:
                cfg = json.loads(config_path.read_text(encoding="utf-8"))
                raw_id2label = cfg.get("id2label", {})
                if raw_id2label:
                    self._id2label = {int(k): str(v).upper() for k, v in raw_id2label.items()}
            except Exception:
                pass

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = self.ort_threads
        sess_opts.inter_op_num_threads = 1
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            str(model_path),
            sess_options=sess_opts,
            providers=["CPUExecutionProvider"],
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

        tokenizer = Tokenizer.from_file(str(tokenizer_path))
        if hasattr(tokenizer, "enable_truncation"):
            # tokenizers < 1.0 API
            tokenizer.enable_truncation(max_length=self.max_length)
            self._tokenizer = tokenizer
        else:
            # tokenizers >= 1.0 API uses Truncation + compile()
            from tokenizers import Truncation

            tokenizer.truncation = Truncation(max_length=self.max_length)
            self._tokenizer = tokenizer.compile()
        self._ready = True

    def warmup(self, text: str = "NeuralMesh distributed inference warmup check.") -> float:
        res = self.predict(text)
        return float(res["execution_time_ms"])

    def predict(self, text: str) -> dict[str, Any]:
        if not self._ready or self._session is None or self._tokenizer is None:
            raise ModelUnavailableError("Inference engine is not loaded. Call load() first.")

        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Input text cannot be empty.")

        start = time.perf_counter()
        encoded = self._tokenizer.encode(cleaned)
        input_ids = np.array([encoded.ids], dtype=np.int64)
        attention_mask = np.array([encoded.attention_mask], dtype=np.int64)

        feed: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        if "token_type_ids" in self._input_names:
            feed["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = self._session.run(None, feed)
        logits = np.asarray(outputs[0], dtype=np.float64)[0]
        probs = _softmax(logits)
        best_idx = int(np.argmax(probs))
        label = self._id2label.get(best_idx, f"LABEL_{best_idx}")
        confidence = float(probs[best_idx])
        scores = {
            self._id2label.get(i, f"LABEL_{i}"): round(float(probs[i]), 6)
            for i in range(len(probs))
        }
        elapsed_ms = (time.perf_counter() - start) * 1000.0

        return {
            "label": label,
            "confidence": round(confidence, 6),
            "scores": scores,
            "execution_time_ms": round(elapsed_ms, 2),
        }
