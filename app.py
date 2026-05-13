from datetime import datetime
from io import BytesIO
import os
import json
import logging
import secrets
import time
import threading
import re
from flask import (
    Flask, flash, jsonify, redirect, render_template,
    request, send_file, url_for, session, Response, stream_with_context
)

from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet

from werkzeug.utils import secure_filename
from werkzeug.exceptions import RequestEntityTooLarge

from auth import db, bcrypt, User, Analysis
from config import DATABASE_URL, SQLALCHEMY_TRACK_MODIFICATIONS
from utils.db import init_db

from utils.entity_highlighter import highlight_medical_entities
from utils.ocr_handler import extract_text_tesseract
from utils.privacy import mask_sensitive_data
from utils.report_qa import answer_question_from_report
from utils.summarizer import (
    extract_medical_terms_from_eli12,
    generate_eli12_from_normal,
    generate_summary,
)
from utils.text_normalizer import normalize_ocr_text
from utils.ocr_postprocessor import clean_ocr_output, extract_lab_values
from utils.insight_engine import (
    extract_report_entities,
    get_insights_for_query,
    get_insights_for_report,
)
from utils.medical_assistant import answer_medical_question


app = Flask(__name__, static_url_path="/static")
app.secret_key = os.environ.get("SECRET_KEY") or os.urandom(24)

# Database configuration
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = SQLALCHEMY_TRACK_MODIFICATIONS

# Initialize database and Flask-Bcrypt extensions
db.init_app(app)
bcrypt.init_app(app)

logger = logging.getLogger(__name__)

UPLOAD_FOLDER = "uploads"
ALLOWED_EXTENSIONS = {"pdf", "png", "jpg", "jpeg"}

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
# Reject oversized uploads with a clean error instead of abrupt disconnects.
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def generate_csrf_token():
    """Return per-session CSRF token for templates/forms."""
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["_csrf_token"] = token
    return token


app.jinja_env.globals["csrf_token"] = generate_csrf_token


# Initialize database on app startup
with app.app_context():
    init_db(app, db, User, Analysis)

# ── Per-request progress store ─────────────────────────────────────────────
# Maps  upload_id  →  {"step": int, "label": str, "done": bool, "error": str}
_progress: dict = {}
_progress_lock = threading.Lock()

STEPS = [
    (1,  "Reading file..."),
    (2,  "Extracting text with OCR..."),
    (3,  "Cleaning & normalising text..."),
    (4,  "Masking private information..."),
    (5,  "Highlighting medical entities..."),
    (6,  "Generating clinical summary..."),
    (7,  "Rewriting in plain language (ELI12)..."),
    (8,  "Fetching medical insights..."),
    (9,  "Saving report..."),
    (10, "Done!"),
]
TOTAL_STEPS = len(STEPS)


def _set_progress(uid: str, step: int, label: str,
                  done: bool = False, error: str = "") -> None:
    with _progress_lock:
        _progress[uid] = {
            "step": step, "label": label,
            "done": done, "error": error,
            "total": TOTAL_STEPS,
        }


def _clear_progress(uid: str) -> None:
    with _progress_lock:
        _progress.pop(uid, None)


def hash_password(password: str) -> str:
    """Hash password with bcrypt — salted, one-way, safe for storage."""
    return bcrypt.generate_password_hash(password.encode("utf-8")).decode("utf-8")


def check_password(password: str, hashed: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.check_password_hash(hashed, password)
    except Exception:
        return False


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def extract_text_with_retry(filepath, max_attempts=3, pause_seconds=0.35):
    """
    OCR can intermittently fail on first pass for heavy PDFs.
    Retry a couple of times before failing the request.
    """
    last_output = ""
    for attempt in range(1, max_attempts + 1):
        output = extract_text_tesseract(filepath)
        last_output = output or ""

        if isinstance(last_output, str) and last_output.startswith("Error:"):
            if attempt < max_attempts:
                time.sleep(pause_seconds)
            continue

        if len(str(last_output).split()) >= 10:
            return last_output

        if attempt < max_attempts:
            time.sleep(pause_seconds)

    return last_output


# -------------------------
# AUTH ROUTES
# -------------------------

@app.route("/signup", methods=["GET", "POST"])
def signup():

    if request.method == "POST":

        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]

        # Check if user already exists
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash("Email already exists")
            return redirect(url_for("signup"))

        # Split username into first_name and last_name
        parts = username.split(" ", 1)
        first_name = parts[0]
        last_name = parts[1] if len(parts) > 1 else ""

        # Create new user
        new_user = User(
            first_name=first_name,
            last_name=last_name,
            email=email,
            role=None
        )
        new_user.set_password(password)

        db.session.add(new_user)
        db.session.commit()

        flash("Account created successfully")
        return redirect(url_for("login"))

    return render_template("signup.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):
            session["user_id"] = user.id
            session["username"] = user.first_name

            return redirect(url_for("dashboard"))

        flash("Invalid login")

    return render_template("login.html")


@app.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_analyses = Analysis.query.filter_by(user_id=session["user_id"]).all()
    total_reports = len(user_analyses)

    # Calculate days since first report
    days_since = 0
    if user_analyses:
        first_analysis = min(user_analyses, key=lambda a: a.created_at)
        days_since = (datetime.now() - first_analysis.created_at.replace(tzinfo=None)).days

    # Get recent reports (up to 3)
    recent_reports = sorted(user_analyses, key=lambda a: a.created_at, reverse=True)[:3]

    return render_template(
        "dashboard.html",
        username=session["username"],
        user_initial=session["username"][0].upper() if session["username"] else "U",
        total_reports=total_reports,
        days_since=days_since,
        recent_reports=recent_reports
    )


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# -------------------------
# PAGE ROUTES
# -------------------------

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/analyze")
def index():

    if "user_id" not in session:
        return redirect(url_for("login"))

    return render_template("index.html")


@app.route("/about")
def about():
    return render_template("about.html")


@app.route("/how-it-works")
def how_it_works():
    return render_template("how-it-works.html")


@app.route("/history")
def history():

    if "user_id" not in session:
        return redirect(url_for("login"))

    user_analyses = Analysis.query.filter_by(user_id=session["user_id"]).all()

    # Sort by date, newest first
    user_analyses.sort(key=lambda a: a.created_at, reverse=True)

    return render_template("history.html", reports=user_analyses, username=session.get("username", "User"))


# -------------------------
# REPORT PROCESSING
# -------------------------

# ─── SSE progress stream ────────────────────────────────────────────────────

@app.route("/progress/<upload_id>")
def progress_stream(upload_id):
    """Server-Sent Events endpoint — streams processing progress to the client."""
    def generate():
        last_step = -1
        for _ in range(300):          # max ~60 s at 200 ms polling
            with _progress_lock:
                state = _progress.get(upload_id)
            if state is None:
                time.sleep(0.2)
                continue
            if state["step"] != last_step:
                last_step = state["step"]
                yield f"data: {json.dumps(state)}\n\n"
            if state["done"] or state["error"]:
                break
            time.sleep(0.2)
    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


# ─── Upload + processing ────────────────────────────────────────────────────

@app.route("/upload", methods=["POST"])
def upload_file():
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    if "user_id" not in session:
        if is_ajax:
            return jsonify({"success": False, "error": "Session expired. Please login again."}), 401
        return redirect(url_for("login"))

    if "file" not in request.files:
        if is_ajax:
            return jsonify({"success": False, "error": "No file uploaded."}), 400
        flash("No file uploaded")
        return redirect(url_for("index"))

    file = request.files["file"]

    if file.filename == "":
        if is_ajax:
            return jsonify({"success": False, "error": "No file selected."}), 400
        flash("No file selected")
        return redirect(url_for("index"))

    if not allowed_file(file.filename):
        if is_ajax:
            return jsonify({"success": False, "error": "Invalid file type."}), 400
        flash("Invalid file type")
        return redirect(url_for("index"))

    original_filename = secure_filename(file.filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"{timestamp}_{original_filename}"
    filepath = os.path.join(app.config["UPLOAD_FOLDER"], filename)

    file.save(filepath)
    if (not os.path.exists(filepath)) or os.path.getsize(filepath) == 0:
        if is_ajax:
            return jsonify({"success": False, "error": "Upload failed. Please try again."}), 400
        flash("Upload failed. Please try again.")
        return redirect(url_for("index"))

    # Create a unique ID for this upload so the client can poll progress
    upload_id = secrets.token_hex(16)
    _set_progress(upload_id, 1, "Reading file...")

    try:
        # Step 2 — OCR
        _set_progress(upload_id, 2, "Extracting text with OCR...")
        raw_text = extract_text_with_retry(filepath, max_attempts=3)
        if not raw_text or str(raw_text).startswith("Error:"):
            raise RuntimeError("Could not reliably read text from uploaded file.")

        # Step 3 — Normalise + clean
        _set_progress(upload_id, 3, "Cleaning & normalising text...")
        normalized_text = normalize_ocr_text(raw_text)
        cleaned_text = clean_ocr_output(normalized_text)
        lab_results = extract_lab_values(cleaned_text)

        # Step 4 — Privacy masking
        _set_progress(upload_id, 4, "Masking private information...")
        masked_text, masking_stats = mask_sensitive_data(cleaned_text)

        # Step 5 — Entity highlighting
        _set_progress(upload_id, 5, "Highlighting medical entities...")
        highlighted_text = highlight_medical_entities(masked_text)

        # Step 6 — Clinical summary
        _set_progress(upload_id, 6, "Generating clinical summary...")
        normal_summary = generate_summary(masked_text, mode="normal", lab_results=lab_results)

        # Step 7 — ELI12
        _set_progress(upload_id, 7, "Rewriting in plain language (ELI12)...")
        eli12_summary = generate_eli12_from_normal(normal_summary)
        eli12_terms = extract_medical_terms_from_eli12(eli12_summary)

        # Step 8 — Insights
        _set_progress(upload_id, 8, "Fetching medical insights...")
        insight_seed = " ".join(eli12_terms) if eli12_terms else normal_summary
        insight_top_k = max(5, min(14, len(eli12_terms) * 2)) if eli12_terms else 5
        insights = get_insights_for_report(
            insight_seed,
            extracted_entities=eli12_terms if eli12_terms else None,
            top_k=insight_top_k,
        )

        # Step 9 — Save
        _set_progress(upload_id, 9, "Saving report...")

        analysis = Analysis(
            user_id=session["user_id"],
            filename=original_filename,
            file_type=original_filename.rsplit(".", 1)[1].lower() if "." in original_filename else "pdf",
            extracted_text=highlighted_text,
            normal_summary=normal_summary,
            eli12_summary=eli12_summary,
            entity_count=len(eli12_terms) if eli12_terms else 0,
            masked_names=masking_stats.get("names", 0),
            masked_phones=masking_stats.get("phones", 0),
            masked_emails=masking_stats.get("emails", 0),
            masked_ids=masking_stats.get("ids", 0),
            status="completed"
        )

        db.session.add(analysis)
        db.session.commit()

        # Step 10 — Done
        _set_progress(upload_id, 10, "Done!", done=True)

        summary_html = render_template(
            "summary.html",
            extracted_text=highlighted_text,
            plain_extracted_text=masked_text,
            normal_summary=normal_summary,
            eli12_summary=eli12_summary,
            masking_stats=masking_stats,
            insights=insights,
            lab_results=lab_results,
        )
        _clear_progress(upload_id)

        if is_ajax:
            return jsonify({"success": True, "html": summary_html, "upload_id": upload_id}), 200
        return summary_html

    except Exception as e:
        logger.exception("Upload processing failed: %s", e)
        _set_progress(upload_id, 0, "", error=f"Processing failed: {e}")
        _clear_progress(upload_id)
        if is_ajax:
            return jsonify({"success": False, "error": f"Processing failed: {e}",
                            "upload_id": upload_id}), 500
        flash(f"Processing failed: {e}")
        return redirect(url_for("index"))


@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(_err):
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"
    if is_ajax:
        return jsonify({"success": False, "error": "File is too large. Max allowed size is 25 MB."}), 413
    flash("File is too large. Please upload a file smaller than 25 MB.")
    return redirect(url_for("index")), 413


# -------------------------
# QUESTION ANSWERING
# -------------------------

@app.route("/ask-report", methods=["POST"])
def ask_report():

    question = request.form.get("question")

    text = request.form.get("extracted_text")

    answer = answer_question_from_report(text, question)
    return jsonify(answer)


@app.route("/insights/query", methods=["POST"])
def insights_query():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()

    if len(question) < 3:
        return jsonify({
            "error": "Please enter a more specific question.",
            "results": []
        }), 400

    try:
        results = get_insights_for_query(question, top_k=4)
        return jsonify({
            "question": question,
            "count": len(results),
            "results": results
        })
    except Exception:
        logger.exception("Insight query failed")
        return jsonify({
            "error": "Search failed. Please try again.",
            "results": []
        }), 500


@app.route("/insights/report", methods=["POST"])
def insights_report():
    data = request.get_json(silent=True) or {}
    report_text = (data.get("report_text") or "").strip()
    eli12_summary = (data.get("eli12_summary") or "").strip()
    entities = data.get("entities")

    if not isinstance(entities, list):
        entities = None
    else:
        entities = [str(e).strip() for e in entities if str(e).strip()]

    if not entities and eli12_summary:
        entities = extract_medical_terms_from_eli12(eli12_summary)
    entities = extract_report_entities(report_text, seed_entities=entities)

    context_seed = " ".join(entities) if entities else (eli12_summary or report_text)
    if not context_seed:
        return jsonify({"error": "No summary terms provided.", "results": []}), 400

    try:
        top_k = max(5, min(14, len(entities) * 2)) if entities else 5
        results = get_insights_for_report(
            context_seed,
            extracted_entities=entities if entities else None,
            top_k=top_k,
        )
        return jsonify({
            "count": len(results),
            "results": results
        })
    except Exception:
        logger.exception("Report insights failed")
        return jsonify({
            "error": "Insight analysis failed.",
            "results": []
        }), 500


@app.route("/ask", methods=["POST"])
def ask_medical():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    entities = data.get("entities") or []

    if not question:
        return jsonify({"error": "No question provided."}), 400

    if not isinstance(entities, list):
        entities = []

    entities = [str(e).strip() for e in entities if str(e).strip()]

    try:
        answer = answer_medical_question(question, report_entities=entities)
        return jsonify({"answer": answer})
    except Exception as exc:
        logger.exception("Medical assistant route failed: %s", exc)
        return jsonify({
            "error": "Assistant failed. Please try again.",
            "answer": None
        }), 500


@app.route("/assistant", methods=["POST"])
def assistant_search():
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    report_text = (data.get("report_text") or "").strip()
    eli12_summary = (data.get("eli12_summary") or "").strip()
    entities = data.get("entities") or []

    if len(question) < 3:
        return jsonify({
            "error": "Please enter a more specific question.",
            "results": []
        }), 400

    if not isinstance(entities, list):
        entities = []
    entities = [str(e).strip() for e in entities if str(e).strip()]
    if not entities and eli12_summary:
        entities = extract_medical_terms_from_eli12(eli12_summary)
    entities = extract_report_entities(report_text, seed_entities=entities)

    try:
        base_results = get_insights_for_query(question, top_k=6)
        context_results = []

        # Enrich relevance using report context whenever available.
        if report_text or entities or eli12_summary:
            context_seed = " ".join(entities) if entities else (eli12_summary or report_text)
            context_results = get_insights_for_report(
                context_seed,
                extracted_entities=entities if entities else None,
                top_k=8
            )

        # Merge by KB id/name and boost entries linked to this report.
        merged = {}
        report_names = {e.lower() for e in entities}

        def add_result(item, boost=0.0):
            key = item.get("id") or item.get("name")
            if not key:
                return
            score = float(item.get("score", 0.0)) + boost
            existing = merged.get(key)
            if (not existing) or (score > float(existing.get("score", 0.0))):
                copy = dict(item)
                copy["score"] = round(score, 4)
                merged[key] = copy

        for item in base_results:
            add_result(item, boost=0.0)
        for item in context_results:
            item_name = str(item.get("name", "")).lower()
            entity_boost = 0.2 if item_name and item_name in report_names else 0.08
            add_result(item, boost=entity_boost)

        ranked = sorted(
            merged.values(),
            key=lambda x: float(x.get("score", 0.0)),
            reverse=True
        )[:5]

        # Fallback to the medical assistant matcher if hybrid search is empty.
        if not ranked:
            ans = answer_medical_question(question, report_entities=entities)
            if ans.get("found"):
                ranked = [{
                    "id": ans.get("icd10", "") or ans.get("disease", ""),
                    "name": ans.get("disease", ""),
                    "category": ans.get("category", "general"),
                    "severity": ans.get("severity", "low"),
                    "icd10": ans.get("icd10", ""),
                    "overview": ans.get("overview", ""),
                    "symptoms": ans.get("symptoms", []),
                    "causes": ans.get("causes", []),
                    "complications": ans.get("complications", []),
                    "treatment": {"medications": ans.get("treatment", [])},
                    "lifestyle": ans.get("lifestyle", []),
                    "normal_range": ans.get("normal_range", ""),
                    "when_to_seek_help": ans.get("when_to_seek_help", ""),
                    "tags": [],
                    "score": round(float(ans.get("score", 0.0)) or 0.2, 4),
                    "match_reason": ans.get("match_reason", "Matched using local assistant"),
                    "matched_terms": ans.get("matched_terms", []),
                }]

        return jsonify({
            "question": question,
            "count": len(ranked),
            "results": ranked
        })
    except Exception:
        logger.exception("Unified assistant search failed")
        return jsonify({
            "error": "Search failed. Please try again.",
            "results": []
        }), 500


# -------------------------
# PDF EXPORT
# -------------------------

@app.route("/export-pdf", methods=["POST"])
def export_pdf():

    extracted_text = request.form.get("extracted_text")

    normal_summary = request.form.get("normal_summary")

    eli12_summary = request.form.get("eli12_summary")

    buffer = BytesIO()

    styles = getSampleStyleSheet()

    doc = SimpleDocTemplate(buffer, pagesize=A4)

    elements = []

    elements.append(Paragraph("<b>Extracted Text</b>", styles["Heading2"]))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(extracted_text.replace("\n", "<br/>"), styles["BodyText"]))

    elements.append(Spacer(1, 20))

    elements.append(Paragraph("<b>Summary</b>", styles["Heading2"]))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(normal_summary.replace("\n", "<br/>"), styles["BodyText"]))

    elements.append(Spacer(1, 20))

    elements.append(Paragraph("<b>ELI12 Explanation</b>", styles["Heading2"]))
    elements.append(Spacer(1, 10))
    elements.append(Paragraph(eli12_summary.replace("\n", "<br/>"), styles["BodyText"]))

    doc.build(elements)

    buffer.seek(0)

    return send_file(buffer, as_attachment=True, download_name="report_summary.pdf")


# -------------------------
# RUN SERVER
# -------------------------

if __name__ == "__main__":
    # Disable auto-reloader to avoid disconnecting active uploads during file changes.
    app.run(debug=True, use_reloader=False, threaded=True)
