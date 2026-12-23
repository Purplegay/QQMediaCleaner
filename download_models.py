"""Download built-in quantized CLIP ONNX models for offline AI visual clustering."""
from __future__ import annotations

import pathlib
import sys
import urllib.request

APP_ROOT = pathlib.Path(__file__).resolve().parent
MODEL_DIR = APP_ROOT / "models" / "clip-vit-base-patch32"

FILES = [
    ("vision_model_quantized.onnx", "onnx/vision_model_quantized.onnx"),
    ("text_model_quantized.onnx", "onnx/text_model_quantized.onnx"),
    ("tokenizer.json", "tokenizer.json"),
]

MIRRORS = [
    "https://hf-mirror.com/Xenova/clip-vit-base-patch32/resolve/main",
    "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main",
]


def main() -> int:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for local_name, remote_rel in FILES:
        dst = MODEL_DIR / local_name
        if dst.is_file() and dst.stat().st_size > 10_000:
            print(f"[SKIP] {local_name} already exists ({dst.stat().st_size:,} bytes)")
            continue
        ok = False
        for base in MIRRORS:
            url = f"{base}/{remote_rel}"
            print(f"[GET ] {url}")
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "QQMediaCleaner/1.0"})
                with urllib.request.urlopen(req, timeout=60) as resp, dst.open("wb") as out:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                print(f"[ OK ] Saved {local_name} ({dst.stat().st_size:,} bytes)")
                ok = True
                break
            except Exception as exc:
                print(f"[WARN] Mirror failed ({base}): {exc}")
                dst.unlink(missing_ok=True)
        if not ok:
            print(f"[FAIL] Could not download {local_name}", file=sys.stderr)
            return 1
    print("\nAll built-in CLIP ONNX models are ready!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
