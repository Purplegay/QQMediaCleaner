import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from app import AppState


class FavoriteFaceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = patch("app.DATA_DIR", Path(tmp.name))
        data.start()
        self.addCleanup(data.stop)
        s = self.state = AppState()
        s.account_dir = tmp.name
        self.root = "人像写真"
        s.items = [
            dict(id=k, media_key=k, total_size=1, filename=k, media_type="image")
            for k in ["old", "new", "third", "sibling", "other", "group", "blank"]
        ]
        s.item_by_id = {it["id"]: it for it in s.items}
        s.set_favorites(["old", "new", "third", "sibling", "group", "blank"], folder=self.root)
        s.set_favorites(["other"], folder="其他")
        self.a = s.save_fav_subfolder(self.root, "甲 / A", ["old"])["folder"]
        self.b = s.save_fav_subfolder(self.root, "乙", ["sibling"])["folder"]
        engine = s.face_engine
        engine.bind_account(tmp.name)
        engine.is_model_ready = lambda: True
        engine._ensure_loaded = lambda: None
        x, y, z = np.eye(3, dtype=np.float32)
        self.faces = engine._face_cache
        self.faces.update(old=[x], new=[x], third=[z], sibling=[y],
                          other=[x], group=[x, y], blank=[])

    def analyze(self, folder=None, threshold=0.45):
        return self.state.favorite_subclusters(folder or self.root, "arcface", threshold)

    def test_existing_target_only_moves_new_images(self):
        s = self.state
        before = s.favorites.copy()
        res = self.analyze()
        self.assertEqual(s.favorites, before)
        self.assertEqual(res["reference_count"], 2)
        self.assertEqual(res["matched_count"], 1)
        matched, = [c for c in res["clusters"] if c.get("existing_folder")]
        self.assertEqual(matched["existing_folder"], self.a)
        self.assertEqual(matched["item_ids"], ["new"])
        self.assertEqual(matched["reference_item"]["id"], "old")
        self.assertFalse({"old", "other", "sibling"} & {i for c in res["clusters"] for i in c["item_ids"]})
        result = s.save_fav_subfolder(self.root, "", matched["item_ids"], existing_folder=self.a)
        self.assertEqual(result["changed"], 1)
        self.assertEqual(s.favorites, {**before, "new": self.a})
        self.assertEqual(s._load_favorites_locked()[1], s.favorites)
        self.assertEqual(self.analyze()["matched_count"], 0)
        self.assertEqual(self.analyze(self.a)["reference_count"], 0)

    def test_nested_reference_and_scope(self):
        s = self.state
        leaf = s.save_fav_subfolder(self.a, "夏季", ["old"])["folder"]
        self.assertEqual(self.analyze()["clusters"][0]["existing_folder"], self.a)
        for invalid in [leaf, "其他", "不存在"]:
            with self.assertRaises(ValueError):
                s.save_fav_subfolder(self.root, "", ["new"], existing_folder=invalid)
        s.save_fav_subfolder(self.root, "", ["new"], existing_folder=self.a)
        self.assertEqual(self.analyze(self.a)["clusters"][0]["existing_folder"], leaf)
        with self.assertRaises(ValueError):
            s.save_fav_subfolder(self.root, "", ["new", "third"], existing_folder=self.b)
        self.assertEqual(s.favorites["third"], self.root)

    def test_conflict_threshold_and_multi_face(self):
        self.faces["new"] = [np.array([0.5, 0, 0.866], dtype=np.float32)]
        self.assertEqual(self.analyze(threshold=0.55)["matched_count"], 0)
        self.assertEqual(self.analyze()["matched_count"], 1)
        self.faces["sibling"] = self.faces["old"]
        self.assertEqual(self.analyze()["matched_count"], 0)
        self.faces["sibling"] = self.faces["group"]
        self.assertEqual(self.analyze()["reference_count"], 1)
        self.assertEqual(self.analyze()["matched_count"], 1)

    def test_clip_keeps_only_direct_items(self):
        with patch.object(self.state.ai_engine, "cluster_favorites_subgroups", return_value={}) as clip:
            self.state.favorite_subclusters(self.root, "clip", 0.86)
            self.assertEqual({it["id"] for it in clip.call_args.args[0]}, {"new", "third", "group", "blank"})
