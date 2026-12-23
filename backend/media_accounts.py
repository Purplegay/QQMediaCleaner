"""Local account discovery and readable Windows WeChat media."""
from __future__ import annotations

import os
import stat
from functools import lru_cache
from pathlib import Path

from .batch_matcher import compute_file_md5
from .qqnt_scanner import (IMAGE_EXTS, VIDEO_EXTS, MediaItem, _detect_month,
                            detect_qqnt_accounts, serialize_media)


def default_locations():
    documents = {Path.home() / "Documents"}
    if os.environ.get("OneDrive"):
        documents.add(Path(os.environ["OneDrive"]) / "Documents")
    if os.name == "nt":
        import winreg
        for key, field in [
            (r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders", "Personal"),
            (r"Software\Tencent\WeChat", "FileSavePath"),
        ]:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as reg:
                    path = Path(os.path.expandvars(winreg.QueryValueEx(reg, field)[0]))
                    if path.is_absolute():
                        documents.add(path)
            except (OSError, TypeError):
                pass
    for doc in sorted(documents):
        if doc.name.lower() in {"tencent files", "xwechat_files", "wechat files"}:
            yield doc
        for name in ("Tencent Files", "xwechat_files", "WeChat Files"):
            yield doc / name


def wechat_layout(root: Path) -> str:
    for layout, dirs in (("msg", ("attach", "video", "file")),
                         ("FileStorage", ("MsgAttach", "Image", "Video", "File"))):
        if any((root / layout / d).is_dir() for d in dirs):
            return layout
    return ""


def account_root(path: str | Path) -> Path:
    root = Path(str(path).strip().strip('"')).expanduser().resolve()
    if not root.is_dir():
        return root
    for p in (root, *list(root.parents)[:5]):
        if (p / "nt_qq" / "nt_data").is_dir() or wechat_layout(p):
            return p
    return root


def detect_accounts(base=None):
    found = {}
    roots = [] if base else list(default_locations())
    if base:
        root = account_root(base)
        roots = [root]
        if not wechat_layout(root) and not (root / "nt_qq" / "nt_data").is_dir():
            roots.extend(root / name for name in ("Tencent Files", "xwechat_files", "WeChat Files"))
    for path in roots:
        if not path.is_dir():
            continue
        for acc in detect_qqnt_accounts(path):
            found[acc["account_dir"]] = dict(acc, platform="qq")
        if (path / "nt_qq" / "nt_data").is_dir():
            continue
        try:
            candidates = [path] if wechat_layout(path) else sorted(path.iterdir())
        except OSError:
            continue
        for p in candidates:
            if not p.is_dir():
                continue
            layout = wechat_layout(p)
            if layout:
                key = str(p.resolve())
                found[key] = dict(account_dir=key, uin=p.name, platform="wechat",
                                  version="4.x" if layout == "msg" else "3.x")
    return sorted(found.values(), key=lambda a: (a["platform"], a["account_dir"]))


@lru_cache(maxsize=32768)
def _content_key(path: Path, size: int, modified_ns: int) -> str:
    # Reuse unchanged files on the periodic scan. WeChat filenames need not be MD5s.
    return compute_file_md5(path)


def _regular(path: Path) -> bool:
    try:
        return not (path.is_symlink() or
                    getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    except OSError:
        return False


def scan_wechat_media(account_dir, include_file_media=False, merge_thumbs=True, **_):
    root = Path(account_dir).resolve()
    layout = wechat_layout(root)
    if not layout:
        raise ValueError("未找到微信账号的 msg 或 FileStorage 媒体目录")
    base = root / layout
    if layout == "msg":
        targets = [("Video", base / "video"), ("Pic", base / "attach"), ("Cache", root / "cache")]
    else:
        targets = [("Video", base / "Video"), ("Pic", base / "Image"),
                   ("Pic", base / "MsgAttach"), ("Cache", base / "Cache")]
    if include_file_media:
        targets.append(("File", base / "File"))
    raw = []
    videos = {}
    skipped = 0
    for category, target in targets:
        if not target.is_dir() or not _regular(target) or not _regular(target.parent):
            continue
        for folder, dirs, files in os.walk(target):
            directory = Path(folder)
            dirs[:] = [d for d in dirs if _regular(directory / d)]
            if category == "Cache" and directory.name.lower() != "thumb":
                continue
            for name in files:
                path = directory / name
                ext = path.suffix.lower()
                if ext == ".dat":
                    skipped += 1
                    continue
                if ext not in IMAGE_EXTS | VIDEO_EXTS or not _regular(path):
                    continue
                try:
                    st = path.stat()
                    if not st.st_size:
                        continue
                    key = _content_key(path, st.st_size, st.st_mtime_ns)
                except OSError:
                    continue
                rel = path.relative_to(root)
                movie = ext in VIDEO_EXTS
                cover = category == "Video" and not movie
                item = MediaItem(
                    id="", media_key=key, media_type="video" if movie or cover else "image",
                    category=category, quality="thumb" if cover or category == "Cache" else "ori",
                    path=str(path), rel_path=rel.as_posix(), filename=name, ext=ext,
                    size=st.st_size, mtime=st.st_mtime, month=_detect_month(rel.parts, st.st_mtime),
                )
                raw.append(item)
                if category == "Video" and movie:
                    videos[(directory, path.stem.lower())] = item

    items = []
    for item in raw:
        if merge_thumbs and item.category == "Video" and item.quality == "thumb":
            path = Path(item.path)
            video = videos.get((path.parent, path.stem.lower().removesuffix("_thumb")))
            if video:
                video.linked_thumbs.append(dict(path=item.path, rel_path=item.rel_path,
                                                filename=item.filename, size=item.size))
                continue
        items.append(item)
    items.sort(key=lambda it: (-it.mtime, it.rel_path))
    result = serialize_media(root, items)
    result["skipped_dat"] = skipped
    return result
