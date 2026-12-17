import re
import secrets
from urllib.parse import urlencode, urlparse
import requests
from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from flask_login import current_user, login_user, logout_user
from sqlalchemy import func
from app.extensions import db
from app.models import User
from app.models.user import validate_password_strength
from app.services.email_otp import (
    OTPRateLimitError,
    clear_session_email_verified,
    is_session_email_verified,
    issue_email_otp,
    verify_email_otp,
)

auth_bp = Blueprint("auth", __name__)

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def _google_oauth_config():
    client_id = (current_app.config.get("GOOGLE_CLIENT_ID") or "").strip()
    client_secret = (current_app.config.get("GOOGLE_CLIENT_SECRET") or "").strip()
    configured_redirect = (current_app.config.get("GOOGLE_REDIRECT_URI") or "").strip()
    if configured_redirect and not configured_redirect.lower().endswith(".py"):
        redirect_uri = configured_redirect
    else:
        redirect_uri = url_for("auth.google_callback", _external=True)
    return client_id, client_secret, redirect_uri


def _is_google_oauth_enabled() -> bool:
    client_id, client_secret, _ = _google_oauth_config()
    return bool(client_id and client_secret)


def _otp_enforced() -> bool:
    return bool(current_app.config.get("OTP_REQUIRED", True))


def _otp_required_for_role(role: str) -> bool:
    return _otp_enforced() and (role or "").strip().lower() in {"student", "teacher"}


@auth_bp.post("/otp/send")
def send_otp():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    purpose = str(payload.get("purpose", "")).strip().lower()
    explicit_role = str(payload.get("role", "")).strip().lower()
    full_name = str(payload.get("full_name", "")).strip() or None

    if purpose not in {"register", "login"}:
        return jsonify({"ok": False, "error": "Invalid verification purpose."}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 255:
        return jsonify({"ok": False, "error": "Enter a valid email address first."}), 400

    existing = User.query.filter(func.lower(User.email) == email).first()
    if purpose == "register":
        reg_role = explicit_role or "student"
        if reg_role not in {"student", "teacher"}:
            return jsonify({"ok": False, "error": "Registration is available for Student and Teacher accounts only."}), 403
        if existing:
            return jsonify({"ok": False, "error": "An account with this email already exists."}), 409
    else:
        if not existing:
            return jsonify({"ok": False, "error": "No account was found for this email address."}), 404
        if not existing.is_active:
            return jsonify({"ok": False, "error": "This account has been deactivated."}), 403
        if explicit_role in {"student", "teacher", "admin"} and existing.role != explicit_role:
            return jsonify({
                "ok": False,
                "error": f"This account is registered as {existing.role}. Switch to the {existing.role.title()} section.",
            }), 403
        if existing.role == "admin":
            return jsonify({
                "ok": True,
                "otp_not_required": True,
                "email": email,
                "message": "Email OTP is not required for administrator accounts. Sign in with your password.",
            })
        full_name = existing.full_name

    try:
        meta = issue_email_otp(email, purpose, recipient_name=full_name)
    except OTPRateLimitError as exc:
        return jsonify({"ok": False, "error": str(exc), "retry_after": exc.retry_after}), 429
    except Exception:
        current_app.logger.exception("Failed to send OTP verification email")
        return jsonify({
            "ok": False,
            "error": "Could not send verification email. Verify SMTP settings in .env and try again.",
        }), 503

    return jsonify({
        "ok": True,
        "email": email,
        "message": f"6-digit verification code sent to {email}.",
        "expires_in": meta["expires_in"],
        "cooldown": meta["cooldown"],
    })


@auth_bp.post("/otp/verify")
def verify_otp():
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email", "")).strip().lower()
    purpose = str(payload.get("purpose", "")).strip().lower()
    code = str(payload.get("code", "")).strip()

    if purpose not in {"register", "login"}:
        return jsonify({"ok": False, "error": "Invalid verification purpose."}), 400
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return jsonify({"ok": False, "error": "Enter a valid email address."}), 400

    try:
        verify_email_otp(email, purpose, code)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400

    return jsonify({
        "ok": True,
        "verified": True,
        "email": email,
        "message": "Email address verified.",
    })


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    raw_role = request.form.get("role", "student").strip().lower() or "student"
    form_values = {
        "full_name": request.form.get("full_name", "").strip(),
        "email": request.form.get("email", "").strip().lower(),
        "role": raw_role,
        "phone": request.form.get("phone", "").strip(),
        "institution": request.form.get("institution", "").strip(),
        "department": request.form.get("department", "").strip(),
        "academic_id": request.form.get("academic_id", "").strip(),
    }
    otp_required = _otp_enforced()
    verified_email = ""
    if form_values["email"] and is_session_email_verified(form_values["email"], "register"):
        verified_email = form_values["email"]

    if request.method == "POST":
        name = form_values["full_name"]
        email = form_values["email"]
        role = form_values["role"]
        phone = form_values["phone"]
        institution = form_values["institution"]
        department = form_values["department"]
        academic_id = form_values["academic_id"]
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        pw_error = validate_password_strength(password)
        if len(name) < 2 or len(name) > 120:
            flash("Please enter your full name (2 to 120 characters).", "error")
        elif role not in {"student", "teacher"}:
            flash("Public registration is available for Student and Teacher accounts only.", "error")
        elif not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) or len(email) > 255:
            flash("Enter a valid email address (maximum 255 characters).", "error")
        elif not phone or not re.fullmatch(r"[0-9+\-\s().]{7,30}", phone):
            flash("Enter a valid phone number (7 to 30 characters).", "error")
        elif len(institution) < 2 or len(institution) > 150:
            flash("Enter your institution or school name (2 to 150 characters).", "error")
        elif len(department) < 2 or len(department) > 120:
            flash("Enter your department or stream (2 to 120 characters).", "error")
        elif len(academic_id) > 60:
            flash("Student or staff ID must be 60 characters or fewer.", "error")
        elif User.query.filter(func.lower(User.email) == email).first():
            flash("An account with this email already exists.", "error")
        elif _otp_required_for_role(role) and not is_session_email_verified(email, "register"):
            flash("Verify your email address using the 6-digit OTP code before creating an account.", "error")
        elif pw_error:
            flash(pw_error, "error")
        elif password != confirm:
            flash("Your passwords do not match.", "error")
        else:
            user = User(
                full_name=name,
                email=email,
                role=role,
                phone=phone,
                institution=institution,
                department=department,
                academic_id=academic_id or None,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            clear_session_email_verified("register")
            flash("Account created successfully. Please sign in to access your workspace.", "success")
            return redirect(url_for("auth.login", email=email, role=role))

    return render_template(
        "auth/register.html",
        form_values=form_values,
        otp_required=otp_required,
        verified_email=verified_email,
    )


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    otp_required = _otp_enforced()
    prefill_email = request.args.get("email", "").strip().lower()
    prefill_role = request.args.get("role", "").strip().lower()
    form_email = (request.form.get("email") if request.method == "POST" else prefill_email) or ""
    form_email = form_email.strip().lower()
    login_role = (request.form.get("login_role") if request.method == "POST" else prefill_role) or ""
    login_role = login_role.strip().lower()
    selected_login_role = login_role if login_role in {"student", "teacher", "admin"} else "student"
    verified_email = ""
    if form_email and is_session_email_verified(form_email, "login"):
        verified_email = form_email
    pending_otp_email = ""

    if request.method == "POST":
        email = form_email
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember"))
        user = User.query.filter(func.lower(User.email) == email).first()

        if not (user and user.is_active and user.check_password(password)):
            flash("The email or password you entered is incorrect.", "error")
        elif login_role in {"student", "teacher", "admin"} and user.role != login_role:
            flash(
                f"This email belongs to a {user.role} account. Switch to the {user.role.title()} section to sign in.",
                "error",
            )
        elif _otp_required_for_role(user.role) and not is_session_email_verified(email, "login"):
            selected_login_role = user.role
            try:
                issue_email_otp(email, "login", recipient_name=user.full_name)
                flash(f"A 6-digit verification code was sent to {email}. Enter it below to complete sign-in.", "info")
                pending_otp_email = email
            except OTPRateLimitError:
                flash(f"Enter the 6-digit verification code sent to {email} to complete sign-in.", "info")
                pending_otp_email = email
            except Exception:
                current_app.logger.exception("Failed to dispatch login OTP")
                flash("Could not send verification email. Check SMTP configuration and try again.", "error")
        else:
            clear_session_email_verified("login")
            session.permanent = False
            session["qm_tab_token"] = secrets.token_hex(16)
            session["qm_tab_bootstrap"] = True
            login_user(user, remember=False)
            next_url = request.args.get("next", "")
            if next_url and urlparse(next_url).netloc == "":
                return redirect(next_url)
            if user.needs_profile_setup:
                flash("Welcome! You can explore your workspace, and complete your profile setup before taking quizzes or uploading files.", "info")
            else:
                flash("Welcome back!", "success")
            return redirect(url_for("dashboard.home"))

    return render_template(
        "auth/login.html",
        google_enabled=_is_google_oauth_enabled(),
        otp_required=otp_required,
        form_email=form_email,
        verified_email=verified_email,
        pending_otp_email=pending_otp_email,
        selected_login_role=selected_login_role,
    )


@auth_bp.get("/google")
def google_login():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))
    client_id, client_secret, redirect_uri = _google_oauth_config()
    if not client_id or not client_secret:
        flash("Google sign-in is not configured for this workspace.", "error")
        return redirect(url_for("auth.login"))

    state = secrets.token_urlsafe(32)
    session["google_oauth_state"] = state
    next_url = request.args.get("next", "")
    if next_url and urlparse(next_url).netloc == "" and next_url.startswith("/"):
        session["google_oauth_next"] = next_url
    else:
        session.pop("google_oauth_next", None)

    params = urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    })
    return redirect(f"{GOOGLE_AUTH_URL}?{params}")


@auth_bp.get("/google/callback")
def google_callback():
    if current_user.is_authenticated:
        return redirect(url_for("dashboard.home"))

    if request.args.get("error"):
        flash("Google sign-in was cancelled or denied.", "error")
        return redirect(url_for("auth.login"))

    expected_state = session.pop("google_oauth_state", None)
    received_state = request.args.get("state", "")
    code = request.args.get("code", "")
    if not expected_state or not received_state or not secrets.compare_digest(expected_state, received_state):
        flash("Google sign-in session expired. Please try again.", "error")
        return redirect(url_for("auth.login"))
    if not code:
        flash("Missing authorization code from Google.", "error")
        return redirect(url_for("auth.login"))

    client_id, client_secret, redirect_uri = _google_oauth_config()
    if not client_id or not client_secret:
        flash("Google sign-in is not configured.", "error")
        return redirect(url_for("auth.login"))

    try:
        token_resp = requests.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=15,
        )
        token_data = token_resp.json() if token_resp.ok else {}
        access_token = token_data.get("access_token")
        if not access_token:
            flash("Could not verify Google authentication token.", "error")
            return redirect(url_for("auth.login"))

        profile_resp = requests.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=15,
        )
        profile = profile_resp.json() if profile_resp.ok else {}
    except requests.RequestException:
        flash("Unable to reach Google authentication service. Try again.", "error")
        return redirect(url_for("auth.login"))

    email = str(profile.get("email", "")).strip().lower()
    email_verified = bool(profile.get("email_verified"))
    if not email or not email_verified:
        flash("Your Google account must have a verified email address.", "error")
        return redirect(url_for("auth.login"))

    user = User.query.filter(func.lower(User.email) == email).first()
    if not user:
        flash(
            f"No QuizMind account was found for {email}. Create an account first before signing in with Google.",
            "error",
        )
        return redirect(url_for("auth.login"))
    if not user.is_active:
        flash("This account has been deactivated. Contact an administrator.", "error")
        return redirect(url_for("auth.login"))

    session.permanent = False
    session["qm_tab_token"] = secrets.token_hex(16)
    session["qm_tab_bootstrap"] = True
    login_user(user, remember=False)
    next_url = session.pop("google_oauth_next", "")
    if user.needs_profile_setup:
        flash("Signed in with Google. Complete your profile setup before taking quizzes or uploading files.", "info")
    else:
        flash("Signed in with Google.", "success")
    if next_url and urlparse(next_url).netloc == "" and next_url.startswith("/"):
        return redirect(next_url)
    return redirect(url_for("dashboard.home"))


@auth_bp.post("/logout")
def logout():
    logout_user()
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("main.index"))


@auth_bp.post("/auto-logout")
def auto_logout():
    logout_user()
    session.clear()
    return jsonify({"ok": True, "redirect": url_for("auth.login")})
