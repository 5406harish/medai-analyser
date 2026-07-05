"""
pdf_export.py
Formats a generated (possibly multilingual) explanation into a clean,
downloadable PDF using fpdf2, with a plain-text fallback if PDF
generation fails for any reason (e.g. an unsupported glyph/font issue).
"""

import io
import os
import logging
from datetime import datetime

from fpdf import FPDF

logger = logging.getLogger(__name__)

FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
# DejaVuSans has broad unicode coverage (Latin, Cyrillic, Arabic subset, etc.)
UNICODE_FONT_PATH = os.path.join(FONT_DIR, "DejaVuSans.ttf")


class PDFExportError(Exception):
    pass


def _build_pdf(title: str, language: str, body_text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    use_unicode_font = os.path.exists(UNICODE_FONT_PATH)
    if use_unicode_font:
        pdf.add_font("DejaVu", "", UNICODE_FONT_PATH, uni=True)
        pdf.add_font("DejaVu", "B", UNICODE_FONT_PATH, uni=True)
        base_font = "DejaVu"
    else:
        # Core fonts only support latin-1; non-latin scripts will be
        # transliterated/escaped safely rather than crashing.
        base_font = "Helvetica"

    pdf.set_font(base_font, "B", 16)
    pdf.cell(0, 10, "Medical Report Explanation", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font(base_font, "", 10)
    pdf.set_text_color(90, 90, 90)
    pdf.cell(0, 6, f"Language: {language}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(
        0, 6,
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        new_x="LMARGIN", new_y="NEXT",
    )
    pdf.ln(4)

    pdf.set_text_color(0, 0, 0)
    pdf.set_font(base_font, "", 11)

    safe_text = body_text
    if not use_unicode_font:
        safe_text = body_text.encode("latin-1", "replace").decode("latin-1")

    for paragraph in safe_text.split("\n"):
        if paragraph.strip() == "":
            pdf.ln(4)
            continue
        # Explicitly reset cursor to the left margin after each line;
        # multi_cell() otherwise leaves X at the right edge, which starves
        # the next call of horizontal space and raises FPDFException.
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, 6, paragraph, new_x="LMARGIN", new_y="NEXT")

    pdf.ln(6)
    pdf.set_x(pdf.l_margin)
    pdf.set_font(base_font, "", 8)
    pdf.set_text_color(150, 0, 0)
    pdf.multi_cell(
        0, 5,
        "Disclaimer: This AI-generated content is for informational purposes "
        "only and does not replace professional medical advice, diagnosis, "
        "or treatment. Always consult a qualified healthcare provider.",
        new_x="LMARGIN", new_y="NEXT",
    )

    out = pdf.output(dest="S")
    if isinstance(out, str):
        out = out.encode("latin-1")
    elif isinstance(out, bytearray):
        out = bytes(out)
    return out


def generate_pdf_bytes(explanation_text: str, language: str = "English") -> bytes:
    try:
        return _build_pdf("Medical Report Explanation", language, explanation_text)
    except Exception as e:
        logger.error("PDF generation failed, falling back to plain text: %s", e)
        raise PDFExportError(str(e)) from e


def generate_txt_bytes(explanation_text: str, language: str = "English") -> bytes:
    header = (
        "MEDICAL REPORT EXPLANATION\n"
        f"Language: {language}\n"
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        + "-" * 40 + "\n\n"
    )
    footer = (
        "\n\n" + "-" * 40 +
        "\nDisclaimer: This AI-generated content is for informational purposes "
        "only and does not replace professional medical advice, diagnosis, or "
        "treatment. Always consult a qualified healthcare provider.\n"
    )
    return (header + explanation_text + footer).encode("utf-8")


def generate_download(explanation_text: str, language: str = "English") -> tuple[bytes, str, str]:
    """
    Returns (file_bytes, filename, mime_type).
    Tries PDF first; falls back to a UTF-8 .txt file (which safely supports
    all languages, including Hindi/Arabic/Mandarin/Tamil) if PDF export fails.
    """
    safe_lang = language.lower()
    try:
        pdf_bytes = generate_pdf_bytes(explanation_text, language)
        return pdf_bytes, f"medical_report_explanation_{safe_lang}.pdf", "application/pdf"
    except PDFExportError:
        txt_bytes = generate_txt_bytes(explanation_text, language)
        return txt_bytes, f"medical_report_explanation_{safe_lang}.txt", "text/plain"
