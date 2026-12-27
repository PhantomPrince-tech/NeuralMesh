# Local AI Model Cache

NeuralMesh uses the lightweight INT8 quantized ONNX model:

- **Model**: `Xenova/distilbert-base-uncased-finetuned-sst-2-english`
- **Task**: Binary sentiment classification (`POSITIVE` / `NEGATIVE`) with real softmax confidence scores
- **Runtime**: CPU-only `onnxruntime` + `tokenizers` (no PyTorch or GPU required)
- **Files downloaded locally** (~68 MB total, gitignored):
  - `model_quantized.onnx`
  - `tokenizer.json`
  - `config.json`

To download and verify the model:

```bash
python scripts/download_model.py
```

Or run `setup.bat` on Windows.
