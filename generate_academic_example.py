"""Generate a fictional two-page academic PDF; page 2 contains only an image.

Run with Python with reportlab, Pillow and PyMuPDF installed.
All content, people, institutions, observations and references are invented.
"""

import io
import json
import os
import time
from pathlib import Path

import fitz
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent
WIDTH, HEIGHT = A4


def draw_page_header(pdf, number, subtitle):
    pdf.setFillColorRGB(0.12, 0.23, 0.32)
    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(52, HEIGHT - 48, "FICTIONAL ACADEMIC DEMONSTRATION")
    pdf.setFillColorRGB(0.3, 0.3, 0.3)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(52, HEIGHT - 66, subtitle)
    pdf.setStrokeColorRGB(0.7, 0.75, 0.78)
    pdf.line(52, HEIGHT - 77, WIDTH - 52, HEIGHT - 77)
    pdf.setFont("Helvetica", 9)
    pdf.drawString(52, 36, "Invented material for software testing. Never cite as real evidence.")
    pdf.drawRightString(WIDTH - 52, 36, str(number))


def draw_paragraph(pdf, text, y, font="Times-Roman", size=12):
    words = text.split()
    lines, line = [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if pdf.stringWidth(candidate, font, size) > WIDTH - 104:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    pdf.setFont(font, size)
    for line in lines:
        pdf.drawString(52, y, line)
        y -= 17
    return y - 12


def draw_heading(pdf, text, y):
    return draw_paragraph(pdf, text, y, "Helvetica-Bold", 12)


def draw_native_page(pdf):
    draw_page_header(pdf, 1, "Mock Research Notes | Volume 1 | Example article | 2026")
    y = draw_paragraph(
        pdf, "Spacing labels in a fictional seed-sorting task", HEIGHT - 115, "Helvetica-Bold", 20
    )
    y = draw_paragraph(pdf, "Lina Fenwick and Oren Vale", y, "Helvetica", 12)
    y = draw_paragraph(
        pdf, "Imaginary Institute of Everyday Cognition, Port Alder", y, "Helvetica", 10
    )
    y = draw_heading(pdf, "Abstract", y - 4)
    y = draw_paragraph(
        pdf,
        "This article is wholly fictional. It presents invented observations "
        "for testing local document intake, OCR, search and statement review. In a simulated "
        "seed-sorting task, labels were either crowded or spaced. No participants were recruited "
        "and no experiment was conducted.",
        y,
    )
    y = draw_heading(pdf, "1. Question and method", y)
    y = draw_paragraph(
        pdf,
        "The demonstration asks whether label spacing could change sorting "
        "time. We invented eight paired observations. Each imaginary sorter assigned twelve "
        "wooden tokens to labelled trays. The crowded-label and spaced-label conditions used "
        "the same tokens. The numbers on page 2 were chosen for demonstration, not measured.",
        y,
    )
    y = draw_heading(pdf, "2. Invented result", y)
    y = draw_paragraph(
        pdf,
        "In the invented dataset, spaced labels reduced mean sorting time "
        "from 42 seconds to 36 seconds. This six-second difference describes the mock values "
        "only. It provides no evidence about people, learning or seed sorting outside this PDF.",
        y,
    )
    y = draw_heading(pdf, "3. Interpretation", y)
    y = draw_paragraph(
        pdf,
        "The example illustrates a distinction between a source passage and "
        "a statement made about it. A reader may verify that the passage appears here, while "
        "still rejecting any claim that the invented result establishes a real effect.",
        y,
    )
    draw_paragraph(
        pdf,
        "Page 1 has native PDF text. Page 2 is a raster image without a text "
        "layer, so its continuation must be recovered by OCR.",
        y,
        "Helvetica-Oblique",
        10,
    )


def draw_scanned_page(pdf):
    draw_page_header(pdf, 2, "Mock Research Notes | Continuation | Image page for OCR")
    y = draw_heading(pdf, "4. Invented observations", HEIGHT - 115)
    y = draw_paragraph(
        pdf,
        "All entries are simulated. Times are in seconds. Each row is a "
        "fictional paired observation; the row names are invented labels.",
        y,
    )
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(62, y, "Sorter")
    pdf.drawString(252, y, "Crowded labels")
    pdf.drawString(398, y, "Spaced labels")
    y -= 10
    pdf.line(52, y, WIDTH - 52, y)
    y -= 23
    pdf.setFont("Helvetica", 11)
    for label, crowded, spaced in zip(
        "ABCDEFGH", [38, 40, 42, 44, 46, 40, 42, 44], [32, 34, 36, 38, 40, 34, 36, 38]
    ):
        pdf.drawString(62, y, "Imaginary sorter " + label)
        pdf.drawString(276, y, str(crowded))
        pdf.drawString(422, y, str(spaced))
        y -= 25
    pdf.line(52, y + 10, WIDTH - 52, y + 10)
    pdf.setFont("Helvetica-Bold", 11)
    pdf.drawString(62, y - 12, "Mean")
    pdf.drawString(276, y - 12, "42")
    pdf.drawString(422, y - 12, "36")
    y = draw_heading(pdf, "5. Limitations and scan check", y - 55)
    y = draw_paragraph(
        pdf,
        "The values were invented for a two-page software demonstration. "
        "The mock study cannot support conclusions about real participants. The scan-only "
        "keyword is amberleaf. Finding amberleaf in the ingested text checks that this image "
        "page reached OCR rather than being silently omitted.",
        y,
    )
    y = draw_heading(pdf, "References (all invented)", y)
    y = draw_paragraph(
        pdf,
        "Fenwick, L. (2025). Labels and trays: An imaginary protocol. "
        "Fictional Methods Quarterly, 3, 11-18.",
        y,
        size=11,
    )
    y = draw_paragraph(
        pdf,
        "Vale, O. (2024). Reading mock tables with care. Journal of Invented Examples, 2, 4-9.",
        y,
        size=11,
    )
    draw_paragraph(
        pdf,
        "Data availability: every mock value is printed on this page. "
        "There is no external dataset, DOI or actual publication.",
        y,
        "Helvetica-Oblique",
        10,
    )


def main():
    started = time.perf_counter()
    demo = ROOT / "demo"
    evidence = Path(
        os.environ.get("BELEGWERK_DEMO_QA", str(Path.home() / "Belegwerk-Demo-QA"))
    ).expanduser()
    demo.mkdir(exist_ok=True)
    evidence.mkdir(exist_ok=True)
    buffer = io.BytesIO()
    scan_source = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    draw_scanned_page(scan_source)
    scan_source.save()
    source = fitz.open(stream=buffer.getvalue(), filetype="pdf")
    pixmap = source[0].get_pixmap(matrix=fitz.Matrix(300 / 72, 300 / 72), alpha=False)
    image = pixmap.tobytes("png")
    pdf = canvas.Canvas(str(demo / "academic-example.pdf"), pagesize=A4, invariant=1)
    pdf.setTitle("Spacing labels in a fictional seed-sorting task")
    pdf.setSubject("Wholly invented academic demonstration; no real evidence")
    pdf.setAuthor("Lina Fenwick and Oren Vale (fictional characters)")
    draw_native_page(pdf)
    pdf.showPage()
    pdf.drawImage(ImageReader(io.BytesIO(image)), 0, 0, WIDTH, HEIGHT)
    pdf.save()
    final = fitz.open(demo / "academic-example.pdf")
    counts = []
    for number, page in enumerate(final, 1):
        counts.append(len(page.get_text()))
        page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5), alpha=False).save(
            evidence / f"page-{number}.png"
        )
    assert len(final) == 2 and counts[0] > 1000 and counts[1] == 0
    report = {
        "pages": 2,
        "extracted_characters_per_page": counts,
        "pdf_bytes": (demo / "academic-example.pdf").stat().st_size,
        "wall_seconds": round(time.perf_counter() - started, 3),
        "spend_usd": 0,
        "native_text_check": "passed",
        "image_only_check": "passed",
    }
    (evidence / "pdf-generation.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
