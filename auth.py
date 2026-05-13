"""
auth.py — MediScan AI authentication blueprint
Handles: register, login, logout, forgot password, per-user history CRUD.

Dependencies (add to requirements.txt):
  Flask-Login==0.6.3
  Flask-WTF==1.2.1
  Flask-Bcrypt==1.0.1
  Flask-SQLAlchemy==3.1.1
  email-validator==2.1.1

Database: SQLite (default). Change DATABASE_URL env-var for Postgres/MySQL.
"""

from datetime import datetime, timedelta
from functools import wraps

from flask import (
    Blueprint, render_template, redirect, url_for,
    flash, request, jsonify, session, current_app
)
from flask_login import (
    login_user, logout_user, login_required,
    current_user, UserMixin
)
from flask_wtf import FlaskForm
from wtforms import StringField, PasswordField, BooleanField, SelectField
from wtforms.validators import DataRequired, Email, Length, EqualTo, Optional
from flask_bcrypt import Bcrypt
from flask_sqlalchemy import SQLAlchemy
import sqlalchemy as sa

# ─── Extensions (initialised in create_app) ──────────────────────────────────
db     = SQLAlchemy()
bcrypt = Bcrypt()


# ═══════════════════════════════════════════════════════════════════════════════
# MODELS
# ═══════════════════════════════════════════════════════════════════════════════

class User(UserMixin, db.Model):
    """Registered user."""
    __tablename__ = "users"

    id          = sa.Column(sa.Integer, primary_key=True)
    first_name  = sa.Column(sa.String(80),  nullable=False)
    last_name   = sa.Column(sa.String(80),  nullable=False)
    email       = sa.Column(sa.String(150), unique=True, nullable=False, index=True)
    password_hash = sa.Column(sa.String(256), nullable=False)
    role        = sa.Column(sa.String(60),  nullable=True)
    created_at  = sa.Column(sa.DateTime,   default=datetime.utcnow)
    last_login  = sa.Column(sa.DateTime,   nullable=True)

    # Relationship to analysis history
    analyses    = db.relationship("Analysis", back_populates="user",
                                  cascade="all, delete-orphan", lazy="dynamic")

    def set_password(self, raw: str):
        self.password_hash = bcrypt.generate_password_hash(raw).decode("utf-8")

    def check_password(self, raw: str) -> bool:
        return bcrypt.check_password_hash(self.password_hash, raw)

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Analysis(db.Model):
    """One medical-report analysis, tied to a user."""
    __tablename__ = "analyses"

    id              = sa.Column(sa.Integer,  primary_key=True)
    user_id         = sa.Column(sa.Integer,  sa.ForeignKey("users.id"), nullable=False, index=True)
    filename        = sa.Column(sa.String(256), nullable=False)
    file_type       = sa.Column(sa.String(10),  nullable=False)   # "pdf" | "image"
    created_at      = sa.Column(sa.DateTime, default=datetime.utcnow)

    # Extracted content
    extracted_text  = sa.Column(sa.Text, nullable=True)
    normal_summary  = sa.Column(sa.Text, nullable=True)
    eli12_summary   = sa.Column(sa.Text, nullable=True)

    # Stats
    entity_count    = sa.Column(sa.Integer, default=0)
    masked_names    = sa.Column(sa.Integer, default=0)
    masked_phones   = sa.Column(sa.Integer, default=0)
    masked_emails   = sa.Column(sa.Integer, default=0)
    masked_ids      = sa.Column(sa.Integer, default=0)

    status          = sa.Column(sa.String(20), default="completed")  # completed | failed

    user            = db.relationship("User", back_populates="analyses")

    def to_dict(self) -> dict:
        return {
            "id":            self.id,
            "filename":      self.filename,
            "file_type":     self.file_type,
            "created_at":    self.created_at.strftime("%Y-%m-%d %H:%M"),
            "entity_count":  self.entity_count,
            "masking_stats": {
                "names":    self.masked_names,
                "phones":   self.masked_phones,
                "emails":   self.masked_emails,
                "ids":      self.masked_ids,
            },
            "normal_summary": self.normal_summary,
            "eli12_summary":  self.eli12_summary,
            "status":         self.status,
        }

    @property
    def summary(self) -> str:
        """Backwards-compatibility property: templates expect .summary, we store as .normal_summary"""
        return self.normal_summary or ""

    @property
    def eli12(self) -> str:
        """Backwards-compatibility property: templates expect .eli12, we store as .eli12_summary"""
        return self.eli12_summary or ""


# ═══════════════════════════════════════════════════════════════════════════════
# FORMS
# ═══════════════════════════════════════════════════════════════════════════════

class LoginForm(FlaskForm):
    email    = StringField("Email",    validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")


class RegisterForm(FlaskForm):
    first_name = StringField("First name", validators=[DataRequired(), Length(1, 80)])
    last_name  = StringField("Last name",  validators=[DataRequired(), Length(1, 80)])
    email      = StringField("Email",      validators=[DataRequired(), Email(), Length(max=150)])
    role       = SelectField("Role",       choices=[
        ("", "Select role"), ("physician","Physician"), ("nurse","Nurse"),
        ("radiologist","Radiologist"), ("pharmacist","Pharmacist"),
        ("patient","Patient/Caregiver"), ("researcher","Researcher"), ("other","Other")
    ], validators=[Optional()])
    password   = PasswordField("Password", validators=[DataRequired(), Length(min=8)])
    confirm_password = PasswordField("Confirm", validators=[
        DataRequired(), EqualTo("password", message="Passwords must match.")
    ])


class ForgotPasswordForm(FlaskForm):
    email = StringField("Email", validators=[DataRequired(), Email()])


# ═══════════════════════════════════════════════════════════════════════════════
# BLUEPRINT
# ═══════════════════════════════════════════════════════════════════════════════

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = RegisterForm()
    if form.validate_on_submit():
        # Check for duplicate email
        existing = User.query.filter_by(email=form.email.data.lower()).first()
        if existing:
            flash("An account with this email already exists.", "error")
            return render_template("register.html", form=form)

        user = User(
            first_name = form.first_name.data.strip(),
            last_name  = form.last_name.data.strip(),
            email      = form.email.data.lower().strip(),
            role       = form.role.data or None,
        )
        user.set_password(form.password.data)
        db.session.add(user)
        db.session.commit()

        flash("Account created! Please sign in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))

    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(email=form.email.data.lower()).first()

        if not user or not user.check_password(form.password.data):
            flash("Invalid email or password.", "error")
            return render_template("login.html", form=form)

        # Update last login timestamp
        user.last_login = datetime.utcnow()
        db.session.commit()

        remember_duration = timedelta(days=30) if form.remember.data else None
        login_user(user, remember=form.remember.data, duration=remember_duration)

        # Redirect to originally requested page, or dashboard
        next_page = request.args.get("next")
        return redirect(next_page or url_for("auth.dashboard"))

    return render_template("login.html", form=form)


@auth_bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    form = ForgotPasswordForm()
    if form.validate_on_submit():
        # In production: generate token, send reset email.
        # Here we just acknowledge the request to avoid user enumeration.
        flash("If an account exists for this email, a reset link has been sent.", "success")
        return redirect(url_for("auth.login"))
    return render_template("forgot_password.html", form=form)


# ═══════════════════════════════════════════════════════════════════════════════
# DASHBOARD (per-user history)
# ═══════════════════════════════════════════════════════════════════════════════

@auth_bp.route("/dashboard")
@login_required
def dashboard():
    analyses = (current_user.analyses
                .order_by(Analysis.created_at.desc())
                .all())
    stats = {
        "total":       len(analyses),
        "completed":   sum(1 for a in analyses if a.status == "completed"),
        "avg_entities": (
            round(sum(a.entity_count for a in analyses) / len(analyses))
            if analyses else 0
        ),
        "avg_masks": (
            round(sum(
                a.masked_names + a.masked_phones + a.masked_emails + a.masked_ids
                for a in analyses
            ) / len(analyses))
            if analyses else 0
        ),
    }
    return render_template("dashboard.html",
                           analyses=analyses,
                           stats=stats)


@auth_bp.route("/dashboard/history.json")
@login_required
def history_json():
    """API endpoint — returns current user's history as JSON (for dashboard JS)."""
    analyses = (current_user.analyses
                .order_by(Analysis.created_at.desc())
                .all())
    return jsonify([a.to_dict() for a in analyses])


@auth_bp.route("/dashboard/delete/<int:analysis_id>", methods=["DELETE"])
@login_required
def delete_analysis(analysis_id):
    analysis = Analysis.query.filter_by(
        id=analysis_id, user_id=current_user.id
    ).first_or_404()
    db.session.delete(analysis)
    db.session.commit()
    return jsonify({"deleted": True, "id": analysis_id})


@auth_bp.route("/dashboard/clear", methods=["DELETE"])
@login_required
def clear_history():
    current_user.analyses.delete()
    db.session.commit()
    return jsonify({"cleared": True})


# ═══════════════════════════════════════════════════════════════════════════════
# HELPER — call this from app.py after analysis to persist result
# ═══════════════════════════════════════════════════════════════════════════════

def save_analysis(
    filename: str,
    file_type: str,
    extracted_text: str,
    normal_summary: str,
    eli12_summary: str,
    masking_stats: dict,
    entity_count: int,
) -> Analysis | None:
    """
    Persist an analysis to the database for the currently-logged-in user.
    Call this at the end of your upload/summarise pipeline in app.py.

    Usage in app.py:
        from auth import save_analysis
        ...
        if current_user.is_authenticated:
            save_analysis(
                filename=file.filename,
                file_type="pdf",
                extracted_text=extracted,
                normal_summary=normal,
                eli12_summary=eli12,
                masking_stats=masking_stats,
                entity_count=entity_count,
            )
    """
    from flask_login import current_user
    if not current_user.is_authenticated:
        return None

    a = Analysis(
        user_id        = current_user.id,
        filename       = filename,
        file_type      = file_type,
        extracted_text = extracted_text,
        normal_summary = normal_summary,
        eli12_summary  = eli12_summary,
        entity_count   = entity_count,
        masked_names   = masking_stats.get("names", 0),
        masked_phones  = masking_stats.get("phones", 0),
        masked_emails  = masking_stats.get("emails", 0),
        masked_ids     = masking_stats.get("ids", 0),
        status         = "completed",
    )
    db.session.add(a)
    db.session.commit()
    return a
