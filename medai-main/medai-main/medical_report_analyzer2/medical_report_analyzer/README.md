# 🩺 Medical Report Analyzer

A Streamlit web app that lets a signed-in user upload a medical report
(PDF/JPEG/PNG), extracts its text, and uses Groq Cloud LLMs to explain the
findings in plain, everyday language — in English, Spanish, French, Hindi,
Arabic, Mandarin, or Tamil — with a one-click PDF/TXT download of the result.

**⚠️ For informational purposes only — this is not a substitute for
professional medical advice.**

---

## Features

| # | Feature | Implementation |
|---|---------|-----------------|
| 1 | Secure login / sign-up | PBKDF2-HMAC-SHA256 password hashing + salt, JSON-backed mock DB, `st.session_state.authenticated` gate |
| 2 | Report upload & analysis | `st.file_uploader` (PDF/JPG/PNG) → `pdfplumber` / `pytesseract` OCR → Groq LLM |
| 3 | Multi-language explanation | `st.selectbox` (7 languages) → language-specific system prompt |
| 4 | Download | `st.download_button` → PDF (fpdf2, bundled Unicode font) with automatic UTF-8 `.txt` fallback for scripts the bundled font can't render |

Every LLM call has a graceful **offline fallback** — if `GROQ_API_KEY` is
missing, invalid, or the API errors/times out, the app still returns a
usable (clearly labeled) result instead of crashing.

---

## Project structure

```
medical_report_analyzer/
├── app.py                     # Streamlit entry point (routing, UI, session state)
├── backend/
│   ├── auth.py                # Registration / login / password hashing
│   ├── extractor.py            # PDF text extraction + image OCR
│   ├── groq_client.py          # Groq SDK wrapper + offline fallback
│   ├── pdf_export.py           # PDF/TXT generation for the download button
│   └── fonts/DejaVuSans.ttf    # Bundled Unicode font for PDF export
├── data/users.json             # Mock user "database" (created at runtime)
├── tests/                      # Automated Build-Test-Fix validation loop
│   ├── test_auth.py
│   ├── test_extractor.py
│   ├── test_pdf_export.py
│   ├── test_groq_client.py
│   ├── test_app_smoke.py
│   └── run_all_tests.py        # Single entry point — runs everything
├── requirements.txt
├── packages.txt                 # apt dependency (tesseract-ocr) for Streamlit Cloud
└── .streamlit/secrets.toml.example
```

---

## Running locally

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# (Optional but recommended) also install the tesseract OCR binary:
#   macOS:   brew install tesseract
#   Ubuntu:  sudo apt-get install tesseract-ocr
#   Windows: https://github.com/UB-Mannheim/tesseract/wiki

# Add your key for local dev (either works):
export GROQ_API_KEY="gsk_your_real_key"
# --- or ---
mkdir -p .streamlit && cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# then edit .streamlit/secrets.toml with your real key

streamlit run app.py
```

Open the printed local URL, sign up for an account, log in, upload a
sample report, and try the analyzer.

---

## Running the automated test suite

```bash
python tests/run_all_tests.py
```

This runs the full **Build-Test-Fix** verification loop described in the
project spec:

* `test_auth` — registration, duplicate handling, password hashing,
  login/logout correctness
* `test_pdf_generation` / extractor tests — PDF text extraction, image
  OCR, unsupported-file handling
* PDF export tests — valid PDF bytes, multilingual fallback-to-TXT,
  disclaimer inclusion
* `test_groq_api_response`-equivalent (`test_groq_client.py`) — missing
  key fallback, simulated API failure fallback, simulated successful
  call (mocked, no real network needed), and an **optional** live smoke
  test that only runs if a real `GROQ_API_KEY` is exported
* An app-level smoke test that imports `app.py` end-to-end to catch
  syntax errors, bad imports, or missing session-state keys

All 19 checks pass with `0 warnings/errors` in this environment.

---

## Deploying to Streamlit Community Cloud

1. Push this folder to a GitHub repository.
2. On [share.streamlit.io](https://share.streamlit.io), create a new app
   pointing at `app.py` on your repo's main branch.
3. In the app's **Settings → Secrets**, paste:
   ```toml
   GROQ_API_KEY = "gsk_your_real_key"
   ```
4. Streamlit Cloud automatically installs `requirements.txt` (Python
   packages) **and** `packages.txt` (the `tesseract-ocr` apt package
   needed for image OCR) — no further configuration needed.
5. Deploy. All file paths in the app are relative, so it will work
   identically on Streamlit Cloud as it does locally.

---

## Security notes

* Passwords are hashed with PBKDF2-HMAC-SHA256 (260,000 iterations) and a
  random 16-byte salt per user — never stored or logged in plaintext.
* The `GROQ_API_KEY` is read only from `st.secrets` (or an environment
  variable for local dev) and is never hard-coded in source.
* `.gitignore` excludes any local `secrets.toml` file from version control.

## Known limitation

The bundled `DejaVuSans.ttf` font covers Latin script well (English,
Spanish, French) but does not include Devanagari, Arabic, or CJK glyphs.
For Hindi, Arabic, Mandarin, and Tamil explanations, the download
button automatically falls back to a UTF-8 `.txt` file so no content is
ever lost or garbled.
