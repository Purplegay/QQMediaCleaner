import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import AppState
from backend.media_accounts import detect_accounts, scan_wechat_media


class MediaAccountsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        data = patch("app.DATA_DIR", self.root / "app-data")
        data.start()
        self.addCleanup(data.stop)
        self.wx = self.root / "xwechat_files" / "wxid_demo"
        self.old = self.root / "WeChat Files" / "old"
        self.qq = self.root / "Tencent Files" / "123456"
        for path in [
            self.qq / "nt_qq/nt_data/Pic/Ori/a.jpg",
            self.wx / "msg/video/2026-12/a.mp4",
            self.wx / "msg/video/2026-12/a_thumb.jpg",
            self.wx / "msg/video/2026-12/b_thumb.jpg",
            self.wx / "msg/attach/one/Img/photo.dat",
            self.wx / "msg/attach/one/Img/photo.jpg",
            self.wx / "msg/file/2026-12/photo.jpg",
            self.wx / "cache/2026-12/Message/user/Thumb/cache.jpg",
            self.wx / "cache/2026-12/WeAppIcon/icon.jpg",
            self.wx / "db_storage/unrelated.jpg",
            self.old / "FileStorage/MsgAttach/user/Image/old.png",
        ]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(str(path).encode())

    def test_auto_manual_and_multiple_accounts(self):
        with patch("backend.media_accounts.default_locations",
                   return_value=[self.qq.parent, self.wx.parent, self.old.parent, self.wx.parent]):
            self.assertEqual([a["platform"] for a in detect_accounts()], ["qq", "wechat", "wechat"])
        self.assertEqual(len(detect_accounts(self.root)), 3)
        self.assertEqual(detect_accounts(self.wx / "msg/video")[0]["account_dir"], str(self.wx))
        self.assertEqual(detect_accounts(self.qq / "nt_qq/nt_data")[0]["account_dir"], str(self.qq))
        self.assertEqual(detect_accounts(self.old.parent)[0]["version"], "3.x")
        self.assertEqual(scan_wechat_media(self.old)["stats"]["image_count"], 1)
        with self.assertRaises(ValueError):
            AppState().scan(str(self.root))

    def test_scoped_scan_and_incremental(self):
        s = AppState()
        summary = s.scan(str(self.wx.parent))
        self.assertEqual(summary["platform"], "wechat")
        self.assertEqual(summary["diagnostics"]["skipped_dat"], 1)
        self.assertEqual(summary["stats"]["item_count"], 4)
        self.assertEqual(s.summary(True)["stats"]["item_count"], 3)
        self.assertEqual(s.inspect_junk_caches()["targets"], [])
        with self.assertRaises(ValueError):
            s.clean_junk_caches(["log"])
        movie = next(i for i in s.items if i["is_video_file"])
        self.assertEqual(len(movie["linked_thumbs"]), 1)
        self.assertEqual(s.scan(str(self.wx), include_file_media=True)["stats"]["duplicate_count"], 0)
        self.assertEqual(len(s.items), 5)
        photo = self.wx / "msg/attach/one/Img/photo.jpg"
        photo.with_name("another.jpg").write_bytes(photo.read_bytes())
        self.assertEqual(s.incremental_sync_new_media(False)["added_count"], 1)
        self.assertEqual(s.incremental_sync_new_media(False)["added_count"], 0)
        self.assertEqual(s.analyze_duplicates()["group_count"], 1)

    def test_isolated_favorites_and_recoverable_trash(self):
        s = AppState()
        s.scan(str(self.qq))
        qq_id = s.items[0]["id"]
        s.set_favorites([qq_id], folder="QQ收藏")
        self.assertEqual(s.scan(str(self.wx))["favorite_count"], 0)
        self.assertNotIn(qq_id, s.item_by_id)
        self.assertNotIn("QQ收藏", s.fav_folders)
        movie = next(i for i in s.items if i["is_video_file"])
        s.delete_items([movie["id"]])
        self.assertFalse(Path(movie["path"]).exists())
        self.assertTrue((self.wx / "msg/attach/one/Img/photo.dat").is_file())
        self.assertEqual(s.scan(str(self.qq))["favorite_count"], 1)
        self.assertEqual(s.trash_vault.list_entries(s.account_dir), [])
        s.scan(str(self.wx))
        entry, = s.trash_vault.list_entries(s.account_dir)
        s.trash_vault.restore_entries(s.account_dir, [entry["trash_id"]])
        self.assertTrue(Path(movie["path"]).exists())
        self.assertTrue(Path(movie["thumb_path"]).exists())
