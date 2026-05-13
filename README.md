# 🏥 MediScan AI — Medical Report Analyser

> An AI-powered web application that reads medical reports, extracts findings, masks private information, generates plain-language summaries, and answers medical questions — all running locally without any external APIs.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)
![Flask](https://img.shields.io/badge/Flask-2.3-lightgrey?logo=flask)
![HuggingFace](https://img.shields.io/badge/HuggingFace-Transformers-orange?logo=huggingface)
![License](https://img.shields.io/badge/License-MIT-green)

---

## 📌 Table of Contents

- [Project Description](#-project-description)
- [Features](#-features)
- [Tech Stack](#-tech-stack)
- [System Architecture](#-system-architecture)
- [Folder Structure](#-folder-structure)
- [Installation](#-installation)
- [Usage](#-usage)
- [Example Input & Output](#-example-input--output)
- [Future Scope](#-future-scope)
- [Contributors](#-contributors)
- [License](#-license)

---

## 📖 Project Description

MediScan AI is a full-stack Flask web application designed to help patients, caregivers, and healthcare professionals understand complex medical reports quickly and safely.

A user uploads a scanned or digital medical report (PDF, JPG, PNG). The system automatically:

1. Extracts text using OCR
2. Cleans and normalises the raw OCR output
3. Masks sensitive personal information (names, phone numbers, IDs)
4. Highlights medical entities with plain-language tooltips
5. Generates a structured clinical summary and a simple "explain like I'm 12" version
6. Retrieves relevant medical knowledge from a local knowledge base
7. Answers follow-up questions about the report

Everything runs **100% locally** — no data is sent to any external API.

---

## ✨ Features

| Feature | Description |
|---|---|
| 📄 **OCR Extraction** | Reads text from scanned PDFs and images using Tesseract with multi-config voting |
| 🧹 **Text Normalisation** | Fixes OCR errors, ligatures, broken lines, and medical abbreviation misspellings |
| 🔒 **Privacy Masking** | Automatically redacts patient names, phone numbers, email addresses, and IDs |
| 🏷️ **Entity Highlighting** | Colour-coded hover tooltips for 200+ medical terms using SciSpaCy NER |
| 📝 **Dual Summaries** | Clinical summary (for professionals) + ELI12 summary (for patients/families) |
| 🔍 **InsightEngine Search** | Hybrid BM25 + TF-IDF knowledge retrieval from MedQuAD (47,000+ QA pairs) and MedlinePlus |
| 💬 **Report Q&A** | Ask natural-language questions about the uploaded report |
| 📊 **Lab Value Extraction** | Detects and flags abnormal lab results with reference ranges |
| 📥 **PDF Export** | Download extracted text + both summaries as a formatted PDF |
| 👤 **User Accounts** | Register, login, per-user report history with dashboard |

---

## 🛠️ Tech Stack

### Backend
| Technology | Purpose |
|---|---|
| **Python 3.10+** | Core language |
| **Flask 2.3** | Web framework and routing |
| **pytesseract** | OCR engine wrapper (Tesseract 5) |
| **pdf2image / pypdf** | PDF-to-image conversion and native text extraction |
| **Pillow** | Image preprocessing (contrast, rotation, binarisation) |
| **spaCy + SciSpaCy** | Biomedical Named Entity Recognition (`en_core_sci_sm`) |
| **HuggingFace Transformers** | `distilbart-cnn-12-6` for summarisation, `flan-t5-small` for ELI12 rewriting |
| **DistilBERT** | `distilbert-base-cased-distilled-squad` for extractive Q&A |
| **scikit-learn** | TF-IDF vectoriser for knowledge retrieval |
| **rank-bm25** | BM25 Okapi ranking for InsightEngine |
| **bcrypt** | Secure password hashing |
| **ReportLab** | PDF export generation |

### Frontend
| Technology | Purpose |
|---|---|
| **HTML5 / CSS3 / JavaScript** | UI templates rendered by Flask/Jinja2 |
| **Instrument Serif / Sans** | Typography |

### Data
| Dataset | Purpose |
|---|---|
| **MedQuAD** | 47,457 medical Q&A pairs (NIH-sourced, CC BY licence) |
| **MedlinePlus XML** | Health topic knowledge base (symptoms, treatments, overviews) |

---

## 🏗️ System Architecture

```
User Browser
     │
     ▼
┌─────────────────────────────────────────────────────┐
│                     Flask App (app.py)              │
│                                                     │
│  /upload ──► OCR ──► Normalise ──► Mask ──► NER    │
│                                          │           │
│                                    Summarise         │
│                                    (Normal + ELI12)  │
│                                          │           │
│                                    InsightEngine     │
│                                    (Knowledge Fetch) │
│                                          │           │
│                               ◄── summary.html ◄──  │
│                                                     │
│  /ask-report ──► DistilBERT QA ──► JSON answer     │
│  /insights/query ──► BM25+TF-IDF ──► JSON results  │
│  /export-pdf ──► ReportLab ──► PDF download         │
└─────────────────────────────────────────────────────┘
     │
     ▼
┌──────────────────┐    ┌──────────────────────────┐
│ SQLite (mediscan.db) │ │   data/medquad_qa.json   │
│ users + analyses     │ │   data/medical_kb.json   │
└──────────────────┘    └──────────────────────────┘
```

### Pipeline — step by step

```
Upload (PDF / Image)
        │
        ▼
  [1] OCR Extraction          ← pytesseract, multi-config voting, OSD rotation
        │
        ▼
  [2] Text Normalisation      ← ligatures, broken lines, unit spacing
        │
        ▼
  [3] OCR Post-processing     ← medical spell corrections, lab value parsing
        │
        ▼
  [4] Privacy Masking         ← regex: names, phones, emails, IDs → [MASKED]
        │
        ▼
  [5] Entity Highlighting     ← SciSpaCy NER + PhraseMatcher → <mark> HTML
        │
        ▼
  [6] Summarisation           ← distilbart-cnn-12-6 (abstractive)
        │
        ▼
  [7] ELI12 Rewriting         ← flan-t5-small + medical glossary injection
        │
        ▼
  [8] Knowledge Retrieval     ← InsightEngine: BM25 + TF-IDF + RRF fusion
        │
        ▼
  [9] Render summary.html     ← extracted text, summaries, insights, lab results
```

---

## 📁 Folder Structure

```
MediScan-AI/
│
├── app.py                      # Main Flask application
├── auth.py                     # SQLAlchemy models + auth helpers
├── config.py                   # App/database configuration
├── requirements.txt            # Python dependencies
├── env.example                 # Environment variable template
├── evaluation_pipeline.py      # Evaluation runner (root-level)
├── evaluation_quality_report.json  # Latest evaluation snapshot
├── evaluation_results.csv      # Latest evaluation outputs
│
├── utils/
│   ├── ocr_handler.py          # OCR extraction (Tesseract, multi-config)
│   ├── text_normalizer.py      # OCR text cleaning and normalisation
│   ├── ocr_postprocessor.py    # Medical corrections + lab value parsing
│   ├── privacy.py              # PII masking (names, phones, IDs, emails)
│   ├── entity_highlighter.py   # SciSpaCy NER + medical tooltip map
│   ├── summarizer.py           # Summarisation pipeline (normal + ELI12)
│   ├── report_qa.py            # DistilBERT extractive Q&A
│   ├── insight_engine.py       # Hybrid BM25+TF-IDF knowledge retrieval
│   ├── medical_assistant.py    # Intent-aware medical question answering
│   └── pdf_exporter.py         # ReportLab PDF generation
│
├── data/
│   ├── medquad_qa.json         # 47,457 NIH medical Q&A pairs
│   ├── medical_knowledge_base.json  # MedlinePlus health topics
│   └── evaluation_dataset.json     # Evaluation ground-truth reports
│
├── scripts/
│   ├── build_med_kb.py         # Build KB from MedlinePlus XML
│   ├── build_medquad_kb.py     # Build KB from MedQuAD XML dataset
│   └── quality_check.py        # Pass/fail gate checks on evaluation output
│
├── templates/
│   ├── landing.html            # Public landing page
│   ├── index.html              # Upload page (requires login)
│   ├── summary.html            # Results display page
│   ├── dashboard.html          # User dashboard
│   ├── history.html            # Per-user report history
│   ├── login.html              # Login page
│   ├── signup.html             # Registration page
│   ├── about.html              # About page
│   └── how-it-works.html       # Pipeline walkthrough page
│
├── uploads/                    # Temporary uploaded files
└── static/                     # CSS, JS, fonts, images
```

---

## ⚙️ Installation

### Prerequisites

- Python 3.10 or higher
- [Tesseract OCR 5](https://github.com/UB-Mannheim/tesseract/wiki) installed on your system
- [Poppler](https://github.com/oschwartz10612/poppler-windows/releases/) (for PDF rendering) — Windows only
- Git

---

### Step 1 — Clone the repository

```bash
git clone https://github.com/your-username/mediscan-ai.git
cd mediscan-ai
```

### Step 2 — Create and activate a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

### Step 3 — Install dependencies

```bash
pip install -r requirements.txt
```

### Step 4 — Configure environment variables

Use `env.example` as reference and set runtime variables in your shell before launching the app:

```bash
# Windows (PowerShell)
$env:SECRET_KEY="your-long-random-secret"
# Optional (Windows): $env:POPPLER_PATH="C:\Program Files\poppler\Library\bin"

# macOS / Linux
export SECRET_KEY="your-long-random-secret"
# Optional: export POPPLER_PATH="/usr/local/bin"
```

### Step 5 — Install the SciSpaCy biomedical model

```bash
pip install https://s3-us-west-2.amazonaws.com/ai2-s2-scispacy/releases/v0.5.1/en_core_sci_sm-0.5.1.tar.gz
```

### Step 6 — Configure Poppler path (Windows only, if needed)

Open `utils/ocr_handler.py` and update:

```python
POPPLER_PATH = r"C:\path\to\your\poppler\bin"
```

On Linux/macOS, install via package manager and remove the `poppler_path` argument:

```bash
# Ubuntu / Debian
sudo apt-get install poppler-utils

# macOS
brew install poppler
```

### Step 7 — Build the knowledge base

```bash
# From MedlinePlus XML (place medlineplus.xml in data/)
python scripts/build_med_kb.py

# From MedQuAD (place MedQuAD dataset folder in datasets/)
python scripts/build_medquad_kb.py
```

### Step 8 — Run the application

```bash
python app.py
```

Open your browser at: **http://localhost:5000**

---

## 🚀 Usage

1. **Register** an account at `/signup`
2. **Login** at `/login`
3. Go to **Analyse** from the dashboard
4. **Upload** a medical report — PDF, JPG, or PNG (max 25 MB)
5. Wait for processing (~15–30 seconds depending on hardware)
6. View:
   - Highlighted extracted text with hover tooltips
   - Clinical summary (structured sections)
   - ELI12 summary (plain language for patients)
   - Medical insights from the knowledge base
   - Lab value flags
7. **Ask a question** about the report in the Q&A box
8. **Export** the results as a PDF
9. View your **History** at `/history`

---

## 📋 Example Input & Output

### Input
A scanned blood test report (PDF) containing:
```
Patient Name: John Doe
HbA1c: 9.2%    Fasting Glucose: 198 mg/dL
Creatinine: 2.1 mg/dL    eGFR: 38 mL/min
```

### Output — Privacy Masked Text
```
Patient Name: [NAME]
HbA1c: 9.2%    Fasting Glucose: 198 mg/dL
Creatinine: 2.1 mg/dL    eGFR: 38 mL/min
```

### Output — Clinical Summary
```
DIAGNOSIS / IMPRESSION
────────────────────────────────
  • Uncontrolled diabetes mellitus (HbA1c 9.2%)

KEY FINDINGS
────────────────────────────────
  • HbA1c: 9.2% (above range; ref 4.0–5.6%)
  • Fasting Glucose: 198 mg/dL (above range)
  • Creatinine: 2.1 mg/dL (elevated)
  • eGFR: 38 mL/min (reduced)

SUGGESTED FOLLOW-UP
────────────────────────────────
  • Review glycemic control and repeat blood sugar profile as advised.
  • Track kidney function and assess hydration and medication impact.
```

### Output — ELI12 Summary
```
Here is the report in simple words:

  • Your blood sugar has been too high for a long time (HbA1c is 9.2%)
  • Your kidneys are not filtering blood as well as they should
  • The doctor wants to check your sugar and kidneys again soon

📋 Medical Terms in This Report:
  • Creatinine: a waste product; high levels mean kidney problems
  • Egfr: measures how well kidneys are filtering blood
  • Hba1c: average blood sugar over 2-3 months
```

### Output — Insights Panel
> Related conditions retrieved: **Diabetes Mellitus**, **Chronic Kidney Disease**, **Hyperglycemia** — each with symptoms, causes, treatment, and when to seek help.

---

## 🔮 Future Scope

- **Full Flask-Login integration** — migrate all session checks to Flask-Login decorators and role-aware access control
- **Multi-language support** — OCR and summarisation in regional languages (Hindi, Tamil, etc.)
- **Voice output** — text-to-speech for ELI12 summaries for low-literacy users
- **Trend tracking** — graph lab values over multiple uploaded reports (e.g. HbA1c trend over 6 months)
- **Specialist routing** — automatically suggest which specialist to consult based on findings
- **Mobile app** — React Native wrapper for on-device report scanning
- **Semantic search upgrade** — enable the `sentence-transformers` hybrid retrieval path in InsightEngine for more accurate knowledge matching
- **Doctor notes integration** — allow doctors to annotate and append notes to patient reports
- **DICOM support** — extend OCR pipeline to handle radiology DICOM files
- **Rate limiting** — add Flask-Limiter to prevent abuse of upload and QA endpoints

---

## 👥 Contributors

| Name | Role |
|---|---|
| [Your Name Here] | Lead Developer |
| [Teammate Name] | [Role] |
| [Guide/Supervisor] | Project Guide |

---

## 📄 License

This project is licensed under the **MIT License**.

```
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT.
```

---

### Data Licences

- **MedQuAD** dataset: Creative Commons Attribution 4.0 International (CC BY 4.0)
  — Ben Abacha & Demner-Fushman, BMC Bioinformatics 2019
- **MedlinePlus**: National Library of Medicine — see [copyright notice](https://medlineplus.gov/copyright.html)

---

> ⚠️ **Medical Disclaimer**: MediScan AI is a research and educational tool. It does not provide medical advice, diagnosis, or treatment. Always consult a qualified healthcare professional for medical decisions.
