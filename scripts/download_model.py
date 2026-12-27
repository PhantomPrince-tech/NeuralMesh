"""Download and verify the local quantized ONNX DistilBERT SST-2 sentiment model."""

from __future__ import annotations

import sys
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models"

REPO_BASE = "https://huggingface.co/Xenova/distilbert-base-uncased-finetuned-sst-2-english/resolve/main"
MODEL_FILES = [
    ("onnx/model_quantized.onnx", "model_quantized.onnx", 10_000_000),  # ~67 MB
    ("tokenizer.json", "tokenizer.json", 100_000),  # ~710 KB
    ("config.json", "config.json", 200),  # ~600 B
]


def download_file(url: str, dest: Path, min_bytes: int) -> None:
    if dest.exists() and dest.stat().st_size >= min_bytes:
        print(f"[OK] {dest.name} already cached ({dest.stat().st_size / (1024 * 1024):.2f} MB)")
        return

    tmp = dest.with_suffix(dest.suffix + ".tmp")
    print(f"[DOWNLOADING] {dest.name} from {url} ...")

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "NeuralMesh/1.0 (+https://github.com/neuralmesh)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, tmp.open("wb") as out:
            total = int(resp.headers.get("Content-Length") or 0)
            downloaded = 0
            last_pct = -1
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                out.write(chunk)
                downloaded += len(chunk)
                if total > 0:
                    pct = int(downloaded * 100 / total)
                    if pct >= last_pct + 10 or pct == 100:
                        last_pct = pct
                        print(f"    {pct:3d}% ({downloaded / (1024 * 1024):.1f} / {total / (1024 * 1024):.1f} MB)")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Failed to download {url}: {exc}") from exc

    if tmp.stat().st_size < min_bytes:
        size = tmp.stat().st_size
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Downloaded file {dest.name} appears incomplete ({size} bytes).")

    tmp.replace(dest)
    print(f"[OK] Saved {dest.name} ({dest.stat().st_size / (1024 * 1024):.2f} MB)")


def verify_inference() -> None:
    sys.path.insert(0, str(PROJECT_ROOT))
    from worker.inference import SentimentInferenceEngine

    engine = SentimentInferenceEngine(model_dir=MODELS_DIR, ort_threads=1)
    engine.load()
    sample_pos = engine.predict("NeuralMesh makes distributed AI inference remarkably fast and reliable.")
    sample_neg = engine.predict("The system crashed repeatedly and delivered terrible results.")
    print(f"[VERIFY] Positive sample -> {sample_pos['label']} ({sample_pos['confidence']:.4f}) in {sample_pos['execution_time_ms']} ms")
    print(f"[VERIFY] Negative sample -> {sample_neg['label']} ({sample_neg['confidence']:.4f}) in {sample_neg['execution_time_ms']} ms")
    if sample_pos["label"] != "POSITIVE" or sample_neg["label"] != "NEGATIVE":
        raise RuntimeError("Model sanity check returned unexpected sentiment labels.")


def main() -> int:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    print("Preparing NeuralMesh local AI model cache...")
    print(f"Target directory: {MODELS_DIR}")
    try:
        for remote_rel, local_name, min_bytes in MODEL_FILES:
            download_file(f"{REPO_BASE}/{remote_rel}", MODELS_DIR / local_name, min_bytes)
        verify_inference()
        print("[SUCCESS] AI model downloaded and verified for local CPU inference.")
        return 0
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        print(
            "\nTroubleshooting:\n"
            "  1. Ensure you have internet access for the initial model download.\n"
            "  2. Check that onnxruntime, tokenizers, and numpy are installed.\n"
            "  3. Re-run: python scripts/download_model.py",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
