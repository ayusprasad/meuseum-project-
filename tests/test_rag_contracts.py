"""Freeze public method and path pairs from the deployed overlay before upgrading."""
import json
import unittest
from pathlib import Path

from backend.app.main import app, event


def operations():
    return sorted(
        f"{method.upper()} {path}"
        for path, methods in app.openapi()["paths"].items()
        for method in methods
        if method in {"get", "post", "patch", "delete", "put"}
    )


class ApiContracts(unittest.TestCase):
    def test_existing_operations_still_available(self):
        baseline = Path(__file__).with_name("rag_operations.txt").read_text().splitlines()
        self.assertGreater(len(baseline), 50)
        self.assertFalse(set(baseline).difference(operations()))

    def test_unicode_sse_format(self):
        payload = {"page": 42, "text": "पृष्ठ · পৃষ্ঠা"}
        value = event("result", payload)
        self.assertTrue(value.startswith("event: result\ndata: "))
        self.assertTrue(value.endswith("\n\n"))
        self.assertEqual(json.loads(value.split("data: ", 1)[1]), payload)


if __name__ == "__main__":
    print("\n".join(operations()))
