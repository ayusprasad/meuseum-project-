"""Regression coverage for ingestion types missing from the parser fixture suite."""

import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import pymupdf
from backend.app.knowledge import parse
from PIL import Image


class SourceBaselineTests(unittest.TestCase):
    def test_markdown_form_feed_nfkc_and_script_preservation(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "source.md"
            path.write_text("\ufeff# Chapter １\nहिंदी मराठी\fবাংলা Español", encoding="utf8")
            rows = list(parse.extract_source(path, first_page=8))
        self.assertEqual([row["page"] for row in rows], [8, 9])
        self.assertEqual(rows[0]["text"], "# Chapter 1\nहिंदी मराठी")
        self.assertEqual(rows[1]["text"], "বাংলা Español")

    def test_numbered_photos_retain_their_page_number_and_skip_committed_ocr(self):
        with tempfile.TemporaryDirectory() as directory, pymupdf.open() as doc:
            page = doc.new_page(width=500, height=300)
            page.insert_text((35, 80), "Museum Gallery", fontsize=28)
            page.insert_text((35, 150), "Silver vase from Warsaw", fontsize=28)
            page.insert_text((35, 220), "The year was 1897", fontsize=28)
            pixels = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
            image = Image.frombytes("RGB", (pixels.width, pixels.height), pixels.samples)
            for page_no, suffix in enumerate(("jpg", "png"), start=2):
                with self.subTest(suffix=suffix):
                    path = Path(directory) / f"{page_no}.{suffix}"
                    image.save(path)
                    with patch.object(parse, "ocr_page", side_effect=AssertionError):
                        (skipped,) = parse.extract_source(path, page_no, page_no + 1)
                        self.assertTrue(skipped["skip"])
                    (row,) = parse.extract_source(path, page_no)
                    self.assertEqual(row["page"], page_no)
                    self.assertTrue(row["ocr"])
                    self.assertIn("1897", row["text"])

    def test_office_archive_is_screened_before_reading_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "slides.pptx"
            for name, error in (("ppt/vbaProject.bin", "macros"), ("../file", "invalid_archive")):
                with self.subTest(name=name):
                    with zipfile.ZipFile(path, "w") as archive:
                        archive.writestr(name, "ignored")
                    with self.assertRaisesRegex(ValueError, error):
                        list(parse.extract_source(path))
