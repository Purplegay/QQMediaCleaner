from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from .qqnt_scanner import IMAGE_EXTS, VIDEO_EXTS, extract_media_key

MEDIA_EXTS = IMAGE_EXTS | VIDEO_EXTS


def compute_file_md5(file_path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with file_path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest().lower()


def compute_bytes_md5(data: bytes) -> str:
    return hashlib.md5(data).hexdigest().lower()


def match_folder_against_items(
    folder_path: str | Path,
    items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Batch-match all media files inside folder_path against scanned QQNT items by MD5."""
    folder = Path(folder_path).resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"文件夹不存在：{folder}")

    sample_keys: set[str] = set()
    sample_sizes: set[int] = set()
    sample_count = 0

    for root_str, _dirs, files in os.walk(folder):
        root_p = Path(root_str)
        for fname in files:
            fp = root_p / fname
            if fp.suffix.lower() not in MEDIA_EXTS:
                continue
            try:
                st = fp.stat()
            except OSError:
                continue
            if st.st_size <= 0:
                continue
            sample_count += 1
            sample_sizes.add(st.st_size)
            # Add both filename-derived MD5 key (if already 32-hex) and true content MD5
            f_key = extract_media_key(fname)
            if len(f_key) == 32:
                sample_keys.add(f_key)
            try:
                sample_keys.add(compute_file_md5(fp))
            except OSError:
                pass

    return match_keys_against_items(
        sample_keys=sample_keys,
        sample_sizes=sample_sizes,
        sample_count=sample_count,
        items=items,
    )


def match_keys_against_items(
    sample_keys: set[str],
    items: list[dict[str, Any]],
    sample_sizes: set[int] | None = None,
    sample_count: int = 0,
) -> dict[str, Any]:
    """Match a set of MD5 hashes against scanned QQNT items (filename key first, size-filtered content MD5 fallback)."""
    matched_ids: list[str] = []
    matched_bytes = 0
    matched_thumb_count = 0

    for it in items:
        key = it.get("media_key", "").lower()
        hit = key in sample_keys
        if not hit and sample_sizes and it.get("size") in sample_sizes:
            # Fallback: if QQNT filename isn't content MD5, compute content MD5 only on same-size candidates
            try:
                if compute_file_md5(Path(it["path"])) in sample_keys:
                    hit = True
            except OSError:
                pass

        if hit:
            matched_ids.append(it["id"])
            matched_bytes += it.get("total_size", it.get("size", 0))
            matched_thumb_count += len(it.get("linked_thumbs", []))

    return {
        "sample_count": sample_count or len(sample_keys),
        "matched_count": len(matched_ids),
        "matched_thumb_count": matched_thumb_count,
        "matched_bytes": matched_bytes,
        "matched_ids": matched_ids,
    }
