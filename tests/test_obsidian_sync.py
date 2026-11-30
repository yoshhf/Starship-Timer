"""Unit test untuk modul obsidian_sync menggunakan direktori sementara."""

import datetime
import pathlib
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "src"))

import config_manager
import obsidian_sync


class TestObsidianSync(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.mkdtemp(prefix="starship_test_")
        self._tmp_path = pathlib.Path(self._tmp)

        self._orig_config_dir = config_manager.CONFIG_DIR
        self._orig_db_path = config_manager.DB_PATH
        self._orig_db = config_manager._DB

        if config_manager._DB is not None:
            config_manager._DB.close()
        config_manager._DB = None
        config_manager.CONFIG_DIR = self._tmp_path
        config_manager.DB_PATH = self._tmp_path / "starship.db"

        self._notes_dir = self._tmp_path / "Daily Notes"
        self._notes_dir.mkdir()

        config_manager.set_config({
            "obsidian_daily_notes_path": str(self._notes_dir),
            "obsidian_heading": "## ⏱️ Log Belajar",
            "log_format": "markdown_table",
            "date_format": "%Y-%m-%d",
        })

        today = datetime.datetime.now().strftime("%Y-%m-%d")
        self._note_path = self._notes_dir / f"{today}.md"

        self._session = {
            "session_id": "test-sid-001",
            "start_time_display": "08:00",
            "end_time_display": "08:25",
            "topic": "Belajar Python",
            "category": "#coding",
            "duration_min": 25,
            "note": "Mempelajari fungsi",
        }

    def tearDown(self):
        if config_manager._DB is not None:
            config_manager._DB.close()
        config_manager._DB = self._orig_db
        config_manager.CONFIG_DIR = self._orig_config_dir
        config_manager.DB_PATH = self._orig_db_path
        shutil.rmtree(self._tmp, ignore_errors=True)

    def test_creates_new_file_with_heading_and_row(self):
        result = obsidian_sync.append_session(self._session)
        self.assertTrue(result)
        self.assertTrue(self._note_path.exists())
        content = self._note_path.read_text(encoding="utf-8")
        self.assertIn("## ⏱️ Log Belajar", content)
        self.assertIn("| 08:00 - 08:25 | Belajar Python | #coding | 25 m | Mempelajari fungsi |", content)

    def test_preserves_existing_content_before_heading(self):
        pre = "# Intro\n\nSome existing content.\n\n"
        self._note_path.write_text(pre, encoding="utf-8")
        obsidian_sync.append_session(self._session)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertTrue(content.startswith(pre))
        self.assertIn("## ⏱️ Log Belajar", content)

    def test_appends_to_existing_table(self):
        existing = (
            "# Daily\n\n"
            "## ⏱️ Log Belajar\n"
            "| Waktu | Topik / Tugas | Kategori | Durasi | Catatan |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 07:00 - 07:25 | Existing | #coding | 25 m | old |  <!-- sid:old-id -->\n"
        )
        self._note_path.write_text(existing, encoding="utf-8")
        obsidian_sync.append_session(self._session)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertIn("07:00 - 07:25", content)
        self.assertIn("08:00 - 08:25", content)

    def test_no_duplicate_on_second_sync(self):
        obsidian_sync.append_session(self._session)
        obsidian_sync.append_session(self._session)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertEqual(content.count("08:00 - 08:25"), 1)

    def test_missing_heading_adds_heading_and_row(self):
        self._note_path.write_text("# My Note\n\nSome text.\n", encoding="utf-8")
        result = obsidian_sync.append_session(self._session)
        self.assertTrue(result)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertIn("## ⏱️ Log Belajar", content)
        self.assertIn("08:00 - 08:25", content)

    def test_pipe_escape_in_topic(self):
        session = dict(self._session)
        session["session_id"] = "test-sid-002"
        session["topic"] = "Topic | with pipe"
        obsidian_sync.append_session(session)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertNotIn("| Topic | with pipe |", content)
        self.assertIn(r"Topic \| with pipe", content)

    def test_content_after_table_preserved(self):
        existing = (
            "## ⏱️ Log Belajar\n"
            "| Waktu | Topik / Tugas | Kategori | Durasi | Catatan |\n"
            "| :--- | :--- | :--- | :--- | :--- |\n"
            "| 07:00 - 07:25 | Existing | #coding | 25 m |  | <!-- sid:old -->\n"
            "\n"
            "## Other Heading\n"
            "Some other content.\n"
        )
        self._note_path.write_text(existing, encoding="utf-8")
        obsidian_sync.append_session(self._session)
        content = self._note_path.read_text(encoding="utf-8")
        self.assertIn("## Other Heading", content)
        self.assertIn("Some other content.", content)

    def test_returns_false_when_no_path_configured(self):
        config_manager.set_config({"obsidian_daily_notes_path": ""})
        result = obsidian_sync.append_session(self._session)
        self.assertFalse(result)


if __name__ == "__main__":
    unittest.main()
