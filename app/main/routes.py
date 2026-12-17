from flask import Blueprint, current_app, jsonify, render_template
from flask_login import current_user
from sqlalchemy import text
from app.extensions import db

main_bp = Blueprint("main", __name__)

@main_bp.get("/")
def index():
    return render_template("index.html")

@main_bp.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        database_status = "connected"
    except Exception:
        db.session.rollback()
        database_status = "disconnected"
    return jsonify({"application": "QuizMind AI", "status": "ok" if database_status == "connected" else "degraded", "database": database_status}), (200 if database_status == "connected" else 503)
