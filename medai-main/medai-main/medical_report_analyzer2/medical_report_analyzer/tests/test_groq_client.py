"""
test_groq_client.py
Validates the Groq wrapper's graceful-fallback behavior (no API key,
invalid key, simulated API failure) and, if a real GROQ_API_KEY is
present in the environment, exercises one live call as a smoke test.

These tests never let a missing/invalid key or network issue crash the
suite — that graceful-degradation behavior is exactly what's being
verified.
"""

import os
import sys
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.groq_client import (
    explain_report,
    get_client,
    GroqClientError,
    SUPPORTED_LANGUAGES,
)

SAMPLE_REPORT = "WBC count: 11.2 x10^9/L (High). Patient advised follow-up CBC."


def test_missing_api_key_falls_back():
    explanation, used_live = explain_report(
        api_key="", report_text=SAMPLE_REPORT, language="English"
    )
    assert used_live is False
    assert "Offline Fallback Mode" in explanation
    assert "does not replace professional medical advice" in explanation
    print("test_missing_api_key_falls_back: ALL CHECKS PASSED")


def test_get_client_raises_without_key():
    try:
        get_client("")
        raised = False
    except GroqClientError:
        raised = True
    assert raised, "get_client should raise GroqClientError with an empty key"
    print("test_get_client_raises_without_key: ALL CHECKS PASSED")


def test_unsupported_language_defaults_to_english():
    explanation, _ = explain_report(
        api_key="", report_text=SAMPLE_REPORT, language="Klingon"
    )
    assert "[Offline Fallback Mode — English]" in explanation
    print("test_unsupported_language_defaults_to_english: ALL CHECKS PASSED")


def test_simulated_api_failure_falls_back_gracefully():
    """Simulate a live-looking key whose API call fails (bad key / network
    error / timeout) and confirm the wrapper degrades gracefully instead
    of raising."""
    with patch("backend.groq_client.Groq") as MockGroq:
        instance = MockGroq.return_value
        instance.chat.completions.create.side_effect = Exception("simulated timeout")

        explanation, used_live = explain_report(
            api_key="fake-key-for-test", report_text=SAMPLE_REPORT, language="Spanish"
        )
        assert used_live is False
        assert "Offline Fallback Mode" in explanation
    print("test_simulated_api_failure_falls_back_gracefully: ALL CHECKS PASSED")


def test_simulated_successful_api_call():
    """Mock a successful Groq response to validate the happy path parsing
    logic without making a real network call."""
    with patch("backend.groq_client.Groq") as MockGroq:
        mock_message = MagicMock()
        mock_message.content = "Your white blood cell count is a bit high, which can mean your body is fighting something."
        mock_choice = MagicMock()
        mock_choice.message = mock_message
        mock_response = MagicMock()
        mock_response.choices = [mock_choice]

        instance = MockGroq.return_value
        instance.chat.completions.create.return_value = mock_response

        explanation, used_live = explain_report(
            api_key="fake-key-for-test", report_text=SAMPLE_REPORT, language="English"
        )
        assert used_live is True
        assert "white blood cell" in explanation.lower()
    print("test_simulated_successful_api_call: ALL CHECKS PASSED")


def test_live_api_smoke_test_if_key_present():
    """Optional: only runs a real API call if a real key is exported in
    the environment. This keeps the suite fully runnable offline/in CI."""
    real_key = os.environ.get("GROQ_API_KEY", "")
    if not real_key:
        print("test_live_api_smoke_test_if_key_present: SKIPPED (no GROQ_API_KEY set)")
        return

    explanation, used_live = explain_report(
        api_key=real_key, report_text=SAMPLE_REPORT, language="English"
    )
    assert isinstance(explanation, str) and len(explanation) > 0
    print(f"test_live_api_smoke_test_if_key_present: ALL CHECKS PASSED (used_live_api={used_live})")


def test_supported_languages_list_sane():
    assert "English" in SUPPORTED_LANGUAGES
    assert "Hindi" in SUPPORTED_LANGUAGES
    assert "Tamil" in SUPPORTED_LANGUAGES
    assert len(SUPPORTED_LANGUAGES) >= 5
    print("test_supported_languages_list_sane: ALL CHECKS PASSED")


if __name__ == "__main__":
    test_missing_api_key_falls_back()
    test_get_client_raises_without_key()
    test_unsupported_language_defaults_to_english()
    test_simulated_api_failure_falls_back_gracefully()
    test_simulated_successful_api_call()
    test_live_api_smoke_test_if_key_present()
    test_supported_languages_list_sane()
