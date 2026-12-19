from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user
from werkzeug.middleware.proxy_fix import ProxyFix
from config import Config
from app.extensions import db, migrate, login_manager, csrf

def create_app(config_class=Config):
    import os

    app = Flask(
        __name__,
        instance_relative_config=True,
        static_folder="../public/static",
        static_url_path="/static",
    )
    app.config.from_object(config_class)
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
    app.config.update(
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        REMEMBER_COOKIE_HTTPONLY=True,
        WTF_CSRF_TIME_LIMIT=3600,
        SEND_FILE_MAX_AGE_DEFAULT=604800,
    )
    db_uri = str(app.config.get("SQLALCHEMY_DATABASE_URI") or "")
    if db_uri.startswith("postgresql"):
        engine_opts = dict(app.config.get("SQLALCHEMY_ENGINE_OPTIONS") or {})
        connect_args = dict(engine_opts.get("connect_args") or {})
        connect_args.setdefault("connect_timeout", 5)
        engine_opts["connect_args"] = connect_args
        app.config["SQLALCHEMY_ENGINE_OPTIONS"] = engine_opts

    db.init_app(app); migrate.init_app(app, db); login_manager.init_app(app); csrf.init_app(app)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["PROCTOR_EVIDENCE_FOLDER"], exist_ok=True)
    from app.models import (
        User,
        EmailOTP,
        Quiz,
        Question,
        Attempt,
        AttemptAnswer,
        QuizProctorPolicy,
        ProctorSession,
        ProctorEvent,
        StudyDocument,
        StudyChunk,
    )
    @login_manager.user_loader
    def load_user(user_id): return db.session.get(User, int(user_id))
    from app.main.routes import main_bp
    from app.auth.routes import auth_bp
    from app.dashboard.routes import dashboard_bp
    from app.quiz.routes import quiz_bp
    from app.study.routes import study_bp
    app.register_blueprint(main_bp); app.register_blueprint(auth_bp, url_prefix="/auth"); app.register_blueprint(dashboard_bp, url_prefix="/dashboard"); app.register_blueprint(quiz_bp); app.register_blueprint(study_bp)
    from app.cli import register_cli
    register_cli(app)
    should_bootstrap_schema = (
        app.config.get("TESTING")
        or not (os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
        or os.getenv("QUIZMIND_AUTO_MIGRATE") == "1"
    )
    if should_bootstrap_schema:
        with app.app_context():
            try:
                from sqlalchemy import inspect
                from app.models.user import ensure_user_profile_columns
                from app.models.quiz import ensure_attempt_review_columns
                from app.services.proctoring import ensure_proctor_tables
                from app.services.email_otp import ensure_otp_table
                if not app.config.get("TESTING") and not inspect(db.engine).has_table("users"):
                    db.create_all()
                ensure_user_profile_columns()
                ensure_attempt_review_columns()
                ensure_proctor_tables()
                ensure_otp_table()
            except Exception:
                pass
    @app.before_request
    def enforce_profile_setup():
        if not current_user.is_authenticated or not current_user.needs_profile_setup:
            return None
        endpoint = request.endpoint or ""
        always_blocked_actions = {
            "quiz.start",
            "quiz.take",
            "quiz.proctor_verify",
            "quiz.proctor_frame",
            "quiz.proctor_event",
            "quiz.publish",
            "quiz.delete",
            "quiz.delete_attempt",
            "quiz.attempt_feedback",
            "quiz.export_reports",
            "study.upload_document",
            "study.index_document",
            "study.delete_document",
        }
        post_blocked_actions = {
            "quiz.create",
            "quiz.edit",
            "study.assistant",
            "study.question_builder",
        }
        is_blocked_action = (
            endpoint in always_blocked_actions
            or (request.method == "POST" and endpoint in post_blocked_actions)
        )
        if not is_blocked_action:
            return None
        setup_msg = "Please complete your profile setup first before taking quizzes, uploading documents, or performing workspace actions."
        wants_json = (
            request.is_json
            or (request.path.startswith("/quizzes/attempt/") and "/proctor/" in request.path)
            or "application/json" in (request.headers.get("Accept") or "")
        )
        if wants_json:
            return jsonify({
                "ok": False,
                "error": setup_msg,
                "redirect": url_for("dashboard.profile_edit"),
            }), 403
        flash(setup_msg, "info")
        return redirect(url_for("dashboard.profile_edit"))

    app.jinja_env.globals["asset_v"] = "20261219i"

    def _to_local_dt(value, fmt="%d %b %Y, %I:%M %p"):
        if not value:
            return "—"
        from datetime import timedelta, timezone as _tz
        try:
            from zoneinfo import ZoneInfo
            local_tz = ZoneInfo(os.getenv("APP_TIMEZONE", "Asia/Kolkata"))
        except Exception:
            local_tz = _tz(timedelta(hours=5, minutes=30))
        dt = value if value.tzinfo is not None else value.replace(tzinfo=_tz.utc)
        return dt.astimezone(local_tz).strftime(fmt)

    app.jinja_env.filters["local_dt"] = _to_local_dt

    @app.context_processor
    def inject_session_guard():
        from flask import session as flask_session
        if not current_user.is_authenticated:
            return {}
        tab_token = flask_session.get("qm_tab_token", "")
        bootstrap = bool(flask_session.pop("qm_tab_bootstrap", False))
        return {
            "qm_auth_nonce": tab_token,
            "qm_auth_bootstrap": bootstrap,
        }

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        if request.path.startswith("/static/") and response.status_code == 200:
            response.headers["Cache-Control"] = "public, max-age=604800, s-maxage=604800, stale-while-revalidate=86400"
        return response

    @app.get("/robots.txt")
    def robots_txt():
        return (
            "User-agent: *\nDisallow: /auth/\nDisallow: /dashboard/\nDisallow: /quizzes/attempt/\n",
            200,
            {"Content-Type": "text/plain; charset=utf-8"},
        )

    @app.errorhandler(404)
    def not_found(error): return render_template("errors/404.html"), 404
    @app.errorhandler(403)
    def forbidden(error): return render_template("errors/403.html"), 403
    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback(); return render_template("errors/500.html"), 500
    return app
