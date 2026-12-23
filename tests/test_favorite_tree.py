import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import AppState


class FavoriteTreeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data_dir = patch("app.DATA_DIR", Path(tmp.name))
        data_dir.start()
        self.addCleanup(data_dir.stop)
        self.state = AppState()
        self.state.account_dir = tmp.name
        self.state.items = [
            dict(id=k, media_key=k, total_size=i, source_id="demo", mtime=i, media_type="image")
            for i, k in enumerate("abcd", 1)
        ]
        self.state.item_by_id = {it["id"]: it for it in self.state.items}
        self.state.set_favorites(["a", "b", "c"], folder="人像写真")
        self.state.set_favorites(["d"], folder="其他 / 风格")

    def query(self, folder, direct=False):
        return self.state.query_items({
            "only_fav": ["1"], "fav_folder": [folder], "fav_direct": [str(int(direct))]
        })["all_ids"]

    def test_nested_counts_filter_and_reload(self):
        s = self.state
        child = s.save_fav_subfolder("人像写真", "人物 / A", ["a", "b"])["folder"]
        leaf = s.save_fav_subfolder(child, "春季", ["a"])["folder"]
        s.fav_folders, s.favorites, s.fav_parents = s._load_favorites_locked()
        stats = {f["name"]: f for f in s._compute_fav_folder_stats_locked()}
        self.assertEqual(stats[leaf]["parent"], child)
        self.assertEqual(stats[child]["parent"], "人像写真")
        self.assertIsNone(stats["其他 / 风格"]["parent"])
        self.assertEqual(stats["人像写真"]["total_bytes"], 6)
        self.assertEqual(stats["人像写真"]["count"], 3)
        self.assertEqual(stats["人像写真"]["direct_count"], 1)
        self.assertEqual(sum(f["count"] for f in stats.values() if not f["parent"]), 4)
        self.assertEqual(self.query("人像写真"), ["c", "b", "a"])
        self.assertEqual(self.query("人像写真", direct=True), ["c"])
        self.assertEqual(self.query(child), ["b", "a"])
        self.assertEqual(self.query(leaf), ["a"])
        self.assertEqual(s.auto_classify_favorites()["protected_custom"], 3)

    def test_existing_flat_names_stay_independent(self):
        s = self.state
        fp = s._favorites_file(s.account_dir)
        fp.write_text(json.dumps({"items": {"a": "人像写真 / A", "b": "人像写真"}}), encoding="utf-8")
        s.fav_folders, s.favorites, s.fav_parents = s._load_favorites_locked()
        self.assertEqual(self.query("人像写真"), ["b"])
        with self.assertRaises(ValueError):
            s.save_fav_subfolder("人像写真", "A", ["b"])
        self.assertEqual(self.query("人像写真 / A"), ["a"])

    def test_stale_results_and_safe_delete(self):
        s = self.state
        child = s.save_fav_subfolder("人像写真", "人物", ["a"])["folder"]
        for ids in (["b", "a"], ["b", "missing"], ["d"], []):
            with self.assertRaises(ValueError):
                s.save_fav_subfolder("人像写真", "第二组", ids)
        self.assertEqual(self.query("人像写真", direct=True), ["c", "b"])
        with self.assertRaises(ValueError):
            s.manage_fav_folder("delete", "人像写真")
        s.manage_fav_folder("delete", child)
        self.assertEqual(self.query("人像写真", direct=True), ["c", "b", "a"])
        self.assertEqual(len(s.favorites), 4)
        self.assertNotIn(child, s.fav_parents)
