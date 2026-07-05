"""
test_pdf_export.py
Validates PDF generation, unicode/multilingual handling, TXT fallback,
and the unified generate_download() dispatcher.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.pdf_export import (
    generate_pdf_bytes,
    generate_txt_bytes,
    generate_download,
)

SAMPLE_EXPLANATION_EN = (
    "Your hemoglobin level is within the normal range.\n\n"
    "This means your blood is carrying oxygen efficiently.\n"
    "Please discuss any concerns with your doctor."
)

SAMPLE_EXPLANATION_HI = (
    "आपका हीमोग्लोबिन स्तर सामान्य सीमा के भीतर है।\n\n"
    "कृपया अपने डॉक्टर से किसी भी चिंता पर चर्चा करें।"
)


def test_pdf_generation_english():
    pdf_bytes = generate_pdf_bytes(SAMPLE_EXPLANATION_EN, "English")
    assert isinstance(pdf_bytes, (bytes, bytearray))
    assert len(pdf_bytes) > 500, "PDF output seems too small to be valid"
    assert pdf_bytes[:4] == b"%PDF", "Output should start with the PDF magic header"
    print("test_pdf_generation_english: ALL CHECKS PASSED")


def test_pdf_generation_multilingual():
    # Hindi uses Devanagari script; our bundled DejaVuSans font does not
    # cover Devanagari glyphs, so this should gracefully raise
    # PDFExportError internally and the caller (generate_download) should
    # fall back to a UTF-8 .txt file rather than crashing.
    file_bytes, filename, mime = generate_download(SAMPLE_EXPLANATION_HI, "Hindi")
    assert len(file_bytes) > 0
    if mime == "application/pdf":
        assert file_bytes[:4] == b"%PDF"
    else:
        assert mime == "text/plain"
        assert filename.endswith(".txt")
        decoded = file_bytes.decode("utf-8")
        assert "हीमोग्लोबिन" in decoded
    print("test_pdf_generation_multilingual: ALL CHECKS PASSED")


def test_txt_fallback_content():
    txt_bytes = generate_txt_bytes(SAMPLE_EXPLANATION_EN, "English")
    text = txt_bytes.decode("utf-8")
    assert "MEDICAL REPORT EXPLANATION" in text
    assert "hemoglobin" in text.lower()
    assert "Disclaimer" in text
    print("test_txt_fallback_content: ALL CHECKS PASSED")


def test_generate_download_dispatcher():
    file_bytes, filename, mime = generate_download(SAMPLE_EXPLANATION_EN, "English")
    assert file_bytes and filename and mime
    assert filename.startswith("medical_report_explanation_")
    print("test_generate_download_dispatcher: ALL CHECKS PASSED")


if __name__ == "__main__":
    test_pdf_generation_english()
    test_pdf_generation_multilingual()
    test_txt_fallback_content()
    test_generate_download_dispatcher()
