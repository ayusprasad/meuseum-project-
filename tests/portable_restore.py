"""Exercise the portable shell scripts on synthetic data in a disposable Linux container.

Run as root inside the test container. The scripts never receive a real volume.
"""

import hashlib
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tarfile
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parent / "backup"
if not SCRIPTS.is_dir():
    SCRIPTS = Path(__file__).resolve().parents[1] / "packaging/portable/backup"
APP = "restore-app-state.sh"
MODELS = "restore-ollama.sh"
PG = "pgvector-init/02-restore-pgvector.sh"


class Fixtures(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.backup = self.root / "backup"
        self.state = self.root / "state"
        self.models = self.root / "models"
        for directory in (self.backup, self.state, self.models):
            directory.mkdir()
        for script in SCRIPTS.rglob("*.sh"):
            target = self.backup / script.relative_to(SCRIPTS)
            target.parent.mkdir(exist_ok=True)
            source = script.read_text()
            for name in ("backup", "state", "models"):
                source = source.replace("/" + name, str(self.root / name))
            target.write_text(source)
        db = self.root / "seed.db"
        with sqlite3.connect(db) as connection:
            connection.execute("CREATE TABLE documents (title TEXT)")
            connection.execute("INSERT INTO documents VALUES ('fixture')")
        connection.close()
        self.seed = db.read_bytes()
        self.app = {".content-initialized": b"", "museum.db": self.seed, "storage/item": b"fixture"}
        self.blob = hashlib.sha256(b"test model").hexdigest()
        self.manifest = "manifests/registry/library/example/latest"
        self.assets = {
            self.manifest: json.dumps({"layers": [{"digest": "sha256:" + self.blob}]}).encode(),
            "blobs/sha256-" + self.blob: b"test model",
        }

    def checksum(self, path):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        (self.backup / "SHA256SUMS.txt").write_text(
            f"{digest}  backup\\{path.name} ({path.stat().st_size} bytes)\n"
        )

    def archive(self, name, entries):
        path = self.backup / name
        with tarfile.open(path, "w:gz" if name.endswith("gz") else "w") as archive:
            for entry, content in entries.items():
                header = tarfile.TarInfo("./" + entry)
                header.size = len(content)
                archive.addfile(header, io.BytesIO(content))
        self.checksum(path)
        return path

    def invoke(self, script, *, success=True):
        env = dict(os.environ, PATH=f"{self.root}:{os.environ['PATH']}",
                   POSTGRES_USER="owner", POSTGRES_DB="vectors")
        result = subprocess.run(
            ["sh", str(self.backup / script)], cwd=self.root, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=15,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout)

    def fake(self, name, body):
        command = self.root / name
        command.write_text("#!/bin/sh\nset -eu\n" + body + "\n")
        command.chmod(0o755)

    def pg_fixture(self):
        dump = self.backup / "pgvector_state.dump"
        dump.write_bytes(b"fixture dump")
        self.checksum(dump)
        self.fake("pg_restore", 'if [ "$1" = -l ]; then echo "100 TABLE public folder_chunks"; '
                  'else printf "%s\\n" "$@" > restore.args; fi')
        self.fake("psql", "cat > grants.sql")


class Compatibility(Fixtures):
    def test_first_start_and_repeat_preserve_site_edits(self):
        self.archive("app_state.tar.gz", self.app)
        self.invoke(APP)
        db = self.state / "museum.db"
        self.assertEqual(db.read_bytes(), self.seed)
        self.assertTrue((self.state / ".content-initialized").is_file())
        self.assertEqual(db.stat().st_uid, 10001)
        with sqlite3.connect(db) as connection:
            connection.execute("INSERT INTO documents VALUES ('site edit')")
        connection.close()
        edited = db.read_bytes()
        self.invoke(APP)
        self.assertEqual(db.read_bytes(), edited)

    def test_models_first_start_and_repeat_preserve_new_files(self):
        self.archive("ollama_models.tar", self.assets)
        self.invoke(MODELS)
        self.assertEqual((self.models / self.manifest).read_bytes(), self.assets[self.manifest])
        added = self.models / "blobs/other"
        added.write_bytes(b"local")
        self.invoke(MODELS)
        self.assertEqual(added.read_bytes(), b"local")

    def test_pg_restores_with_app_role(self):
        self.pg_fixture()
        self.invoke(PG)
        args = (self.root / "restore.args").read_text().splitlines()
        self.assertIn("--role=museum_app", args)
        self.assertIn("--exit-on-error", args)
        self.assertIn("TO museum_app", (self.root / "grants.sql").read_text())


class Catalogue(Fixtures):
    def test_existing_site_with_uncheckpointed_wal_is_untouched(self):
        db = self.state / "museum.db"
        (self.state / ".content-initialized").touch()
        with sqlite3.connect(db) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE local (id INTEGER)")
            connection.commit()
            wal = db.with_name("museum.db-wal")
            before = wal.read_bytes()
            self.invoke(APP)
            self.assertEqual(wal.read_bytes(), before)
            self.assertEqual(connection.execute("SELECT count(*) FROM local").fetchone(), (0,))
        connection.close()

    def test_unmarked_state_must_never_be_overwritten(self):
        self.archive("app_state.tar.gz", self.app)
        original = self.state / "museum.db"
        original.write_bytes(b"existing site data")
        self.invoke(APP, success=False)
        self.assertEqual(original.read_bytes(), b"existing site data")
        self.assertFalse((self.state / ".content-initialized").exists())

    def test_marker_without_db_is_not_an_empty_install(self):
        self.archive("app_state.tar.gz", self.app)
        (self.state / ".content-initialized").touch()
        self.invoke(APP, success=False)
        self.assertFalse((self.state / "museum.db").exists())

    def test_bad_archive_checksum_stops_before_publication(self):
        archive = self.archive("app_state.tar.gz", self.app)
        with archive.open("ab") as handle:
            handle.write(b"changed")
        self.invoke(APP, success=False)
        self.assertFalse((self.state / "museum.db").exists())

    def test_invalid_sqlite_never_publishes_seed_marker(self):
        self.archive("app_state.tar.gz", {**self.app, "museum.db": b"broken"})
        self.invoke(APP, success=False)
        self.assertFalse((self.state / ".content-initialized").exists())
        self.assertFalse((self.state / "museum.db").exists())

    def test_interrupted_publication_retries_without_recopied_data(self):
        self.archive("app_state.tar.gz", self.app)
        self.fake("touch", "exit 1")
        self.invoke(APP, success=False)
        db = self.state / "museum.db"
        self.assertEqual(db.read_bytes(), self.seed)
        inode = db.stat().st_ino
        self.assertFalse((self.state / ".content-initialized").exists())
        self.fake("touch", 'exec /usr/bin/touch "$@"')
        self.invoke(APP)
        self.assertTrue((self.state / ".content-initialized").is_file())
        self.assertEqual(db.stat().st_ino, inode)


class ModelRestore(Fixtures):
    def test_legacy_complete_install_does_not_require_archive(self):
        for relative, content in self.assets.items():
            dest = self.models / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(content)
        self.invoke(MODELS)
        self.assertEqual((self.models / self.manifest).read_bytes(), self.assets[self.manifest])

    def test_half_restored_legacy_volume_fails_with_original_files_intact(self):
        self.archive("ollama_models.tar", self.assets)
        manifest = self.models / self.manifest
        manifest.parent.mkdir(parents=True)
        manifest.write_bytes(self.assets[self.manifest])
        self.invoke(MODELS, success=False)
        self.assertEqual(manifest.read_bytes(), self.assets[self.manifest])
        self.assertFalse((self.models / "blobs").exists())

    def test_incomplete_model_not_published(self):
        self.archive("ollama_models.tar", {self.manifest: self.assets[self.manifest]})
        self.invoke(MODELS, success=False)
        self.assertFalse((self.models / "manifests").exists())

    def test_interrupted_publication_resumes_without_overwriting_custom_files(self):
        self.archive("ollama_models.tar", self.assets)
        self.fake("mv", 'if [ "$1" = "-n" ]; then exit 1; fi; exec /usr/bin/mv "$@"')
        self.invoke(MODELS, success=False)
        self.assertFalse((self.models / "manifests").exists())
        self.fake("mv", 'exec /usr/bin/mv "$@"')
        local = self.models / "blobs"
        local.mkdir()
        (local / "custom").write_bytes(b"local")
        self.invoke(MODELS, success=False)
        self.assertEqual((local / "custom").read_bytes(), b"local")
        self.assertFalse((self.models / ".museum-restore-v1/complete").exists())


class VectorRestore(Fixtures):
    def test_missing_dump_never_counts_as_success(self):
        self.invoke(PG, success=False)

    def test_changed_dump_is_rejected_before_import(self):
        self.pg_fixture()
        (self.backup / "pgvector_state.dump").write_bytes(b"corrupt")
        self.invoke(PG, success=False)
        self.assertFalse((self.root / "restore.args").exists())

    def test_list_failure_with_partial_output_cannot_begin_import(self):
        self.pg_fixture()
        self.fake("pg_restore", 'if [ "$1" = -l ]; then echo partial; exit 1; '
                  'else echo unexpected > restore.args; fi')
        self.invoke(PG, success=False)
        self.assertFalse((self.root / "restore.args").exists())

    def test_transaction_required_and_failed_import_never_grants_privileges(self):
        self.pg_fixture()
        self.fake("pg_restore", 'if [ "$1" = -l ]; then echo "100 TABLE public folder_chunks"; '
                  'else printf "%s\\n" "$@" > restore.args; exit 1; fi')
        self.invoke(PG, success=False)
        self.assertIn("--single-transaction", (self.root / "restore.args").read_text().splitlines())
        self.assertFalse((self.root / "grants.sql").exists())


if __name__ == "__main__":
    unittest.main()
