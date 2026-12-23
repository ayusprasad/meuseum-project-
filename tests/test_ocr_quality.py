"""OCR and bounded parser regression tests. Labels and page fixtures are machine-generated."""

import os
import sys
import tempfile
import unittest
import zipfile
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pymupdf
from backend.app.knowledge import ocr, paddle_worker, parse, photo
from openpyxl import Workbook
from PIL import Image, ImageDraw, ImageFilter


def scan():
    with pymupdf.open() as original:
        page = original.new_page(width=500, height=340)
        for line in range(8):
            page.insert_text(
                (40, 40 + 35 * line), f"Museum Gallery, row {line}. Silver vase from Warsaw, 1897.", fontsize=16
            )
        pix = page.get_pixmap(matrix=pymupdf.Matrix(2, 2))
        return (
            Image.frombytes("L", (pix.width, pix.height), pix.samples)
            if pix.n == 1
            else Image.frombytes("RGB", (pix.width, pix.height), pix.samples).convert("L")
        )


class OCRQualityTests(unittest.TestCase):
    def test_rotated_and_skewed_recovered_with_confidence(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "skew.png"
            scan().rotate(94, expand=True, fillcolor=255).save(path)
            (row,) = parse.extract_source(path)
        self.assertIn("Warsaw", row["text"])
        self.assertGreater(row["ocr_quality"]["confidence"], 70)
        self.assertFalse(row["ocr_quality"]["retake"])

    def test_spread_blur_shadow_and_perspective(self):
        image = scan()
        spread = Image.new("L", (2200, 700), 255)
        spread.paste(image, (0, 0))
        spread.paste(image, (1200, 0))
        self.assertEqual(len(photo.prepare(spread)), 2)
        self.assertFalse(photo.blurry(image))
        self.assertTrue(photo.blurry(image.filter(ImageFilter.GaussianBlur(6))))
        dark = Image.new("L", (900, 600), 10)
        ImageDraw.Draw(dark).polygon([(90, 40), (770, 80), (810, 570), (45, 520)], fill=230)
        self.assertGreater(np.asarray(photo.flatten_page(dark)).mean(), 205)
        shadow = Image.linear_gradient("L").resize((200, 200)).point(lambda p: 150 + p * 0.35)
        self.assertGreater(photo.remove_shadow(shadow).getextrema()[0], 235)

    def test_curved_baselines_become_straighter(self):
        pixels = np.full((600, 810), 255, dtype=np.uint8)
        for x in range(pixels.shape[1]):
            dy = round(8 * ((x - 405) / 405) ** 2)
            for y in range(40, 570, 35):
                pixels[y + dy : y + dy + 6, x] = 0
        straight = np.asarray(photo.uncurve(Image.fromarray(pixels)))
        self.assertGreater((straight < 100).sum(axis=1).max(), (pixels < 100).sum(axis=1).max())

    def test_garbled_layer_precedes_ocr_and_good_indic_is_preserved(self):
        for broken in ("\ufffd", "\ue000" * 15, "(cid:54)(cid:27)", "!" * 100):
            self.assertTrue(parse.garbled(broken))
        self.assertFalse(parse.garbled("किल्ल्याचा इतिहास आहे। ঐতিহাসিক দুর্গের ইতিহাস"))

    def test_paddle_priority_and_tesseract_fallback(self):
        image = Image.new("L", (400, 300), 255)
        with (
            patch.dict(os.environ, {"KNOWLEDGE_PADDLE_VL": "always"}),
            patch.object(
                ocr._paddle, "try_page", side_effect=[("A | B", None), None, ("किल्ला", 84), None, None]
            ) as paddle,
            patch.object(ocr, "_tesseract", return_value="5\t1\t1\t1\t1\t1\t0\t0\t5\t5\t91\tBlue"),
        ):
            self.assertEqual(ocr._recognize(image, "", "", "")[2], "paddleocr-vl")
            self.assertEqual(ocr._recognize(image, "Devanagari", "", "")[2], "paddleocr")
            self.assertEqual(ocr._recognize(image, "", "", ""), ("Blue", 91, "tesseract"))
            self.assertEqual([c.args[1] for c in paddle.call_args_list[:3]], ["vl", "vl", "hi"])

    def test_ocr_worker_failure_cools_down_and_never_leaks_server_secrets(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(
                os.environ,
                {"STORAGE_DIR": root, "KNOWLEDGE_PADDLE_PYTHON": "/unavailable", "MYSQL_PASSWORD": "test"},
            ),
            patch.object(ocr.subprocess, "Popen", side_effect=FileNotFoundError) as launch,
        ):
            for _ in range(2):
                worker = ocr.Paddle()
                self.assertIsNone(worker.try_page(scan(), "hi"))
            self.assertEqual(launch.call_count, 1)
            self.assertNotIn("MYSQL_PASSWORD", launch.call_args.kwargs["env"])

    def test_mobile_models_are_explicitly_paired(self):
        package = MagicMock()
        self.addCleanup(paddle_worker.load.cache_clear)
        with patch.dict(sys.modules, {"paddleocr": package}):
            for language, script in (("hi", "devanagari"), ("mr", "devanagari"), ("es", "latin"), ("en", "en")):
                paddle_worker.load(language)
                args = package.PaddleOCR.call_args.kwargs
                self.assertNotIn("lang", args)
                self.assertEqual(args["text_recognition_model_name"], f"{script}_PP-OCRv5_mobile_rec")
            with self.assertRaisesRegex(ValueError, "unsupported"):
                paddle_worker.load("bn")

    def test_low_signal_recapture_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "blur.png"
            Image.new("L", (600, 400), 210).save(path)
            (row,) = parse.extract_source(path)
            self.assertTrue(row["ocr_quality"]["blur"])
            self.assertTrue(row["ocr_quality"]["retake"])
            self.assertEqual(row["ocr_quality"]["confidence"], 0)

    def test_page_map_and_running_margins_with_one_thousand_pages(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "book.pdf"
            with pymupdf.open() as doc:
                for n in range(1, 1002):
                    doc.new_page().insert_text(
                        (40, 50),
                        f"Museum bulletin\nChapter {n}\nItem {n} was blue.\nThe city was Warsaw.\nPage {n}",
                    )
                doc.save(path)
            count = 0
            for row in parse.extract_source(path):
                count += 1
                self.assertEqual(row["page_count"], 1001)
                self.assertEqual(row["page"], count)
                self.assertFalse(row["ocr"])
                self.assertIn(f"Chapter {count}", row["text"])
                self.assertIn(f"Item {count} was blue", row["text"])
                self.assertNotIn(f"Page {count}", row["text"])
                if count >= 3:
                    self.assertNotIn("Museum bulletin", row["text"])
            self.assertEqual(count, 1001)

    def test_shared_strings_lookup_and_multiline_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "table.xlsx"
            buffer = BytesIO()
            book = Workbook()
            book.active.append([0, 1, 0])
            book.save(buffer)
            with zipfile.ZipFile(buffer) as src, zipfile.ZipFile(path, "w") as dst:
                for name in src.namelist():
                    part = src.read(name)
                    if name == "xl/worksheets/sheet1.xml":
                        part = part.replace(b't="n"', b't="s"')
                    if name == "[Content_Types].xml":
                        part = part.replace(
                            b"</Types>",
                            b'<Override PartName="/xl/sharedStrings.xml" '
                            b'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/></Types>',
                        )
                    dst.writestr(name, part)
                dst.writestr(
                    "xl/sharedStrings.xml",
                    '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                    "<si><t>मराठी</t></si><si><r><t>Blue</t></r><r><t> vase</t></r></si></sst>",
                )
            (row,) = parse.extract_source(path)
            self.assertIn("मराठी | Blue vase | मराठी", row["text"])
            path = root / "table.csv"
            path.write_text('year,site\n1897,"Gallery\nWarsaw"\n', encoding="utf-8")
            (row,) = parse.extract_source(path)
            self.assertIn("1897 | Gallery\nWarsaw", row["text"])
