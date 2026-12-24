import contextlib
import csv
import io
import os
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from pclog import db, pclog


class PclogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        patcher = mock.patch.object(db, "DB_PATH", self.tmp / "data" / "jobs.db")
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_cli(self, *argv):
        """Run a command in-process. Returns (exit code, stdout, stderr)."""
        out, err, code = io.StringIO(), io.StringIO(), 0
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                pclog.main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, out.getvalue(), err.getvalue()

    def test_add_list_resolve(self):
        self.assertEqual(self.run_cli("add", "Dell", "No POST")[0], 0)
        self.assertIn("Dell", self.run_cli("list")[1])
        self.assertEqual(self.run_cli("resolve", "1")[0], 0)
        self.assertNotIn("Dell", self.run_cli("list")[1])
        self.assertIn("Dell", self.run_cli("list", "--all")[1])

    def test_brackets_are_shown_literally(self):
        code, out, _ = self.run_cli("add", "Dell [USB]", "bad [/dock]", "-n", "[red]")
        self.assertEqual(code, 0)
        self.assertIn("Dell [USB]", out)
        _, out, _ = self.run_cli("list")
        self.assertIn("Dell [USB]", out)
        self.assertIn("bad [/dock]", out)
        _, out, _ = self.run_cli("view", "1")
        self.assertIn("bad [/dock]", out)
        self.assertIn("[red]", out)

    def test_table_fits_80_columns(self):
        self.run_cli("add", "HP OfficeJet Pro 8130e", "No POST, stuck at BIOS screen")
        with mock.patch.dict("os.environ", {"COLUMNS": "80"}):
            _, out, _ = self.run_cli("list")
        self.assertIn(db.get_job(1)["created_at"], out)

    def test_resolving_keeps_intake_notes(self):
        self.run_cli("add", "Dell", "No POST", "-n", "Charger included")
        self.run_cli("resolve", "1", "-n", "Reseated RAM")
        self.assertEqual(
            db.get_job(1)["notes"], "Charger included\nResolution: Reseated RAM"
        )

    def test_resolving_without_notes_leaves_notes_alone(self):
        self.run_cli("add", "Dell", "No POST", "-n", "Charger included")
        self.run_cli("resolve", "1")
        self.assertEqual(db.get_job(1)["notes"], "Charger included")

    def test_resolving_job_that_had_no_notes(self):
        self.run_cli("add", "Dell", "No POST")
        self.run_cli("resolve", "1", "-n", "Reseated RAM")
        self.assertEqual(db.get_job(1)["notes"], "Resolution: Reseated RAM")

    def test_missing_or_already_resolved_job_fails(self):
        self.assertEqual(self.run_cli("view", "9")[0], 1)
        self.run_cli("add", "Dell", "No POST")
        self.run_cli("resolve", "1")
        code, _, err = self.run_cli("resolve", "1")
        self.assertEqual(code, 1)
        self.assertIn("already resolved", err)

    def test_blank_device_or_issue_rejected(self):
        self.assertEqual(self.run_cli("add", " ", "No POST")[0], 2)
        self.assertEqual(self.run_cli("add", "Dell", "")[0], 2)

    def test_export_opens_in_excel_with_greek_text(self):
        self.run_cli("add", "Εκτυπωτής", "Δεν τυπώνει")
        path = self.tmp / "jobs.csv"
        self.assertEqual(self.run_cli("export", str(path))[0], 0)
        self.assertTrue(path.read_bytes().startswith(b"\xef\xbb\xbf"))
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["device"], "Εκτυπωτής")

    def test_export_expands_home(self):
        self.run_cli("add", "Dell", "No POST")
        env = {"HOME": str(self.tmp), "USERPROFILE": str(self.tmp)}
        with mock.patch.dict("os.environ", env):
            self.assertEqual(self.run_cli("export", "~/jobs.csv")[0], 0)
        self.assertTrue((self.tmp / "jobs.csv").exists())

    def test_export_to_bad_path_is_a_clean_error(self):
        self.run_cli("add", "Dell", "No POST")
        code, _, err = self.run_cli("export", str(self.tmp / "missing" / "jobs.csv"))
        self.assertEqual(code, 1)
        self.assertIn("missing", err.replace("\n", ""))

    def test_connections_are_closed(self):
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            db.init_db()
            with db.get_connection() as conn:
                pass
        with self.assertRaises(db.sqlite3.ProgrammingError):
            conn.execute("SELECT 1")

    def test_output_survives_legacy_code_page(self):
        script = (
            "import sys; from pathlib import Path; from pclog import db, pclog;"
            "db.DB_PATH = Path(sys.argv[1]);"
            "pclog.main(['add', 'Dell', 'No POST']); pclog.main(['list'])"
        )
        result = subprocess.run(
            [sys.executable, "-X", "utf8=0", "-c", script, str(self.tmp / "jobs.db")],
            env={**os.environ, "PYTHONIOENCODING": "cp1253"},
            cwd=Path(__file__).parent.parent,
            capture_output=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"Dell", result.stdout)


if __name__ == "__main__":
    unittest.main()
