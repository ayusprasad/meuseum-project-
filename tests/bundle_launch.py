"""Windows host checks. Only 'docker compose config' runs outside the mock launcher."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "MuseumGuide_Docker_Bundle"
FAKE_SETTINGS = """HOST_PORT=19071
MYSQL_ROOT_PASSWORD=fixture_root
MYSQL_DB=museum_logs
MYSQL_USER=museum_app
MYSQL_PASSWORD=fixture_app
MYSQL_SESSION_SALT=fixture_salt
MYSQL_READONLY_PASSWORD=fixture_readonly
VECTOR_DB_PASSWORD=fixture_vector
VECTOR_DB_ADMIN_PASSWORD=fixture_admin
MUSEUM_NAME="My test museum"
MAX_CONCURRENT_LLM=3
"""


class BundleLaunch(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="museum bundle ")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.bundle = self.root / BUNDLE.name
        for path in [".env.docker.example", "compose.yaml", "compose.lan.yaml", "scripts/install_and_run.ps1",
                     "fixes/start.ps1", "docker/isolation-image.txt", "docker/ollama.Dockerfile",
                     "scripts/scan_placeholders.ps1", "retrieval-rs/src/main.rs", "retrieval-rs/Dockerfile"]:
            target = self.bundle / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(BUNDLE / path, target)
        for path in (BUNDLE / "scripts").glob("*environment.ps1"):
            shutil.copyfile(path, self.bundle / "scripts" / path.name)
        (self.bundle / "knowledge").mkdir()
        self.env = self.bundle / ".env.docker"
        (self.root / "scripts").mkdir()
        script = self.root / "scripts/museum_launcher.py"
        shutil.copyfile(ROOT / "scripts/museum_launcher.py", script)
        spec = importlib.util.spec_from_file_location("launcher", script)
        self.launch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.launch)
        # Keep Compose from consulting any local deployment context or secrets.
        keep = {"SYSTEMROOT", "TEMP", "TMP", "PATH", "PATHEXT", "USERPROFILE", "APPDATA",
                "PROGRAMDATA", "LOCALAPPDATA", "COMSPEC", "WINDIR", "PROGRAMFILES", "HOME"}
        self.public = {key: value for key, value in os.environ.items() if key.upper() in keep}
        self.public["DOCKER_HOST"] = "tcp://127.0.0.1:1"

    def render(self, *extra):
        command = ["docker", "compose"]
        if (self.bundle / ".env.docker.defaults").is_file():
            command.extend(["--env-file", ".env.docker.defaults"])
        command += ["--env-file", ".env.docker", "-p", "museum_fixture", "-f", "compose.yaml",
                    *extra, "--profile", "init", "config", "--format", "json"]
        result = subprocess.run(command, capture_output=True, cwd=self.bundle, env=self.public, timeout=20)
        self.assertEqual(result.returncode, 0, "Compose could not render synthetic settings")
        return json.loads(result.stdout)["services"]

    def test_preserve_legacy_ports_models_and_readonly_init(self):
        self.env.write_text(FAKE_SETTINGS + "LLM_MODEL=example:3b\n")
        with patch.dict(os.environ, self.public, clear=True):
            self.launch.settings()
        services = self.render()
        self.assertEqual(services["app"]["ports"][0]["published"], "19071")
        self.assertEqual(services["models"]["environment"]["LLM_MODEL"], "example:3b")
        self.assertEqual(services["readonly_init"]["environment"]["MYSQL_ROOT_PASSWORD"], "fixture_root")
        self.assertEqual(services["readonly_init"]["environment"]["MYSQL_READONLY_PASSWORD"], "fixture_readonly")
        self.assertEqual(services["app"]["environment"]["MUSEUM_NAME"], "My test museum")
        self.assertEqual(services["app"]["environment"]["MAX_CONCURRENT_LLM"], "3")

    def assert_scoped(self, services):
        app = services["app"]["environment"]
        search = services["retrieval"]["environment"]
        self.assertFalse("MYSQL_ROOT_PASSWORD" in app)
        self.assertFalse("VECTOR_DB_ADMIN_PASSWORD" in app)
        self.assertTrue(bool(app.get("MUSEUM_RAG_TOKEN")))
        self.assertTrue(app["MUSEUM_RAG_TOKEN"] == search.get("MUSEUM_RAG_TOKEN"))
        for name, service in services.items():
            env = service.get("environment", {})
            if name not in {"retrieval", "app"}:
                self.assertFalse("MUSEUM_RAG_TOKEN" in env)
            if name not in {"readonly_init", "db"}:
                self.assertFalse("MYSQL_ROOT_PASSWORD" in env)
            if name != "postgres":
                self.assertFalse("POSTGRES_PASSWORD" in env)
        self.assertFalse("MYSQL_PASSWORD" in services["readonly_init"]["environment"])
        self.assertFalse("MYSQL_SESSION_SALT" in services["db"]["environment"])
        self.assertFalse("VECTOR_DB_PASSWORD" in services["db"]["environment"])

    def test_existing_legacy_and_explicit_tokens(self):
        stale = self.bundle / ".env.docker.app"
        stale.write_text("MYSQL_ROOT_PASSWORD=stale\nVECTOR_DB_ADMIN_PASSWORD=stale\n")
        stale_bytes = stale.read_bytes()
        for extra in ("", "MUSEUM_RAG_TOKEN=" + "q" * 64 + "\n"):
            self.env.write_text(FAKE_SETTINGS + extra)
            original = self.env.read_bytes()
            with patch.dict(os.environ, self.public, clear=True):
                self.launch.settings()
                before = self.render()
                self.launch.settings()
            after = self.render()
            self.assert_scoped(after)
            self.assertTrue(before == after)
            if extra:
                self.assertTrue(after["app"]["environment"]["MUSEUM_RAG_TOKEN"] == "q" * 64)
            self.assertTrue(self.env.read_bytes() == original and stale.read_bytes() == stale_bytes)

    def test_fresh_install_generates_credentials_and_keeps_them(self):
        with patch.dict(os.environ, self.public, clear=True), patch.object(self.launch, "run", return_value=""):
            self.launch.settings()
            original = self.env.read_bytes()
            self.launch.settings()
        self.assertTrue(original == self.env.read_bytes())
        services = self.render()
        self.assert_scoped(services)
        values = [services[service]["environment"][key] for service, key in (
            ("db", "MYSQL_ROOT_PASSWORD"), ("app", "MYSQL_PASSWORD"), ("app", "MYSQL_READONLY_PASSWORD"),
            ("app", "MUSEUM_RAG_TOKEN"), ("postgres", "POSTGRES_PASSWORD"), ("retrieval", "VECTOR_DB_PASSWORD"))]
        self.assertTrue(all(len(v) == 64 for v in values) and len(set(values)) == len(values))

    def test_launcher_builds_retrieval_and_refreshes_changed_sources(self):
        with patch.object(self.launch, "image", return_value="cached"), patch.object(self.launch, "compose") as compose:
            self.launch.ensure_images()
            compose.assert_any_call("build", "retrieval")
            compose.reset_mock()
            self.launch.ensure_images()
            compose.assert_not_called()
            source = self.bundle / "retrieval-rs/src/main.rs"
            source.write_text(source.read_text(encoding="utf-8") + "\n", encoding="utf-8")
            self.launch.ensure_images()
            compose.assert_called_once_with("build", "retrieval")


if __name__ == "__main__":
    unittest.main()
