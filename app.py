from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import shutil
import subprocess
import threading
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from backend.ai_cluster import LocalAIClusterEngine
from backend.batch_matcher import (
    compute_bytes_md5,
    match_folder_against_items,
    match_keys_against_items,
)
from backend.demo_generator import generate_demo_qqnt_dataset
from backend.face_cluster import LocalArcFaceEngine
from backend.feature_analyzer import build_feature_groups
from backend.media_accounts import account_root, detect_accounts, scan_wechat_media, wechat_layout
from backend.qqnt_scanner import extract_media_key, scan_qqnt_media
from backend.safe_cleaner import delete_media_files, is_path_within
from backend.source_resolver import SourceResolver, detect_image_mime
from backend.trash_vault import TrashVault
from backend.media_stream import preview_reader
from backend.recommendations import RecommendationFeed, sort_media

APP_ROOT = Path(__file__).resolve().parent
WEB_DIR = APP_ROOT / "web"
DEMO_DIR = APP_ROOT / "demo_data"
DATA_DIR = APP_ROOT / "data"
MODEL_DIR = APP_ROOT / "models" / "clip-vit-base-patch32"
FACE_MODEL_DIR = APP_ROOT / "models" / "buffalo_sc"


DEFAULT_FAV_FOLDERS = ["默认收藏", "人像写真", "二次元壁纸", "表情包", "重要资料"]


class AppState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.account_dir: str = ""
        self.platform = "qq"
        self.nt_data_dir: str = ""
        self.decrypted_db_dir: str = ""
        self.mapping_json_path: str = ""
        self.include_emoji: bool = False
        self.include_file_media: bool = False
        self.merge_thumbs: bool = True
        self.is_demo: bool = False
        self.items: list[dict[str, Any]] = []
        self.item_by_id: dict[str, dict[str, Any]] = {}
        self.groups: list[dict[str, Any]] = []
        self.group_by_id: dict[str, dict[str, Any]] = {}
        self.stats: dict[str, Any] = {}
        self.diagnostics: dict[str, Any] = {}
        self.months: list[str] = []
        self.month_stats: list[dict[str, Any]] = []
        self.feature_groups: list[dict[str, Any]] | None = None
        self.feature_running: bool = False
        self.feature_done: int = 0
        self.feature_total: int = 0
        self.fav_folders: list[str] = list(DEFAULT_FAV_FOLDERS)
        self.favorites: dict[str, str] = {}
        self.fav_parents: dict[str, str] = {}
        self.dislikes: set[str] = set()
        self.dismissed: set[str] = set()
        self.ai_engine = LocalAIClusterEngine(model_dir=MODEL_DIR, data_dir=DATA_DIR)
        self.face_engine = LocalArcFaceEngine(model_dir=FACE_MODEL_DIR, data_dir=DATA_DIR)
        self.trash_vault = TrashVault(data_dir=DATA_DIR)

    def scan(
        self,
        account_dir: str,
        decrypted_db_dir: str = "",
        mapping_json_path: str = "",
        include_emoji: bool = False,
        include_file_media: bool = False,
        merge_thumbs: bool = True,
        is_demo: bool = False,
    ) -> dict[str, Any]:
        if not account_dir.strip():
            raise ValueError("请先选择 QQ 或微信账号目录")
        root = account_root(account_dir)
        if not wechat_layout(root) and not (root / "nt_qq" / "nt_data").is_dir():
            matches = detect_accounts(root)
            if len(matches) != 1:
                raise ValueError("发现多个账号，请选择其中一个" if matches else "未找到 QQ 或微信账号，请检查目录")
            root = Path(matches[0]["account_dir"])
        account_dir = str(root)
        is_wechat = bool(wechat_layout(root))
        if is_wechat:
            decrypted_db_dir = mapping_json_path = ""
            include_emoji = False
        scanner = scan_wechat_media if is_wechat else scan_qqnt_media
        scan_res = scanner(
            account_dir=account_dir,
            include_emoji=include_emoji,
            include_file_media=include_file_media,
            merge_thumbs=merge_thumbs,
        )
        nt_data_path = Path(scan_res["nt_data_dir"])
        nt_db_path = nt_data_path.parent / "nt_db"

        resolver = SourceResolver(
            nt_data_dir=None if is_wechat else nt_data_path,
            nt_db_dir=nt_db_path if not is_wechat and nt_db_path.is_dir() else None,
            decrypted_db_dir=Path(decrypted_db_dir) if decrypted_db_dir else None,
            mapping_json_path=Path(mapping_json_path) if mapping_json_path else None,
        )
        diagnostics = resolver.load()
        diagnostics["skipped_dat"] = scan_res.get("skipped_dat", 0)
        # Also auto-load user's persisted custom group assignments for this account
        if not is_demo:
            custom_json = self._custom_groups_file(str(Path(account_dir).resolve()))
            if custom_json.is_file():
                resolver._load_mapping_json(custom_json)
        items = scan_res["items"]
        for item in items:
            item["id"] = self._media_id(item["path"])
        groups = resolver.attach_to_items(items)
        months = sorted({it["month"] for it in items}, reverse=True)

        with self.lock:
            if self.account_dir and account_dir != self.account_dir:
                # A retiring worker must finish writing to its own account cache.
                self.ai_engine.stop_indexing()
                self.ai_engine = LocalAIClusterEngine(model_dir=MODEL_DIR, data_dir=DATA_DIR)
                self.face_engine = LocalArcFaceEngine(model_dir=FACE_MODEL_DIR, data_dir=DATA_DIR)
            self.account_dir = account_dir
            self.platform = "wechat" if is_wechat else "qq"
            self.nt_data_dir = scan_res["nt_data_dir"]
            self.decrypted_db_dir = decrypted_db_dir
            self.mapping_json_path = mapping_json_path
            self.include_emoji = include_emoji
            self.include_file_media = include_file_media
            self.merge_thumbs = merge_thumbs
            self.is_demo = is_demo
            self.items = items
            self.item_by_id = {it["id"]: it for it in items}
            self.groups = groups
            self.group_by_id = {g["source_id"]: g for g in groups}
            self.stats = scan_res["stats"]
            self.diagnostics = diagnostics
            self.months = months
            self.month_stats = self._compute_month_stats_locked()
            self.feature_groups = None
            self.feature_running = False
            self.feature_done = 0
            self.feature_total = len(items)
            if not is_demo:
                self.fav_folders, self.favorites, self.fav_parents = self._load_favorites_locked()
                self.dislikes = self._read_dislikes(self.account_dir)
                self.dismissed = self._load_dismissed_locked()
                self.ai_engine.bind_account(self.account_dir)
            else:
                self.fav_folders = list(DEFAULT_FAV_FOLDERS)
                self.favorites = {}
                self.fav_parents = {}
                self.dislikes = set()
                self.dismissed = set()

        return self.summary()

    @staticmethod
    def _media_id(path: str) -> str:
        # An old tab's selection cannot refer to a different file after switching accounts.
        return "m_" + hashlib.sha256(path.encode("utf-8")).hexdigest()[:24]

    def summary(self, hide_video_thumbs: bool = False) -> dict[str, Any]:
        with self.lock:
            stats_out = self.stats
            month_stats_out = self.month_stats
            if hide_video_thumbs and self.items:
                vis = [
                    it
                    for it in self.items
                    if it.get("media_type") != "video" or it.get("is_video_file", True)
                ]
                stats_out = {
                    "item_count": len(vis),
                    "file_count": sum(1 + len(it.get("linked_thumbs", [])) for it in vis),
                    "total_bytes": sum(int(it.get("total_size", it.get("size", 0))) for it in vis),
                    "image_count": sum(1 for it in vis if it.get("media_type") == "image"),
                    "video_count": sum(1 for it in vis if it.get("media_type") == "video"),
                }
                m_map: dict[str, dict[str, Any]] = {}
                for it in vis:
                    m = it.get("month") or "unknown"
                    b = m_map.setdefault(m, {"month": m, "count": 0, "image_count": 0, "video_count": 0, "total_bytes": 0})
                    b["count"] += 1
                    if it.get("media_type") == "video":
                        b["video_count"] += 1
                    else:
                        b["image_count"] += 1
                    b["total_bytes"] += int(it.get("total_size", it.get("size", 0)))
                month_stats_out = sorted(m_map.values(), key=lambda x: x["month"], reverse=True)
            return {
                "account_dir": self.account_dir,
                "platform": self.platform,
                "nt_data_dir": self.nt_data_dir,
                "decrypted_db_dir": self.decrypted_db_dir,
                "mapping_json_path": self.mapping_json_path,
                "include_emoji": self.include_emoji,
                "include_file_media": self.include_file_media,
                "merge_thumbs": self.merge_thumbs,
                "is_demo": self.is_demo,
                "favorite_count": len(self.favorites),
                "dislike_count": len(self.dislikes),
                "dismissed_count": len(self.dismissed),
                "fav_folders": self._compute_fav_folder_stats_locked(),
                "trash_summary": self.trash_vault.summary(self.account_dir) if self.account_dir else {"count": 0, "total_bytes": 0},
                "stats": stats_out,
                "groups": self.groups,
                "months": self.months,
                "month_stats": month_stats_out,
                "feature_groups": self.feature_groups,
                "diagnostics": self.diagnostics,
            }

    def query_items(self, params: dict[str, list[str]], *, unpaged: bool = False) -> dict[str, Any]:
        source_id = (params.get("source_id") or ["all"])[0]
        group_type = (params.get("group_type") or ["all"])[0]
        feature_id = (params.get("feature_id") or ["all"])[0]
        media_type = (params.get("media_type") or ["all"])[0]
        category = (params.get("category") or ["all"])[0]
        month = (params.get("month") or ["all"])[0]
        only_dup = (params.get("only_dup") or ["0"])[0] == "1"
        only_fav = (params.get("only_fav") or ["0"])[0] == "1"
        fav_folder = (params.get("fav_folder") or ["all"])[0]
        hide_video_thumbs = (params.get("hide_video_thumbs") or ["0"])[0] == "1"
        min_mb = float((params.get("min_mb") or ["0"])[0] or 0)
        q = (params.get("q") or [""])[0].strip().lower()
        sort_by = (params.get("sort") or ["time_desc"])[0]
        page = max(1, int((params.get("page") or ["1"])[0] or 1))
        page_size = min(200, max(10, int((params.get("page_size") or ["60"])[0] or 60)))

        fav_direct = (params.get("fav_direct") or ["0"])[0] == "1"
        min_bytes = int(min_mb * 1024 * 1024)
        if feature_id != "all":
            self.get_feature_groups()

        with self.lock:
            group_by_id = self.group_by_id
            scope = None
            if only_fav and fav_folder != "all":
                scope = {fav_folder} if fav_direct else self._fav_scope_locked(fav_folder)
            filtered: list[dict[str, Any]] = []
            for it in self.items:
                sid = it["source_id"]
                grp = group_by_id.get(sid)
                if source_id != "all" and sid != source_id:
                    continue
                if group_type != "all":
                    gtype = grp["type"] if grp else "unassigned"
                    if gtype != group_type:
                        continue
                if feature_id != "all" and it.get("feature_id") != feature_id:
                    continue
                if media_type != "all" and it["media_type"] != media_type:
                    continue
                if category != "all" and it["category"] != category:
                    continue
                if month != "all" and it["month"] != month:
                    continue
                if only_dup and not it.get("is_duplicate"):
                    continue
                if only_fav:
                    item_folder = self.favorites.get(it.get("media_key", ""))
                    if not item_folder:
                        continue
                    if scope is not None and item_folder not in scope:
                        continue
                if hide_video_thumbs and it.get("media_type") == "video" and not it.get("is_video_file", True):
                    continue
                if min_bytes > 0 and it["total_size"] < min_bytes:
                    continue
                if q:
                    hay = " ".join(
                        [
                            it["filename"],
                            it["rel_path"],
                            it.get("sender_name", ""),
                            grp["display_name"] if grp else "",
                            grp["nickname"] if grp else "",
                            grp["remark"] if grp else "",
                            grp["uin"] if grp else "",
                        ]
                    ).lower()
                    if q not in hay:
                        continue
                filtered.append(it)

            if not unpaged:
                sort_media(filtered, sort_by)

            total = len(filtered)
            total_bytes = sum(x["total_size"] for x in filtered)
            start = (page - 1) * page_size
            page_items = []
            for it in (filtered if unpaged else filtered[start : start + page_size]):
                grp = group_by_id.get(it["source_id"])
                enriched = dict(it)
                enriched["has_thumb"] = bool(it.get("thumb_path"))
                enriched["is_video_file"] = bool(it.get("is_video_file", it["media_type"] == "video"))
                enriched["is_favorite"] = it.get("media_key") in self.favorites
                enriched["fav_folder"] = self.favorites.get(it.get("media_key", ""), "")
                if grp:
                    enriched["source_name"] = grp["display_name"]
                    enriched["source_nickname"] = grp["nickname"]
                    enriched["source_remark"] = grp["remark"]
                    enriched["source_type"] = grp["type"]
                    enriched["source_uin"] = grp["uin"]
                page_items.append(enriched)

        return {
            "total": total,
            "total_bytes": total_bytes,
            "page": page,
            "page_size": page_size,
            "items": page_items,
            "all_ids": [x["id"] for x in filtered],
        }

    def delete_items(
        self,
        item_ids: list[str],
        include_thumbs: bool = True,
        permanent: bool = False,
        skip_favorites: bool = True,
        dislike_on_recycle: bool = True,
    ) -> dict[str, Any]:
        with self.lock:
            if not self.nt_data_dir:
                raise ValueError("尚未扫描任何媒体目录")
            target_items: list[dict[str, Any]] = []
            target_paths: list[str] = []
            thumb_owners: dict[Path, Path] = {}
            skipped_fav_count = 0
            for iid in item_ids:
                it = self.item_by_id.get(iid)
                if not it:
                    continue
                if skip_favorites and it.get("media_key") in self.favorites:
                    skipped_fav_count += 1
                    continue
                target_items.append(it)
                target_paths.append(it["path"])
                if include_thumbs:
                    for th in it.get("linked_thumbs", []):
                        target_paths.append(th["path"])
                        thumb_owners[Path(th["path"])] = Path(it["path"])
            nt_data_dir = self.nt_data_dir
            account_dir = self.account_dir
            is_demo = self.is_demo

        if permanent:
            res = delete_media_files(target_paths, allowed_root=nt_data_dir, permanent=True,
                                     thumb_owners=thumb_owners)
        else:
            res = self.trash_vault.move_items_to_trash(
                account_dir=account_dir,
                items=target_items,
                allowed_root=nt_data_dir,
                include_thumbs=include_thumbs,
            )
        res["skipped_favorites"] = skipped_fav_count
        res["missing_count"] = len(item_ids) - len(target_items) - skipped_fav_count

        # Refresh in-memory state by removing deleted files
        deleted_set = set(res["deleted_paths"])
        removed = [it for it in target_items if it["path"] in deleted_set]
        res["removed_ids"] = [it["id"] for it in removed]
        res["dislikes_added"] = 0
        if deleted_set:
            with self.lock:
                if not permanent and dislike_on_recycle and removed:
                    # The active account can change while large files are moving.
                    active = self.account_dir == account_dir and self.is_demo == is_demo
                    keys = {it["media_key"] for it in removed}
                    try:
                        previous = self.dislikes if active else self._read_dislikes(account_dir)
                        added = keys - previous
                        if added and not is_demo:
                            self._write_dislikes(account_dir, previous | added)
                        if active:
                            self.dislikes.update(added)
                        res["dislikes_added"] = len(added)
                    except OSError:
                        # The move already succeeded. Never report it as a failed deletion.
                        res["dislike_warning"] = "未能保存不喜欢记录"
                remaining: list[dict[str, Any]] = []
                for it in self.items:
                    if it["path"] in deleted_set:
                        continue
                    it["linked_thumbs"] = [
                        th for th in it.get("linked_thumbs", []) if th["path"] not in deleted_set
                    ]
                    it["total_size"] = it["size"] + sum(t["size"] for t in it["linked_thumbs"])
                    remaining.append(it)
                self.items = remaining
                self.item_by_id = {it["id"]: it for it in remaining}
                self._recompute_groups_locked()

        res["state"] = self.summary()
        return res

    def assign_items_to_group(
        self,
        item_ids: list[str],
        name: str,
        group_type: str = "group",
        remark: str = "",
    ) -> dict[str, Any]:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("分组名称不能为空")
        stype = "friend" if group_type == "friend" else "group"
        sid = f"{stype}:custom_{hashlib.md5((stype + ':' + clean_name).encode('utf-8')).hexdigest()[:10]}"

        with self.lock:
            if sid not in self.group_by_id:
                new_grp = {
                    "source_id": sid,
                    "type": stype,
                    "uin": "",
                    "uid": "",
                    "nickname": clean_name,
                    "remark": remark.strip(),
                    "display_name": remark.strip() or clean_name,
                    "category": "手动归类",
                    "member_count": 0,
                    "avatar_path": "",
                    "avatar_hint": "",
                    "item_count": 0,
                    "image_count": 0,
                    "video_count": 0,
                    "total_bytes": 0,
                    "latest_mtime": 0.0,
                }
                self.groups.append(new_grp)
                self.group_by_id[sid] = new_grp

            updated = 0
            for iid in item_ids:
                it = self.item_by_id.get(iid)
                if it:
                    it["source_id"] = sid
                    updated += 1
            self._recompute_groups_locked()
            if not self.is_demo and self.account_dir:
                self._persist_custom_groups_locked()

        return {"source_id": sid, "updated": updated, "state": self.summary()}

    def _custom_groups_file(self, account_dir: str) -> Path:
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        return DATA_DIR / f"custom_groups_{safe_uin}_{key}.json"

    def _persist_custom_groups_locked(self) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        custom_sources = [
            {
                "source_id": g["source_id"],
                "type": g["type"],
                "uin": g.get("uin", ""),
                "nickname": g.get("nickname", ""),
                "remark": g.get("remark", ""),
                "category": g.get("category", "手动归类"),
                "avatar_path": g.get("avatar_path", ""),
            }
            for g in self.groups
            if ":custom_" in g["source_id"]
        ]
        custom_sids = {s["source_id"] for s in custom_sources}
        media_links = [
            {"media_key": it["media_key"], "source_id": it["source_id"]}
            for it in self.items
            if it["source_id"] in custom_sids
        ]
        out_path = self._custom_groups_file(self.account_dir)
        out_path.write_text(
            json.dumps({"sources": custom_sources, "media_links": media_links}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def query_sessions(self, params: dict[str, list[str]]) -> dict[str, Any]:
        """Cluster media items into burst chat sessions by time gap."""
        gap_minutes = max(1, min(1440, int((params.get("gap_minutes") or ["5"])[0] or 5)))
        only_unassigned = (params.get("only_unassigned") or ["1"])[0] == "1"
        hide_video_thumbs = (params.get("hide_video_thumbs") or ["0"])[0] == "1"
        min_count = max(1, int((params.get("min_count") or ["2"])[0] or 2))
        sort_by = (params.get("sort") or ["size_desc"])[0]
        page = max(1, int((params.get("page") or ["1"])[0] or 1))
        page_size = min(60, max(5, int((params.get("page_size") or ["20"])[0] or 20)))

        gap_sec = gap_minutes * 60
        with self.lock:
            pool = [
                it
                for it in self.items
                if (not only_unassigned or it.get("source_id") == "unassigned")
                and (not hide_video_thumbs or it.get("media_type") != "video" or it.get("is_video_file", True))
            ]

        pool.sort(key=lambda x: x["mtime"])
        clusters: list[list[dict[str, Any]]] = []
        for it in pool:
            if not clusters or (it["mtime"] - clusters[-1][-1]["mtime"]) > gap_sec:
                clusters.append([it])
            else:
                clusters[-1].append(it)

        sessions: list[dict[str, Any]] = []
        for idx, cl in enumerate(clusters, start=1):
            if len(cl) < min_count:
                continue
            total_bytes = sum(x["total_size"] for x in cl)
            img_cnt = sum(1 for x in cl if x["media_type"] == "image")
            vid_cnt = len(cl) - img_cnt
            sessions.append({
                "session_id": f"sess_{idx}",
                "start_time": cl[0]["mtime"],
                "end_time": cl[-1]["mtime"],
                "month": cl[-1]["month"],
                "count": len(cl),
                "image_count": img_cnt,
                "video_count": vid_cnt,
                "total_bytes": total_bytes,
                "item_ids": [x["id"] for x in cl],
                "preview_items": [
                    {
                        "id": x["id"],
                        "media_key": x["media_key"],
                        "media_type": x["media_type"],
                        "is_video_file": bool(x.get("is_video_file", x["media_type"] == "video")),
                        "has_thumb": bool(x.get("thumb_path")),
                        "is_favorite": x.get("media_key") in self.favorites,
                        "total_size": x["total_size"],
                        "filename": x["filename"],
                    }
                    for x in cl[:6]
                ],
            })

        if sort_by == "count_desc":
            sessions.sort(key=lambda s: (s["count"], s["total_bytes"]), reverse=True)
        elif sort_by == "time_desc":
            sessions.sort(key=lambda s: s["end_time"], reverse=True)
        else:
            sessions.sort(key=lambda s: s["total_bytes"], reverse=True)

        total = len(sessions)
        total_items = sum(s["count"] for s in sessions)
        total_bytes_all = sum(s["total_bytes"] for s in sessions)
        start = (page - 1) * page_size
        return {
            "total": total,
            "total_items": total_items,
            "total_bytes": total_bytes_all,
            "page": page,
            "page_size": page_size,
            "gap_minutes": gap_minutes,
            "sessions": sessions[start : start + page_size],
        }

    def inspect_junk_caches(self) -> dict[str, Any]:
        """Measure purely disposable QQNT junk folders (nt_data/log and nt_temp)."""
        with self.lock:
            nt_data = Path(self.nt_data_dir) if self.platform == 'qq' and self.nt_data_dir else None
        if not nt_data or not nt_data.is_dir():
            return {"targets": []}

        nt_qq = nt_data.parent
        specs = [
            ("log", "QQ 运行日志 (nt_data/log)", nt_data / "log"),
            ("nt_temp", "长图瓦片临时缓存 (nt_temp)", nt_qq / "nt_temp"),
        ]
        targets = []
        for key, label, folder in specs:
            fcount = 0
            fbytes = 0
            if folder.is_dir():
                for root_str, _dirs, files in os.walk(folder):
                    rp = Path(root_str)
                    for fn in files:
                        try:
                            fbytes += (rp / fn).stat().st_size
                            fcount += 1
                        except OSError:
                            pass
            targets.append({
                "key": key,
                "label": label,
                "path": str(folder),
                "file_count": fcount,
                "total_bytes": fbytes,
            })
        return {"targets": targets}

    def clean_junk_caches(self, keys: list[str], permanent: bool = False) -> dict[str, Any]:
        """Delete files inside verified QQNT junk folders only (nt_data/log, nt_temp)."""
        with self.lock:
            nt_data = Path(self.nt_data_dir) if self.platform == 'qq' and self.nt_data_dir else None
        if not nt_data or not nt_data.is_dir():
            raise ValueError("尚未扫描 QQNT 目录")
        nt_qq = nt_data.parent
        allowed_map = {
            "log": nt_data / "log",
            "nt_temp": nt_qq / "nt_temp",
        }
        total_deleted = 0
        total_freed = 0
        total_dirs = 0
        errors = []
        skipped = []
        for key in keys:
            folder = allowed_map.get(key)
            if not folder or not folder.is_dir():
                continue
            files = [str(p) for p in folder.rglob("*") if p.is_file()]
            if not files:
                continue
            res = delete_media_files(files, allowed_root=folder, permanent=permanent)
            total_deleted += res["deleted_count"]
            total_freed += res["freed_bytes"]
            total_dirs += res.get("removed_empty_dirs", 0)
            errors.extend(res["errors"])
            skipped.extend(res["skipped"])
        return {
            "deleted_count": total_deleted,
            "freed_bytes": total_freed,
            "removed_empty_dirs": total_dirs,
            "errors": errors,
            "skipped": skipped,
            "junk": self.inspect_junk_caches(),
        }

    def incremental_sync_new_media(self, auto_ai_index: bool = True) -> dict[str, Any]:
        """Scan current account for newly arrived media files without resetting UI/caches."""
        with self.lock:
            if not self.account_dir or self.is_demo:
                return {"added_count": 0, "ai_started": False}
            account_dir = self.account_dir
            include_emoji = self.include_emoji
            include_file_media = self.include_file_media
            merge_thumbs = self.merge_thumbs
            existing_paths = {it["path"] for it in self.items}
            scanner = scan_wechat_media if self.platform == "wechat" else scan_qqnt_media
            snapshot = self.items

        fresh = scanner(
            account_dir=account_dir,
            include_emoji=include_emoji,
            include_file_media=include_file_media,
            merge_thumbs=merge_thumbs,
        )
        new_items: list[dict[str, Any]] = []
        for it in fresh["items"]:
            if it["path"] not in existing_paths:
                it["id"] = self._media_id(it["path"])
                it["source_id"] = "unassigned"
                new_items.append(it)

        ai_started = False
        if new_items:
            with self.lock:
                if self.items is not snapshot:
                    return {"added_count": 0, "ai_started": False}
                self.items = new_items + self.items
                for it in new_items:
                    self.item_by_id[it["id"]] = it
                self._recompute_groups_locked()
                items_ref = list(self.items)
                engine = self.ai_engine
            if auto_ai_index and engine.is_model_ready():
                st = engine.start_indexing(account_dir, items_ref, max_items=0)
                ai_started = bool(st.get("running"))

        return {
            "added_count": len(new_items),
            "ai_started": ai_started,
            "state": self.summary() if new_items else None,
        }

    def get_feature_groups(self) -> list[dict[str, Any]]:
        with self.lock:
            if self.feature_groups is not None:
                return self.feature_groups
            snapshot = self.items
            items_ref = list(self.items)
        groups = build_feature_groups(items_ref)
        with self.lock:
            if snapshot is not self.items:
                return groups
            self.feature_groups = groups
            self.feature_done = len(items_ref)
            self.feature_total = len(items_ref)
            self.feature_running = False
            return groups

    def get_feature_status(self, sync: bool = False) -> dict[str, Any]:
        if sync:
            groups = self.get_feature_groups()
            return {
                "ready": True,
                "running": False,
                "done": self.feature_total,
                "total": self.feature_total,
                "features": groups,
            }
        with self.lock:
            if self.feature_groups is not None:
                return {
                    "ready": True,
                    "running": False,
                    "done": self.feature_total,
                    "total": self.feature_total,
                    "features": self.feature_groups,
                }
            if not self.feature_running and self.items:
                self.feature_running = True
                self.feature_done = 0
                self.feature_total = len(self.items)
                account = self.account_dir
                items_ref = list(self.items)

                def _worker() -> None:
                    def _on_prog(done: int, total: int) -> None:
                        with self.lock:
                            if account != self.account_dir:
                                return
                            self.feature_done = done
                            self.feature_total = total

                    groups = build_feature_groups(items_ref, progress_cb=_on_prog)
                    with self.lock:
                        if account != self.account_dir:
                            return
                        self.feature_groups = groups
                        self.feature_done = len(items_ref)
                        self.feature_total = len(items_ref)
                        self.feature_running = False

                threading.Thread(target=_worker, daemon=True).start()

            return {
                "ready": False,
                "running": self.feature_running,
                "done": self.feature_done,
                "total": self.feature_total,
                "features": [],
            }

    def _favorites_file(self, account_dir: str) -> Path:
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        return DATA_DIR / f"favorites_{safe_uin}_{key}.json"

    def _load_favorites_locked(self) -> tuple[list[str], dict[str, str], dict[str, str]]:
        folders = list(DEFAULT_FAV_FOLDERS)
        if not self.account_dir:
            return folders, {}, {}
        fp = self._favorites_file(self.account_dir)
        if not fp.is_file():
            return folders, {}, {}
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data.get("folders"), list):
                for fn in data["folders"]:
                    s = str(fn).strip()
                    if s == "美女写真":
                        s = "人像写真"
                    if s and s not in folders:
                        folders.append(s)
            mapping: dict[str, str] = {}
            if isinstance(data.get("items"), dict):
                for k, v in data["items"].items():
                    if k:
                        folder = str(v).strip() or "默认收藏"
                        if folder == "美女写真":
                            folder = "人像写真"
                        if folder not in folders:
                            folders.append(folder)
                        mapping[str(k).lower()] = folder
            elif isinstance(data.get("favorites"), list):
                # Backward-compatible migration from v1.1.x list format
                for k in data["favorites"]:
                    if k:
                        mapping[str(k).lower()] = "默认收藏"
            # Only explicit links define hierarchy. Existing names can contain " / ".
            parents = {}
            links = data.get("parents")
            if isinstance(links, dict):
                for child, parent in links.items():
                    if (child in folders and parent in folders
                            and child.startswith(parent + " / ") and len(child) > len(parent) + 3):
                        parents[child] = parent
            return folders, mapping, parents
        except Exception:
            return folders, {}, {}

    def _persist_favorites_locked(self) -> None:
        if self.is_demo or not self.account_dir:
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fp = self._favorites_file(self.account_dir)
        fp.write_text(
            json.dumps(
                {"folders": self.fav_folders, "items": self.favorites, "parents": self.fav_parents},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

    def _fav_scope_locked(self, folder: str) -> set[str]:
        scope = {folder}
        # Each parent is a strict prefix, so shorter paths always come first.
        for child in sorted(self.fav_parents, key=len):
            if self.fav_parents[child] in scope:
                scope.add(child)
        return scope

    def _compute_fav_folder_stats_locked(self) -> list[dict[str, Any]]:
        stats = {
            f: {"name": f, "parent": self.fav_parents.get(f),
                "count": 0, "direct_count": 0, "total_bytes": 0}
            for f in self.fav_folders
        }
        for it in self.items:
            folder = self.favorites.get(it.get("media_key", ""))
            if folder in stats:
                stats[folder]["direct_count"] += 1
                stats[folder]["count"] += 1
                stats[folder]["total_bytes"] += int(it.get("total_size", it.get("size", 0)))
        for child in sorted(self.fav_parents, key=len, reverse=True):
            parent = stats[self.fav_parents[child]]
            parent["count"] += stats[child]["count"]
            parent["total_bytes"] += stats[child]["total_bytes"]
        return list(stats.values())

    def favorite_subclusters(self, folder: str, mode: str, threshold: float) -> dict[str, Any]:
        with self.lock:
            account = self.account_dir
            face_engine, ai_engine = self.face_engine, self.ai_engine
            use_faces = mode == "arcface" and face_engine.is_model_ready()
            # Resolve descendants to the immediate child visible at the current level.
            branches = {}
            if use_faces and folder != "all":
                for child in sorted(self.fav_parents, key=len):
                    parent = self.fav_parents[child]
                    if parent == folder:
                        branches[child] = child
                    elif parent in branches:
                        branches[child] = branches[parent]
            candidates, references = [], []
            for it in self.items:
                current = self.favorites.get(it.get("media_key", ""))
                if not current:
                    continue
                if folder == "all" or current == folder:
                    candidates.append(it)
                elif current in branches:
                    references.append((branches[current], it))
        if use_faces:
            return face_engine.cluster_faces(account, candidates, threshold=threshold, references=references)
        result = ai_engine.cluster_favorites_subgroups(candidates, threshold=threshold)
        result["mode"] = "clip"
        return result

    def save_fav_subfolder(
        self, parent: str, name: str, item_ids: list[str], *, existing_folder: str = ""
    ) -> dict[str, Any]:
        name = name.strip()
        with self.lock:
            if parent not in self.fav_folders or parent == "all":
                raise ValueError("请先选择已有收藏夹")
            if existing_folder:
                child = existing_folder
                if self.fav_parents.get(child) != parent or child not in self.fav_folders:
                    raise ValueError("目标子分类已变化，请重新聚类")
            else:
                if not name:
                    raise ValueError("子分类名称不能为空")
                child = f"{parent} / {name}"
                if child in self.fav_folders:
                    raise ValueError("该名称已存在，请选择已有子分类或换个名称")
            # A result may be stale or overlap another face group in the same photo.
            if not item_ids or any(
                self.favorites.get(self.item_by_id.get(iid, {}).get("media_key")) != parent
                for iid in item_ids
            ):
                raise ValueError("本组图片的收藏归属已变化，请重新聚类")
            self.fav_parents[child] = parent
            return self.set_favorites(item_ids, folder=child)

    def set_favorites(
        self,
        item_ids: list[str],
        favorite: bool = True,
        folder: str = "默认收藏",
        auto_classify: bool = False,
    ) -> dict[str, Any]:
        clean_folder = (folder or "").strip() or "默认收藏"
        ai_map: dict[str, str] = {}
        if favorite and auto_classify:
            with self.lock:
                keys_to_cls = [
                    self.item_by_id[iid]["media_key"]
                    for iid in item_ids
                    if iid in self.item_by_id and self.item_by_id[iid].get("media_key")
                ]
            if keys_to_cls:
                try:
                    ai_map = self.ai_engine.classify_favorite_keys(keys_to_cls, min_confidence=0.55)
                except Exception:
                    ai_map = {}

        assigned_counts: dict[str, int] = {}
        with self.lock:
            changed = 0
            for iid in item_ids:
                it = self.item_by_id.get(iid)
                if not it:
                    continue
                mk = it["media_key"]
                if favorite:
                    dest_folder = ai_map.get(mk) or clean_folder
                    if dest_folder not in self.fav_folders:
                        self.fav_folders.append(dest_folder)
                    assigned_counts[dest_folder] = assigned_counts.get(dest_folder, 0) + 1
                    if self.favorites.get(mk) != dest_folder:
                        self.favorites[mk] = dest_folder
                        changed += 1
                else:
                    if mk in self.favorites:
                        self.favorites.pop(mk, None)
                        changed += 1
            if favorite and not assigned_counts and clean_folder not in self.fav_folders:
                self.fav_folders.append(clean_folder)
            self._persist_favorites_locked()
            fav_count = len(self.favorites)
            folder_stats = self._compute_fav_folder_stats_locked()

        primary_folder = clean_folder
        if len(assigned_counts) == 1:
            primary_folder = next(iter(assigned_counts.keys()))
        elif assigned_counts:
            primary_folder = max(assigned_counts.items(), key=lambda kv: kv[1])[0]

        return {
            "changed": changed,
            "favorite_count": fav_count,
            "favorite": favorite,
            "folder": primary_folder,
            "assigned_folders": assigned_counts,
            "auto_classified": bool(ai_map),
            "fav_folders": folder_stats,
        }

    AI_SYSTEM_FAV_FOLDERS = {
        "默认收藏",
        "人像写真",
        "二次元壁纸",
        "表情包",
        "重要资料",
        "数码手办",
        "游戏截图",
        "萌宠",
        "风景旅行",
        "美食餐饮",
    }

    def auto_classify_favorites(
        self, only_default: bool = True, protect_custom: bool = True
    ) -> dict[str, Any]:
        with self.lock:
            target_keys = []
            protected_custom = 0
            for mk, folder in self.favorites.items():
                if protect_custom and folder not in self.AI_SYSTEM_FAV_FOLDERS:
                    protected_custom += 1
                    continue
                if not only_default or folder == "默认收藏":
                    target_keys.append(mk)
        if not target_keys:
            return {
                "moved": 0,
                "protected_custom": protected_custom,
                "breakdown": {},
                "fav_folders": self._compute_fav_folder_stats_locked(),
                "favorite_count": len(self.favorites),
            }

        assignments = self.ai_engine.classify_favorite_keys(target_keys, min_confidence=0.55)
        breakdown: dict[str, int] = {}
        moved = 0
        with self.lock:
            for mk, new_folder in assignments.items():
                if mk not in self.favorites:
                    continue
                if protect_custom and self.favorites[mk] not in self.AI_SYSTEM_FAV_FOLDERS:
                    continue
                if new_folder not in self.fav_folders:
                    self.fav_folders.append(new_folder)
                if self.favorites[mk] != new_folder:
                    self.favorites[mk] = new_folder
                    moved += 1
                    breakdown[new_folder] = breakdown.get(new_folder, 0) + 1
            self._persist_favorites_locked()
            return {
                "moved": moved,
                "checked": len(target_keys),
                "protected_custom": protected_custom,
                "breakdown": breakdown,
                "fav_folders": self._compute_fav_folder_stats_locked(),
                "favorite_count": len(self.favorites),
            }

    def manage_fav_folder(self, action: str, name: str) -> dict[str, Any]:
        clean = name.strip()
        if not clean:
            raise ValueError("收藏夹名称不能为空")
        with self.lock:
            if action == "create":
                if clean not in self.fav_folders:
                    self.fav_folders.append(clean)
            elif action == "delete":
                if clean == "默认收藏":
                    raise ValueError("不能删除默认收藏夹")
                if clean in self.fav_parents.values():
                    raise ValueError("请先处理该收藏夹下的子分类")
                fallback = self.fav_parents.pop(clean, "默认收藏")
                self.fav_folders = [f for f in self.fav_folders if f != clean]
                for mk, f in list(self.favorites.items()):
                    if f == clean:
                        self.favorites[mk] = fallback
            else:
                raise ValueError(f"不支持的操作: {action}")
            self._persist_favorites_locked()
            return {
                "fav_folders": self._compute_fav_folder_stats_locked(),
                "favorite_count": len(self.favorites),
            }

    def _dislikes_file(self, account_dir: str) -> Path:
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        return DATA_DIR / f"dislikes_{safe_uin}_{key}.json"

    def _read_dislikes(self, account_dir: str) -> set[str]:
        fp = self._dislikes_file(account_dir)
        if not fp.is_file():
            return set()
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            return {str(k).lower() for k in data.get("dislikes", []) if k}
        except Exception:
            return set()

    def _persist_dislikes_locked(self) -> None:
        if self.is_demo or not self.account_dir:
            return
        self._write_dislikes(self.account_dir, self.dislikes)

    def _write_dislikes(self, account_dir: str, keys: set[str]) -> None:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fp = self._dislikes_file(account_dir)
        temp = fp.with_suffix(".tmp")
        temp.write_text(
            json.dumps({"dislikes": sorted(keys)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temp.replace(fp)

    def set_dislikes(self, item_ids: list[str], dislike: bool = True, clear_all: bool = False) -> dict[str, Any]:
        with self.lock:
            if clear_all:
                self.dislikes.clear()
                self._persist_dislikes_locked()
                return {"dislike_count": 0, "cleared": True}
            changed = 0
            for iid in item_ids:
                it = self.item_by_id.get(iid)
                if not it:
                    continue
                mk = it["media_key"]
                if dislike:
                    if mk not in self.dislikes:
                        self.dislikes.add(mk)
                        changed += 1
                else:
                    if mk in self.dislikes:
                        self.dislikes.discard(mk)
                        changed += 1
            self._persist_dislikes_locked()
            return {"changed": changed, "dislike_count": len(self.dislikes)}

    def _dismissed_file(self, account_dir: str) -> Path:
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        return DATA_DIR / f"dismissed_{safe_uin}_{key}.json"

    def _load_dismissed_locked(self) -> set[str]:
        if not self.account_dir:
            return set()
        fp = self._dismissed_file(self.account_dir)
        if not fp.is_file():
            return set()
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            return {str(k).lower() for k in data.get("dismissed", []) if k}
        except Exception:
            return set()

    def _persist_dismissed_locked(self) -> None:
        if self.is_demo or not self.account_dir:
            return
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        fp = self._dismissed_file(self.account_dir)
        fp.write_text(
            json.dumps({"dismissed": sorted(self.dismissed)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def set_dismissed(self, item_ids: list[str], dismiss: bool = True, clear_all: bool = False) -> dict[str, Any]:
        with self.lock:
            if clear_all:
                self.dismissed.clear()
                self._persist_dismissed_locked()
                return {"dismissed_count": 0, "cleared": True}
            changed = 0
            for iid in item_ids:
                it = self.item_by_id.get(iid)
                if not it:
                    continue
                mk = it["media_key"]
                if dismiss:
                    if mk not in self.dismissed:
                        self.dismissed.add(mk)
                        changed += 1
                else:
                    if mk in self.dismissed:
                        self.dismissed.discard(mk)
                        changed += 1
            self._persist_dismissed_locked()
            return {"changed": changed, "dismissed_count": len(self.dismissed)}

    def analyze_duplicates(self, strategy: str = "keep_best", limit: int = 120) -> dict[str, Any]:
        """Group duplicate items by canonical 32-hex MD5 media_key and pick 1 copy to keep per group."""
        with self.lock:
            buckets: dict[str, list[dict[str, Any]]] = {}
            for it in self.items:
                key = (it.get("media_key") or "").lower()
                if not key:
                    continue
                buckets.setdefault(key, []).append(it)

            dup_groups: list[dict[str, Any]] = []
            redundant_ids: list[str] = []
            redundant_bytes = 0
            total_items = 0

            def keep_sort_key(x: dict[str, Any]) -> tuple[Any, ...]:
                is_fav = 1 if x.get("media_key") in self.favorites else 0
                is_ori = 1 if x.get("quality") == "ori" else 0
                if strategy == "keep_oldest":
                    return (is_fav, is_ori, -x.get("mtime", 0.0), x.get("size", 0))
                if strategy == "keep_newest":
                    return (is_fav, x.get("mtime", 0.0), is_ori, x.get("size", 0))
                # keep_best: Favorited first, then Ori, then largest original size, then newest
                return (is_fav, is_ori, x.get("size", 0), x.get("mtime", 0.0))

            for key, group_items in buckets.items():
                if len(group_items) < 2:
                    continue
                ordered = sorted(group_items, key=keep_sort_key, reverse=True)
                keep_item = ordered[0]
                remove_items = ordered[1:]
                save_bytes = sum(x.get("total_size", x.get("size", 0)) for x in remove_items)

                total_items += len(ordered)
                redundant_bytes += save_bytes
                redundant_ids.extend(x["id"] for x in remove_items)

                dup_groups.append({
                    "media_key": key,
                    "media_type": keep_item["media_type"],
                    "count": len(ordered),
                    "save_bytes": save_bytes,
                    "keep": {
                        "id": keep_item["id"],
                        "filename": keep_item["filename"],
                        "month": keep_item["month"],
                        "quality": keep_item["quality"],
                        "size": keep_item["size"],
                        "total_size": keep_item["total_size"],
                        "rel_path": keep_item["rel_path"],
                    },
                    "remove": [
                        {
                            "id": r["id"],
                            "filename": r["filename"],
                            "month": r["month"],
                            "quality": r["quality"],
                            "size": r["size"],
                            "total_size": r["total_size"],
                            "rel_path": r["rel_path"],
                        }
                        for r in remove_items
                    ],
                })

            dup_groups.sort(key=lambda g: g["save_bytes"], reverse=True)
            return {
                "strategy": strategy,
                "group_count": len(dup_groups),
                "total_items": total_items,
                "redundant_count": len(redundant_ids),
                "redundant_bytes": redundant_bytes,
                "redundant_ids": redundant_ids,
                "preview_groups": dup_groups[:limit],
            }

    def _recompute_groups_locked(self) -> None:
        key_counts: dict[str, int] = {}
        for it in self.items:
            mk = (it.get("media_key") or "").lower()
            if mk:
                key_counts[mk] = key_counts.get(mk, 0) + 1
        for it in self.items:
            mk = (it.get("media_key") or "").lower()
            it["is_duplicate"] = key_counts.get(mk, 0) > 1

        by_sid: dict[str, list[dict[str, Any]]] = {}
        for it in self.items:
            by_sid.setdefault(it["source_id"], []).append(it)

        new_groups: list[dict[str, Any]] = []
        for g in self.groups:
            sid = g["source_id"]
            g_items = by_sid.get(sid, [])
            if not g_items:
                continue
            g["item_count"] = len(g_items)
            g["image_count"] = sum(1 for x in g_items if x["media_type"] == "image")
            g["video_count"] = sum(1 for x in g_items if x["media_type"] == "video")
            g["total_bytes"] = sum(x["total_size"] for x in g_items)
            g["latest_mtime"] = max(x["mtime"] for x in g_items)
            new_groups.append(g)

        new_groups.sort(key=lambda x: (x["type"] == "unassigned", -x["total_bytes"]))
        self.groups = new_groups
        self.group_by_id = {g["source_id"]: g for g in new_groups}
        self.months = sorted({it["month"] for it in self.items}, reverse=True)
        self.month_stats = self._compute_month_stats_locked()
        if self.feature_groups is not None:
            # Fast in-memory recount using cached feature_id on remaining items (no disk I/O!)
            self.feature_groups = build_feature_groups(self.items)
            self.feature_done = len(self.items)
            self.feature_total = len(self.items)
        self.stats = {
            "item_count": len(self.items),
            "file_count": sum(1 + len(x.get("linked_thumbs", [])) for x in self.items),
            "total_bytes": sum(x["total_size"] for x in self.items),
            "image_count": sum(1 for x in self.items if x["media_type"] == "image"),
            "video_count": sum(1 for x in self.items if x["media_type"] == "video"),
            "duplicate_count": sum(1 for x in self.items if x.get("is_duplicate")),
        }

    def _compute_month_stats_locked(self) -> list[dict[str, Any]]:
        by_m: dict[str, dict[str, Any]] = {}
        for it in self.items:
            m = it.get("month") or "未知"
            rec = by_m.get(m)
            if not rec:
                rec = {"month": m, "count": 0, "image_count": 0, "video_count": 0, "total_bytes": 0}
                by_m[m] = rec
            rec["count"] += 1
            if it.get("media_type") == "video":
                rec["video_count"] += 1
            else:
                rec["image_count"] += 1
            rec["total_bytes"] += it.get("total_size", it.get("size", 0))
        return sorted(by_m.values(), key=lambda x: x["month"], reverse=True)


def _extract_video_first_frame_ffmpeg(video_path: Path, media_key: str) -> Path | None:
    """If ffmpeg is installed, extract and cache the first frame JPEG of a video."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return None
    cache_dir = DATA_DIR / "video_thumbs"
    cache_dir.mkdir(parents=True, exist_ok=True)
    out_jpg = cache_dir / f"{media_key}.jpg"
    if out_jpg.is_file() and out_jpg.stat().st_size > 0:
        return out_jpg
    try:
        subprocess.run(
            [
                ffmpeg,
                "-y",
                "-ss",
                "0.1",
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-vf",
                "scale=320:-1",
                "-q:v",
                "5",
                str(out_jpg),
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=8,
            check=False,
        )
        if out_jpg.is_file() and out_jpg.stat().st_size > 0:
            return out_jpg
    except Exception:
        pass
    return None


def _svg_avatar(name: str, stype: str) -> bytes:
    label = (name or "?").strip()[:2]
    digest = hashlib.md5((name + stype).encode("utf-8")).hexdigest()
    palettes = [
        ("#38bdf8", "#2563eb"),
        ("#f472b6", "#9333ea"),
        ("#34d399", "#059669"),
        ("#fb923c", "#dc2626"),
        ("#a78bfa", "#4f46e5"),
        ("#fbbf24", "#d97706"),
    ]
    c1, c2 = palettes[int(digest[:2], 16) % len(palettes)]
    if stype == "unassigned":
        c1, c2 = ("#64748b", "#334155")
        label = "?"
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">
  <defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
    <stop offset="0%" stop-color="{c1}"/><stop offset="100%" stop-color="{c2}"/>
  </linearGradient></defs>
  <rect width="96" height="96" rx="22" fill="url(#g)"/>
  <text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle"
        fill="#ffffff" font-family="Microsoft YaHei, Segoe UI, sans-serif" font-size="34" font-weight="700">{label}</text>
</svg>"""
    return svg.encode("utf-8")


def make_handler(primary: AppState):
    feed = RecommendationFeed(primary)

    class CleanerHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def handle(self) -> None:
            try:
                super().handle()
            except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
                # Browsers cancel outstanding images and video ranges when switching feeds.
                self.close_connection = True

        def log_message(self, format: str, *args: Any) -> None:
            # Keep console clean unless debug env is enabled
            if os.environ.get("QQ_CLEANER_DEBUG"):
                super().log_message(format, *args)

        def _send_json(self, payload: Any, status: int = 200) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _serve_file_with_range(self, file_path: Path, content_type: str) -> None:
            try:
                with preview_reader(file_path) as fh:
                    size = file_path.stat().st_size
                    start, end = 0, size - 1
                    partial = False
                    header = self.headers.get("Range", "")
                    if header.startswith("bytes="):
                        try:
                            first, last = header[6:].split(",")[0].strip().split("-", 1)
                            start = int(first) if first else max(0, size - int(last))
                            end = min(int(last), size - 1) if first and last else size - 1
                            partial = True
                        except ValueError:
                            start, end = 0, size - 1
                        if partial and (start < 0 or start > end):
                            self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                            return
                    remaining = end - start + 1
                    fh.seek(start)
                    self.send_response(HTTPStatus.PARTIAL_CONTENT if partial else HTTPStatus.OK)
                    self.send_header("Content-Type", content_type)
                    self.send_header("Accept-Ranges", "bytes")
                    if partial:
                        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(remaining))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    while remaining:
                        chunk = fh.read(min(65536, remaining))
                        if not chunk:
                            self.close_connection = True
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)
            except FileNotFoundError:
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            except ValueError:
                # A move/delete closed this preview while the browser was still reading.
                self.close_connection = True

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            qs = parse_qs(parsed.query)

            state = primary
            if path in {"/api/media", "/api/avatar"} and "origin" in qs:
                try:
                    with feed.lock:
                        state = feed.resolve(qs["origin"][0])
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=409)
                    return

            if path == "/api/accounts":
                custom_base = (qs.get("base") or [""])[0]
                accounts = detect_accounts(custom_base or None)
                self._send_json({"accounts": accounts})
                return

            if path == "/api/state":
                hide_vt = (qs.get("hide_video_thumbs") or ["0"])[0] == "1"
                self._send_json(state.summary(hide_video_thumbs=hide_vt))
                return

            if path == "/api/items":
                try:
                    if qs.get("only_fav") == ["1"] and qs.get("peer"):
                        self._send_json(feed.favorites(qs))
                    else:
                        self._send_json(state.query_items(qs))
                except (ValueError, OSError) as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/duplicates":
                strategy = (qs.get("strategy") or ["keep_best"])[0]
                limit = min(300, max(20, int((qs.get("limit") or ["120"])[0] or 120)))
                self._send_json(state.analyze_duplicates(strategy=strategy, limit=limit))
                return

            if path == "/api/sessions":
                self._send_json(state.query_sessions(qs))
                return

            if path == "/api/junk":
                self._send_json(state.inspect_junk_caches())
                return

            if path == "/api/trash":
                with state.lock:
                    acc = state.account_dir
                entries = state.trash_vault.list_entries(acc) if acc else []
                self._send_json({
                    "entries": entries,
                    "summary": state.trash_vault.summary(acc) if acc else {"count": 0, "total_bytes": 0},
                })
                return

            if path == "/api/trash/media":
                tid = (qs.get("id") or [""])[0]
                variant = (qs.get("variant") or ["thumb"])[0]
                with state.lock:
                    acc = state.account_dir
                entry = state.trash_vault.get_entry(acc, tid) if acc else None
                if not entry:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                target = Path(
                    entry["thumb_trash_path"]
                    if (variant == "thumb" and entry.get("thumb_trash_path"))
                    else entry["trash_path"]
                )
                if not target.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                if not ctype:
                    ctype = detect_image_mime(target) if not entry.get("is_video_file") else "video/mp4"
                self._serve_file_with_range(target, ctype)
                return

            if path == "/api/features":
                sync = (qs.get("sync") or ["0"])[0] == "1"
                self._send_json(state.get_feature_status(sync=sync))
                return

            if path == "/api/ai/status":
                threshold = max(0.1, min(0.99, float((qs.get("threshold") or ["0.65"])[0] or 0.65)))
                hide_vt = (qs.get("hide_video_thumbs") or ["0"])[0] == "1"
                with state.lock:
                    items_ref = [
                        it
                        for it in state.items
                        if not hide_vt or it.get("media_type") != "video" or it.get("is_video_file", True)
                    ]
                self._send_json(state.ai_engine.status(items_ref, threshold=threshold))
                return

            if path == "/api/ai/query":
                preset = (qs.get("preset") or ["beauty"])[0]
                custom_q = (qs.get("q") or [""])[0]
                threshold = max(0.1, min(0.99, float((qs.get("threshold") or ["0.65"])[0] or 0.65)))
                sort_by = (qs.get("sort") or ["score_desc"])[0]
                media_type = (qs.get("media_type") or ["all"])[0]
                only_fav = (qs.get("only_fav") or ["0"])[0] == "1"
                exclude_fav = (qs.get("exclude_fav") or ["0"])[0] == "1"
                min_kb = float((qs.get("min_kb") or ["0"])[0] or 0)
                hide_vt = (qs.get("hide_video_thumbs") or ["0"])[0] == "1"
                page = max(1, int((qs.get("page") or ["1"])[0] or 1))
                page_size = min(200, max(10, int((qs.get("page_size") or ["60"])[0] or 60)))
                with state.lock:
                    items_ref = [
                        it
                        for it in state.items
                        if not hide_vt or it.get("media_type") != "video" or it.get("is_video_file", True)
                    ]
                    favs = set(state.favorites.keys())
                    fav_map = dict(state.favorites)
                try:
                    res = state.ai_engine.query(
                        items=items_ref,
                        preset=preset,
                        custom_query=custom_q,
                        threshold=threshold,
                        sort_by=sort_by,
                        media_type=media_type,
                        only_fav=only_fav,
                        exclude_fav=exclude_fav,
                        min_kb=min_kb,
                        favorites=favs,
                        page=page,
                        page_size=page_size,
                    )
                    for it in res["items"]:
                        it["has_thumb"] = bool(it.get("thumb_path"))
                        it["is_video_file"] = bool(it.get("is_video_file", it["media_type"] == "video"))
                        it["is_favorite"] = it.get("media_key") in favs
                        it["fav_folder"] = fav_map.get(it.get("media_key", ""), "")
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/ai/recommend":
                try:
                    self._send_json(feed.query(qs))
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/ai/similar":
                threshold = max(0.80, min(0.995, float((qs.get("threshold") or ["0.95"])[0] or 0.95)))
                sort_by = (qs.get("sort") or ["save_desc"])[0]
                hide_vt = (qs.get("hide_video_thumbs") or ["1"])[0] == "1"
                exclude_gif = (qs.get("exclude_gif") or ["1"])[0] == "1"
                page = max(1, int((qs.get("page") or ["1"])[0] or 1))
                page_size = min(50, max(5, int((qs.get("page_size") or ["20"])[0] or 20)))
                with state.lock:
                    items_ref = [
                        it
                        for it in state.items
                        if (not hide_vt or it.get("media_type") != "video" or it.get("is_video_file", True))
                        and (not exclude_gif or ((it.get("ext") or "").lower() not in (".gif", ".webp") and it.get("category") != "Emoji"))
                    ]
                    favs = set(state.favorites.keys())
                try:
                    res = state.ai_engine.find_similar_groups(
                        items=items_ref,
                        favorites=favs,
                        threshold=threshold,
                        sort_by=sort_by,
                        page=page,
                        page_size=page_size,
                    )
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/favorites/ai-subclusters":
                fav_folder = (qs.get("fav_folder") or ["all"])[0]
                mode = (qs.get("mode") or ["arcface"])[0]
                default_th = "0.45" if mode == "arcface" else "0.86"
                threshold = max(0.25, min(0.96, float((qs.get("threshold") or [default_th])[0] or default_th)))
                try:
                    res = state.favorite_subclusters(fav_folder, mode, threshold)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/media":
                item_id = (qs.get("id") or [""])[0]
                variant = (qs.get("variant") or ["ori"])[0]
                with state.lock:
                    it = state.item_by_id.get(item_id)
                    nt_data_dir = state.nt_data_dir
                if not it or not nt_data_dir:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                if variant == "thumb" and it["media_type"] == "video" and not it.get("thumb_path"):
                    vid_path = Path(it["path"])
                    if is_path_within(vid_path, Path(nt_data_dir)):
                        cached_jpg = _extract_video_first_frame_ffmpeg(vid_path, it["media_key"])
                        if cached_jpg:
                            self._serve_file_with_range(cached_jpg, "image/jpeg")
                            return
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.end_headers()
                    return
                target = Path(it["thumb_path"] if (variant == "thumb" and it.get("thumb_path")) else it["path"])
                if not is_path_within(target, Path(nt_data_dir)):
                    self.send_error(HTTPStatus.FORBIDDEN)
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                if not ctype:
                    ctype = detect_image_mime(target) if it["media_type"] == "image" else "video/mp4"
                self._serve_file_with_range(target, ctype)
                return

            if path == "/api/avatar":
                sid = (qs.get("source_id") or [""])[0]
                with state.lock:
                    grp = state.group_by_id.get(sid)
                if grp and grp.get("avatar_path"):
                    ap = Path(grp["avatar_path"])
                    if ap.is_file():
                        self._serve_file_with_range(ap, detect_image_mime(ap))
                        return
                name = grp["display_name"] if grp else "?"
                stype = grp["type"] if grp else "unassigned"
                svg = _svg_avatar(name, stype)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/svg+xml; charset=utf-8")
                self.send_header("Content-Length", str(len(svg)))
                self.end_headers()
                self.wfile.write(svg)
                return

            if path == "/api/export-template":
                template = {
                    "sources": [
                        {
                            "type": "friend",
                            "uin": "123456789",
                            "nickname": "好友原昵称",
                            "remark": "我的备注名",
                            "category": "我的好友",
                            "avatar_path": "",
                        },
                        {
                            "type": "group",
                            "uin": "987654321",
                            "nickname": "示例群名称",
                            "remark": "群备注名",
                            "member_count": 120,
                            "avatar_path": "",
                        },
                    ],
                    "media_links": [
                        {
                            "media_key": "c834c004fdaf129e12f9b32da60a83a4",
                            "type": "friend",
                            "uin": "123456789",
                            "sender_name": "我的备注名",
                        }
                    ],
                }
                body = json.dumps(template, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="qq_source_mapping_template.json"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return

            # Serve static frontend files
            rel = "index.html" if path in ("/", "") else path.lstrip("/")
            static_file = (WEB_DIR / rel).resolve()
            if not str(static_file).startswith(str(WEB_DIR.resolve())) or not static_file.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            ctype, _ = mimetypes.guess_type(str(static_file))
            if static_file.suffix == ".js":
                ctype = "application/javascript; charset=utf-8"
            elif static_file.suffix == ".css":
                ctype = "text/css; charset=utf-8"
            elif static_file.suffix == ".html":
                ctype = "text/html; charset=utf-8"
            self._serve_file_with_range(static_file, ctype or "application/octet-stream")

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            try:
                body = self._read_json()
            except Exception as exc:
                self._send_json({"error": f"无效的 JSON 请求体: {exc}"}, status=400)
                return

            if "origin" in body:
                if path not in {"/api/delete", "/api/favorite", "/api/dislike", "/api/dismiss", "/api/reveal"}:
                    self._send_json({"error": "该操作不支持指定来源"}, status=400)
                    return
                with feed.lock:
                    try:
                        owner = feed.resolve(str(body["origin"]))
                        ids = [body.get("item_id")] if path == "/api/reveal" else body.get("item_ids")
                        if (body.get("clear_all") or not isinstance(ids, list) or not ids
                                or any(str(i) not in owner.item_by_id for i in ids)):
                            raise ValueError("媒体与来源不匹配，请刷新推荐")
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, status=409)
                        return
                    self._post_for_account(path, body, owner)
            elif path in {"/api/scan", "/api/demo"}:
                with feed.lock:
                    self._post_for_account(path, body, primary)
            else:
                self._post_for_account(path, body, primary)

        def _post_for_account(self, path, body, state):
            if path == "/api/scan":
                account_dir = (body.get("account_dir") or "").strip()
                if not account_dir:
                    self._send_json({"error": "请先选择或填写 QQNT 账号目录"}, status=400)
                    return
                try:
                    summary = state.scan(
                        account_dir=account_dir,
                        decrypted_db_dir=(body.get("decrypted_db_dir") or "").strip(),
                        mapping_json_path=(body.get("mapping_json_path") or "").strip(),
                        include_emoji=bool(body.get("include_emoji", False)),
                        include_file_media=bool(body.get("include_file_media", False)),
                        merge_thumbs=bool(body.get("merge_thumbs", True)),
                        is_demo=False,
                    )
                    feed.reset()
                    self._send_json(summary)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/demo":
                try:
                    info = generate_demo_qqnt_dataset(DEMO_DIR)
                    summary = state.scan(
                        account_dir=info["account_dir"],
                        decrypted_db_dir=info["nt_db_dir"],
                        merge_thumbs=True,
                        is_demo=True,
                    )
                    feed.reset()
                    self._send_json(summary)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/delete":
                item_ids = body.get("item_ids") or []
                if not isinstance(item_ids, list) or not item_ids:
                    self._send_json({"error": "未选择任何要清理的文件"}, status=400)
                    return
                try:
                    res = state.delete_items(
                        item_ids=[str(x) for x in item_ids],
                        include_thumbs=bool(body.get("include_thumbs", True)),
                        permanent=bool(body.get("permanent", False)),
                        skip_favorites=bool(body.get("skip_favorites", True)),
                        dislike_on_recycle=bool(body.get("dislike_on_recycle", True)),
                    )
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/favorite":
                item_ids = body.get("item_ids") or []
                favorite = bool(body.get("favorite", True))
                folder = str(body.get("folder") or "默认收藏")
                auto_classify = bool(body.get("auto_classify", False))
                if not isinstance(item_ids, list) or not item_ids:
                    self._send_json({"error": "未选择要收藏的文件"}, status=400)
                    return
                res = state.set_favorites(
                    [str(x) for x in item_ids],
                    favorite=favorite,
                    folder=folder,
                    auto_classify=auto_classify,
                )
                self._send_json(res)
                return

            if path == "/api/favorites/subfolder":
                ids = body.get("item_ids")
                if not isinstance(ids, list):
                    self._send_json({"error": "请选择要细分的图片"}, status=400)
                    return
                try:
                    res = state.save_fav_subfolder(
                        str(body.get("parent") or ""), str(body.get("name") or ""), [str(i) for i in ids],
                        existing_folder=str(body.get("existing_folder") or ""),
                    )
                    self._send_json(res)
                except ValueError as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/favorites/folders":
                action = str(body.get("action") or "create")
                name = str(body.get("name") or "")
                try:
                    res = state.manage_fav_folder(action=action, name=name)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/favorites/auto-classify":
                only_default = bool(body.get("only_default", True))
                try:
                    res = state.auto_classify_favorites(only_default=only_default)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/ai/face-cluster":
                item_ids = body.get("item_ids") or []
                mode = str(body.get("mode") or "arcface")
                default_th = 0.45 if mode == "arcface" else 0.86
                threshold = max(0.25, min(0.96, float(body.get("threshold", default_th) or default_th)))
                max_items = max(20, min(600, int(body.get("max_items", 300) or 300)))
                if not isinstance(item_ids, list) or not item_ids:
                    self._send_json({"error": "当前没有可整合的图片"}, status=400)
                    return
                with state.lock:
                    acc_dir = state.account_dir
                    target_items = []
                    for iid in item_ids:
                        it = state.item_by_id.get(str(iid))
                        if it and not it.get("is_video_file"):
                            target_items.append(it)
                total_candidates = len(target_items)
                capped = total_candidates > max_items
                if capped:
                    target_items = target_items[:max_items]
                try:
                    if mode == "arcface" and state.face_engine.is_model_ready():
                        res = state.face_engine.cluster_faces(acc_dir, target_items, threshold=threshold)
                    else:
                        res = state.ai_engine.cluster_favorites_subgroups(target_items, threshold=threshold)
                        res["mode"] = "clip"
                    res["total_candidates"] = total_candidates
                    res["analyzed_limit"] = max_items
                    res["capped"] = capped
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            if path == "/api/dislike":
                item_ids = body.get("item_ids") or []
                dislike = bool(body.get("dislike", True))
                clear_all = bool(body.get("clear_all", False))
                res = state.set_dislikes(
                    [str(x) for x in item_ids], dislike=dislike, clear_all=clear_all
                )
                self._send_json(res)
                return

            if path == "/api/dismiss":
                item_ids = body.get("item_ids") or []
                dismiss = bool(body.get("dismiss", True))
                clear_all = bool(body.get("clear_all", False))
                res = state.set_dismissed(
                    [str(x) for x in item_ids], dismiss=dismiss, clear_all=clear_all
                )
                self._send_json(res)
                return

            if path == "/api/trash/restore":
                trash_ids = body.get("trash_ids") or []
                if not isinstance(trash_ids, list) or not trash_ids:
                    self._send_json({"error": "未选择要还原的项"}, status=400)
                    return
                with state.lock:
                    acc = state.account_dir
                res = state.trash_vault.restore_entries(acc, [str(x) for x in trash_ids])
                # Incrementally add restored files back into current memory view
                state.incremental_sync_new_media(auto_ai_index=False)
                res["state"] = state.summary()
                self._send_json(res)
                return

            if path == "/api/trash/delete":
                trash_ids = body.get("trash_ids") or []
                delete_all = bool(body.get("all", False))
                with state.lock:
                    acc = state.account_dir
                res = state.trash_vault.delete_permanently(
                    acc, trash_ids=[str(x) for x in trash_ids], delete_all=delete_all
                )
                res["state"] = state.summary()
                self._send_json(res)
                return

            if path == "/api/trash/purge-expired":
                expire_days = float(body.get("expire_days", 7) or 0)
                with state.lock:
                    acc = state.account_dir
                res = state.trash_vault.purge_expired(acc, expire_days=expire_days)
                res["state"] = state.summary()
                self._send_json(res)
                return

            if path == "/api/reveal":
                item_id = str(body.get("item_id") or "")
                with state.lock:
                    it = state.item_by_id.get(item_id)
                    nt_data_dir = state.nt_data_dir
                if not it or not nt_data_dir:
                    self._send_json({"error": "文件未找到"}, status=404)
                    return
                target = Path(it["path"])
                if not is_path_within(target, Path(nt_data_dir)) or not target.exists():
                    self._send_json({"error": "文件不存在或超出安全边界"}, status=403)
                    return
                if os.name == "nt":
                    # Must pass /select,"<path>" with quotes ONLY around the path (not /select,)
                    # otherwise explorer.exe falls back to Documents when path contains spaces (e.g. Tencent Files)
                    resolved = str(target.resolve())
                    subprocess.Popen(f'explorer /select,"{resolved}"')
                self._send_json({"ok": True, "path": str(target)})
                return

            if path == "/api/pick-folder":
                try:
                    import tkinter as tk
                    from tkinter import filedialog

                    root = tk.Tk()
                    root.withdraw()
                    root.attributes("-topmost", True)
                    title = "选择 QQ 或微信数据目录" if body.get("account") else "选择包含图片或视频的文件夹"
                    selected = filedialog.askdirectory(title=title)
                    root.destroy()
                    self._send_json({"folder_path": selected or ""})
                except Exception as exc:
                    self._send_json({"error": f"打开文件夹选择器失败：{exc}"}, status=500)
                return

            if path == "/api/match-folder":
                folder_path = (body.get("folder_path") or "").strip()
                if not folder_path:
                    self._send_json({"error": "请先选择或填写文件夹路径"}, status=400)
                    return
                with state.lock:
                    items_snapshot = list(state.items)
                if not items_snapshot:
                    self._send_json({"error": "请先扫描媒体目录"}, status=400)
                    return
                try:
                    res = match_folder_against_items(folder_path, items_snapshot)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/match-files":
                import base64

                files_payload = body.get("files") or []
                if not isinstance(files_payload, list) or not files_payload:
                    self._send_json({"error": "未提供任何待反查文件"}, status=400)
                    return
                sample_keys: set[str] = set()
                sample_sizes: set[int] = set()
                for entry in files_payload:
                    fname = str(entry.get("name") or "")
                    if fname:
                        fk = extract_media_key(fname)
                        if len(fk) == 32:
                            sample_keys.add(fk)
                    b64 = entry.get("content_base64")
                    if b64:
                        try:
                            raw = base64.b64decode(b64)
                            sample_sizes.add(len(raw))
                            sample_keys.add(compute_bytes_md5(raw))
                        except Exception:
                            pass
                with state.lock:
                    items_snapshot = list(state.items)
                res = match_keys_against_items(
                    sample_keys=sample_keys,
                    items=items_snapshot,
                    sample_sizes=sample_sizes,
                    sample_count=len(files_payload),
                )
                self._send_json(res)
                return

            if path == "/api/assign-group":
                item_ids = body.get("item_ids") or []
                name = str(body.get("name") or "").strip()
                gtype = str(body.get("type") or "group")
                remark = str(body.get("remark") or "")
                if not item_ids or not name:
                    self._send_json({"error": "请提供命中的文件与分组名称"}, status=400)
                    return
                try:
                    res = state.assign_items_to_group(
                        item_ids=[str(x) for x in item_ids],
                        name=name,
                        group_type=gtype,
                        remark=remark,
                    )
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/clean-junk":
                keys = body.get("keys") or []
                permanent = bool(body.get("permanent", False))
                if not isinstance(keys, list) or not keys:
                    self._send_json({"error": "请选择要清理的缓存项"}, status=400)
                    return
                try:
                    res = state.clean_junk_caches([str(k) for k in keys], permanent=permanent)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=400)
                return

            if path == "/api/ai/start":
                max_items = max(0, int(body.get("max_items", 0) or 0))
                with state.lock:
                    acc_dir = state.account_dir
                    engine = state.ai_engine
                    items_ref = list(state.items)
                if not acc_dir or not items_ref:
                    self._send_json({"error": "请先扫描媒体目录"}, status=400)
                    return
                res = engine.start_indexing(acc_dir, items_ref, max_items=max_items)
                self._send_json(res)
                return

            if path == "/api/ai/stop":
                state.ai_engine.stop_indexing()
                with state.lock:
                    items_ref = list(state.items)
                self._send_json(state.ai_engine.status(items_ref))
                return

            if path == "/api/incremental-sync":
                auto_ai = bool(body.get("auto_ai_index", True))
                try:
                    res = state.incremental_sync_new_media(auto_ai_index=auto_ai)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"error": str(exc)}, status=500)
                return

            self._send_json({"error": "Not found"}, status=404)

    return CleanerHandler


def create_server(host: str = "127.0.0.1", port: int = 18765) -> tuple[ThreadingHTTPServer, AppState]:
    state = AppState()
    if port == 0:
        server = ThreadingHTTPServer((host, 0), make_handler(state))
        return server, state
    last_err: OSError | None = None
    for candidate in range(port, port + 20):
        try:
            server = ThreadingHTTPServer((host, candidate), make_handler(state))
            return server, state
        except OSError as exc:
            last_err = exc
    raise last_err or OSError(f"无法绑定端口 {port}")


def main() -> None:
    parser = argparse.ArgumentParser(description="QQNT 图片视频分组清理工具")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    server, _state = create_server(args.host, args.port)
    actual_port = server.server_address[1]
    url = f"http://{args.host}:{actual_port}"
    print(f"QQMediaCleaner 已启动: {url}")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
