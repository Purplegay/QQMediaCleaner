from __future__ import annotations

import threading
import uuid
from collections import deque
from itertools import zip_longest
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .media_accounts import account_root, detect_accounts

if TYPE_CHECKING:
    from app import AppState


def sort_media(items, sort_by):
    field = "total_size" if sort_by in ("size_desc", "size_asc") else "mtime"
    items.sort(key=lambda item: item[field], reverse=sort_by not in ("time_asc", "size_asc"))


class RecommendationFeed:
    """Keep one companion account separate from the main browser and its workers."""

    def __init__(self, primary: AppState):
        self.primary = primary
        self.lock = threading.RLock()
        self.reset()

    def reset(self):
        self.peer: AppState | None = None
        self.origins = {uuid.uuid4().hex: self.primary}
        self.snapshots = {}

    def resolve(self, token: str) -> AppState:
        owner = self.origins.get(token)
        if not owner:
            raise ValueError("来源账号已切换，请刷新列表")
        return owner

    def _companion(self, directory: str) -> AppState:
        main = self.primary
        if main.is_demo or not main.account_dir:
            raise ValueError("请先选择本机账号")
        path = account_root(directory)
        if self.peer and self.peer.account_dir == str(path) and path.is_dir():
            return self.peer
        if not any(a["account_dir"] == str(path) and a["platform"] != main.platform
                   for a in detect_accounts(path)):
            raise ValueError("找不到另一平台的账号，请重新检测数据源")
        peer = type(main)()
        # WeChat always reports include_emoji=False. Saved QQ emoji must still resolve
        # in the combined favorites view. Candidate filtering uses the QQ preference.
        peer.scan(str(path), merge_thumbs=main.merge_thumbs, include_file_media=main.include_file_media,
                  include_emoji=main.platform == "wechat")
        if peer.platform == main.platform:
            raise ValueError("混源需要一个 QQ 和一个微信账号")
        if self.peer:
            self.origins.pop(self._token(self.peer))
            self.snapshots.clear()
        self.peer = peer
        self.origins[uuid.uuid4().hex] = peer
        return peer

    def _token(self, owner: AppState) -> str:
        return next(key for key, value in self.origins.items() if value is owner)

    @staticmethod
    def _mix_sources(ranked):
        # Keep the highest match first and preserve each source's own order.
        # Give both platforms a spot in the first four and avoid long one-source runs.
        queues = {}
        for index, row in enumerate(ranked):
            queues.setdefault(row[0], deque()).append((index, row))
        if len(queues) < 2:
            return ranked
        mixed = []
        previous, run = None, 0
        while queues:
            source = min(queues, key=lambda key: queues[key][0][0])
            if len(queues) > 1 and source == previous and (run >= 11 or len(mixed) == run == 3):
                source = next(key for key in queues if key != previous)
            mixed.append(queues[source].popleft()[1])
            if not queues[source]:
                del queues[source]
            run = run + 1 if source == previous else 1
            previous = source
        return mixed

    def _source_info(self, account):
        return {
            "platform": account.platform,
            "account": Path(account.account_dir).name,
            "primary": account is self.primary,
            "folders": account._compute_fav_folder_stats_locked(),
            "favorite_count": len(account.favorites),
        }

    def favorites(self, qs):
        # Keep both records even for identical media keys. Each has its own owner.
        with self.lock:
            peer = self._companion(qs["peer"][0])
            sources, items = {}, []
            for account in (self.primary, peer):
                token = self._token(account)
                with account.lock:
                    sources[token] = self._source_info(account)
                    found = account.query_items(qs, unpaged=True)
                for item in found["items"]:
                    item.update(origin=token, platform=account.platform)
                    items.append(item)
            sort_media(items, qs.get("sort", ["time_desc"])[0])
            page, size = found["page"], found["page_size"]
            start = (page - 1) * size
            return {
                "sources": sources, "total": len(items), "page": page, "page_size": size,
                "total_bytes": sum(i["total_size"] for i in items),
                "items": items[start:start + size],
                "all_ids": [i["id"] for i in items],
                "origins": {i["id"]: i["origin"] for i in items},
            }

    def _rank_separately(self, accounts, *args):
        # Scores are normalized per library. Interleave ranks, never compare percentages.
        sources, lists = {}, []
        for account in accounts:
            info, rows = self._rank([account], *args)
            token = self._token(account)
            source = info["sources"][token]
            source.update(seed_count=info["seed_count"], dislike_count=info["dislike_count"])
            sources[token] = source
            lists.append(rows)
        ranked = [row for pair in zip_longest(*lists) for row in pair if row is not None]
        seeds = sum(s["seed_count"] for s in sources.values())
        return {
            "sources": sources, "total": len(ranked), "seed_count": seeds,
            "dislike_count": sum(s["dislike_count"] for s in sources.values()),
            "cold_start": seeds == 0,
        }, ranked

    def _rank(self, accounts, folder, min_kb, seed, hide_thumbs, peer_emoji):
        candidates = []
        favorites, dislikes, excluded = set(), set(), set()
        sources = {}
        for account in accounts:
            with account.lock:
                origin = self._token(account)
                sources[origin] = dict(self._source_info(account), count=0)
                for item in account.items:
                    if account is self.peer and item.get("category") == "Emoji" and not peer_emoji:
                        continue
                    if hide_thumbs and item["media_type"] == "video" and not item.get("is_video_file", True):
                        continue
                    candidates.append(item)
                if folder == "all":
                    favorites.update(account.favorites)
                else:
                    scope = account._fav_scope_locked(folder)
                    favorites.update(k for k, f in account.favorites.items() if f in scope)
                dislikes.update(account.dislikes)
                excluded.update(account.favorites)
                excluded.update(account.dismissed)
        result = accounts[0].ai_engine.recommend(
            items=candidates, fav_keys=favorites, dislike_keys=dislikes, exclude_keys=excluded,
            min_kb=min_kb, seed=seed, page_size=max(1, len(candidates)), rank_only=True,
            companion=accounts[1].ai_engine if len(accounts) > 1 else None,
        )
        ranked = []
        for iid, score in result.pop("items"):
            owner = next((a for a in accounts if iid in a.item_by_id), None)
            if owner:
                token = self._token(owner)
                sources[token]["count"] += 1
                ranked.append((token, iid, score))
        result.update(sources=sources, total=len(ranked))
        return result, self._mix_sources(ranked) if len(accounts) > 1 else ranked

    def query(self, qs: dict[str, list[str]]) -> dict[str, Any]:
        def param(name, default=""):
            return qs.get(name, [default])[0]

        page = max(1, int(param("page", "1")))
        size = min(120, max(10, int(param("page_size", "48"))))
        snapshot = param("snapshot")
        with self.lock:
            if snapshot:
                if snapshot not in self.snapshots:
                    raise ValueError("推荐列表已更新，请点击换一批")
                info, ranked = self.snapshots[snapshot]
            else:
                accounts = [self.primary]
                if param("peer"):
                    accounts.append(self._companion(param("peer")))
                separate = param("separate", "0") == "1"
                rank = self._rank_separately if separate else self._rank
                info, ranked = rank(accounts, param("fav_folder", "all"),
                                    float(param("min_kb", "100")), max(0, int(param("seed", "0"))),
                                    param("hide_video_thumbs", "1") == "1", param("peer_emoji") == "1")
                info["separate"] = separate
                # Freeze ID order for scrolling even if feedback changes between pages.
                snapshot = uuid.uuid4().hex
                if len(self.snapshots) >= 4:
                    self.snapshots.pop(next(iter(self.snapshots)))
                self.snapshots[snapshot] = info, ranked

            items = []
            start = (page - 1) * size
            for token, iid, score in ranked[start:start + size]:
                owner = self.resolve(token)
                with owner.lock:
                    item = owner.item_by_id.get(iid)
                    if not item:
                        continue
                    key = item["media_key"]
                    if key in owner.favorites or key in owner.dislikes or key in owner.dismissed:
                        continue
                    group = owner.group_by_id.get(item.get("source_id"), {})
                    items.append(dict(item, origin=token, platform=owner.platform, rec_score=score,
                                      source_name=group.get("display_name", ""),
                                      has_thumb=bool(item.get("thumb_path")),
                                      is_video_file=bool(item.get("is_video_file", item["media_type"] == "video")),
                                      is_favorite=False, fav_folder=""))
            return dict(info, items=items, page=page, page_size=size, snapshot=snapshot)
