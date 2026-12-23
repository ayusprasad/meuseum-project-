import tempfile
import unittest
from pathlib import Path

import pymupdf
from backend.app.knowledge import parse
from docx import Document
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches


class IngestionFormatTests(unittest.TestCase):
    def test_supported_text_office_and_photo_inputs_preserve_content(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            txt = root / 'notes.txt'
            txt.write_text('A source book about a historic leader', encoding='utf-8')
            csv_path = root / 'events.csv'
            csv_path.write_text('year,event\n1674,opened to visitors', encoding='utf-8')
            docx = Document()
            docx.add_paragraph('Marathi source book about a historic leader')
            docx_path = root / 'book.docx'
            docx.save(docx_path)
            pptx = Presentation()
            slide = pptx.slides.add_slide(pptx.slide_layouts[6])
            shape = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(1))
            shape.text = 'A leader and the regional empire'
            pptx_path = root / 'slides.pptx'
            pptx.save(pptx_path)
            workbook = Workbook()
            workbook.active.append(['site', 'historic fort'])
            xlsx_path = root / 'sites.xlsx'
            workbook.save(xlsx_path)
            pdf = pymupdf.open()
            page = pdf.new_page()
            page.insert_text((50, 50), 'Text layer confirms page extraction')
            pdf_path = root / 'book.pdf'
            pdf.save(pdf_path)

            expectations = {
                txt: 'historic leader',
                csv_path: 'opened to visitors',
                docx_path: 'Marathi source book',
                pptx_path: 'regional empire',
                xlsx_path: 'historic fort',
                pdf_path: 'Text layer confirms',
            }
            for path, text in expectations.items():
                with self.subTest(format=path.suffix):
                    rows = list(parse.extract_source(path))
                    self.assertTrue(rows)
                    self.assertIn(text, '\n'.join(row['text'] for row in rows))

