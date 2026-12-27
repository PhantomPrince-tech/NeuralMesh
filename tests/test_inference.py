"""Tests for real local CPU ONNX sentiment inference."""

from __future__ import annotations

from pathlib import Path

import pytest

from worker.inference import DEFAULT_MODEL_DIR, ModelUnavailableError, SentimentInferenceEngine


def test_missing_model_raises_helpful_error(tmp_path: Path) -> None:
    engine = SentimentInferenceEngine(model_dir=tmp_path)
    with pytest.raises(ModelUnavailableError, match="setup.bat"):
        engine.load()


def test_real_onnx_inference_positive_and_negative() -> None:
    engine = SentimentInferenceEngine(model_dir=DEFAULT_MODEL_DIR, ort_threads=1)
    engine.load()
    warmup_ms = engine.warmup()
    assert warmup_ms > 0

    pos = engine.predict("This distributed platform is wonderfully fast, reliable, and easy to use!")
    assert pos["label"] == "POSITIVE"
    assert 0.85 <= pos["confidence"] <= 1.0
    assert pos["execution_time_ms"] > 0
    assert set(pos["scores"].keys()) == {"POSITIVE", "NEGATIVE"}
    assert abs(sum(pos["scores"].values()) - 1.0) < 0.01

    neg = engine.predict("Everything crashed repeatedly and the results were completely terrible and broken.")
    assert neg["label"] == "NEGATIVE"
    assert 0.85 <= neg["confidence"] <= 1.0
    assert neg["execution_time_ms"] > 0


def test_long_text_truncation() -> None:
    engine = SentimentInferenceEngine(model_dir=DEFAULT_MODEL_DIR, ort_threads=1, max_length=128)
    engine.load()
    long_text = "This product is fantastic and reliable. " * 60
    res = engine.predict(long_text)
    assert res["label"] in {"POSITIVE", "NEGATIVE"}
    assert 0.0 <= res["confidence"] <= 1.0


def test_empty_text_rejected() -> None:
    engine = SentimentInferenceEngine(model_dir=DEFAULT_MODEL_DIR, ort_threads=1)
    engine.load()
    with pytest.raises(ValueError):
        engine.predict("   ")
