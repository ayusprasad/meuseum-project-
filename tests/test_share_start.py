"""Exercise the deployment entrypoint without credentials or network access."""
import importlib.util
import io
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

script = Path(__file__).resolve().parents[1] / "MuseumGuide_Docker_Bundle/docker/museum-start.py"
if not script.exists():
    script = Path("/glue/start.py")
spec = importlib.util.spec_from_file_location("share_start", script)
launch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launch)


class Launch(unittest.TestCase):
    def test_backend_sets_retrieval_secret(self):
        with TemporaryDirectory() as temp, patch.object(launch, "K", Path(temp)), \
                patch.dict(os.environ), patch.object(os, "execv") as execute:
            for name in launch.APP_KEYS + ["MUSEUM_RAG_TOKEN"]:
                (Path(temp) / name).write_text("fixture-" + name)
            launch.serve("backend")
            self.assertEqual(os.environ["MUSEUM_RAG_TOKEN"], "fixture-MUSEUM_RAG_TOKEN")
            self.assertIn("backend.app.main:app", execute.call_args.args[1])

    def test_worker_health_separate_from_document_errors(self):
        for worker, expected in (("ready", 0), ("warming", 1)):
            data = dict(status="ok", llm_state="warm",
                        readiness=dict(indexes="ready", knowledge=worker, knowledge_errors=1))
            with patch.object(launch.urllib.request, "urlopen", return_value=io.BytesIO(json.dumps(data).encode())), \
                    self.assertRaises(SystemExit) as result:
                launch.health()
            self.assertEqual(result.exception.code, expected)
