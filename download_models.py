"""Download built-in quantized CLIP ONNX models for offline AI visual clustering."""
from __future__ import annotations

import pathlib
import sys
import urllib.request

APP_ROOT = pathlib.Path(__file__).resolve().parent
MODEL_DIR = APP_ROOT / "models" / "clip-vit-base-patch32"
FACE_MODEL_DIR = APP_ROOT / "models" / "buffalo_sc"

FILES = [
    ("vision_model_quantized.onnx", "onnx/vision_model_quantized.onnx"),
    ("text_model_quantized.onnx", "onnx/text_model_quantized.onnx"),
    ("tokenizer.json", "tokenizer.json"),
]

FACE_FILES = [
    ("det_500m.onnx", "det_500m.onnx"),
    ("w600k_mbf.onnx", "w600k_mbf.onnx"),
]

MIRRORS = [
    "https://hf-mirror.com/Xenova/clip-vit-base-patch32/resolve/main",
    "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main",
]

FACE_MIRRORS = [
    "https://hf-mirror.com/WePrompt/buffalo_sc/resolve/main",
    "https://huggingface.co/WePrompt/buffalo_sc/resolve/main",
]


def _download_group(target_dir: pathlib.Path, files: list[tuple[str, str]], mirrors: list[str]) -> int:
    target_dir.mkdir(parents=True, exist_ok=True)
    for local_name, remote_rel in files:
        dst = target_dir / local_name
        if dst.is_file() and dst.stat().st_size > 10_000:
            print(f"[SKIP] {local_name} already exists ({dst.stat().st_size:,} bytes)")
            continue
        ok = False
        for base in mirrors:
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
    return 0


def main() -> int:
    if _download_group(MODEL_DIR, FILES, MIRRORS) != 0:
        return 1
    if _download_group(FACE_MODEL_DIR, FACE_FILES, FACE_MIRRORS) != 0:
        return 1
    print("\nAll built-in CLIP + ArcFace ONNX models are ready!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
