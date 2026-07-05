"""
test_extractor.py
Validates PDF text extraction, image OCR extraction, unsupported file
type handling, and the unified extract_text() dispatcher.
"""

import os
import sys
import io

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fpdf import FPDF
from PIL import Image, ImageDraw, ImageFont

from backend.extractor import (
    extract_text_from_pdf,
    extract_text_from_image,
    extract_text,
    ExtractionError,
)

SAMPLE_REPORT_LINE = "Hemoglobin level 13.5 g/dL Normal Range"


def _make_sample_pdf_bytes(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=14)
    pdf.cell(0, 10, text, new_x="LMARGIN", new_y="NEXT")
    out = pdf.output(dest="S")
    if isinstance(out, str):
        out = out.encode("latin-1")
    return bytes(out)


def _make_sample_image_bytes(text: str) -> bytes:
    img = Image.new("RGB", (600, 120), color="white")
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype(
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28
        )
    except Exception:
        font = ImageFont.load_default()
    draw.text((10, 40), text, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_pdf_generation():
    """Named to match the spec's requested test_pdf_generation() check —
    validates that sample PDFs can be created AND parsed back correctly."""
    pdf_bytes = _make_sample_pdf_bytes(SAMPLE_REPORT_LINE)
    assert len(pdf_bytes) > 100, "Generated PDF should not be empty"

    extracted = extract_text_from_pdf(pdf_bytes)
    assert "Hemoglobin" in extracted, "Extracted PDF text should contain expected content"
    assert "13.5" in extracted

    # Corrupt/empty PDF should raise ExtractionError, not crash
    try:
        extract_text_from_pdf(b"not a real pdf")
        raised = False
    except ExtractionError:
        raised = True
    assert raised, "Corrupt PDF bytes should raise ExtractionError"

    print("test_pdf_generation: ALL CHECKS PASSED")


def test_image_ocr_extraction():
    image_bytes = _make_sample_image_bytes("BLOOD SUGAR 95 MG DL")
    try:
        extracted = extract_text_from_image(image_bytes)
    except ExtractionError as e:
        # If tesseract truly isn't installed in this environment, the
        # graceful-fallback error message itself is the expected behavior.
        assert "OCR" in str(e) or "tesseract" in str(e).lower()
        print("test_image_ocr_extraction: SKIPPED (tesseract unavailable) - fallback message OK")
        return

    assert len(extracted.strip()) > 0
    # OCR isn't 100% deterministic, so check a robust subset of the text
    assert "BLOOD" in extracted.upper() or "SUGAR" in extracted.upper(), (
        f"Expected OCR to detect key words, got: {extracted!r}"
    )
    print("test_image_ocr_extraction: ALL CHECKS PASSED")


def test_unsupported_file_type():
    try:
        extract_text("report.docx", b"irrelevant bytes")
        raised = False
    except ExtractionError:
        raised = True
    assert raised, "Unsupported file types should raise ExtractionError"
    print("test_unsupported_file_type: ALL CHECKS PASSED")


def test_dispatcher_routes_correctly():
    pdf_bytes = _make_sample_pdf_bytes(SAMPLE_REPORT_LINE)
    text = extract_text("report.pdf", pdf_bytes)
    assert "Hemoglobin" in text
    print("test_dispatcher_routes_correctly: ALL CHECKS PASSED")


if __name__ == "__main__":
    test_pdf_generation()
    test_image_ocr_extraction()
    test_unsupported_file_type()
    test_dispatcher_routes_correctly()
