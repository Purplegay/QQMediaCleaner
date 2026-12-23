import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from app import AppState, create_server
from backend.recommendations import RecommendationFeed


def seed_account(root, platform, count=14):
    folder = root / ("nt_qq/nt_data/Pic/Ori" if platform == "qq" else "msg/attach/chat/Img")
    folder.mkdir(parents=True)
    for i in range(count):
        Image.new("RGB", (48, 48), (i, 12 if platform == "qq" else 24, 81)).save(folder / f"{i}.png")
    state = AppState()
    state.scan(str(root))
    items = {int(Path(it["filename"]).stem): it for it in state.items}
    for i, it in items.items():
        # Favorites are perpendicular. Candidate 2 matches ONLY the other account.
        if i == 0:
            vector = np.eye(2)[int(platform == "wechat")]
        elif i == 1:
            vector = np.array([-1.0, 0.0])
        else:
            angle = (i - 2) / (count - 2) * np.pi / 2
            vector = np.array([np.sin(angle), np.cos(angle)])
            if platform == "wechat":
                vector = vector[::-1]
        state.ai_engine._embeddings[it["media_key"]] = vector
    state.ai_engine._save_cache_locked()
    state.set_favorites([items[0]["id"]], folder=platform)
    return items


class MixedRecommendationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        data = patch("app.DATA_DIR", root / "test-data")
        data.start()
        self.addCleanup(data.stop)
        self.qq = root / "Tencent Files/12345"
        self.wx = root / "xwechat_files/wxid_example"
        self.q = seed_account(self.qq, "qq")
        self.w = seed_account(self.wx, "wechat")
        self.server, self.main = create_server(port=0)
        self.main.scan(str(self.qq))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/"
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def api(self, path, body=None, **query):
        url = self.url + path + "?" + urllib.parse.urlencode(query)
        with self.opener.open(url, json.dumps(body).encode() if body is not None else None, timeout=5) as response:
            return response.read() if path == "media" else json.load(response)

    def mixed(self, **params):
        return self.api("ai/recommend", peer=str(self.wx), min_kb=0, **params)

    def test_smaller_source_remains_visible_in_ranked_feed(self):
        for large, small in [("qq", "wechat"), ("wechat", "qq")]:
            ranked = [(large, i, 90) for i in range(100)] + [(small, i, 70) for i in range(8)]
            mixed = RecommendationFeed._mix_sources(ranked)
            self.assertEqual(mixed[0], ranked[0])
            self.assertEqual({row[0] for row in mixed[:4]}, {large, small})
            self.assertGreaterEqual(sum(row[0] == small for row in mixed[:48]), 4)
            for source in (large, small):
                self.assertEqual([r for r in mixed if r[0] == source], [r for r in ranked if r[0] == source])

    def test_shared_preference_changes_rank_and_snapshot_stays_stable(self):
        solo = self.api("ai/recommend", min_kb=0)
        self.assertEqual(solo["seed_count"], 1)
        self.assertEqual({i["platform"] for i in solo["items"]}, {"qq"})
        mixed = self.mixed()
        self.assertEqual(mixed["seed_count"], 2)
        self.assertEqual(mixed["total"], 26)
        self.assertEqual({i["platform"] for i in mixed["items"]}, {"qq", "wechat"})
        for folder, expected in [("qq", self.w), ("wechat", self.q)]:
            top = self.mixed(fav_folder=folder)["items"][0]
            self.assertEqual(top["id"], expected[2]["id"])
        first = self.mixed(page_size=10)
        peer = next(i for i in first["items"] if i["platform"] == "wechat")
        self.api("dislike", {"origin": peer["origin"], "item_ids": [peer["id"]]})
        second = self.api("ai/recommend", snapshot=first["snapshot"], page_size=10, page=2)
        self.assertEqual(second["items"], mixed["items"][10:20])
        refreshed = self.mixed()
        self.assertEqual(refreshed["dislike_count"], 1)
        self.assertNotIn(peer["id"], [it["id"] for it in refreshed["items"]])
        self.assertFalse(self.main.dislikes)
        self.assertEqual(self.main.account_dir, str(self.qq))

    def test_separate_scoring_matches_each_account_without_changing_display(self):
        self.main.set_dislikes([self.q[4]["id"]])
        companion = AppState()
        companion.scan(str(self.wx))
        companion.set_favorites([self.w[5]["id"]], folder="wechat")
        local = self.api("ai/recommend", min_kb=0)
        separate = self.mixed(separate=1)
        self.assertTrue(separate["separate"])
        self.assertEqual({i["platform"] for i in separate["items"][:2]}, {"qq", "wechat"})
        stats = {s["platform"]: (s["seed_count"], s["dislike_count"])
                 for s in separate["sources"].values()}
        self.assertEqual(stats, {"qq": (1, 1), "wechat": (2, 0)})

        def scores(feed, platform):
            return [(i["id"], i["rec_score"]) for i in feed["items"] if i["platform"] == platform]

        self.assertEqual(scores(separate, "qq"), scores(local, "qq"))
        shared = self.mixed(separate=0)
        self.assertFalse(shared["separate"])
        self.assertEqual((shared["seed_count"], shared["dislike_count"]), (3, 1))
        self.assertNotEqual(scores(shared, "qq"), scores(local, "qq"))
        self.api("scan", {"account_dir": str(self.wx)})
        self.assertEqual(scores(separate, "wechat"), scores(self.api("ai/recommend", min_kb=0), "wechat"))

    def test_wechat_can_display_saved_qq_emoji_without_recommending_other_emoji(self):
        folder = self.qq / "nt_qq/nt_data/Emoji"
        folder.mkdir()
        for name in ("saved", "other"):
            (folder / (name + ".png")).write_bytes(Path(self.q[0]["path"]).read_bytes())
        self.main.scan(str(self.qq), include_emoji=True)
        saved = next(i for i in self.main.items if i["filename"] == "saved.png")
        self.main.set_favorites([saved["id"]])
        self.main.ai_engine._embeddings["other"] = np.array([1.0, 0.0])
        self.main.ai_engine._save_cache_locked()
        self.api("scan", {"account_dir": str(self.wx)})
        favs = self.api("items", only_fav=1, peer=str(self.qq))
        self.assertIn(saved["id"], favs["all_ids"])
        for enabled in (0, 1):
            result = self.api("ai/recommend", peer=str(self.qq), min_kb=0, peer_emoji=enabled)
            self.assertEqual(any(i["filename"] == "other.png" for i in result["items"]), bool(enabled))

    def test_same_media_in_both_libraries_keeps_two_owners(self):
        image = self.w[0]
        copy = self.qq / "nt_qq/nt_data/Pic/Ori" / (image["media_key"] + ".png")
        copy.write_bytes(Path(image["path"]).read_bytes())
        self.main.scan(str(self.qq))
        duplicate = next(i for i in self.main.items if i["path"] == str(copy))
        self.main.set_favorites([duplicate["id"]], folder="wechat")
        params = dict(peer=str(self.wx), only_fav=1, fav_folder="wechat")
        items = self.api("items", **params)["items"]
        self.assertEqual({it["platform"] for it in items}, {"qq", "wechat"})
        self.assertEqual({it["media_key"] for it in items}, {image["media_key"]})
        qq = next(it for it in items if it["platform"] == "qq")
        self.api("favorite", {"origin": qq["origin"], "item_ids": [qq["id"]], "favorite": False})
        remaining, = self.api("items", **params)["items"]
        self.assertEqual(remaining["platform"], "wechat")
        self.assertTrue(copy.exists())

    def test_merged_favorites_sort_filter_and_edit_in_original_library(self):
        peer = AppState()
        peer.scan(str(self.wx))
        for owner, rows in ((self.main, self.q), (peer, self.w)):
            owner.set_favorites([rows[i]["id"] for i in range(1, 12)], folder="shared")
        before = {p: p.read_bytes() for p in self.main.trash_vault.data_dir.glob("favorites_*.json")}
        self.assertEqual(len(before), 2)
        params = dict(only_fav=1, peer=str(self.wx), page_size=10, sort="time_asc")
        first = self.api("items", **params)
        self.assertEqual(first["total"], 24)
        self.assertEqual(len(first["sources"]), 2)
        rows = first["items"] + self.api("items", **params, page=2)["items"] + self.api("items", **params, page=3)["items"]
        self.assertEqual(len({i["id"] for i in rows}), 24)
        self.assertEqual([i["mtime"] for i in rows], sorted(i["mtime"] for i in rows))
        self.assertEqual(self.api("items", **params, fav_folder="shared")["total"], 22)
        self.assertEqual(self.api("items", **params, media_type="video")["total"], 0)
        self.assertEqual(self.api("items", only_fav=1)["total"], 12)
        self.assertEqual({p: p.read_bytes() for p in before}, before)
        item, = self.api("items", **params, fav_folder="wechat")["items"]
        self.assertEqual(item["platform"], "wechat")
        self.assertEqual(self.api("media", id=item["id"], origin=item["origin"], variant="thumb"),
                         Path(item["path"]).read_bytes())
        self.api("favorite", {"origin": item["origin"], "item_ids": [item["id"]], "favorite": False})
        self.assertEqual(self.api("items", **params)["total"], 23)
        self.assertEqual(self.main.summary()["favorite_count"], 12)
        self.assertEqual(peer.scan(str(self.wx))["favorite_count"], 11)

    def test_owner_routes_preview_favorite_trash_and_rejects_wrong_account(self):
        mixed = self.mixed()
        a, b = [it for it in mixed["items"] if it["platform"] == "wechat"][:2]
        token = a["origin"]
        self.assertEqual(self.api("media", origin=token, id=a["id"], variant="ori"), Path(a["path"]).read_bytes())
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.api("delete", {"origin": token, "item_ids": [self.q[2]["id"]]})
        self.assertEqual(error.exception.code, 409)
        self.assertTrue(Path(self.q[2]["path"]).exists())
        self.api("favorite", {"origin": token, "item_ids": [a["id"]]})
        self.api("delete", {"origin": token, "item_ids": [b["id"]]})
        self.assertEqual(len(self.main.favorites), 1)
        self.assertFalse(self.main.dislikes)
        self.assertTrue(Path(a["path"]).is_file())
        self.assertFalse(Path(b["path"]).exists())
        current = self.api("scan", {"account_dir": str(self.wx)})
        self.assertEqual(current["favorite_count"], 2)
        self.assertEqual(current["trash_summary"]["count"], 1)
        self.assertEqual(current["dislike_count"], 1)
        with self.assertRaises(urllib.error.HTTPError):
            self.api("dismiss", {"origin": token, "item_ids": [a["id"]]})
        self.assertFalse(self.main.dismissed)
