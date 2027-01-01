from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from owlnomanssky import gallery, save_manager


class SavesAndGalleryTests(unittest.TestCase):
    def test_save_backup_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            save_dir = Path(td) / "st_12345"
            save_dir.mkdir()
            sf = save_dir / "save.hg"
            sf.write_bytes(b"original-save")
            bak_dir = Path(td) / "backups"

            loc = save_manager.SaveLocation("Steam (12345)", "steam", save_dir, 1, sf.stat().st_size, sf.stat().st_mtime)
            bk = save_manager.backup_saves(loc, backup_dir=bak_dir)
            self.assertTrue(bk.is_file())
            self.assertEqual(len(save_manager.list_save_backups(bak_dir)), 1)

            # Modify save, restore, verify original restored & pre_restore safety backup exists
            sf.write_bytes(b"modified-save")
            with mock.patch.object(save_manager, "ensure_game_closed"):
                safety = save_manager.restore_save_backup(bk, loc, backup_dir=bak_dir)
            self.assertTrue(safety.is_file())
            self.assertEqual(sf.read_bytes(), b"original-save")

    def test_gallery_scan_and_thumbnail(self) -> None:
        from PIL import Image

        with tempfile.TemporaryDirectory() as td:
            pics = Path(td) / "No Man's Sky"
            pics.mkdir()
            img_path = pics / "shot1.png"
            Image.new("RGB", (640, 360), (20, 40, 90)).save(img_path)

            entries = gallery.scan_gallery_photos([pics])
            self.assertEqual(len(entries), 1)
            thumb = gallery.get_or_create_thumbnail(entries[0], Path(td) / "cache", (160, 90))
            self.assertTrue(thumb.is_file())
            self.assertEqual(thumb.suffix, ".jpg")


if __name__ == "__main__":
    unittest.main()
