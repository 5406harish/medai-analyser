"""
run_all_tests.py
Single entry point for the "Automated Verification Loop" described in
the project spec. Runs every internal self-test module and prints a
clear PASS/FAIL summary. Exits with code 1 if anything fails, so it can
also be wired into CI.

Usage:
    python tests/run_all_tests.py
"""

import sys
import os
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests import test_app_smoke
from tests import test_auth
from tests import test_extractor
from tests import test_pdf_export
from tests import test_groq_client


TEST_FUNCTIONS = [
    ("App compiles", test_app_smoke.test_app_compiles),
    ("Backend modules import", test_app_smoke.test_backend_imports),
    ("App module imports cleanly", test_app_smoke.test_app_module_imports_under_streamlit_stub),
    ("Auth: full suite", test_auth.test_auth),
    ("Extractor: PDF generation/extraction", test_extractor.test_pdf_generation),
    ("Extractor: image OCR extraction", test_extractor.test_image_ocr_extraction),
    ("Extractor: unsupported file type", test_extractor.test_unsupported_file_type),
    ("Extractor: dispatcher routing", test_extractor.test_dispatcher_routes_correctly),
    ("PDF export: English PDF", test_pdf_export.test_pdf_generation_english),
    ("PDF export: multilingual fallback", test_pdf_export.test_pdf_generation_multilingual),
    ("PDF export: TXT fallback content", test_pdf_export.test_txt_fallback_content),
    ("PDF export: download dispatcher", test_pdf_export.test_generate_download_dispatcher),
    ("Groq client: missing key fallback", test_groq_client.test_missing_api_key_falls_back),
    ("Groq client: get_client raises without key", test_groq_client.test_get_client_raises_without_key),
    ("Groq client: unsupported language default", test_groq_client.test_unsupported_language_defaults_to_english),
    ("Groq client: simulated API failure fallback", test_groq_client.test_simulated_api_failure_falls_back_gracefully),
    ("Groq client: simulated successful call", test_groq_client.test_simulated_successful_api_call),
    ("Groq client: live smoke test (optional)", test_groq_client.test_live_api_smoke_test_if_key_present),
    ("Groq client: supported languages sane", test_groq_client.test_supported_languages_list_sane),
]


def main():
    results = []
    for name, fn in TEST_FUNCTIONS:
        try:
            fn()
            results.append((name, True, None))
        except Exception as e:
            results.append((name, False, f"{e}\n{traceback.format_exc()}"))

    print("\n" + "=" * 70)
    print("BUILD-TEST-FIX VALIDATION SUMMARY")
    print("=" * 70)
    passed = 0
    for name, ok, err in results:
        status = "PASS" if ok else "FAIL"
        print(f"[{status}] {name}")
        if not ok:
            print(f"        -> {err.splitlines()[0]}")
        passed += int(ok)

    print("-" * 70)
    print(f"{passed}/{len(results)} checks passed")
    print("=" * 70)

    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
