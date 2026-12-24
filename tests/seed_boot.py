"""Run inside the Linux app image. Exercise seed semantics without real volumes."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest


class Seed(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.state = self.root / "state"
        self.seed = self.root / "seed"
        for directory in (self.state, self.seed):
            directory.mkdir()
        (self.seed / "museum.db").write_bytes(b"fresh")
        # Execute the installed entrypoint, replacing only container paths and
        # the integrity-check/server commands, never the bootstrap logic.
        path = Path("/usr/local/bin/museum-entrypoint")
        self.script = path.read_text().replace("/opt/museum/content", str(self.seed)).replace("/state", str(self.state))
        binary = self.root / "python"
        binary.write_text('#!/bin/sh\nprintf "%s\\n" "$*"\n')
        binary.chmod(0o700)

    def run_seed(self):
        return subprocess.run(["sh", "-c", self.script], capture_output=True, text=True,
                              env={**os.environ, "PATH": f"{self.root}:{os.environ['PATH']}"}, timeout=10)

    def test_fresh_and_repeat_boot(self):
        result = self.run_seed()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("uvicorn backend.app.main:app", result.stdout)
        self.assertEqual((self.state / "museum.db").read_bytes(), b"fresh")
        (self.state / "museum.db").write_bytes(b"edited")
        self.assertEqual(self.run_seed().returncode, 0)
        self.assertEqual((self.state / "museum.db").read_bytes(), b"edited")

    def test_missing_marked_catalogue_is_not_replaced(self):
        (self.state / ".content-initialized").touch()
        self.assertNotEqual(self.run_seed().returncode, 0)
        self.assertFalse((self.state / "museum.db").exists())

    def test_unmarked_data_is_never_overwritten(self):
        db = self.state / "museum.db"
        db.write_bytes(b"existing")
        self.assertNotEqual(self.run_seed().returncode, 0)
        self.assertEqual(db.read_bytes(), b"existing")
        self.assertFalse((self.state / ".content-initialized").exists())

    def test_partial_seed_and_empty_database_do_not_start(self):
        (self.state / "images").mkdir()
        self.assertNotEqual(self.run_seed().returncode, 0)
        self.assertFalse((self.state / "museum.db").exists())
        (self.state / ".content-initialized").touch()
        (self.state / "museum.db").touch()
        self.assertNotEqual(self.run_seed().returncode, 0)

    def test_access_logs_do_not_capture_qr_links(self):
        self.assertIn("--no-access-log", self.run_seed().stdout)


if __name__ == "__main__":
    unittest.main()
