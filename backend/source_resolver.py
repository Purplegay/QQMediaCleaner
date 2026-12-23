from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from .qqnt_scanner import extract_media_key, inspect_nt_db_status, is_plaintext_sqlite

MD5_32_RE = re.compile(r"([0-9a-fA-F]{32})")


def detect_image_mime(file_path: Path) -> str:
    """Detect image MIME type by file header magic bytes (QQNT avatars have no extension)."""
    try:
        with file_path.open("rb") as fh:
            head = fh.read(16)
    except OSError:
        return "application/octet-stream"

    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "image/webp"
    if head.startswith(b"BM"):
        return "image/bmp"
    return "image/jpeg"


class AvatarIndex:
    """Index local QQNT avatar cache files under nt_data/avatar/{user,group}."""

    def __init__(self, nt_data_dir: Path | None):
        self.user_map: dict[str, Path] = {}
        self.group_map: dict[str, Path] = {}
        self.direct_map: dict[str, Path] = {}
        if nt_data_dir:
            self._build(nt_data_dir / "avatar")

    def _build(self, avatar_dir: Path) -> None:
        if not avatar_dir.is_dir():
            return
        for bucket, target in (("user", self.user_map), ("group", self.group_map)):
            sub = avatar_dir / bucket
            if not sub.is_dir():
                continue
            for p in sub.rglob("*"):
                if not p.is_file():
                    continue
                name = p.name.lower()
                # QQNT stores b_<hash> (big) and s_<hash> (small); prefer b_ over s_
                clean_key = name
                is_big = False
                if name.startswith("b_"):
                    clean_key = name[2:]
                    is_big = True
                elif name.startswith("s_"):
                    clean_key = name[2:]
                stem = Path(clean_key).stem
                if stem not in target or is_big:
                    target[stem] = p
                self.direct_map[f"{bucket}:{stem}"] = p

    def find_avatar(
        self,
        source_type: str,
        uin: str = "",
        uid: str = "",
        avatar_hint: str = "",
    ) -> str:
        # 1. Explicit existing file path
        if avatar_hint:
            hp = Path(avatar_hint)
            if hp.is_file():
                return str(hp)

        bucket_map = self.group_map if source_type == "group" else self.user_map
        candidates = []
        for raw in (avatar_hint, uin, uid):
            if not raw:
                continue
            r = str(raw).strip().lower()
            candidates.append(r)
            candidates.append(Path(r).stem)
            # QQNT often hashes uin or uid into avatar filename
            candidates.append(hashlib.md5(r.encode("utf-8")).hexdigest())

        for cand in candidates:
            if cand in bucket_map:
                return str(bucket_map[cand])
        return ""


class SourceResolver:
    """Resolve QQNT media items to friend/group sources with avatar, nickname, and remark."""

    def __init__(
        self,
        nt_data_dir: Path | None = None,
        nt_db_dir: Path | None = None,
        decrypted_db_dir: Path | None = None,
        mapping_json_path: Path | None = None,
    ):
        self.nt_data_dir = nt_data_dir
        self.nt_db_dir = nt_db_dir
        self.decrypted_db_dir = decrypted_db_dir
        self.mapping_json_path = mapping_json_path
        self.avatar_index = AvatarIndex(nt_data_dir)

        self.sources: dict[str, dict[str, Any]] = {}
        self.media_to_source: dict[str, dict[str, Any]] = {}
        self.diagnostics: dict[str, Any] = {
            "db_status": inspect_nt_db_status(nt_db_dir) if nt_db_dir else {},
            "decrypted_db_status": inspect_nt_db_status(decrypted_db_dir) if decrypted_db_dir else {},
            "loaded_sources": [],
            "loaded_from_dbs": [],
            "loaded_from_json": False,
            "matched_media_keys": 0,
            "warnings": [],
        }

    def load(self) -> dict[str, Any]:
        # 1. Load any plaintext SQLite DBs from decrypted_db_dir (preferred) or nt_db_dir
        db_dirs: list[Path] = []
        if self.decrypted_db_dir and self.decrypted_db_dir.is_dir():
            db_dirs.append(self.decrypted_db_dir)
        if self.nt_db_dir and self.nt_db_dir.is_dir() and self.nt_db_dir != self.decrypted_db_dir:
            db_dirs.append(self.nt_db_dir)

        for d in db_dirs:
            self._load_sqlite_dir(d)

        # 2. Load optional user-supplied JSON mapping
        if self.mapping_json_path and self.mapping_json_path.is_file():
            self._load_mapping_json(self.mapping_json_path)

        # 3. Diagnostics warning when nt_db is encrypted and no decrypted DB / JSON provided
        nt_status = self.diagnostics.get("db_status", {})
        if (
            nt_status.get("encrypted_dbs")
            and not self.diagnostics["loaded_from_dbs"]
            and not self.diagnostics["loaded_from_json"]
        ):
            self.diagnostics["warnings"].append(
                "检测到当前 QQNT 的 nt_db 为加密数据库，无法直接读取加密聊天记录。请在右上角「数据源配置」中指定已解密的 SQLite 目录或导入联系人/媒体映射 JSON，或点击「加载演示数据」体验完整好友/群分组。"
            )

        # 4. Resolve local avatar paths for every discovered source
        for src in self.sources.values():
            if not src.get("avatar_path"):
                src["avatar_path"] = self.avatar_index.find_avatar(
                    src["type"],
                    uin=src.get("uin", ""),
                    uid=src.get("uid", ""),
                    avatar_hint=src.get("avatar_hint", ""),
                )

        self.diagnostics["matched_media_keys"] = len(self.media_to_source)
        self.diagnostics["source_count"] = len(self.sources)
        return self.diagnostics

    def _upsert_source(
        self, source_id: str, data: dict[str, Any], overwrite: bool = True
    ) -> None:
        existing = self.sources.get(source_id)
        if not existing:
            self.sources[source_id] = {
                "source_id": source_id,
                "type": data.get("type", "friend"),  # "friend" | "group"
                "uin": str(data.get("uin", "") or ""),
                "uid": str(data.get("uid", "") or ""),
                "nickname": str(data.get("nickname", "") or ""),
                "remark": str(data.get("remark", "") or ""),
                "category": str(data.get("category", "") or ""),
                "member_count": int(data.get("member_count", 0) or 0),
                "avatar_path": str(data.get("avatar_path", "") or ""),
                "avatar_hint": str(data.get("avatar_hint", "") or ""),
            }
        else:
            for k in ("uin", "uid", "nickname", "remark", "category", "avatar_path", "avatar_hint"):
                if data.get(k) and (overwrite or not existing.get(k)):
                    existing[k] = str(data[k])
            if data.get("member_count") and (overwrite or not existing.get("member_count")):
                existing["member_count"] = int(data["member_count"])

    def _load_mapping_json(self, json_path: Path) -> None:
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except Exception as exc:
            self.diagnostics["warnings"].append(f"读取映射 JSON 失败：{exc}")
            return

        self.diagnostics["loaded_from_json"] = True
        for s in payload.get("sources", []):
            stype = s.get("type", "friend")
            uin = str(s.get("uin", "") or s.get("group_code", "") or "")
            uid = str(s.get("uid", "") or "")
            sid = s.get("source_id") or f"{stype}:{uin or uid}"
            self._upsert_source(sid, {
                "type": stype,
                "uin": uin,
                "uid": uid,
                "nickname": s.get("nickname") or s.get("name") or "",
                "remark": s.get("remark") or "",
                "category": s.get("category") or "",
                "member_count": s.get("member_count", 0),
                "avatar_path": s.get("avatar_path") or "",
                "avatar_hint": s.get("avatar_hint") or "",
            })

        for link in payload.get("media_links", []):
            raw_key = str(link.get("media_key") or link.get("filename") or link.get("md5") or "")
            if not raw_key:
                continue
            key = extract_media_key(raw_key)
            sid = str(link.get("source_id", ""))
            if not sid:
                stype = link.get("type", "friend")
                peer = str(link.get("uin") or link.get("group_code") or link.get("uid") or "")
                if peer:
                    sid = f"{stype}:{peer}"
            if sid:
                self.media_to_source[key] = {
                    "source_id": sid,
                    "sender_id": str(link.get("sender_id", "") or ""),
                    "sender_name": str(link.get("sender_name", "") or ""),
                    "msg_time": float(link.get("msg_time", 0) or 0),
                }

    def _load_sqlite_dir(self, db_dir: Path) -> None:
        db_files = [f for f in sorted(db_dir.glob("*.db")) if is_plaintext_sqlite(f)]
        parsed_dbs: set[str] = set()

        # Pass 1: load friend profiles and group info first so aliases & real names exist
        for db_file in db_files:
            self._scan_sqlite_file(db_file, pass_kind="metadata", parsed_dbs=parsed_dbs)
        # Pass 2: load message/media links referencing those friends & groups
        for db_file in db_files:
            self._scan_sqlite_file(db_file, pass_kind="links", parsed_dbs=parsed_dbs)

        for name in sorted(parsed_dbs):
            if name not in self.diagnostics["loaded_from_dbs"]:
                self.diagnostics["loaded_from_dbs"].append(name)

    def _scan_sqlite_file(self, db_file: Path, pass_kind: str, parsed_dbs: set[str]) -> None:
        try:
            conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
        except sqlite3.Error:
            return

        try:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
            for tbl in tables:
                tl = tbl.lower()
                cols = [
                    r[1]
                    for r in conn.execute(f'PRAGMA table_info("{tbl}")').fetchall()
                ]
                if pass_kind == "metadata":
                    if self._try_parse_profile_table(conn, tbl, cols, tl):
                        parsed_dbs.add(db_file.name)
                    if self._try_parse_group_table(conn, tbl, cols, tl):
                        parsed_dbs.add(db_file.name)
                else:
                    if self._try_parse_media_link_table(conn, tbl, cols, tl):
                        parsed_dbs.add(db_file.name)
        except sqlite3.Error:
            pass
        finally:
            conn.close()

    def _pick_col(self, cols: list[str], candidates: tuple[str, ...]) -> str | None:
        cmap = {c.lower(): c for c in cols}
        for cand in candidates:
            if cand.lower() in cmap:
                return cmap[cand.lower()]
        return None

    def _try_parse_profile_table(
        self, conn: sqlite3.Connection, tbl: str, cols: list[str], tl: str
    ) -> bool:
        if not any(k in tl for k in ("profile", "buddy", "friend", "contact")):
            return False
        if "msg" in tl or "group" in tl:
            return False

        c_uin = self._pick_col(cols, ("uin", "friend_uin", "qq", "1002"))
        c_uid = self._pick_col(cols, ("uid", "friend_uid", "1000"))
        c_nick = self._pick_col(cols, ("nick", "nickname", "name", "20002"))
        c_remark = self._pick_col(cols, ("remark", "remark_name", "20009"))
        c_cat = self._pick_col(cols, ("category", "category_name", "group_name"))
        c_avatar = self._pick_col(cols, ("avatar", "avatar_path", "avatar_url"))

        if not (c_uin or c_uid) or not (c_nick or c_remark):
            return False

        sel = [c for c in (c_uin, c_uid, c_nick, c_remark, c_cat, c_avatar) if c]
        rows = conn.execute(f'SELECT {", ".join(f"""\"{c}\"""" for c in sel)} FROM "{tbl}"').fetchall()
        for row in rows:
            uin = str(row[c_uin]) if c_uin and row[c_uin] is not None else ""
            uid = str(row[c_uid]) if c_uid and row[c_uid] is not None else ""
            key = uin or uid
            if not key:
                continue
            sid = f"friend:{key}"
            self._upsert_source(sid, {
                "type": "friend",
                "uin": uin,
                "uid": uid,
                "nickname": row[c_nick] if c_nick else "",
                "remark": row[c_remark] if c_remark else "",
                "category": row[c_cat] if c_cat else "",
                "avatar_hint": row[c_avatar] if c_avatar else "",
            })
            # Also register alias by uid if both uin & uid exist
            if uin and uid:
                self.sources.setdefault(f"alias:{uid}", self.sources[sid])
        return len(rows) > 0

    def _try_parse_group_table(
        self, conn: sqlite3.Connection, tbl: str, cols: list[str], tl: str
    ) -> bool:
        if "group" not in tl or "msg" in tl:
            return False

        c_code = self._pick_col(cols, ("group_code", "group_uin", "uin", "code", "id"))
        c_name = self._pick_col(cols, ("group_name", "name", "nickname"))
        c_remark = self._pick_col(cols, ("remark_name", "remark"))
        c_members = self._pick_col(cols, ("member_count", "members"))
        c_avatar = self._pick_col(cols, ("avatar", "avatar_path", "avatar_url"))

        if not c_code or not (c_name or c_remark):
            return False

        sel = [c for c in (c_code, c_name, c_remark, c_members, c_avatar) if c]
        rows = conn.execute(f'SELECT {", ".join(f"""\"{c}\"""" for c in sel)} FROM "{tbl}"').fetchall()
        for row in rows:
            code = str(row[c_code]) if row[c_code] is not None else ""
            if not code:
                continue
            sid = f"group:{code}"
            self._upsert_source(sid, {
                "type": "group",
                "uin": code,
                "nickname": row[c_name] if c_name else "",
                "remark": row[c_remark] if c_remark else "",
                "member_count": row[c_members] if c_members else 0,
                "avatar_hint": row[c_avatar] if c_avatar else "",
            })
        return len(rows) > 0

    def _try_parse_media_link_table(
        self, conn: sqlite3.Connection, tbl: str, cols: list[str], tl: str
    ) -> bool:
        if not any(k in tl for k in ("msg", "media", "file", "rich")):
            return False

        c_peer = self._pick_col(
            cols, ("peer_uin", "group_code", "peer_uid", "chat_uin", "uin", "40021", "40027")
        )
        c_chat_type = self._pick_col(cols, ("chat_type", "source_type", "40010"))
        c_md5 = self._pick_col(
            cols, ("media_key", "file_md5", "md5", "file_name", "filename", "file_path", "content", "40800")
        )
        c_sender = self._pick_col(cols, ("sender_uin", "sender_uid", "40030"))
        c_sender_name = self._pick_col(cols, ("sender_name", "sender_nick", "40090"))
        c_time = self._pick_col(cols, ("msg_time", "time", "timestamp", "40050"))

        if not c_peer or not c_md5:
            return False

        default_type = "group" if "group" in tl else "friend"
        sel = [c for c in (c_peer, c_chat_type, c_md5, c_sender, c_sender_name, c_time) if c]
        rows = conn.execute(f'SELECT {", ".join(f"""\"{c}\"""" for c in sel)} FROM "{tbl}"').fetchall()
        matched = 0
        for row in rows:
            peer = str(row[c_peer]) if row[c_peer] is not None else ""
            raw_val = row[c_md5]
            if not peer or raw_val is None:
                continue

            # Determine friend vs group
            stype = default_type
            if c_chat_type and row[c_chat_type] is not None:
                ct = str(row[c_chat_type]).lower()
                if ct in ("2", "group"):
                    stype = "group"
                elif ct in ("1", "friend", "c2c"):
                    stype = "friend"

            # Resolve uid alias if present
            sid = f"{stype}:{peer}"
            if stype == "friend" and f"alias:{peer}" in self.sources:
                sid = self.sources[f"alias:{peer}"]["source_id"]

            # Ensure source exists even if profile table didn't have it
            if sid not in self.sources:
                self._upsert_source(
                    sid,
                    {"type": stype, "uin": peer, "nickname": f"{'群' if stype == 'group' else '好友'} {peer}"},
                    overwrite=False,
                )

            # Extract one or more 32-char MD5 hashes from text/blob/filename
            keys: list[str] = []
            if isinstance(raw_val, bytes):
                text = raw_val.decode("latin1", errors="ignore")
                keys = [m.lower() for m in MD5_32_RE.findall(text)]
            else:
                text = str(raw_val)
                found = [m.lower() for m in MD5_32_RE.findall(text)]
                keys = found if found else [extract_media_key(text)]

            sender_id = str(row[c_sender]) if c_sender and row[c_sender] is not None else ""
            sender_name = str(row[c_sender_name]) if c_sender_name and row[c_sender_name] is not None else ""
            msg_time = float(row[c_time]) if c_time and row[c_time] is not None else 0.0

            for k in keys:
                if not k:
                    continue
                self.media_to_source[k] = {
                    "source_id": sid,
                    "sender_id": sender_id,
                    "sender_name": sender_name,
                    "msg_time": msg_time,
                }
                matched += 1
        return matched > 0

    def attach_to_items(self, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Bind each scanned media item to its resolved source and return grouped summary."""
        group_stats: dict[str, dict[str, Any]] = {}

        # Initialize entries for real sources (skip alias keys)
        for sid, src in self.sources.items():
            if sid.startswith("alias:"):
                continue
            group_stats[sid] = {
                **src,
                "display_name": src["remark"] or src["nickname"] or src["uin"] or sid,
                "item_count": 0,
                "image_count": 0,
                "video_count": 0,
                "total_bytes": 0,
                "latest_mtime": 0.0,
            }

        unassigned_bucket = {
            "source_id": "unassigned",
            "type": "unassigned",
            "uin": "",
            "uid": "",
            "nickname": "未归属来源",
            "remark": "",
            "display_name": "未归属来源",
            "category": "",
            "member_count": 0,
            "avatar_path": "",
            "avatar_hint": "",
            "item_count": 0,
            "image_count": 0,
            "video_count": 0,
            "total_bytes": 0,
            "latest_mtime": 0.0,
        }

        for item in items:
            link = self.media_to_source.get(item["media_key"])
            if link and link["source_id"] in group_stats:
                sid = link["source_id"]
                item["source_id"] = sid
                item["sender_id"] = link.get("sender_id", "")
                item["sender_name"] = link.get("sender_name", "")
                if link.get("msg_time"):
                    item["msg_time"] = link["msg_time"]
                bucket = group_stats[sid]
            else:
                item["source_id"] = "unassigned"
                bucket = unassigned_bucket

            bucket["item_count"] += 1
            if item["media_type"] == "image":
                bucket["image_count"] += 1
            else:
                bucket["video_count"] += 1
            bucket["total_bytes"] += item["total_size"]
            if item["mtime"] > bucket["latest_mtime"]:
                bucket["latest_mtime"] = item["mtime"]

        groups = [g for g in group_stats.values() if g["item_count"] > 0]
        groups.sort(key=lambda g: g["total_bytes"], reverse=True)
        if unassigned_bucket["item_count"] > 0:
            groups.append(unassigned_bucket)
        return groups
