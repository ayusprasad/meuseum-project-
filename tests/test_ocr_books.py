"""Exercise watcher order, photo OCR, physical page IDs, resume and shared book margins."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf
from backend.app.knowledge import parse, watcher


class PhotoBooks(unittest.TestCase):
    @staticmethod
    def photo(path, item):
        with pymupdf.open() as book:
            page = book.new_page(width=450, height=500)
            for i, line in enumerate(
                (
                    "Museum bulletin",
                    "Chapter Seven",
                    f"Artwork {item}",
                    "Silver vase from Warsaw",
                    "Archive copy",
                )
            ):
                page.insert_text((40, 50 + 70 * i), line, fontsize=22)
            page.get_pixmap(dpi=144).save(path)

    def test_grouped_photo_book_keeps_order_and_removes_only_running_margins(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            collection = root / "Gallery"
            collection.mkdir()
            for name, item in (("10.png", "Blue"), ("2.jpg", "Yellow"), ("1.png", "Red")):
                self.photo(collection / name, item)
            with patch.dict(os.environ, {"DOCS_REQUIRE_MOUNT": "0"}):
                (group,), complete = watcher.scan(root)
            self.assertTrue(complete)
            result = subprocess.run(
                [sys.executable, "-I", "-B", parse.__file__, *group["paths"]],
                capture_output=True,
                check=True,
                timeout=90,
                env={**os.environ, "KNOWLEDGE_PACE": "0", "KNOWLEDGE_OCR_LANGUAGE": "eng"},
            )
            rows = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([row["page"] for row in rows], [1, 2, 3])
        for row, item in zip(rows, ("Red", "Yellow", "Blue"), strict=True):
            self.assertIn("Chapter Seven", row["text"])
            self.assertIn(f"Artwork {item}", row["text"])
            self.assertIn("Silver vase from Warsaw", row["text"])
            self.assertLess(row["text"].index("Chapter Seven"), row["text"].index("Artwork"))
            self.assertTrue(row["ocr"])
            self.assertFalse(row["ocr_quality"]["retake"])
        self.assertIn("Museum bulletin", rows[0]["text"])
        self.assertNotIn("Museum bulletin", rows[2]["text"])
        self.assertNotIn("Archive copy", rows[2]["text"])

    def test_headings_table_rows_and_catalogue_numbers_are_not_running_titles(self):
        for edge in ("Chapter 7", "अध्याय ७", "প্রথম অধ্যায়", "Sección 2", "Artwork 27", "CAT-1745", "Size | 2 cm"):
            with self.subTest(edge=edge):
                records = [{"page": n, "text": f"{edge}\nPage body\nItem {n}\nPage {n}"} for n in range(1, 5)]
                rows = list(parse.remove_margins(records))
                for row in rows:
                    self.assertTrue(row["text"].startswith(edge))
                    self.assertFalse(row["text"].endswith(f"Page {row['page']}"))

    def test_resumed_photo_still_checks_the_next_source_size(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, KNOWLEDGE_MAX_MB="1"):
            photo = Path(temp) / "Book_page_2.png"
            with photo.open("wb") as raw:
                raw.truncate(1024 * 1024 + 1)
            with self.assertRaisesRegex(ValueError, "file_limit"):
                next(parse.extract_source(photo, first_page=2, resume_page=2))

    def test_group_resume_skips_unreadable_committed_photos_and_streams_next_page(self):
        with tempfile.TemporaryDirectory() as temp:
            files = [Path(temp) / f"Book_page_{n}.png" for n in (1, 2, 10, 11)]
            self.photo(files[2], "Red")
            with patch.object(parse, "ocr_page", return_value=("Artwork 7", {"engine": "test"})) as ocr:
                rows = parse.extract_book(files, resume_page=3)
                self.assertTrue(next(rows)["skip"])
                self.assertTrue(next(rows)["skip"])
                ocr.assert_not_called()
                current = next(rows)
                self.assertEqual(current["page"], 3)
                self.assertEqual(current["page_count"], 4)
                self.assertEqual(current["text"], "Artwork 7")
                ocr.assert_called_once()
                rows.close()
