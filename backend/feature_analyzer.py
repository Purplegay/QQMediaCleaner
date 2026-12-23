from __future__ import annotations

import struct
from pathlib import Path
from typing import Any

DESKTOP_RES = {
    (1920, 1080),
    (2560, 1440),
    (3840, 2160),
    (1280, 720),
    (1366, 768),
    (1600, 900),
    (1920, 1200),
    (2560, 1600),
    (3440, 1440),
    (2880, 1800),
}


def read_image_info(file_path: Path) -> tuple[int, int, str]:
    """Fast pure-stdlib reader returning (width, height, exif_device_model) from image headers."""
    try:
        with file_path.open("rb") as fh:
            head = fh.read(65536)
    except OSError:
        return (0, 0, "")

    if len(head) < 24:
        return (0, 0, "")

    # PNG
    if head.startswith(b"\x89PNG\r\n\x1a\n") and head[12:16] == b"IHDR":
        w, h = struct.unpack("!II", head[16:24])
        return (w, h, "")

    # GIF
    if head.startswith((b"GIF87a", b"GIF89a")):
        w, h = struct.unpack("<HH", head[6:10])
        return (w, h, "")

    # BMP
    if head.startswith(b"BM") and len(head) >= 26:
        w, h = struct.unpack("<ii", head[18:26])
        return (abs(w), abs(h), "")

    # WEBP
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP" and len(head) >= 30:
        chunk = head[12:16]
        if chunk == b"VP8X":
            w = 1 + int.from_bytes(head[24:27], "little")
            h = 1 + int.from_bytes(head[27:30], "little")
            return (w, h, "")
        if chunk == b"VP8 " and len(head) >= 30:
            w = struct.unpack("<H", head[26:28])[0] & 0x3FFF
            h = struct.unpack("<H", head[28:30])[0] & 0x3FFF
            return (w, h, "")
        if chunk == b"VP8L" and len(head) >= 25:
            b0, b1, b2, b3 = head[21:25]
            w = 1 + (((b1 & 0x3F) << 8) | b0)
            h = 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6))
            return (w, h, "")

    # JPEG (parse SOF for size + APP1 EXIF for Make/Model)
    if head.startswith(b"\xff\xd8"):
        w, h = 0, 0
        device = ""
        pos = 2
        n = len(head)
        while pos + 4 <= n:
            if head[pos] != 0xFF:
                pos += 1
                continue
            while pos < n and head[pos] == 0xFF:
                pos += 1
            if pos >= n:
                break
            marker = head[pos]
            pos += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if pos + 2 > n:
                break
            seg_len = struct.unpack("!H", head[pos : pos + 2])[0]
            if seg_len < 2 or pos + seg_len > n:
                break
            seg_data = head[pos + 2 : pos + seg_len]
            if marker == 0xE1 and seg_data.startswith(b"Exif\x00\x00") and not device:
                device = _parse_exif_device(seg_data[6:])
            elif marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB) and len(seg_data) >= 5:
                h, w = struct.unpack("!HH", seg_data[1:5])
                if device or w > 0:
                    if w > 0 and device:
                        break
            pos += seg_len
        return (w, h, device)

    return (0, 0, "")


def _parse_exif_device(tiff: bytes) -> str:
    """Extract EXIF Make (0x010F) and Model (0x0110) from TIFF header bytes."""
    if len(tiff) < 8:
        return ""
    if tiff[:2] == b"II":
        endian = "<"
    elif tiff[:2] == b"MM":
        endian = ">"
    else:
        return ""
    try:
        ifd_offset = struct.unpack(endian + "I", tiff[4:8])[0]
        if ifd_offset + 2 > len(tiff):
            return ""
        num_entries = struct.unpack(endian + "H", tiff[ifd_offset : ifd_offset + 2])[0]
        make = ""
        model = ""
        cur = ifd_offset + 2
        for _ in range(min(num_entries, 64)):
            if cur + 12 > len(tiff):
                break
            tag, typ, count, val_off = struct.unpack(endian + "HHII", tiff[cur : cur + 12])
            cur += 12
            if tag not in (0x010F, 0x0110) or typ != 2 or count <= 0:
                continue
            if count <= 4:
                raw = tiff[cur - 4 : cur - 4 + count]
            else:
                if val_off + count > len(tiff):
                    continue
                raw = tiff[val_off : val_off + count]
            text = raw.split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()
            if tag == 0x010F:
                make = text
            elif tag == 0x0110:
                model = text
        if model:
            if make and make.lower() not in model.lower():
                return f"{make} {model}".strip()
            return model
        return make
    except Exception:
        return ""


def classify_item_feature(item: dict[str, Any]) -> tuple[str, str, str]:
    """Return (feature_id, label, sublabel) for a scanned QQNT media item."""
    size = item.get("total_size", item.get("size", 0))
    if item.get("media_type") == "video":
        if not item.get("is_video_file", True):
            return ("feat:video_thumb_cache", "视频封面缓存（无原视频）", "仅本地封面缩略图，可安全清理")
        if size >= 10 * 1024 * 1024:
            return ("feat:video_large", "大视频 (.mp4 ≥10 MB)", "高占用真实视频，优先整理")
        return ("feat:video_short", "真实短视频 (.mp4 <10 MB)", "已下载到本地的真实短视频")

    ext = (item.get("ext") or "").lower()
    cat = item.get("category") or ""
    if cat == "Emoji" or ext in (".gif", ".webp"):
        if size >= 500 * 1024:
            return ("feat:gif_large", "大体积动图 / 表情 (≥500 KB)", "占空间的 GIF / WEBP / 大表情")
        return ("feat:gif_emoji", "表情包 / 小动图", "常规 GIF / WEBP / 表情缓存")

    w, h, device = read_image_info(Path(item["path"]))
    if device:
        clean_dev = " ".join(device.split())[:32]
        return (f"exif:{clean_dev}", f"设备 · {clean_dev}", "EXIF 相机/手机实拍照片")

    if w > 0 and h > 0:
        ratio_h = h / w
        ratio_w = w / h
        if max(w, h) <= 520 and 0.65 <= ratio_h <= 1.55:
            return ("feat:gif_emoji", "表情包 / 小动图", "小尺寸方形图与表情")
        if ratio_h >= 2.55 or ratio_w >= 3.2:
            return ("feat:long_screenshot", "超长截屏 / 拼接图", "聊天记录长图与网页长截图")
        if (w, h) in DESKTOP_RES or (ext == ".png" and w >= 1000 and 1.25 <= ratio_w <= 2.4):
            return ("feat:desktop_screenshot", "电脑桌面截图", "标准桌面分辨率 / 横屏 PNG 截图")
        if ext == ".png" and w >= 540 and 1.65 <= ratio_h < 2.55:
            return ("feat:phone_screenshot", "手机截屏", "竖屏手机截图")
        if size >= 2 * 1024 * 1024 or max(w, h) >= 2000:
            return ("feat:hd_photo", "高清大图 / 摄影原片", "分辨率 ≥2000px 或单张 ≥2 MB")

    if size >= 2 * 1024 * 1024:
        return ("feat:hd_photo", "高清大图 / 摄影原片", "单张 ≥2 MB 的高体积图片")

    return ("feat:chat_compressed", "常规聊天压缩图", "普通尺寸聊天转发图片")


def build_feature_groups(
    items: list[dict[str, Any]],
    progress_cb: Any | None = None,
) -> list[dict[str, Any]]:
    """Classify all items and attach feature_id in-place, returning sorted feature groups."""
    groups: dict[str, dict[str, Any]] = {}
    total = len(items)
    for idx, it in enumerate(items, start=1):
        fid = it.get("feature_id")
        if not fid:
            fid, label, sublabel = classify_item_feature(it)
            it["feature_id"] = fid
            it["feature_label"] = label
        else:
            label = it.get("feature_label", fid)
            sublabel = ""

        g = groups.get(fid)
        if not g:
            g = {
                "feature_id": fid,
                "label": label,
                "sublabel": sublabel,
                "is_exif": fid.startswith("exif:"),
                "count": 0,
                "image_count": 0,
                "video_count": 0,
                "total_bytes": 0,
            }
            groups[fid] = g

        g["count"] += 1
        if it.get("media_type") == "video":
            g["video_count"] += 1
        else:
            g["image_count"] += 1
        g["total_bytes"] += it.get("total_size", it.get("size", 0))

        if progress_cb and (idx % 120 == 0 or idx == total):
            progress_cb(idx, total)

    result = list(groups.values())
    result.sort(key=lambda x: x["total_bytes"], reverse=True)
    return result
