# 🩺 MedAnalyze AI

**MedAnalyze AI** is a professional, intelligent medical report analysis platform built with Python and Streamlit. It uses the state-of-the-art **Groq Cloud API** (Llama 3.1 & 3.3 models) to extract, translate, and explain complex medical reports in simple, everyday language.

Whether you upload a PDF, JPEG, or PNG, MedAnalyze AI instantly breaks down the jargon, highlights abnormal lab values, extracts patient details, and allows you to chat interactively with an AI grounded entirely in your report.

![MedAnalyze AI Demo Placeholder](https://via.placeholder.com/1000x500.png?text=MedAnalyze+AI+Dashboard)

---

## ✨ Key Features (v3.1)

### 1. 📤 Universal Report Upload
- **Formats Supported**: PDF, JPG, JPEG, and PNG.
- **Multilingual Output**: Select from 7 supported languages (English, Spanish, French, Hindi, Chinese, Arabic, German). The AI will generate the entire explanation in your chosen language.
- **Parallel Processing**: AI Explanation, Lab Extraction, and Patient Detail Extraction run simultaneously for lightning-fast results.

### 2. 🏥 Patient Overview
- Automatically extracts patient demographics and metadata from the raw report text, including Name, Age, Gender, DOB, Lab Name, Doctor, and Report ID.
- Displays extraction statistics (Words Extracted, Character Count, Processing Time).

### 3. 🤖 Intelligent AI Analysis
- **Health Score Gauge**: A visual 0-100 score computed automatically based on the ratio of normal, borderline, and critical findings in your report.
- **Structured Breakdown**: Parses the AI's explanation into distinct UI cards for **Summary**, **Abnormal / Notable Values**, and **Recommended Next Steps**.
- **Smart Key Findings**: Automatically highlights critical warnings (🔴), notable borderline values (🟡), and normal readings (🟢).

### 4. 🧪 Lab Results & Trend Analysis
- Extracts all numerical lab test results into a clean, structured table.
- Automatically calculates status (Low, Normal, High) based on the test's normal range.
- **Trend Tracking**: Compares current test values against previously uploaded reports in your session history to show trend arrows (↗ Trending Up, ↘ Trending Down, or → Stable).

### 5. 📖 Medical Term Explainer
- An interactive, expandable knowledge base for 17 common lab tests (Hemoglobin, WBC, Creatinine, HbA1c, etc.).
- Explains what the test measures, its standard normal range, and specifically what dangerously high or low values could indicate.

### 6. 💬 Dedicated AI Assistant (Q&A)
- A separated chat interface specifically for asking follow-up questions about your report.
- **Context-Grounded**: The AI uses strict system prompts to only answer questions based on the uploaded report and refuses to provide ungrounded medical diagnoses.

### 7. 📥 Export & Re-Analyze
- **PDF Export**: Download a beautifully formatted PDF of your AI explanation, complete with Unicode language support and medical disclaimers.
- **Re-Analyze**: Instantly switch the target language or the backing AI model (Llama 3.3 70B vs Llama 3.1 8B) without having to re-upload the file.

---

## 🛠️ Technology Stack

- **Frontend**: [Streamlit](https://streamlit.io/) with custom HTML/CSS (Glassmorphism, CSS Grid, Custom SVG Animations).
- **Backend**: Pure Python.
- **AI Inference**: [Groq Cloud API](https://groq.com/).
- **Text Extraction**: `pdfplumber` (for PDFs) and `pytesseract` / OpenCV (for images).
- **PDF Generation**: `fpdf2` with custom font subsetting.

---

## 🚀 Installation & Setup

### Prerequisites
- Python 3.10+
- [Tesseract OCR](https://github.com/tesseract-ocr/tesseract) installed on your system (required for image extraction).
- A free API key from [Groq Cloud](https://console.groq.com/).

### 1. Clone the repository
```bash
git clone https://github.com/yourusername/medical_report_analyzer.git
cd medical_report_analyzer
2. Set up a Virtual Environment
bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Mac/Linux
source .venv/bin/activate
3. Install Dependencies
bash
pip install -r requirements.txt
4. Configure API Keys
Create a .streamlit/secrets.toml file in the root directory and add your Groq API key:

toml
GROQ_API_KEY = "gsk_your_api_key_here"
(Alternatively, you can create a .env file or export the key to your system environment variables).

5. Run the Application
bash
streamlit run app.py
The app will launch locally at http://localhost:8501.

🔒 Privacy & Security Note
This application is built as a proof-of-concept. It is not HIPAA compliant. Do not upload real patient data containing Protected Health Information (PHI) to public APIs unless you have a Business Associate Agreement (BAA) with the provider.

By default, this app uses Groq Cloud for inference. Be sure to review Groq's privacy policy regarding data retention.

📜 Disclaimer
MedAnalyze AI is for informational and educational purposes only. It does not replace professional medical advice, diagnosis, or treatment. Always consult a qualified healthcare provider regarding any medical condition or laboratory results.
