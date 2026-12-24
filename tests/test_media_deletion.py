import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import ProxyHandler, Request, build_opener

import app
from backend.media_stream import preview_reader


class MediaDeletionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        data = patch("app.DATA_DIR", root / "data")
        data.start()
        self.addCleanup(data.stop)
        wx = root / "xwechat_files" / "wxid_test"
        folder = wx / "msg/video/2026-12"
        folder.mkdir(parents=True)
        self.path = folder / "movie.mp4"
        with self.path.open("wb") as f:
            f.write(b"sample")
            f.truncate(16 * 1024 * 1024)
        self.server, self.state = app.create_server(port=0)
        self.addCleanup(self.server.server_close)
        self.state.scan(str(wx))
        self.item = self.state.items[0]
        self.account = self.state.account_dir
        self.trash = self.state.trash_vault
        self.base = f"http://127.0.0.1:{self.server.server_port}/api/"
        self.client = build_opener(ProxyHandler({}))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)

    def post(self, endpoint, **body):
        request = Request(self.base + endpoint, data=json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        with self.client.open(request, timeout=5) as response:
            return json.load(response)

    def test_playing_video_recycle_and_trash_preview_delete(self):
        request = Request(self.base + "media?id=" + self.item["id"], headers={"Range": "bytes=1-"})
        with self.client.open(request, timeout=5) as stream:
            self.assertEqual(stream.status, 206)
            self.assertEqual(stream.read(5), b"ample")
            result = self.post("delete", item_ids=[self.item["id"]])
            self.assertEqual(result["removed_ids"], [self.item["id"]])
            self.assertFalse(self.path.exists())
        entry, = self.trash.list_entries(self.account)
        url = self.base + "trash/media?variant=ori&id=" + entry["trash_id"]
        with self.client.open(url, timeout=5) as stream:
            self.assertEqual(stream.status, 200)
            self.assertEqual(stream.read(6), b"sample")
            result = self.post("trash/delete", trash_ids=[entry["trash_id"]])
            self.assertEqual(result["deleted_count"], 1)
            self.assertFalse(Path(entry["trash_path"]).exists())

    def test_permanent_delete_releases_all_target_readers_only(self):
        other = self.path.with_name("other.mp4")
        other.write_bytes(b"keep")
        with preview_reader(self.path) as first, preview_reader(self.path) as second, preview_reader(other) as keep:
            result = self.post("delete", item_ids=[self.item["id"], "stale"], permanent=True)
            self.assertEqual(result["missing_count"], 1)
            self.assertEqual(result["removed_ids"], [self.item["id"]])
            self.assertTrue(first.closed and second.closed)
            self.assertFalse(self.path.exists())
            self.assertEqual(keep.read(), b"keep")

    @unittest.skipUnless(os.name == "nt", "Windows file sharing semantics")
    def test_external_lock_failure_and_retry_after_unlock(self):
        thumb = self.path.with_name("movie_thumb.jpg")
        thumb.write_bytes(b"thumb")
        self.state.scan(self.account)
        self.item = self.state.item_by_id[self.item["id"]]
        self.assertEqual(len(self.item["linked_thumbs"]), 1)
        with self.path.open("rb"):
            for permanent in (True, False):
                result = self.post("delete", item_ids=[self.item["id"]], permanent=permanent)
                self.assertFalse(result["removed_ids"])
                self.assertIn("WinError 32", result["errors"][0]["reason"])
                self.assertEqual(result["dislikes_added"], 0)
                self.assertTrue(self.path.exists())
                self.assertTrue(thumb.exists())
                self.assertEqual(result["freed_bytes"], 0)
        self.post("delete", item_ids=[self.item["id"]])
        entry, = self.trash.list_entries(self.account)
        path = Path(entry["trash_path"])
        with path.open("rb"):
            result = self.post("trash/delete", all=True)
            self.assertEqual(result["trash_count"], 1)
            self.assertEqual(result["deleted_count"], 0)
            self.assertEqual(result["freed_bytes"], 0)
            self.assertTrue(result["errors"])
            self.assertTrue(path.is_file())
        result = self.post("trash/delete", all=True)
        self.assertEqual(result["deleted_count"], 1)
        self.assertEqual(result["trash_count"], 0)
        self.assertFalse(path.exists())
