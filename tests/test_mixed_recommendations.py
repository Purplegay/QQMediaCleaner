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
