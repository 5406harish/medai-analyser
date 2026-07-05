"""
groq_client.py
Wraps the Groq Cloud SDK to translate/explain a medical report's contents
in plain, everyday language, in the user's chosen language.

Designed to fail *gracefully*: if the GROQ_API_KEY is missing, invalid,
the SDK isn't installed, or the request errors/times out, a clearly
labeled offline fallback explanation is produced instead of crashing
the app.
"""

import json
import logging
import re
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)


try:
    from groq import Groq
    _GROQ_SDK_AVAILABLE = True
except ImportError:
    _GROQ_SDK_AVAILABLE = False

DEFAULT_MODEL = "llama-3.3-70b-versatile"
FALLBACK_MODEL = "llama-3.1-8b-instant"

SUPPORTED_LANGUAGES = [
    "English",
    "Spanish",
    "French",
    "Hindi",
    "Arabic",
    "Mandarin",
    "Tamil",
]

_SYSTEM_PROMPT_TEMPLATE = """You are a careful, compassionate medical-literacy assistant.
A patient has uploaded a medical report and wants it explained in {language}.

Your task:
1. Summarize the key findings in plain, everyday {language} — avoid jargon; when a
   medical term is unavoidable, briefly explain what it means in parentheses.
2. Highlight any values that are flagged as abnormal, high, or low, and explain in
   simple terms what that could generally indicate (without diagnosing).
3. Suggest general next steps (e.g., "discuss this result with your doctor"),
   never a definitive diagnosis or treatment plan.
4. Keep a warm, reassuring, non-alarming tone.
5. Respond ENTIRELY in {language}.
6. End with a short reminder that this is not a substitute for professional
   medical advice.

Do not invent findings that are not present in the report text."""


class GroqClientError(Exception):
    """Raised when the Groq client cannot be constructed (e.g. no API key)."""


def get_client(api_key: str):
    if not _GROQ_SDK_AVAILABLE:
        raise GroqClientError("The 'groq' Python package is not installed.")
    if not api_key or not api_key.strip():
        raise GroqClientError("No Groq API key was provided.")
    return Groq(api_key=api_key)


def _offline_fallback_explanation(report_text: str, language: str) -> str:
    """A rule-based, non-LLM fallback so the app never hard-fails."""
    snippet = report_text.strip().replace("\n", " ")
    if len(snippet) > 500:
        snippet = snippet[:500].rsplit(" ", 1)[0] + "..."

    note = {
        "English": "AI explanation service is temporarily unavailable, so here is a raw excerpt of your report instead.",
        "Spanish": "El servicio de explicación por IA no está disponible temporalmente, así que aquí tienes un extracto de tu informe.",
        "French": "Le service d'explication par IA est temporairement indisponible ; voici donc un extrait brut de votre rapport.",
        "Hindi": "एआई व्याख्या सेवा अस्थायी रूप से अनुपलब्ध है, इसलिए यहाँ आपकी रिपोर्ट का एक अंश दिया गया है।",
        "Arabic": "خدمة الشرح بالذكاء الاصطناعي غير متاحة مؤقتًا، لذا إليك مقتطفًا من تقريرك.",
        "Mandarin": "AI 解释服务暂时不可用，以下是您报告的原始摘录。",
        "Tamil": "AI விளக்க சேவை தற்காலிகமாக கிடைக்கவில்லை, எனவே இது உங்கள் அறிக்கையின் ஒரு பகுதி.",
    }.get(language, "AI explanation service is temporarily unavailable, so here is a raw excerpt of your report instead.")

    return (
        f"[Offline Fallback Mode — {language}]\n\n"
        f"{note}\n\n"
        f"--- Report excerpt ---\n{snippet}\n\n"
        "Reminder: This tool is for informational purposes only and does not "
        "replace professional medical advice. Please consult a qualified "
        "healthcare provider to interpret your results."
    )


def _strip_markdown_noise(text: str) -> str:
    # Keep formatting light for PDF export later
    return re.sub(r"\n{3,}", "\n\n", text.strip())


def explain_report(
    api_key: str,
    report_text: str,
    language: str = "English",
    model: str = DEFAULT_MODEL,
    max_tokens: int = 1200,
) -> tuple[str, bool]:
    """
    Returns a tuple of (explanation_text, used_live_api: bool).
    Never raises — always returns *something* usable to the UI.
    """
    if language not in SUPPORTED_LANGUAGES:
        language = "English"

    truncated_report = report_text[:12000]  # guard against oversized prompts

    try:
        client = get_client(api_key)
    except GroqClientError as e:
        logger.warning("Groq client unavailable: %s", e)
        return _offline_fallback_explanation(report_text, language), False

    system_prompt = _SYSTEM_PROMPT_TEMPLATE.format(language=language)
    user_prompt = (
        "Here is the extracted medical report text. Please explain it as "
        f"instructed, entirely in {language}:\n\n---\n{truncated_report}\n---"
    )

    models_to_try = [model, FALLBACK_MODEL] if model != FALLBACK_MODEL else [model]

    last_error = None
    for candidate_model in models_to_try:
        try:
            response = client.chat.completions.create(
                model=candidate_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                max_tokens=max_tokens,
                temperature=0.3,
            )
            content = response.choices[0].message.content
            if content and content.strip():
                return _strip_markdown_noise(content), True
        except Exception as e:  # network errors, auth errors, rate limits, timeouts
            last_error = e
            logger.warning("Groq call failed for model %s: %s", candidate_model, e)
            continue

    logger.error("All Groq model attempts failed: %s", last_error)
    return _offline_fallback_explanation(report_text, language), False


_QA_SYSTEM_PROMPT = """You are a knowledgeable and compassionate medical-literacy assistant.
The user has uploaded a medical report and received an AI explanation of it.
Now they have a follow-up question about their report.

Rules:
1. Answer ONLY based on the report text and explanation provided — do not invent information.
2. Keep answers concise (2–5 sentences), plain, and easy to understand.
3. Avoid medical jargon; when unavoidable, briefly explain the term.
4. Never provide a diagnosis or treatment recommendation.
5. If the question cannot be answered from the report, say so clearly.
6. Always end with a brief reminder to consult a healthcare provider.
7. Respond in the same language as the question."""

_QA_FALLBACK = (
    "I'm unable to connect to the AI service right now to answer your question. "
    "Please try again shortly, or consult your healthcare provider directly. "
    "Reminder: This tool does not replace professional medical advice."
)


def answer_question(
    api_key: str,
    report_text: str,
    explanation: str,
    question: str,
    model: str = DEFAULT_MODEL,
) -> tuple[str, bool]:
    """
    Answer a follow-up question about the report using report context.
    Returns (answer_text, used_live_api: bool).
    Never raises — always returns something usable.
    """
    try:
        client = get_client(api_key)
    except GroqClientError as e:
        logger.warning("Groq client unavailable for Q&A: %s", e)
        return _QA_FALLBACK, False

    context = (
        f"--- Medical Report (excerpt) ---\n{report_text[:6000]}\n\n"
        f"--- AI Explanation Already Provided ---\n{explanation[:3000]}\n\n"
        f"--- User Question ---\n{question}"
    )

    models_to_try = [model, FALLBACK_MODEL] if model != FALLBACK_MODEL else [model]
    last_error = None

    for candidate_model in models_to_try:
        try:
            response = client.chat.completions.create(
                model=candidate_model,
                messages=[
                    {"role": "system", "content": _QA_SYSTEM_PROMPT},
                    {"role": "user", "content": context},
                ],
                max_tokens=600,
                temperature=0.3,
            )
            content = response.choices[0].message.content
            if content and content.strip():
                return _strip_markdown_noise(content), True
        except Exception as e:
            last_error = e
            logger.warning("Q&A Groq call failed for model %s: %s", candidate_model, e)
            continue

    logger.error("All Q&A model attempts failed: %s", last_error)
    return _QA_FALLBACK, False


# --------------------------------------------------------------------------
# Lab Value Extraction
# --------------------------------------------------------------------------
_LAB_EXTRACT_PROMPT = """Extract ALL laboratory test results from this medical report.
Return a JSON array. Each item MUST have exactly these keys:
- "test": test name (string)
- "value": measured value with unit as string (e.g. "10.5 g/dL")
- "numeric": numeric value only as float, or null if not parseable
- "unit": unit of measurement as string, or null
- "normal_range_text": normal range text (e.g. "13-17" or "70-110 mg/dL"), or null
- "normal_low": numeric lower bound of normal range as float, or null
- "normal_high": numeric upper bound of normal range as float, or null

Return ONLY the raw JSON array. No explanation, no markdown code blocks, no extra text."""


def extract_lab_values(
    api_key: str,
    report_text: str,
    model: str = DEFAULT_MODEL,
) -> list:
    """
    Extract structured lab test values from report text.
    Returns list of dicts. Never raises — returns [] on failure.
    """
    try:
        client = get_client(api_key)
    except GroqClientError:
        return []

    truncated = report_text[:8000]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _LAB_EXTRACT_PROMPT},
                {"role": "user", "content": f"Extract lab values from this report:\n\n{truncated}"},
            ],
            max_tokens=1500,
            temperature=0.05,
        )
        content = response.choices[0].message.content.strip()
        # Strip any accidental markdown wrapping
        content = re.sub(r'^```(?:json)?\s*', '', content)
        content = re.sub(r'\s*```$', '', content)
        data = json.loads(content)
        if isinstance(data, list):
            return data[:25]
        return []
    except Exception as e:
        logger.warning("Lab value extraction failed: %s", e)
        return []


# --------------------------------------------------------------------------
# Patient Detail Extraction
# --------------------------------------------------------------------------
_PATIENT_EXTRACT_PROMPT = """Extract patient and report metadata from this medical report.
Return a JSON object with exactly these keys (use null for any missing field):
- "name": patient full name
- "age": age as string (e.g. "34 years")
- "gender": gender
- "dob": date of birth as string
- "test_date": date of the test/report
- "doctor": referring or ordering doctor name
- "lab": laboratory or hospital name
- "report_id": report or accession number

Return ONLY the raw JSON object. No explanation, no markdown, no extra text."""


def extract_patient_details(
    api_key: str,
    report_text: str,
    model: str = DEFAULT_MODEL,
) -> dict:
    """
    Extract patient demographics and report metadata from report text.
    Returns dict. Never raises — returns {} on failure.
    """
    try:
        client = get_client(api_key)
    except GroqClientError:
        return {}

    truncated = report_text[:4000]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _PATIENT_EXTRACT_PROMPT},
                {"role": "user", "content": f"Extract patient info from:\n\n{truncated}"},
            ],
            max_tokens=400,
            temperature=0.05,
        )
        content = response.choices[0].message.content.strip()
        content = re.sub(r'^```(?:json)?\s*', '', content)
        content = re.sub(r'\s*```$', '', content)
        data = json.loads(content)
        if isinstance(data, dict):
            return data
        return {}
    except Exception as e:
        logger.warning("Patient detail extraction failed: %s", e)
        return {}


# --------------------------------------------------------------------------
# Doctor Prep Sheet Generation
# --------------------------------------------------------------------------
_DOCTOR_PREP_PROMPT = """You are a clinical preparation assistant.
Your task is to review the patient's medical report and:
1. Draft 4-5 precise, non-alarmist questions the patient should ask their primary care physician regarding any abnormal, borderline, or notable values.
2. Create a concise "Clinical Handout Summary" in a professional, dense medical format (listing patient metadata, abnormal findings with reference ranges, and potential clinical context to discuss).

Keep the tone professional, clinical, and helpful. Respond entirely in {language}."""


def _offline_fallback_doctor_prep(report_text: str, language: str) -> str:
    # A friendly rule-based offline fallback for doctor prep questions
    return (
        f"### 🩺 Doctor Consultation Prep (Offline Mode)\n\n"
        f"Here are general questions you may want to ask your doctor regarding your report:\n\n"
        f"1. **Understanding the Results:** Can you explain the main findings in my report and what they mean for my health?\n"
        f"2. **Abnormal Values:** I noticed some test values might be out of range. What are the potential causes for these levels?\n"
        f"3. **Next Steps:** Do you recommend repeating any of these tests, or should I see a specialist?\n"
        f"4. **Lifestyle Changes:** Are there any dietary, exercise, or lifestyle modifications I should make based on these results?\n\n"
        f"### 📋 Clinical Summary Handout\n"
        f"**Source File:** Raw report text loaded (approx. {len(report_text.split())} words).\n\n"
        f"*Note: Please provide your Groq API key to generate a personalized question list and clinical handout based on your specific report findings.*"
    )


def generate_doctor_prep(
    api_key: str,
    report_text: str,
    language: str = "English",
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Generate doctor questions and clinical handout summary.
    Returns markdown string. Never raises — returns offline fallback on failure.
    """
    if language not in SUPPORTED_LANGUAGES:
        language = "English"

    try:
        client = get_client(api_key)
    except GroqClientError:
        return _offline_fallback_doctor_prep(report_text, language)

    truncated = report_text[:6000]
    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": _DOCTOR_PREP_PROMPT.format(language=language)},
                {"role": "user", "content": f"Review this report and generate a doctor prep sheet:\n\n{truncated}"},
            ],
            max_tokens=800,
            temperature=0.3,
        )
        content = response.choices[0].message.content
        if content and content.strip():
            return _strip_markdown_noise(content)
        return _offline_fallback_doctor_prep(report_text, language)
    except Exception as e:
        logger.warning("Doctor prep generation failed: %s", e)
        return _offline_fallback_doctor_prep(report_text, language)
