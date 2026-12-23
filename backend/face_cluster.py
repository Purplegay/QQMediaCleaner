from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

# Standard ArcFace 112x112 5-point reference landmarks (left eye, right eye, nose, left mouth, right mouth)
ARCFACE_DST = np.array(
    [
        [38.2946, 51.6963],
        [73.5318, 51.5014],
        [56.0252, 71.7366],
        [41.5493, 92.3655],
        [70.7299, 92.2041],
    ],
    dtype=np.float32,
)


def _nms(boxes: np.ndarray, scores: np.ndarray, iou_thresh: float = 0.4) -> list[int]:
    if len(boxes) == 0:
        return []
    x1, y1, x2, y2 = boxes[:, 0], boxes[:, 1], boxes[:, 2], boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = np.argsort(-scores)
    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break
        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])
        inter = np.maximum(0.0, xx2 - xx1) * np.maximum(0.0, yy2 - yy1)
        iou = inter / (areas[i] + areas[order[1:]] - inter + 1e-6)
        order = order[1:][iou <= iou_thresh]
    return keep


def _estimate_affine_inv_for_pil(src_pts: np.ndarray, dst_pts: np.ndarray) -> tuple[float, float, float, float, float, float]:
    """Solve 2D similarity transform mapping dst(112x112) -> src(orig image) for PIL.Image.transform(AFFINE).
    PIL AFFINE expects (a, b, c, d, e, f) such that src_x = a*dst_x + b*dst_y + c, src_y = d*dst_x + e*dst_y + f.
    """
    # Fit similarity transform from dst -> src directly via least squares:
    # [x, -y, 1, 0] * [s*cos, s*sin, tx, ty]^T = src_x
    # [y,  x, 0, 1] * [s*cos, s*sin, tx, ty]^T = src_y
    n = dst_pts.shape[0]
    A = np.zeros((2 * n, 4), dtype=np.float64)
    b = np.zeros((2 * n,), dtype=np.float64)
    for i in range(n):
        dx, dy = float(dst_pts[i, 0]), float(dst_pts[i, 1])
        sx, sy = float(src_pts[i, 0]), float(src_pts[i, 1])
        A[2 * i] = [dx, -dy, 1.0, 0.0]
        b[2 * i] = sx
        A[2 * i + 1] = [dy, dx, 0.0, 1.0]
        b[2 * i + 1] = sy
    params, *_ = np.linalg.lstsq(A, b, rcond=None)
    sc, ss, tx, ty = [float(v) for v in params]
    return (sc, -ss, tx, ss, sc, ty)


class LocalArcFaceEngine:
    """Lightweight offline SCRFD-500M + MobileFaceNet ArcFace (buffalo_sc) face clustering engine."""

    def __init__(self, model_dir: Path, data_dir: Path) -> None:
        self.model_dir = model_dir
        self.data_dir = data_dir
        self.lock = threading.RLock()
        self._det_sess = None
        self._rec_sess = None
        self._det_input = ""
        self._rec_input = ""
        self._anchor_cache: dict[tuple[int, int, int], np.ndarray] = {}

        # Per-account cache: media_key -> list of normalized float16(512,) face embeddings
        self._account_key = ""
        self._cache_path: Path | None = None
        self._face_cache: dict[str, list[np.ndarray]] = {}

    def is_model_ready(self) -> bool:
        return (
            (self.model_dir / "det_500m.onnx").is_file()
            and (self.model_dir / "w600k_mbf.onnx").is_file()
        )

    def _ensure_loaded(self) -> None:
        with self.lock:
            if self._det_sess is not None and self._rec_sess is not None:
                return
            if not self.is_model_ready():
                raise RuntimeError("内置 ArcFace 模型缺失，请运行 download_models.py 下载 buffalo_sc 模型")
            import onnxruntime as ort

            self._det_sess = ort.InferenceSession(
                str(self.model_dir / "det_500m.onnx"),
                providers=["CPUExecutionProvider"],
            )
            self._rec_sess = ort.InferenceSession(
                str(self.model_dir / "w600k_mbf.onnx"),
                providers=["CPUExecutionProvider"],
            )
            self._det_input = self._det_sess.get_inputs()[0].name
            self._rec_input = self._rec_sess.get_inputs()[0].name

    def bind_account(self, account_dir: str) -> None:
        if not account_dir:
            return
        key = hashlib.md5(account_dir.lower().encode("utf-8")).hexdigest()[:12]
        uin = Path(account_dir).name
        safe_uin = "".join(ch for ch in uin if ch.isalnum() or ch in ("_", "-")) or "account"
        cache_path = self.data_dir / f"face_embeddings_{safe_uin}_{key}.json"
        with self.lock:
            if self._account_key == key:
                return
            self._account_key = key
            self._cache_path = cache_path
            self._face_cache = {}
            if cache_path.is_file():
                try:
                    raw = json.loads(cache_path.read_text(encoding="utf-8"))
                    for mk, vec_list in raw.items():
                        self._face_cache[mk] = [np.array(v, dtype=np.float16) for v in vec_list]
                except Exception:
                    self._face_cache = {}

    def _save_cache_locked(self) -> None:
        if not self._cache_path:
            return
        self.data_dir.mkdir(parents=True, exist_ok=True)
        serializable = {
            mk: [v.astype(np.float32).round(4).tolist() for v in vecs]
            for mk, vecs in self._face_cache.items()
        }
        tmp = self._cache_path.with_suffix(".tmp.json")
        tmp.write_text(json.dumps(serializable), encoding="utf-8")
        tmp.replace(self._cache_path)

    def _get_anchors(self, height: int, width: int, stride: int) -> np.ndarray:
        key = (height, width, stride)
        if key not in self._anchor_cache:
            fh, fw = height // stride, width // stride
            yy, xx = np.mgrid[:fh, :fw]
            centers = np.stack([xx, yy], axis=-1).reshape(-1, 2).astype(np.float32) * stride
            # SCRFD uses 2 anchors per grid cell
            centers = np.repeat(centers, 2, axis=0)
            self._anchor_cache[key] = centers
        return self._anchor_cache[key]

    def extract_faces(self, image_path: Path, score_thresh: float = 0.45) -> list[np.ndarray]:
        """Detect faces with SCRFD-500M, align to 112x112, and return normalized 512-d ArcFace embeddings."""
        self._ensure_loaded()
        try:
            with Image.open(image_path) as im:
                im = im.convert("RGB")
                orig_w, orig_h = im.size
                if orig_w < 32 or orig_h < 32:
                    return []

                # Letterbox resize to 640x640
                in_size = 640
                scale = min(in_size / orig_w, in_size / orig_h)
                new_w, new_h = max(1, int(round(orig_w * scale))), max(1, int(round(orig_h * scale)))
                resized = im.resize((new_w, new_h), Image.Resampling.BILINEAR)
                canvas = Image.new("RGB", (in_size, in_size), (0, 0, 0))
                canvas.paste(resized, (0, 0))

                arr = np.asarray(canvas, dtype=np.float32)
                blob = ((arr - 127.5) / 128.0).transpose(2, 0, 1)[None, ...]

                outs = self._det_sess.run(None, {self._det_input: blob})
                strides = (8, 16, 32)
                all_boxes = []
                all_scores = []
                all_kps = []

                for idx, stride in enumerate(strides):
                    scores = outs[idx].reshape(-1)
                    bbox_preds = outs[idx + 3] * stride
                    kps_preds = outs[idx + 6] * stride
                    mask = scores >= score_thresh
                    if not np.any(mask):
                        continue
                    anchors = self._get_anchors(in_size, in_size, stride)[mask]
                    sc = scores[mask]
                    bp = bbox_preds[mask]
                    kp = kps_preds[mask]

                    x1 = (anchors[:, 0] - bp[:, 0]) / scale
                    y1 = (anchors[:, 1] - bp[:, 1]) / scale
                    x2 = (anchors[:, 0] + bp[:, 2]) / scale
                    y2 = (anchors[:, 1] + bp[:, 3]) / scale
                    boxes = np.stack([x1, y1, x2, y2], axis=1)

                    kps = np.empty((len(sc), 5, 2), dtype=np.float32)
                    for p in range(5):
                        kps[:, p, 0] = (anchors[:, 0] + kp[:, 2 * p]) / scale
                        kps[:, p, 1] = (anchors[:, 1] + kp[:, 2 * p + 1]) / scale

                    all_boxes.append(boxes)
                    all_scores.append(sc)
                    all_kps.append(kps)

                if not all_boxes:
                    return []

                boxes_cat = np.concatenate(all_boxes, axis=0)
                scores_cat = np.concatenate(all_scores, axis=0)
                kps_cat = np.concatenate(all_kps, axis=0)
                keep = _nms(boxes_cat, scores_cat, iou_thresh=0.4)[:6]

                embeds: list[np.ndarray] = []
                for ki in keep:
                    pts = kps_cat[ki]
                    affine = _estimate_affine_inv_for_pil(pts, ARCFACE_DST)
                    aligned = im.transform((112, 112), Image.Transform.AFFINE, affine, resample=Image.Resampling.BILINEAR)
                    f_arr = np.asarray(aligned, dtype=np.float32)
                    f_blob = ((f_arr - 127.5) / 127.5).transpose(2, 0, 1)[None, ...]
                    vec = self._rec_sess.run(None, {self._rec_input: f_blob})[0].reshape(-1).astype(np.float32)
                    norm = float(np.linalg.norm(vec)) + 1e-8
                    embeds.append((vec / norm).astype(np.float16))
                return embeds
        except Exception:
            return []

    def cluster_faces(
        self,
        account_dir: str,
        items: list[dict[str, Any]],
        threshold: float = 0.45,
        references: list[tuple[str, dict[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """Cluster images by ArcFace 512-d facial identity across outfits & backgrounds."""
        self.bind_account(account_dir)
        self._ensure_loaded()

        # Extract missing faces and update cache
        dirty = False
        face_records: list[tuple[dict[str, Any], np.ndarray]] = []
        seen_keys: set[str] = set()
        no_face_count = 0

        def faces(it: dict[str, Any]) -> list[np.ndarray]:
            nonlocal dirty
            mk = it["media_key"]
            with self.lock:
                cached = self._face_cache.get(mk)
            if cached is None:
                path = Path(it.get("path") or it.get("thumb_path") or "")
                cached = self.extract_faces(path) if path.is_file() and not it.get("is_video_file") else []
                with self.lock:
                    self._face_cache[mk] = cached
                dirty = True
            return cached

        # Only single-face images can identify an existing folder unambiguously.
        anchors = []
        anchor_keys = set()
        for folder, it in references or []:
            key = it.get("media_key")
            if not key or key in anchor_keys:
                continue
            anchor_keys.add(key)
            vectors = faces(it)
            if len(vectors) == 1:
                anchors.append((folder, it, vectors[0]))
        anchor_mat = np.stack([a[2] for a in anchors]).astype(np.float32) if anchors else None
        matches: dict[str, list[tuple[dict, int, float]]] = {}
        face_count = 0
        for it in items:
            mk = it.get("media_key", "")
            if not mk or mk in seen_keys or mk in anchor_keys:
                continue
            seen_keys.add(mk)
            cached = faces(it)
            face_count += len(cached)
            if not cached:
                no_face_count += 1
                continue
            if anchor_mat is not None and len(cached) == 1:
                scores = anchor_mat @ cached[0].astype(np.float32)
                hits = np.flatnonzero(scores >= threshold)
                if len({anchors[i][0] for i in hits}) == 1:
                    best = int(scores.argmax())
                    matches.setdefault(anchors[best][0], []).append((it, best, float(scores[best])))
                    continue
            # Keep unmatched faces separate: a similarity chain cannot join two saved folders.
            face_records.extend((it, vec) for vec in cached)

        if dirty:
            with self.lock:
                self._save_cache_locked()

        n = len(face_records)
        parent = list(range(n))

        def find(x: int) -> int:
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def union(a: int, b: int) -> None:
            ra, rb = find(a), find(b)
            if ra != rb:
                parent[rb] = ra

        if n >= 2:
            mat = np.stack([v for _it, v in face_records]).astype(np.float32)
            sims = mat @ mat.T
            rows, cols = np.where(sims >= threshold)
            for r, c in zip(rows.tolist(), cols.tolist()):
                if c > r:
                    union(r, c)

        raw_groups: dict[int, list[int]] = {}
        for idx in range(n):
            raw_groups.setdefault(find(idx), []).append(idx)

        clusters: list[dict[str, Any]] = []

        def preview(it: dict[str, Any]) -> dict[str, Any]:
            return {
                "id": it["id"], "media_key": it["media_key"], "filename": it["filename"],
                "media_type": it.get("media_type", "image"),
                "is_video_file": bool(it.get("is_video_file", False)),
                "has_thumb": bool(it.get("thumb_path")), "total_size": it.get("total_size", 0),
            }

        for folder, group in matches.items():
            _, best, _ = max(group, key=lambda match: match[2])
            clusters.append({
                "cluster_id": f"existing_{len(clusters)}",
                "existing_folder": folder,
                "suggested_name": folder,
                "ai_sub_label": "匹配已有子分类，仅加入新图",
                "reference_item": preview(anchors[best][1]),
                "count": len(group),
                "total_bytes": sum(it.get("total_size", 0) for it, _, _ in group),
                "item_ids": [it["id"] for it, _, _ in group],
                "preview_items": [preview(it) for it, _, _ in group],
            })

        ordered = sorted(raw_groups.values(), key=len, reverse=True)
        for ci, idxs in enumerate(ordered, start=1):
            # Deduplicate items within same person cluster
            uniq_items: list[dict[str, Any]] = []
            seen_iids: set[str] = set()
            for idx in idxs:
                it = face_records[idx][0]
                if it["id"] not in seen_iids:
                    seen_iids.add(it["id"])
                    uniq_items.append(it)
            if len(uniq_items) < 2 and len(ordered) > 12:
                continue
            total_bytes = sum(int(x.get("total_size", x.get("size", 0))) for x in uniq_items)
            clusters.append({
                "cluster_id": f"face_{ci}",
                "suggested_name": f"人物 #{ci}",
                "ai_sub_label": "ArcFace 人脸识别（跨服装匹配）",
                "count": len(uniq_items),
                "total_bytes": total_bytes,
                "item_ids": [x["id"] for x in uniq_items],
                "preview_items": [preview(it) for it in uniq_items[:6]],
            })

        return {
            "mode": "arcface",
            "indexed_count": len(seen_keys),
            "face_count": face_count,
            "reference_count": len(anchors),
            "matched_count": sum(len(group) for group in matches.values()),
            "no_face_count": no_face_count,
            "cluster_count": len(clusters),
            "clusters": clusters,
        }
