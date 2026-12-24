from __future__ import annotations

import hashlib
import json
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .media_stream import changing_media
from .safe_cleaner import cleanup_empty_dirs, is_path_within


class TrashVault:
    """App-managed visual recycle bin with restore and auto-expiry purging."""

    def __init__(self, data_dir: Path) -> None:
        self.data_dir = data_dir
        self.lock = threading.RLock()

    def _account_trash_dir(self, account_dir: str) -> Path:
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        return self.data_dir / "trash" / f"{safe_uin}_{key}"

    def _index_file(self, account_dir: str) -> Path:
        return self._account_trash_dir(account_dir) / "trash_index.json"

    def _load_entries_locked(self, account_dir: str) -> list[dict[str, Any]]:
        idx_path = self._index_file(account_dir)
        if not idx_path.is_file():
            return []
        try:
            data = json.loads(idx_path.read_text(encoding="utf-8"))
            entries = data.get("entries", [])
            # Filter out entries whose trashed main file was manually removed
            valid = [e for e in entries if e.get("trash_path") and Path(e["trash_path"]).is_file()]
            if len(valid) != len(entries):
                self._save_entries_locked(account_dir, valid)
            return valid
        except Exception:
            return []

    def _save_entries_locked(self, account_dir: str, entries: list[dict[str, Any]]) -> None:
        tdir = self._account_trash_dir(account_dir)
        tdir.mkdir(parents=True, exist_ok=True)
        idx_path = self._index_file(account_dir)
        idx_path.write_text(
            json.dumps({"entries": entries}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def move_items_to_trash(
        self,
        account_dir: str,
        items: list[dict[str, Any]],
        allowed_root: str | Path,
        include_thumbs: bool = True,
    ) -> dict[str, Any]:
        root_path = Path(allowed_root).resolve()
        tdir = self._account_trash_dir(account_dir)
        tdir.mkdir(parents=True, exist_ok=True)

        deleted_paths: list[str] = []
        skipped: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        freed_bytes = 0
        new_entries: list[dict[str, Any]] = []
        touched_parents: set[Path] = set()
        now = time.time()

        for it in items:
            src = Path(it["path"])
            if not src.is_file():
                skipped.append({"path": str(src), "reason": "文件不存在"})
                continue
            if not is_path_within(src, root_path):
                skipped.append({"path": str(src), "reason": "路径超出当前 QQ 媒体目录安全边界"})
                continue

            tid = uuid.uuid4().hex[:12]
            item_dir = tdir / tid
            item_dir.mkdir(parents=True, exist_ok=True)
            dst_main = item_dir / src.name

            try:
                sz = src.stat().st_size
                with changing_media(src):
                    shutil.move(str(src), str(dst_main))
                deleted_paths.append(str(src))
                touched_parents.add(src.parent)
                freed_bytes += sz
            except OSError as exc:
                errors.append({"path": str(src), "reason": str(exc)})
                shutil.rmtree(item_dir, ignore_errors=True)
                continue

            moved_thumbs: list[dict[str, Any]] = []
            if include_thumbs:
                for th in it.get("linked_thumbs", []):
                    tsrc = Path(th["path"])
                    if not tsrc.is_file() or not is_path_within(tsrc, root_path):
                        continue
                    tdst = item_dir / f"thumb_{tsrc.name}"
                    try:
                        tsz = tsrc.stat().st_size
                        with changing_media(tsrc):
                            shutil.move(str(tsrc), str(tdst))
                        deleted_paths.append(str(tsrc))
                        touched_parents.add(tsrc.parent)
                        freed_bytes += tsz
                        moved_thumbs.append({
                            "orig_path": str(tsrc),
                            "trash_path": str(tdst),
                            "filename": tsrc.name,
                            "size": tsz,
                        })
                    except OSError as exc:
                        errors.append({"path": str(tsrc), "reason": str(exc)})

            thumb_trash_path = (
                moved_thumbs[0]["trash_path"]
                if moved_thumbs
                else (str(dst_main) if not it.get("is_video_file", False) else "")
            )
            new_entries.append({
                "trash_id": tid,
                "deleted_at": now,
                "media_key": it.get("media_key", ""),
                "media_type": it.get("media_type", "image"),
                "is_video_file": bool(it.get("is_video_file", False)),
                "category": it.get("category", "Pic"),
                "quality": it.get("quality", "ori"),
                "month": it.get("month", ""),
                "filename": src.name,
                "ext": src.suffix.lower(),
                "orig_path": str(src),
                "trash_path": str(dst_main),
                "thumb_trash_path": thumb_trash_path,
                "size": sz,
                "total_size": sz + sum(t["size"] for t in moved_thumbs),
                "mtime": it.get("mtime", now),
                "linked_thumbs": moved_thumbs,
            })

        removed_dirs = cleanup_empty_dirs(touched_parents, stop_root=root_path)

        with self.lock:
            entries = self._load_entries_locked(account_dir)
            entries = new_entries + entries
            self._save_entries_locked(account_dir, entries)

        return {
            "mode": "app_trash",
            "requested_count": len(items),
            "deleted_count": len(deleted_paths),
            "deleted_paths": deleted_paths,
            "removed_empty_dirs": removed_dirs,
            "skipped": skipped,
            "errors": errors,
            "freed_bytes": freed_bytes,
            "trashed_items": len(new_entries),
        }

    def list_entries(self, account_dir: str) -> list[dict[str, Any]]:
        if not account_dir:
            return []
        with self.lock:
            entries = self._load_entries_locked(account_dir)
        entries.sort(key=lambda x: x.get("deleted_at", 0.0), reverse=True)
        return entries

    def get_entry(self, account_dir: str, trash_id: str) -> dict[str, Any] | None:
        for e in self.list_entries(account_dir):
            if e["trash_id"] == trash_id:
                return e
        return None

    def summary(self, account_dir: str) -> dict[str, int]:
        entries = self.list_entries(account_dir)
        return {
            "count": len(entries),
            "total_bytes": sum(int(e.get("total_size", e.get("size", 0))) for e in entries),
        }

    def restore_entries(self, account_dir: str, trash_ids: list[str]) -> dict[str, Any]:
        target_set = set(trash_ids)
        restored: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []

        with self.lock:
            entries = self._load_entries_locked(account_dir)
            remaining: list[dict[str, Any]] = []
            for e in entries:
                if e["trash_id"] not in target_set:
                    remaining.append(e)
                    continue
                src = Path(e["trash_path"])
                dst = Path(e["orig_path"])
                try:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if src.is_file():
                        shutil.move(str(src), str(dst))
                    for th in e.get("linked_thumbs", []):
                        tsrc = Path(th["trash_path"])
                        tdst = Path(th["orig_path"])
                        if tsrc.is_file():
                            tdst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.move(str(tsrc), str(tdst))
                    shutil.rmtree(src.parent, ignore_errors=True)
                    restored.append(e)
                except OSError as exc:
                    errors.append({"trash_id": e["trash_id"], "reason": str(exc)})
                    remaining.append(e)
            self._save_entries_locked(account_dir, remaining)

        return {
            "restored_count": len(restored),
            "restored_entries": restored,
            "errors": errors,
            "trash_count": len(remaining),
        }

    def delete_permanently(
        self, account_dir: str, trash_ids: list[str] | None = None, delete_all: bool = False
    ) -> dict[str, Any]:
        target_set = set(trash_ids or [])
        deleted_count = 0
        freed_bytes = 0
        errors: list[dict[str, str]] = []
        root = self._account_trash_dir(account_dir).resolve()

        with self.lock:
            entries = self._load_entries_locked(account_dir)
            remaining: list[dict[str, Any]] = []
            for e in entries:
                if not delete_all and e["trash_id"] not in target_set:
                    remaining.append(e)
                    continue
                main = Path(e["trash_path"])
                folder = main.parent
                try:
                    if folder.resolve().parent != root or folder.name != e["trash_id"]:
                        raise OSError("回收站路径不匹配")
                    # Keep the indexed main file until all its thumbnails are gone.
                    for thumb in e.get("linked_thumbs", []):
                        path = Path(thumb["trash_path"])
                        if path.parent != folder or path == main:
                            raise OSError("回收站缩略图路径不匹配")
                        if path.is_file():
                            with changing_media(path):
                                path.unlink()
                    with changing_media(main):
                        main.unlink()
                except OSError as exc:
                    errors.append({"trash_id": e["trash_id"], "reason": str(exc)})
                    e["linked_thumbs"] = [t for t in e.get("linked_thumbs", []) if Path(t["trash_path"]).is_file()]
                    e["total_size"] = e["size"] + sum(t["size"] for t in e["linked_thumbs"])
                    if not e["linked_thumbs"] and e.get("is_video_file"):
                        e["thumb_trash_path"] = ""
                    remaining.append(e)
                    continue
                freed_bytes += int(e.get("total_size", e.get("size", 0)))
                deleted_count += 1
                try:
                    folder.rmdir()
                except OSError:
                    pass  # Never recursively remove unindexed files.
            self._save_entries_locked(account_dir, remaining)

        return {
            "deleted_count": deleted_count,
            "errors": errors,
            "freed_bytes": freed_bytes,
            "trash_count": len(remaining),
        }

    def purge_expired(self, account_dir: str, expire_days: float) -> dict[str, Any]:
        if not account_dir or expire_days <= 0:
            return {"purged_count": 0, "freed_bytes": 0, "trash_count": self.summary(account_dir)["count"]}
        cutoff = time.time() - expire_days * 86400.0
        entries = self.list_entries(account_dir)
        expired_ids = [e["trash_id"] for e in entries if e.get("deleted_at", 0.0) <= cutoff]
        if not expired_ids:
            return {"purged_count": 0, "freed_bytes": 0, "trash_count": len(entries)}
        res = self.delete_permanently(account_dir, trash_ids=expired_ids, delete_all=False)
        return {
            "purged_count": res["deleted_count"],
            "errors": res["errors"],
            "freed_bytes": res["freed_bytes"],
            "trash_count": res["trash_count"],
        }
