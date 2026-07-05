"""
extractor.py
Extracts raw text from uploaded medical reports.
  - PDFs   -> pdfplumber (falls back page-by-page; skips unreadable pages)
  - Images -> Pillow + pytesseract OCR (falls back gracefully if the
              tesseract binary is unavailable in the deployment environment)
"""

import io
import logging

import pdfplumber
from PIL import Image
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)

try:
    import pytesseract
    import os
    
    # Check if a custom path is provided in environment variables (e.g. .env)
    custom_path = os.environ.get("TESSERACT_CMD", "")
    if custom_path:
        pytesseract.pytesseract.tesseract_cmd = custom_path
    # On Windows, auto-configure the path if tesseract isn't in system PATH
    elif os.name == 'nt':
        default_paths = [
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe")
        ]
        try:
            pytesseract.get_tesseract_version()
        except Exception:
            for path in default_paths:
                if os.path.exists(path):
                    pytesseract.pytesseract.tesseract_cmd = path
                    break

    _TESSERACT_AVAILABLE = True
    # Confirm the actual binary is on PATH or configured path, not just the python wrapper
    try:
        pytesseract.get_tesseract_version()
    except Exception:
        _TESSERACT_AVAILABLE = False
except ImportError:
    _TESSERACT_AVAILABLE = False



class ExtractionError(Exception):
    """Raised when no usable text could be extracted from a file."""


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from a PDF file's raw bytes using pdfplumber."""
    text_chunks = []
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            for i, page in enumerate(pdf.pages):
                try:
                    page_text = page.extract_text() or ""
                    if page_text.strip():
                        text_chunks.append(page_text)
                except Exception as page_err:  # keep going on a bad page
                    logger.warning("Could not read page %s: %s", i, page_err)
    except Exception as e:
        raise ExtractionError(f"Unable to open PDF: {e}") from e

    full_text = "\n\n".join(text_chunks).strip()
    if not full_text:
        raise ExtractionError(
            "No selectable text was found in this PDF. It may be a scanned "
            "image-only document — try uploading it as a JPEG/PNG instead "
            "so OCR can be used."
        )
    return full_text


def extract_text_from_image(file_bytes: bytes) -> str:
    """Extract text from an image (JPEG/PNG) using OCR."""
    if not _TESSERACT_AVAILABLE:
        raise ExtractionError(
            "OCR engine (tesseract) is not available in this environment, "
            "so text could not be extracted from the image. Please upload "
            "a text-based PDF instead, or install tesseract-ocr on the host."
        )

    try:
        image = Image.open(io.BytesIO(file_bytes))
        image = image.convert("RGB")
    except Exception as e:
        raise ExtractionError(f"Unable to read image file: {e}") from e

    try:
        text = pytesseract.image_to_string(image)
    except Exception as e:
        raise ExtractionError(f"OCR failed: {e}") from e

    text = text.strip()
    if not text:
        raise ExtractionError(
            "OCR did not detect any readable text in this image. Please "
            "upload a clearer photo or scan of the report."
        )
    return text


def extract_text(filename: str, file_bytes: bytes) -> str:
    """Dispatch extraction based on file extension."""
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return extract_text_from_pdf(file_bytes)
    elif lower.endswith((".jpg", ".jpeg", ".png")):
        return extract_text_from_image(file_bytes)
    else:
        raise ExtractionError(
            "Unsupported file type. Please upload a PDF, JPEG, or PNG file."
        )
