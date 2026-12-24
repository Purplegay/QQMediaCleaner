from __future__ import annotations

import ctypes
import os
from ctypes import wintypes
from pathlib import Path
from typing import Any

from .media_stream import changing_media

# Windows SHFileOperationW constants
FO_DELETE = 3
FOF_SILENT = 0x0004
FOF_NOCONFIRMATION = 0x0010
FOF_ALLOWUNDO = 0x0040
FOF_NOERRORUI = 0x0400


class SHFILEOPSTRUCTW(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("wFunc", wintypes.UINT),
        ("pFrom", wintypes.LPCWSTR),
        ("pTo", wintypes.LPCWSTR),
        ("fFlags", ctypes.c_uint16),
        ("fAnyOperationsAborted", wintypes.BOOL),
        ("hNameMappings", wintypes.LPVOID),
        ("lpszProgressTitle", wintypes.LPCWSTR),
    ]


def is_path_within(path: Path, allowed_root: Path) -> bool:
    """Verify target path is strictly inside the allowed QQNT nt_data directory."""
    try:
        resolved_target = path.resolve()
        resolved_root = allowed_root.resolve()
        return resolved_root in resolved_target.parents
    except OSError:
        return False


def move_to_recycle_bin(paths: list[Path]) -> tuple[bool, int]:
    """Move files to Windows Recycle Bin using native Shell32 SHFileOperationW."""
    if not paths:
        return True, 0
    if os.name != "nt":
        for p in paths:
            p.unlink(missing_ok=True)
        return True, 0

    # Double-null-terminated string list required by SHFileOperationW
    from_buf = "\0".join(str(p.resolve()) for p in paths) + "\0\0"
    op = SHFILEOPSTRUCTW()
    op.hwnd = None
    op.wFunc = FO_DELETE
    op.pFrom = from_buf
    op.pTo = None
    op.fFlags = FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
    op.fAnyOperationsAborted = False
    op.hNameMappings = None
    op.lpszProgressTitle = None

    res = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return (res == 0 and not op.fAnyOperationsAborted), int(res)


def delete_media_files(
    file_paths: list[str],
    allowed_root: str | Path,
    permanent: bool = False,
    thumb_owners: dict[Path, Path] | None = None,
) -> dict[str, Any]:
    """Safely delete verified QQNT media files (to Recycle Bin by default)."""
    root_path = Path(allowed_root).resolve()
    valid_paths: list[Path] = []
    skipped: list[dict[str, str]] = []
    sizes: dict[Path, int] = {}

    for raw in file_paths:
        p = Path(raw)
        if not p.exists() or not p.is_file():
            skipped.append({"path": raw, "reason": "文件不存在"})
            continue
        if not is_path_within(p, root_path):
            skipped.append({"path": raw, "reason": "路径超出当前 QQ 媒体目录安全边界"})
            continue
        try:
            sizes[p] = p.stat().st_size
            valid_paths.append(p)
        except OSError as exc:
            skipped.append({"path": raw, "reason": str(exc)})

    deleted_paths: list[str] = []
    errors: list[dict[str, str]] = []

    if permanent:
        removed: set[Path] = set()
        for p in valid_paths:
            if thumb_owners and p in thumb_owners and thumb_owners[p] not in removed:
                skipped.append({"path": str(p), "reason": "原文件未删除，已保留缩略图"})
                continue
            try:
                with changing_media(p):
                    p.unlink()
                removed.add(p)
                deleted_paths.append(str(p))
            except OSError as exc:
                errors.append({"path": str(p), "reason": str(exc)})
    else:
        # Batch recycle in chunks of 100 to avoid overly long buffer strings
        chunk_size = 100
        for i in range(0, len(valid_paths), chunk_size):
            chunk = valid_paths[i : i + chunk_size]
            ok, code = move_to_recycle_bin(chunk)
            if ok:
                for p in chunk:
                    if not p.exists():
                        deleted_paths.append(str(p))
                    else:
                        errors.append({"path": str(p), "reason": "移入回收站后文件仍存在"})
            else:
                for p in chunk:
                    errors.append({"path": str(p), "reason": f"移入回收站失败 (code={code})"})

    actual_freed = sum(sizes[Path(path)] for path in deleted_paths)
    removed_dirs = cleanup_empty_dirs(
        {Path(p).parent for p in deleted_paths},
        stop_root=root_path,
    )

    return {
        "mode": "permanent" if permanent else "recycle_bin",
        "requested_count": len(file_paths),
        "deleted_count": len(deleted_paths),
        "deleted_paths": deleted_paths,
        "removed_empty_dirs": removed_dirs,
        "skipped": skipped,
        "errors": errors,
        "freed_bytes": actual_freed,
    }


def cleanup_empty_dirs(start_dirs: set[Path], stop_root: Path) -> int:
    """Remove empty parent directories strictly inside stop_root."""
    removed = 0
    stop_resolved = stop_root.resolve()
    for d in sorted(start_dirs, key=lambda x: len(x.parts), reverse=True):
        cur = d.resolve()
        while cur != stop_resolved and stop_resolved in cur.parents:
            try:
                cur.rmdir()
                removed += 1
                cur = cur.parent
            except OSError:
                break
    return removed
