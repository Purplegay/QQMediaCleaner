from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from app import create_server
from backend.demo_generator import generate_demo_qqnt_dataset
from backend.qqnt_scanner import detect_qqnt_accounts, scan_qqnt_media
from backend.safe_cleaner import delete_media_files
from backend.source_resolver import SourceResolver, detect_image_mime


class TestQQMediaCleaner(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.demo_info = generate_demo_qqnt_dataset(self.tmpdir.name)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_scan_and_sqlite_source_resolution(self) -> None:
        accounts = detect_qqnt_accounts(self.tmpdir.name)
        self.assertEqual(len(accounts), 1)
        self.assertEqual(accounts[0]["uin"], "10001001" if False else "100010001")
        self.assertIn("nt_msg.db", accounts[0]["db_status"]["plaintext_dbs"])

        scan_res = scan_qqnt_media(self.demo_info["account_dir"], merge_thumbs=True)
        self.assertEqual(scan_res["stats"]["item_count"], 12)
        self.assertEqual(scan_res["stats"]["video_count"], 2)
        self.assertEqual(scan_res["stats"]["image_count"], 10)
        # Every demo item has 1 linked thumb
        self.assertTrue(all(len(it["linked_thumbs"]) == 1 for it in scan_res["items"]))

        nt_data = Path(scan_res["nt_data_dir"])
        resolver = SourceResolver(
            nt_data_dir=nt_data,
            nt_db_dir=Path(self.demo_info["nt_db_dir"]),
        )
        diag = resolver.load()
        self.assertGreaterEqual(diag["source_count"], 5)
        self.assertEqual(len(diag["warnings"]), 0)

        groups = resolver.attach_to_items(scan_res["items"])
        by_id = {g["source_id"]: g for g in groups}

        # Verify friend with remark + nickname + local extensionless avatar
        alice = by_id["friend:20001001"]
        self.assertEqual(alice["display_name"], "产品-小夏")
        self.assertEqual(alice["nickname"], "林小夏")
        self.assertEqual(alice["remark"], "产品-小夏")
        self.assertEqual(alice["item_count"], 3)
        self.assertTrue(Path(alice["avatar_path"]).is_file())
        self.assertEqual(detect_image_mime(Path(alice["avatar_path"])), "image/png")

        # Verify group with remark + group_name + local avatar
        grp1 = by_id["group:88001001"]
        self.assertEqual(grp1["type"], "group")
        self.assertEqual(grp1["display_name"], "核心研发群（置顶）")
        self.assertEqual(grp1["nickname"], "铁潮研发核心群")
        self.assertEqual(grp1["video_count"], 1)
        self.assertEqual(grp1["image_count"], 2)
        self.assertTrue(Path(grp1["avatar_path"]).is_file())

        # Verify unassigned fallback
        self.assertEqual(by_id["unassigned"]["item_count"], 1)

    def test_json_mapping_and_safe_boundary(self) -> None:
        scan_res = scan_qqnt_media(self.demo_info["account_dir"], merge_thumbs=True)
        unassigned_item = scan_res["items"][-1]

        mapping_file = Path(self.tmpdir.name) / "custom_map.json"
        mapping_file.write_text(
            json.dumps(
                {
                    "sources": [
                        {
                            "type": "friend",
                            "uin": "999888",
                            "nickname": "外部导入好友",
                            "remark": "重要客户",
                        }
                    ],
                    "media_links": [
                        {
                            "media_key": unassigned_item["media_key"],
                            "type": "friend",
                            "uin": "999888",
                        }
                    ],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        resolver = SourceResolver(
            nt_data_dir=Path(scan_res["nt_data_dir"]),
            mapping_json_path=mapping_file,
        )
        resolver.load()
        groups = resolver.attach_to_items(scan_res["items"])
        matched = [g for g in groups if g["source_id"] == "friend:999888"]
        self.assertEqual(len(matched), 1)
        self.assertEqual(matched[0]["display_name"], "重要客户")

        # Security boundary test: refuse deleting files outside nt_data
        outside_file = Path(self.tmpdir.name) / "outside.txt"
        outside_file.write_text("keep me", encoding="utf-8")
        res = delete_media_files(
            [str(outside_file)],
            allowed_root=scan_res["nt_data_dir"],
            permanent=True,
        )
        self.assertEqual(res["deleted_count"], 0)
        self.assertEqual(len(res["skipped"]), 1)
        self.assertTrue(outside_file.exists())

    def test_http_api_end_to_end(self) -> None:
        server, state = create_server("127.0.0.1", 0)
        port = server.server_address[1]
        base = f"http://127.0.0.1:{port}"
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()

        try:
            # 1. Scan demo dataset via API
            req = urllib.request.Request(
                f"{base}/api/scan",
                data=json.dumps({"account_dir": self.demo_info["account_dir"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req) as resp:
                summary = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(summary["stats"]["item_count"], 12)
            self.assertEqual(len(summary["groups"]), 6)  # 3 friends + 2 groups + 1 unassigned

            # 2. Filter items by group
            with urllib.request.urlopen(f"{base}/api/items?source_id=group:88001001&sort=size_desc") as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["total"], 3)
            self.assertEqual(data["items"][0]["media_type"], "video")
            target_item = data["items"][0]

            # 3. Verify avatar endpoint returns PNG
            with urllib.request.urlopen(f"{base}/api/avatar?source_id=group:88001001") as resp:
                self.assertEqual(resp.headers.get("Content-Type"), "image/png")
                self.assertTrue(resp.read(8).startswith(b"\x89PNG"))

            # 4. Verify media endpoint supports HTTP Range 206
            range_req = urllib.request.Request(
                f"{base}/api/media?id={target_item['id']}&variant=ori",
                headers={"Range": "bytes=0-15"},
            )
            with urllib.request.urlopen(range_req) as resp:
                self.assertEqual(resp.status, 206)
                chunk = resp.read()
                self.assertEqual(len(chunk), 16)

            # 5. Delete item (permanent inside temp sandbox) with linked thumbs
            del_req = urllib.request.Request(
                f"{base}/api/delete",
                data=json.dumps(
                    {"item_ids": [target_item["id"]], "include_thumbs": True, "permanent": True}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(del_req) as resp:
                del_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(del_res["deleted_count"], 2)  # ori + thumb
            self.assertFalse(Path(target_item["path"]).exists())
            self.assertEqual(del_res["state"]["stats"]["item_count"], 11)

            # 6. Batch folder MD5 reverse-match (even when saved files are renamed!) + custom group assign
            export_dir = Path(self.tmpdir.name) / "qq_saved_batch"
            export_dir.mkdir(exist_ok=True)
            sample_item = state.items[0]
            # Copy sample item with a completely different filename to prove content-MD5 matching works
            renamed_copy = export_dir / "saved_from_qq_group_01.png"
            renamed_copy.write_bytes(Path(sample_item["path"]).read_bytes())

            match_req = urllib.request.Request(
                f"{base}/api/match-folder",
                data=json.dumps({"folder_path": str(export_dir)}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(match_req) as resp:
                match_res = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(match_res["matched_count"], 1)
            self.assertIn(sample_item["id"], match_res["matched_ids"])

            assign_req = urllib.request.Request(
                f"{base}/api/assign-group",
                data=json.dumps(
                    {"item_ids": match_res["matched_ids"], "name": "广告清理群", "type": "group"}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(assign_req) as resp:
                assign_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(assign_res["updated"], len(match_res["matched_ids"]))
            self.assertTrue(
                any(g["display_name"] == "广告清理群" for g in assign_res["state"]["groups"])
            )

            # 7. Auto-dedup analysis: create an older duplicate copy in another month and verify keep_best
            dup_dir = Path(self.demo_info["account_dir"]) / "nt_qq" / "nt_data" / "Pic" / "2025-01" / "Ori"
            dup_dir.mkdir(parents=True, exist_ok=True)
            ori_sample = Path(sample_item["path"])
            dup_copy = dup_dir / ori_sample.name
            dup_copy.write_bytes(ori_sample.read_bytes())
            # Re-scan so the duplicate copy is indexed
            rescan_req = urllib.request.Request(
                f"{base}/api/scan",
                data=json.dumps({"account_dir": self.demo_info["account_dir"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(rescan_req) as resp:
                resp.read()
            with urllib.request.urlopen(f"{base}/api/duplicates?strategy=keep_best") as resp:
                dedup = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(dedup["group_count"], 1)
            self.assertEqual(dedup["redundant_count"], 1)
            self.assertGreater(dedup["redundant_bytes"], 0)

            # 8. Burst session clustering & junk cache inspection
            with urllib.request.urlopen(f"{base}/api/sessions?only_unassigned=0&min_count=1&gap_minutes=1440") as resp:
                sess = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(sess["total"], 1)
            self.assertGreaterEqual(sess["total_items"], 1)

            with urllib.request.urlopen(f"{base}/api/junk") as resp:
                junk = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(len(junk["targets"]), 2)

            # 9. Smart feature grouping
            with urllib.request.urlopen(f"{base}/api/features?sync=1") as resp:
                feat = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(feat["ready"])
            self.assertGreaterEqual(len(feat["features"]), 2)
            first_fid = feat["features"][0]["feature_id"]
            with urllib.request.urlopen(f"{base}/api/items?feature_id={first_fid}") as resp:
                f_items = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(f_items["total"], feat["features"][0]["count"])

            # 10. Favorite folders & protection: favorited item cannot be deleted when skip_favorites=True
            fav_target = state.items[0]
            fav_req = urllib.request.Request(
                f"{base}/api/favorite",
                data=json.dumps({"item_ids": [fav_target["id"]], "favorite": True, "folder": "人像写真"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(fav_req) as resp:
                fav_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(fav_res["favorite_count"], 1)
            self.assertEqual(fav_res["folder"], "人像写真")

            with urllib.request.urlopen(f"{base}/api/items?only_fav=1&fav_folder=%E4%BA%BA%E5%83%8F%E5%86%99%E7%9C%9F") as resp:
                only_fav_res = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(only_fav_res["total"], 1)

            prot_del_req = urllib.request.Request(
                f"{base}/api/delete",
                data=json.dumps(
                    {"item_ids": [fav_target["id"]], "permanent": True, "skip_favorites": True}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(prot_del_req) as resp:
                prot_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(prot_res["deleted_count"], 0)
            self.assertEqual(prot_res["skipped_favorites"], 1)
            self.assertTrue(Path(fav_target["path"]).exists())

            # 11. App built-in Trash Vault: move to trash -> preview -> restore -> auto-purge expired
            trash_target = next(it for it in state.items if it["media_key"] != fav_target["media_key"])
            orig_path = Path(trash_target["path"])
            to_trash_req = urllib.request.Request(
                f"{base}/api/delete",
                data=json.dumps({"item_ids": [trash_target["id"]], "permanent": False}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(to_trash_req) as resp:
                t_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(t_res["mode"], "app_trash")
            self.assertEqual(t_res["dislikes_added"], 1)
            self.assertIn(trash_target["media_key"], state.dislikes)
            self.assertFalse(orig_path.exists())

            with urllib.request.urlopen(f"{base}/api/trash") as resp:
                t_list = json.loads(resp.read().decode("utf-8"))
            self.assertGreaterEqual(len(t_list["entries"]), 1)
            tid = t_list["entries"][0]["trash_id"]

            # Restore back to original QQ path
            rest_req = urllib.request.Request(
                f"{base}/api/trash/restore",
                data=json.dumps({"trash_ids": [tid]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(rest_req) as resp:
                r_res = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(r_res["restored_count"], 1)
            self.assertTrue(orig_path.exists())
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
