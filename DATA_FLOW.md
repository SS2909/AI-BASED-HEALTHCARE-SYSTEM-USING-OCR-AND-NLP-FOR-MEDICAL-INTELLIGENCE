# 📊 MediScan AI - Data Flow Architecture

## System Overview

```mermaid
graph TB
    subgraph Client ["🌐 Frontend - User Interface"]
        Landing["Landing Page<br/>Demo & Features"]
        Auth["Auth Pages<br/>Login/Signup"]
        Upload["Upload Page<br/>File Selection"]
        Results["Results Page<br/>Display Analysis"]
        Dashboard["Dashboard<br/>User Reports"]
        History["History<br/>Past Analyses"]
    end

    subgraph Server ["⚙️ Backend - Flask Application"]
        Router["Flask Router<br/>/upload /ask /export"]
        OCR["OCR Handler<br/>Tesseract + pdf2image"]
        Normalize["Text Normalizer<br/>Clean & Fix Text"]
        Privacy["Privacy Masker<br/>Redact PII"]
        NER["Entity Highlighter<br/>SciSpaCy NER"]
        Summarize["Summarizer<br/>DistilBART + T5"]
        QA["Report Q&A<br/>DistilBERT"]
    end

    subgraph Knowledge ["🧠 Knowledge Bases"]
        MedQuAD["MedQuAD KB<br/>47k+ QA pairs"]
        MedLinePlus["MedlinePlus KB<br/>Health Topics"]
        InsightEngine["Insight Engine<br/>BM25 + TF-IDF"]
    end

    subgraph Database ["💾 Data Storage"]
        SQLite["SQLite Database<br/>Users & Analyses"]
        UserTable["Users Table<br/>Credentials"]
        AnalysisTable["Analysis Table<br/>Report Data"]
        JSONStorage["JSON Storage<br/>KB Data"]
    end

    subgraph Models ["🤖 ML Models"]
        Tesseract["Tesseract OCR<br/>Text Extraction"]
        SciSpaCy["SciSpaCy<br/>Medical NER"]
        DistilBART["DistilBART<br/>Summarization"]
        FLAN_T5["FLAN-T5<br/>ELI12 Rewriting"]
        DistilBERT["DistilBERT<br/>QA Model"]
    end

    subgraph Output ["📤 Output Generation"]
        HTMLGen["HTML Rendering<br/>summary.html"]
        PDFExport["PDF Generator<br/>ReportLab"]
        JSONResponse["JSON Response<br/>API Endpoints"]
    end

    %% User Flow
    Landing -->|Navigate| Auth
    Auth -->|Login/Register| Router
    Router -->|Validate Session| Dashboard
    Dashboard -->|Click Analyze| Upload
    
    %% Upload & Processing Pipeline
    Upload -->|Upload File| Router
    Router -->|Save File| OCR
    
    %% Processing Steps
    OCR -->|Extract Text| Tesseract
    Tesseract -->|Raw Text| Normalize
    Normalize -->|Clean Text| Privacy
    Privacy -->|Masked Text| NER
    NER -->|Highlight Entities| SciSpaCy
    
    %% Parallel Summarization
    NER -->|Text + Entities| Summarize
    Summarize -->|Normal Summary| DistilBART
    DistilBART -->|Summary Text| QA
    Summarize -->|ELI12 Creation| FLAN_T5
    FLAN_T5 -->|Simple Text| QA
    
    %% Knowledge Retrieval
    NER -->|Extract Terms| InsightEngine
    InsightEngine -->|Query KB| MedQuAD
    InsightEngine -->|Query KB| MedLinePlus
    MedQuAD -->|Relevant Data| InsightEngine
    MedLinePlus -->|Relevant Data| InsightEngine
    
    %% Database Storage
    Privacy -->|Statistics| SQLite
    AnalysisTable -->|Store Report| UserTable
    NER -->|Save Analysis| AnalysisTable
    
    %% Output Generation
    QA -->|Highlighted Text| HTMLGen
    QA -->|Summaries| HTMLGen
    InsightEngine -->|Insights| HTMLGen
    HTMLGen -->|Render HTML| Results
    HTMLGen -->|PDF Data| PDFExport
    PDFExport -->|PDF File| Output["Download"]
    
    %% Q&A Flow
    Results -->|Ask Question| Router
    Router -->|Extract Text| QA
    QA -->|Answer| JSONResponse
    JSONResponse -->|Display| Results
    
    %% History
    Results -->|Finish| Dashboard
    Dashboard -->|View History| History
    History -->|Fetch Reports| AnalysisTable
    
    %% Styling
    classDef client fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#000
    classDef server fill:#f3e5f5,stroke:#7b1fa2,stroke-width:2px,color:#000
    classDef knowledge fill:#e8f5e9,stroke:#388e3c,stroke-width:2px,color:#000
    classDef database fill:#fff3e0,stroke:#f57c00,stroke-width:2px,color:#000
    classDef models fill:#fce4ec,stroke:#c2185b,stroke-width:2px,color:#000
    classDef output fill:#e0f2f1,stroke:#00796b,stroke-width:2px,color:#000
    
    class Landing,Auth,Upload,Results,Dashboard,History client
    class Router,OCR,Normalize,Privacy,NER,Summarize,QA server
    class MedQuAD,MedLinePlus,InsightEngine knowledge
    class SQLite,UserTable,AnalysisTable,JSONStorage database
    class Tesseract,SciSpaCy,DistilBART,FLAN_T5,DistilBERT models
    class HTMLGen,PDFExport,JSONResponse output
```

---

## Detailed Data Flow - Step by Step

### **Phase 1: Authentication**
```
User Input (Email/Password)
    ↓
[Flask Route: /signup or /login]
    ↓
Hash Password (bcrypt)
    ↓
Store/Verify in SQLite Users Table
    ↓
Session Created (session["user_id"])
    ↓
Redirect to Dashboard
```

### **Phase 2: File Upload**
```
User Browser
    ↓
Drag & Drop / File Input → index.html
    ↓
JavaScript Validation (format, size)
    ↓
POST to /upload endpoint
    ↓
[Flask] Save file to uploads/ folder
    ↓
Generate unique upload_id
    ↓
Start processing in background thread
    ↓
Client polls /progress/<upload_id> via SSE (Server-Sent Events)
```

### **Phase 3: OCR Extraction Pipeline**
```
Raw PDF/Image File
    ↓
pdf2image (PDF → images) OR Direct Image
    ↓
Image Preprocessing (contrast, rotation, binarization)
    ↓
Tesseract OCR (Multi-config voting)
    ↓
Retry logic (up to 3 attempts if text < 10 words)
    ↓
Raw Extracted Text
```

**Example Input:** `"pattent age 45 pbs 120/80 hba1c 9.2 creattinin 2.1"`

### **Phase 4: Text Normalization**
```
Raw OCR Text
    ↓
utils/text_normalizer.py
    ├─ Fix ligatures (fi → fi, ffi → ffi)
    ├─ Fix broken lines (detect & join)
    ├─ Normalize whitespace
    ├─ Fix common OCR errors
    └─ Standardize units (mg/dL, mmHg, etc.)
    ↓
utils/ocr_postprocessor.py
    ├─ Medical spell corrections (pattent → patient)
    ├─ Lab value extraction (e.g., "HbA1c: 9.2%")
    └─ Abbreviation expansion
    ↓
Cleaned Text
```

**Example Output:** `"Patient age 45 PBS 120/80 mmHg HbA1c 9.2% Creatinine 2.1 mg/dL"`

### **Phase 5: Privacy Masking (PII Redaction)**
```
Cleaned Text
    ↓
utils/privacy.py (Regex-based detection)
    ├─ Names: ^[A-Z][a-z]+ [A-Z][a-z]+$ → [NAME]
    ├─ Phone: \d{3}-\d{3}-\d{4} → [PHONE]
    ├─ Email: \S+@\S+ → [EMAIL]
    └─ IDs: SSN, Passport, Medical Record → [ID]
    ↓
Masked Text + Stats {"names": 2, "phones": 1, "emails": 0, "ids": 3}
    ↓
Database: Store stats in Analysis table
```

**Example:** `"[NAME] age 45 PBS 120/80 mmHg [PHONE] [EMAIL]"`

### **Phase 6: Entity Highlighting (Medical NER)**
```
Masked Text
    ↓
utils/entity_highlighter.py
    ├─ Load SciSpaCy model (en_core_sci_sm)
    ├─ Run NER pipeline
    ├─ Detect entities: Disease, Drug, Procedure, etc.
    ├─ Add HTML markup: <mark class="ent-cardio">HbA1c</mark>
    ├─ Attach tooltips (hover → definition)
    └─ Color-code by category
    ↓
HTML-Highlighted Text + Entity List
```

**Colors:**
- 🔵 General Medical: Blue
- 🔴 Cardiovascular: Red
- 🟢 Respiratory: Green
- 🟣 Oncology: Purple
- 🟡 Numeric Values: Yellow

### **Phase 7: Dual Summarization**

#### **7A: Clinical Summary (Professional)**
```
Masked Text + Lab Values
    ↓
utils/summarizer.py (mode="normal")
    ├─ Load DistilBART-CNN-12-6
    ├─ Input: Full masked text
    ├─ Output: Abstract summary with:
    │  ├─ Diagnosis/Impression
    │  ├─ Key Findings
    │  ├─ Lab Results (flagged if abnormal)
    │  └─ Suggested Follow-up
    └─ Return as structured text
    ↓
Clinical Summary
```

**Example Output:**
```
DIAGNOSIS / IMPRESSION
• Uncontrolled Diabetes Mellitus (HbA1c 9.2%)

KEY FINDINGS
• HbA1c: 9.2% (⚠️ above range; ref 4.0–5.6%)
• Fasting Glucose: 198 mg/dL
• Creatinine: 2.1 mg/dL (elevated kidney concern)
```

#### **7B: ELI12 Summary (Patient-Friendly)**
```
Clinical Summary
    ↓
utils/summarizer.py (mode="eli12")
    ├─ Load FLAN-T5-small
    ├─ Input: Clinical summary
    ├─ Prompt: "Explain this in simple words a 12-year-old understands"
    ├─ Inject medical glossary definitions
    └─ Output: Plain language explanation
    ↓
ELI12 Summary + Medical Glossary
```

**Example Output:**
```
Here's your report in simple words:
• Your blood sugar has been too high for a long time
• Your kidneys are not filtering blood as well as they should
• The doctor wants to check these again soon

📚 Medical Terms Explained:
• Creatinine: a waste product - high levels mean kidney problems
• HbA1c: average blood sugar over 2-3 months
```

### **Phase 8: Medical Insight Retrieval**

```
Entity List + ELI12 Summary
    ↓
utils/insight_engine.py
    ├─ Extract medical terms from ELI12
    ├─ Query MedQuAD KB with BM25 ranking
    │  └─ Returns top-k similar Q&A pairs
    ├─ Query MedlinePlus with TF-IDF
    │  └─ Returns health topic overviews
    ├─ Reciprocal Rank Fusion (RRF)
    │  └─ Merge and rank results
    └─ Return top 5-8 insights
    ↓
Insight Results (structured JSON)
```

**Sample Insight:**
```json
{
  "id": "diabetes-mellitus",
  "name": "Diabetes Mellitus",
  "category": "endocrine",
  "severity": "high",
  "overview": "A chronic condition affecting blood sugar...",
  "symptoms": ["Increased thirst", "Frequent urination", ...],
  "causes": ["Insulin resistance", "Beta cell dysfunction", ...],
  "treatment": ["Medications", "Lifestyle", ...],
  "score": 0.87
}
```

### **Phase 9: Report Q&A (Interactive)**

#### **Question Answering from Report:**
```
User Question: "What is my HbA1c level?"
Extracted Report Text
    ↓
utils/report_qa.py
    ├─ Load DistilBERT-SQuAD
    ├─ Extract answer span from report
    └─ Return: {"answer": "9.2%", "confidence": 0.94}
    ↓
Display Answer
```

#### **Medical Insight Search:**
```
User Question: "What causes kidney problems?"
    ↓
utils/medical_assistant.py
    ├─ Match question to KB terms
    ├─ Search MedQuAD + MedlinePlus
    └─ Return structured answer with causes, treatments, etc.
    ↓
Display Insight Cards
```

### **Phase 10: Output Generation**

#### **HTML Rendering:**
```
All Results (text, summaries, insights, highlights)
    ↓
Flask render_template("summary.html", data)
    ├─ Pass highlighted_text
    ├─ Pass normal_summary + eli12_summary
    ├─ Pass insights JSON
    └─ Pass masking_stats
    ↓
Render summary.html with Jinja2
    ├─ Display highlighted text with tooltips
    ├─ Show dual summaries (tabs)
    ├─ Display insight cards (expandable)
    ├─ Q&A input box
    └─ Export PDF button
    ↓
User Browser Display
```

#### **PDF Export:**
```
User clicks "Export PDF"
    ↓
POST to /export-pdf
    ├─ Extract: highlighted_text, summaries
    ├─ Generate PDF with ReportLab
    │  ├─ Title: "Medical Report Analysis"
    │  ├─ Section 1: Extracted Text
    │  ├─ Section 2: Clinical Summary
    │  ├─ Section 3: ELI12 Summary
    │  └─ Footer: Generated timestamp
    └─ Return PDF file for download
    ↓
Browser Download: "report_summary.pdf"
```

### **Phase 11: Report Storage**

```
Analysis Complete
    ↓
app.py → Create Analysis object
    ├─ user_id (from session)
    ├─ filename
    ├─ extracted_text
    ├─ normal_summary
    ├─ eli12_summary
    ├─ entity_count
    ├─ masking_stats
    └─ created_at (timestamp)
    ↓
db.session.add(analysis)
db.session.commit()
    ↓
Saved to SQLite: analyses table
```

### **Phase 12: History & Dashboard**

```
User Views Dashboard
    ↓
GET /dashboard
    ├─ Query: Analysis.query.filter_by(user_id=current_user.id)
    ├─ Calculate stats:
    │  ├─ total_reports
    │  ├─ days_since_first
    │  └─ recent_reports (last 3)
    └─ Render dashboard.html
    ↓
Display User Stats + Recent Reports
```

---

## Database Schema

### **Users Table**
```sql
CREATE TABLE users (
  id INTEGER PRIMARY KEY,
  first_name VARCHAR(80),
  last_name VARCHAR(80),
  email VARCHAR(150) UNIQUE,
  password_hash VARCHAR(256),
  role VARCHAR(60),
  created_at DATETIME,
  last_login DATETIME
);
```

### **Analyses Table**
```sql
CREATE TABLE analyses (
  id INTEGER PRIMARY KEY,
  user_id INTEGER FOREIGN KEY,
  filename VARCHAR(256),
  file_type VARCHAR(10),  -- "pdf" | "jpg" | "png"
  created_at DATETIME,
  
  -- Content
  extracted_text TEXT,
  normal_summary TEXT,
  eli12_summary TEXT,
  
  -- Stats
  entity_count INTEGER,
  masked_names INTEGER,
  masked_phones INTEGER,
  masked_emails INTEGER,
  masked_ids INTEGER,
  status VARCHAR(20)  -- "completed" | "failed"
);
```

### **Knowledge Bases (JSON files)**
```
data/medquad_qa.json
├─ Format: [{"question": "...", "answer": "...", "source": "..."}, ...]
├─ Size: 47,457 QA pairs
└─ Source: NIH MedQuAD

data/medical_knowledge_base.json
├─ Format: {"condition_name": {"overview": "...", "symptoms": [...], ...}, ...}
├─ Topics: 1000+ health conditions
└─ Source: MedlinePlus
```

---

## API Endpoints Data Flow

### **POST /upload**
```
Request:
  - file: <binary file data>
  
Processing:
  - Validate format/size
  - Save file
  - Run pipeline (OCR → Normalize → Mask → NER → Summarize → Insights)
  - Store in DB
  
Response (AJAX):
  - success: true
  - html: <rendered summary page HTML>
```

### **POST /ask-report**
```
Request:
  - question: "What is my HbA1c?"
  - extracted_text: "<full report text>"
  
Processing:
  - DistilBERT QA model
  - Extract answer span
  
Response:
  {
    "answer": "9.2%",
    "confidence": 0.87,
    "start_pos": 145,
    "end_pos": 150
  }
```

### **POST /assistant**
```
Request:
  - question: "What causes kidney problems?"
  - report_text: "..."
  - eli12_summary: "..."
  - entities: [...]
  
Processing:
  - Hybrid search (BM25 + TF-IDF)
  - Merge KB results
  - Rank by relevance + report context
  
Response:
  [
    {
      "id": "chronic_kidney_disease",
      "name": "Chronic Kidney Disease",
      "overview": "...",
      "symptoms": [...],
      "causes": [...],
      "score": 0.92
    },
    ...
  ]
```

### **POST /export-pdf**
```
Request:
  - extracted_text: "..."
  - normal_summary: "..."
  - eli12_summary: "..."
  
Processing:
  - ReportLab PDF generation
  - Add sections
  - Add metadata
  
Response:
  - Content-Type: application/pdf
  - Content-Disposition: attachment; filename="report_summary.pdf"
  - Binary PDF data
```

---

## Performance Considerations

### **Bottlenecks & Optimizations:**
1. **OCR (5-15 seconds)**
   - Multi-config voting ensures accuracy
   - Retry logic handles failures
   - Could add image preprocessing caching

2. **Model Loading (10-30 seconds on first request)**
   - Models loaded at startup (not per-request)
   - Could cache to Redis for multi-instance deployments

3. **Knowledge Base Queries (1-3 seconds)**
   - BM25 + TF-IDF are fast
   - Pre-computed TF-IDF vectors stored in memory

4. **Summarization (3-8 seconds)**
   - DistilBART is lightweight vs full BART
   - T5 base models are efficient

### **Recommended Optimizations (Future):**
- Redis caching for QA responses
- Pre-load models into GPU memory
- Lazy-load knowledge base (load on first use)
- Database query indexing on `user_id`, `created_at`

---

## Security Data Flow

```
User Password
    ↓
bcrypt.hash(password, salt)
    ↓
Store hash in DB (NOT plaintext)
    ↓
Login: bcrypt.check(input, stored_hash)
    ↓
Session token created
```

```
User File Upload
    ↓
Validate extension + size
    ↓
Secure filename (werkzeug.secure_filename)
    ↓
Save to /uploads/<timestamp>_<filename>
    ↓
Process from disk (not memory)
    ↓
Delete temp file after processing
```

```
Sensitive Data in Report
    ↓
Regex pattern matching:
  - Names: ^[A-Z][a-z]+ [A-Z][a-z]+$
  - Phone: \d{10}
  - SSN: \d{3}-\d{2}-\d{4}
    ↓
Replace with [MASKED]
    ↓
Count statistics stored
    ↓
Original file deleted
```

---

## Summary: End-to-End Request Timeline

```
User uploads report (t=0s)
├─ OCR extraction (t=0-10s) ────► Tesseract processes PDF
├─ Text normalization (t=10-11s) → Ligatures, line breaks fixed
├─ Privacy masking (t=11-12s) ──► PII redacted
├─ Entity highlighting (t=12-14s) → SciSpaCy NER runs
├─ Normal summary (t=14-18s) ───► DistilBART generates
├─ ELI12 summary (t=18-22s) ────► FLAN-T5 simplifies
├─ Insight retrieval (t=22-24s) → BM25 + TF-IDF search
├─ Database save (t=24-25s) ────► SQLite insert
└─ HTML render (t=25-26s) ──────► Jinja2 template render

Total: ~26 seconds
User sees: Progress bar with 10 visual steps
Browser displays: summary.html with all results
```

---

*Last updated: 2026-04-21*
