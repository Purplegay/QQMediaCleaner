from __future__ import annotations

import os
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".jfif", ".avif"}
VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".flv", ".wmv", ".m4v"}
MD5_PREFIX_RE = re.compile(r"^([0-9a-fA-F]{32})")
MONTH_RE = re.compile(r"^\d{4}-\d{2}$")


@dataclass
class MediaItem:
    id: str
    media_key: str
    media_type: str  # "image" | "video"
    category: str  # "Pic" | "Video" | "Emoji" | "File"
    quality: str  # "ori" | "thumb" | "other"
    path: str
    rel_path: str
    filename: str
    ext: str
    size: int
    mtime: float
    month: str
    linked_thumbs: list[dict[str, Any]] = field(default_factory=list)
    total_size: int = 0
    source_id: str = "unassigned"
    sender_id: str = ""
    sender_name: str = ""
    msg_time: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def detect_qqnt_accounts(base_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Auto-discover QQNT account directories under Tencent Files."""
    candidates: list[Path] = []
    if base_dir:
        p = Path(base_dir)
        if p.exists():
            candidates.append(p)
    else:
        user_profile = os.environ.get("USERPROFILE", "")
        if user_profile:
            default_tf = Path(user_profile) / "Documents" / "Tencent Files"
            if default_tf.exists():
                candidates.append(default_tf)

    accounts: list[dict[str, Any]] = []
    seen: set[str] = set()

    for root in candidates:
        # Case 1: root itself is a QQNT account dir (contains nt_qq/nt_data)
        if (root / "nt_qq" / "nt_data").is_dir():
            acc = _inspect_account_dir(root)
            if acc and acc["account_dir"] not in seen:
                seen.add(acc["account_dir"])
                accounts.append(acc)
            continue

        # Case 2: root itself is nt_qq dir
        if (root / "nt_data").is_dir() and root.name.lower() == "nt_qq":
            acc = _inspect_account_dir(root.parent)
            if acc and acc["account_dir"] not in seen:
                seen.add(acc["account_dir"])
                accounts.append(acc)
            continue

        # Case 3: root is Tencent Files containing <uin>/nt_qq/nt_data
        try:
            for child in sorted(root.iterdir()):
                if not child.is_dir():
                    continue
                if (child / "nt_qq" / "nt_data").is_dir():
                    acc = _inspect_account_dir(child)
                    if acc and acc["account_dir"] not in seen:
                        seen.add(acc["account_dir"])
                        accounts.append(acc)
        except OSError:
            continue

    return accounts


def _inspect_account_dir(account_dir: Path) -> dict[str, Any] | None:
    nt_qq = account_dir / "nt_qq"
    nt_data = nt_qq / "nt_data"
    nt_db = nt_qq / "nt_db"
    if not nt_data.is_dir():
        return None

    uin = account_dir.name if account_dir.name.isdigit() else account_dir.name
    db_status = inspect_nt_db_status(nt_db)
    return {
        "uin": uin,
        "account_dir": str(account_dir.resolve()),
        "nt_qq_dir": str(nt_qq.resolve()),
        "nt_data_dir": str(nt_data.resolve()),
        "nt_db_dir": str(nt_db.resolve()) if nt_db.is_dir() else "",
        "has_pic": (nt_data / "Pic").is_dir(),
        "has_video": (nt_data / "Video").is_dir(),
        "has_emoji": (nt_data / "Emoji").is_dir(),
        "has_avatar": (nt_data / "avatar").is_dir(),
        "db_status": db_status,
    }


def inspect_nt_db_status(db_dir: Path | str) -> dict[str, Any]:
    """Check whether SQLite files in nt_db are plaintext or encrypted."""
    result = {
        "exists": False,
        "plaintext_dbs": [],
        "encrypted_dbs": [],
        "total_dbs": 0,
    }
    if not db_dir:
        return result
    p = Path(db_dir)
    if not p.is_dir():
        return result
    result["exists"] = True

    try:
        for f in sorted(p.iterdir()):
            if not f.is_file() or f.suffix.lower() != ".db":
                continue
            result["total_dbs"] += 1
            if is_plaintext_sqlite(f):
                result["plaintext_dbs"].append(f.name)
            else:
                result["encrypted_dbs"].append(f.name)
    except OSError:
        pass
    return result


def is_plaintext_sqlite(file_path: Path) -> bool:
    try:
        with file_path.open("rb") as fh:
            header = fh.read(16)
        return header == b"SQLite format 3\x00"
    except OSError:
        return False


def extract_media_key(filename: str) -> str:
    """Extract canonical 32-char MD5 key from QQNT filename if present."""
    stem = Path(filename).stem
    m = MD5_PREFIX_RE.match(stem)
    if m:
        return m.group(1).lower()
    return stem.lower()


def _detect_month(rel_parts: tuple[str, ...], mtime: float) -> str:
    for part in rel_parts:
        if MONTH_RE.match(part):
            return part
    return datetime.fromtimestamp(mtime).strftime("%Y-%m")


def _detect_quality(rel_parts: tuple[str, ...]) -> str:
    lower_parts = {p.lower() for p in rel_parts}
    if "ori" in lower_parts:
        return "ori"
    if "thumb" in lower_parts:
        return "thumb"
    return "other"


def _classify_media_type(ext: str, category: str) -> str | None:
    ext_l = ext.lower()
    if ext_l in VIDEO_EXTS:
        return "video"
    if ext_l in IMAGE_EXTS:
        return "image"
    if category == "Video" and ext_l in IMAGE_EXTS:
        return "image"
    return None


def scan_qqnt_media(
    account_dir: str | Path,
    include_emoji: bool = False,
    include_file_media: bool = False,
    merge_thumbs: bool = True,
) -> dict[str, Any]:
    """Scan QQNT nt_data for images and videos, optionally merging Ori + Thumb pairs."""
    acc_path = Path(account_dir).resolve()
    nt_data = acc_path / "nt_qq" / "nt_data"
    if not nt_data.is_dir():
        if (acc_path / "nt_data").is_dir():
            nt_data = acc_path / "nt_data"
        elif (acc_path / "Pic").is_dir() or (acc_path / "Video").is_dir():
            nt_data = acc_path
        else:
            raise FileNotFoundError(f"未在 {acc_path} 下找到 QQNT nt_data 目录")

    scan_targets: list[tuple[str, Path]] = [
        ("Pic", nt_data / "Pic"),
        ("Video", nt_data / "Video"),
    ]
    if include_emoji:
        scan_targets.append(("Emoji", nt_data / "Emoji"))
    if include_file_media:
        scan_targets.append(("File", nt_data / "File"))

    raw_items: list[MediaItem] = []
    idx = 0

    for category, target_dir in scan_targets:
        if not target_dir.is_dir():
            continue
        for root_str, _dirs, files in os.walk(target_dir):
            root_path = Path(root_str)
            for fname in files:
                fpath = root_path / fname
                ext = fpath.suffix.lower()
                media_type = _classify_media_type(ext, category)
                if not media_type:
                    continue
                try:
                    st = fpath.stat()
                except OSError:
                    continue
                if st.st_size <= 0:
                    continue

                rel = fpath.relative_to(nt_data)
                rel_parts = rel.parts
                quality = _detect_quality(rel_parts)
                # Video/Thumb/*.jpg is a video thumbnail, keep media_type="video" when merging
                if category == "Video" and quality == "thumb":
                    media_type = "video"

                month = _detect_month(rel_parts, st.st_mtime)
                media_key = extract_media_key(fname)
                idx += 1
                item = MediaItem(
                    id=f"m_{idx}",
                    media_key=media_key,
                    media_type=media_type,
                    category=category,
                    quality=quality,
                    path=str(fpath),
                    rel_path=str(rel).replace("\\", "/"),
                    filename=fname,
                    ext=ext,
                    size=st.st_size,
                    mtime=st.st_mtime,
                    month=month,
                    total_size=st.st_size,
                )
                raw_items.append(item)

    if merge_thumbs:
        items = _merge_ori_and_thumbs(raw_items)
    else:
        items = raw_items

    return serialize_media(nt_data, items)


def serialize_media(nt_data: Path, items: list[MediaItem]) -> dict[str, Any]:
    # Re-assign stable IDs and mark duplicate keys
    key_counts: dict[str, int] = {}
    for it in items:
        key_counts[it.media_key] = key_counts.get(it.media_key, 0) + 1

    serialized: list[dict[str, Any]] = []
    total_bytes = 0
    total_files = 0
    for i, it in enumerate(items, start=1):
        it.id = f"m_{i}"
        it.total_size = it.size + sum(t["size"] for t in it.linked_thumbs)
        total_bytes += it.total_size
        total_files += 1 + len(it.linked_thumbs)
        d = it.to_dict()
        d["is_duplicate"] = key_counts.get(it.media_key, 0) > 1
        d["is_video_file"] = it.ext in VIDEO_EXTS
        d["thumb_path"] = it.linked_thumbs[0]["path"] if it.linked_thumbs else (
            it.path if it.ext in IMAGE_EXTS else ""
        )
        serialized.append(d)

    return {
        "nt_data_dir": str(nt_data),
        "items": serialized,
        "stats": {
            "item_count": len(serialized),
            "file_count": total_files,
            "total_bytes": total_bytes,
            "image_count": sum(1 for x in serialized if x["media_type"] == "image"),
            "video_count": sum(1 for x in serialized if x["media_type"] == "video"),
            "duplicate_count": sum(1 for x in serialized if x["is_duplicate"]),
        },
    }


def _merge_ori_and_thumbs(raw_items: list[MediaItem]) -> list[MediaItem]:
    """Attach Thumb files to their matching Ori item by (category, media_key)."""
    ori_map: dict[tuple[str, str], MediaItem] = {}
    thumbs: list[MediaItem] = []
    others: list[MediaItem] = []

    for it in raw_items:
        key = (it.category, it.media_key)
        if it.quality == "ori":
            # Keep the largest Ori if multiple exist with same key in different months
            existing = ori_map.get(key)
            if existing is None:
                ori_map[key] = it
            else:
                others.append(it)
        elif it.quality == "thumb":
            thumbs.append(it)
        else:
            others.append(it)

    orphan_thumbs: list[MediaItem] = []
    for th in thumbs:
        key = (th.category, th.media_key)
        ori = ori_map.get(key)
        if ori is not None:
            ori.linked_thumbs.append({
                "path": th.path,
                "rel_path": th.rel_path,
                "filename": th.filename,
                "size": th.size,
            })
        else:
            orphan_thumbs.append(th)

    merged = list(ori_map.values()) + orphan_thumbs + others
    merged.sort(key=lambda x: x.mtime, reverse=True)
    return merged
