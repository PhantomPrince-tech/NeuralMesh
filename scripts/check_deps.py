"""Detect missing Python / Node dependencies and provide clear install instructions."""

from __future__ import annotations

import importlib
import shutil
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_PYTHON_MODULES = [
    ("fastapi", "fastapi"),
    ("uvicorn", "uvicorn[standard]"),
    ("websockets", "websockets"),
    ("pydantic", "pydantic"),
    ("dotenv", "python-dotenv"),
    ("multipart", "python-multipart"),
    ("psutil", "psutil"),
    ("httpx", "httpx"),
    ("numpy", "numpy"),
    ("onnxruntime", "onnxruntime"),
    ("tokenizers", "tokenizers"),
    ("pytest", "pytest"),
]


def main() -> int:
    print(f"Python executable : {sys.executable}")
    print(f"Python version    : {sys.version.split()[0]}")
    if sys.version_info < (3, 11):
        print("[WARNING] Python 3.11 or newer is recommended for NeuralMesh.")

    missing_py: list[str] = []
    for mod, pkg in REQUIRED_PYTHON_MODULES:
        try:
            importlib.import_module(mod)
            print(f"  [OK] {pkg}")
        except ImportError:
            missing_py.append(pkg)
            print(f"  [MISSING] {pkg}")

    node = shutil.which("node")
    npm = shutil.which("npm")
    print(f"Node.js           : {node or 'NOT FOUND'}")
    print(f"npm               : {npm or 'NOT FOUND'}")

    model_ok = (PROJECT_ROOT / "models" / "model_quantized.onnx").exists() and (
        PROJECT_ROOT / "models" / "tokenizer.json"
    ).exists()
    print(f"ONNX model cache  : {'OK' if model_ok else 'MISSING'}")

    issues = False
    if missing_py:
        issues = True
        print("\nInstall missing Python packages:")
        print(f"  \"{sys.executable}\" -m pip install -r requirements.txt")
    if not node or not npm:
        issues = True
        print("\nInstall Node.js LTS (v20+):")
        print("  https://nodejs.org/en/download")
    if not model_ok:
        issues = True
        print("\nDownload the local ONNX sentiment model:")
        print(f"  \"{sys.executable}\" scripts/download_model.py")

    if not issues:
        print("\n[OK] All NeuralMesh dependencies and model files are ready.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
