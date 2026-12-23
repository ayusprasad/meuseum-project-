"""Create only NEW synthetic files. Run in the app image with a disposable /fixtures mount."""
import json
import sys
from pathlib import Path
import pymupdf as fitz

data = json.loads(Path(__file__).with_name("rag_labels.json").read_text(encoding="utf8"))


def page(pdf, text, scan):
    p = pdf.new_page(width=540, height=300)
    if not scan:
        p.insert_text((32, 68), text, fontsize=13)
        return
    with fitz.open() as art:
        surface = art.new_page(width=540, height=300)
        surface.insert_text((32, 70), text, fontsize=16, lineheight=1.9)
        pix = surface.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        p.insert_image(p.rect, stream=pix.tobytes("jpeg", jpg_quality=92))
        assert not p.get_text().strip()


def make(kind):
    root = Path("/fixtures")
    assert (root / ".rag-test-only").is_file(), "Refuse to write outside a disposable fixture directory"
    with fitz.open() as pdf:
        if kind == "scan":
            for text in data["pages"]:
                page(pdf, text, True)
            path = root / data["collection"] / "Field notes.pdf"
        elif kind == "book":
            for i in range(1, 607):
                text = f"Log entry {i} records the rainfall at station number {9000+i}."
                if i == 606:
                    text = "The code name of the final expedition is Cobalt Orchard."
                page(pdf, text, i % 100 == 1 or i == 606)
            path = root / "Long expedition RAG acceptance" / "Expedition log.pdf"
        else:
            raise ValueError(kind)
        path.parent.mkdir(exist_ok=True)
        with path.open("xb") as stream:
            pdf.save(stream, deflate=True)
        print(kind, len(pdf), path.stat().st_size, "bytes")


if __name__ == "__main__":
    make(sys.argv[1])
