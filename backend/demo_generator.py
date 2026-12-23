from __future__ import annotations

import hashlib
import os
import sqlite3
import struct
import time
import zlib
from pathlib import Path
from typing import Any


def _make_png(width: int, height: int, rgb: tuple[int, int, int], accent: tuple[int, int, int]) -> bytes:
    """Generate a valid solid/gradient PNG image using pure Python stdlib (no Pillow needed)."""
    r1, g1, b1 = rgb
    r2, g2, b2 = accent
    raw_rows = bytearray()
    for y in range(height):
        raw_rows.append(0)  # filter type 0
        t = y / max(1, height - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        # Draw a bright diagonal stripe so each preview looks distinct
        for x in range(width):
            if abs((x * height // max(1, width)) - y) < max(6, height // 12):
                raw_rows.extend((min(255, r + 45), min(255, g + 45), min(255, b + 45)))
            else:
                raw_rows.extend((r, g, b))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack("!I", len(data)) + tag + data + struct.pack("!I", crc)

    ihdr = struct.pack("!IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def generate_demo_qqnt_dataset(demo_root: str | Path) -> dict[str, Any]:
    """Create a realistic QQNT demo workspace with avatars, plaintext SQLite DBs, images, and videos."""
    root = Path(demo_root).resolve()
    account_dir = root / "100010001"
    nt_qq = account_dir / "nt_qq"
    nt_data = nt_qq / "nt_data"
    nt_db = nt_qq / "nt_db"

    for sub in (
        nt_data / "Pic" / "2026-08" / "Ori",
        nt_data / "Pic" / "2026-08" / "Thumb",
        nt_data / "Pic" / "2026-09" / "Ori",
        nt_data / "Pic" / "2026-09" / "Thumb",
        nt_data / "Video" / "2026-09" / "Ori",
        nt_data / "Video" / "2026-09" / "Thumb",
        nt_data / "avatar" / "user" / "01",
        nt_data / "avatar" / "group" / "01",
        nt_db,
    ):
        sub.mkdir(parents=True, exist_ok=True)

    friends = [
        ("20001001", "u_alice", "林小夏", "产品-小夏", "工作同事", (56, 189, 248), (37, 99, 235)),
        ("20001002", "u_bob", "夜航星", "大学室友阿凯", "老朋友", (244, 114, 182), (147, 51, 234)),
        ("20001003", "u_carol", "摄影师老陈", "", "兴趣同好", (52, 211, 153), (5, 150, 105)),
    ]
    groups = [
        ("88001001", "铁潮研发核心群", "核心研发群（置顶）", 48, (251, 146, 60), (220, 38, 38)),
        ("88001002", "周末徒步与摄影交流", "", 216, (167, 139, 250), (79, 70, 229)),
    ]

    # Create extensionless local QQNT avatars
    for uin, _uid, _nick, _remark, _cat, c1, c2 in friends:
        h = hashlib.md5(uin.encode("utf-8")).hexdigest()
        (nt_data / "avatar" / "user" / "01" / f"b_{h}").write_bytes(_make_png(96, 96, c1, c2))

    for code, _name, _remark, _cnt, c1, c2 in groups:
        h = hashlib.md5(code.encode("utf-8")).hexdigest()
        (nt_data / "avatar" / "group" / "01" / f"b_{h}").write_bytes(_make_png(96, 96, c1, c2))

    # Build plaintext SQLite DBs matching QQNT naming & columns
    profile_db = nt_db / "profile_info.db"
    if profile_db.exists():
        profile_db.unlink()
    conn = sqlite3.connect(profile_db)
    conn.execute(
        """
        CREATE TABLE profile_info_v6 (
            uin TEXT PRIMARY KEY,
            uid TEXT,
            nick TEXT,
            remark TEXT,
            category_name TEXT
        )
        """
    )
    for uin, uid, nick, remark, cat, _c1, _c2 in friends:
        conn.execute(
            "INSERT INTO profile_info_v6 VALUES (?, ?, ?, ?, ?)",
            (uin, uid, nick, remark, cat),
        )
    conn.commit()
    conn.close()

    group_db = nt_db / "group_info.db"
    if group_db.exists():
        group_db.unlink()
    conn = sqlite3.connect(group_db)
    conn.execute(
        """
        CREATE TABLE group_info_v1 (
            group_code TEXT PRIMARY KEY,
            group_name TEXT,
            remark_name TEXT,
            member_count INTEGER
        )
        """
    )
    for code, name, remark, cnt, _c1, _c2 in groups:
        conn.execute(
            "INSERT INTO group_info_v1 VALUES (?, ?, ?, ?)",
            (code, name, remark, cnt),
        )
    conn.commit()
    conn.close()

    msg_db = nt_db / "nt_msg.db"
    if msg_db.exists():
        msg_db.unlink()
    conn = sqlite3.connect(msg_db)
    conn.execute(
        """
        CREATE TABLE c2c_msg_table (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            peer_uin TEXT,
            chat_type INTEGER,
            file_md5 TEXT,
            sender_uin TEXT,
            sender_name TEXT,
            msg_time REAL
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE group_msg_table (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            group_code TEXT,
            chat_type INTEGER,
            file_md5 TEXT,
            sender_uin TEXT,
            sender_name TEXT,
            msg_time REAL
        )
        """
    )

    now = time.time()
    specs = [
        # (chat_type, peer, sender_uin, sender_name, month, kind, label, rgb1, rgb2, size_pad_kb)
        (1, "20001001", "20001001", "产品-小夏", "2026-09", "image", "ui_draft_1", (30, 64, 175), (96, 165, 250), 220),
        (1, "20001001", "20001001", "产品-小夏", "2026-09", "image", "ui_draft_2", (14, 116, 144), (34, 211, 238), 310),
        (1, "20001001", "20001001", "产品-小夏", "2026-08", "image", "wireframe_old", (71, 85, 105), (148, 163, 184), 180),
        (1, "20001002", "20001002", "大学室友阿凯", "2026-09", "image", "dinner_photo", (157, 23, 77), (244, 114, 182), 420),
        (1, "20001002", "20001002", "大学室友阿凯", "2026-09", "video", "game_clip_1", (88, 28, 135), (192, 132, 252), 1850),
        (1, "20001003", "20001003", "摄影师老陈", "2026-08", "image", "sunset_raw", (6, 95, 70), (52, 211, 153), 680),
        (2, "88001001", "20001001", "产品-小夏", "2026-09", "image", "sprint_board", (154, 52, 18), (251, 146, 60), 540),
        (2, "88001001", "20001002", "阿凯", "2026-09", "image", "bug_screenshot", (153, 27, 27), (248, 113, 113), 290),
        (2, "88001001", "20001001", "产品-小夏", "2026-09", "video", "build_demo", (124, 45, 18), (251, 191, 36), 2400),
        (2, "88001002", "20001003", "摄影师老陈", "2026-08", "image", "mountain_1", (67, 56, 202), (165, 180, 252), 760),
        (2, "88001002", "20001003", "摄影师老陈", "2026-09", "image", "mountain_2", (49, 46, 129), (129, 140, 248), 640),
        (0, "", "", "", "2026-08", "image", "unassigned_cache", (51, 65, 85), (100, 116, 139), 150),
    ]

    for idx, (ctype, peer, suin, sname, month, kind, label, c1, c2, pad_kb) in enumerate(specs):
        md5_key = hashlib.md5(f"demo_{label}_{idx}".encode("utf-8")).hexdigest()
        ts = now - idx * 3600 * 14

        if kind == "image":
            ori_bytes = _make_png(320, 200, c1, c2) + (b"\x00" * (pad_kb * 1024))
            thumb_bytes = _make_png(120, 75, c1, c2)
            ori_file = nt_data / "Pic" / month / "Ori" / f"{md5_key}.png"
            thumb_file = nt_data / "Pic" / month / "Thumb" / f"{md5_key}_0.png"
            ori_file.write_bytes(ori_bytes)
            thumb_file.write_bytes(thumb_bytes)
            os.utime(ori_file, (ts, ts))
            os.utime(thumb_file, (ts, ts))
        else:
            # Write a placeholder mp4 header + padded body + real PNG video poster thumb
            ori_file = nt_data / "Video" / month / "Ori" / f"{md5_key}.mp4"
            thumb_file = nt_data / "Video" / month / "Thumb" / f"{md5_key}_0.png"
            mp4_stub = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + (b"\x00" * (pad_kb * 1024))
            ori_file.write_bytes(mp4_stub)
            thumb_file.write_bytes(_make_png(240, 135, c1, c2))
            os.utime(ori_file, (ts, ts))
            os.utime(thumb_file, (ts, ts))

        if ctype == 1:
            conn.execute(
                "INSERT INTO c2c_msg_table (peer_uin, chat_type, file_md5, sender_uin, sender_name, msg_time) VALUES (?, ?, ?, ?, ?, ?)",
                (peer, 1, md5_key, suin, sname, ts),
            )
        elif ctype == 2:
            conn.execute(
                "INSERT INTO group_msg_table (group_code, chat_type, file_md5, sender_uin, sender_name, msg_time) VALUES (?, ?, ?, ?, ?, ?)",
                (peer, 2, md5_key, suin, sname, ts),
            )

    conn.commit()
    conn.close()

    return {
        "account_dir": str(account_dir),
        "nt_db_dir": str(nt_db),
        "item_count": len(specs),
    }
