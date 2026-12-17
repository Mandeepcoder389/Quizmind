import re
from datetime import datetime, timezone
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from app.extensions import db


def validate_password_strength(password: str) -> str | None:
    """Validate password complexity and return an error message if invalid."""
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if len(password) > 128:
        return "Password must be 128 characters or fewer."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter (A-Z)."
    if not re.search(r"\d", password):
        return "Password must include at least one number (0-9)."
    if not re.search(r"[^A-Za-z0-9\s]", password):
        return "Password must include at least one special character (e.g. !@#$%)."
    return None


class User(UserMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student", index=True)
    phone = db.Column(db.String(30))
    institution = db.Column(db.String(150))
    department = db.Column(db.String(120))
    academic_id = db.Column(db.String(60))
    bio = db.Column(db.String(400))
    avatar_filename = db.Column(db.String(255))
    profile_setup_required = db.Column(db.Boolean, nullable=False, default=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False,
                           default=lambda: datetime.now(timezone.utc))

    def set_password(self, password):
        error = validate_password_strength(password)
        if error:
            raise ValueError(error)
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def needs_profile_setup(self) -> bool:
        return bool(self.role in {"student", "teacher"} and self.profile_setup_required)

    def __repr__(self):
        return f"<User {self.email}>"


def ensure_user_profile_columns() -> None:
    """Add extended registration profile columns to users table if missing."""
    inspector = inspect(db.engine)
    if "users" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("users")}
    alter_specs = (
        ("phone", "VARCHAR(30)"),
        ("institution", "VARCHAR(150)"),
        ("department", "VARCHAR(120)"),
        ("academic_id", "VARCHAR(60)"),
        ("bio", "VARCHAR(400)"),
        ("avatar_filename", "VARCHAR(255)"),
        ("profile_setup_required", "BOOLEAN NOT NULL DEFAULT FALSE"),
    )
    missing = [(name, col_type) for name, col_type in alter_specs if name not in existing]
    if not missing:
        return
    with db.engine.begin() as conn:
        for name, col_type in missing:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {col_type}"))


class EmailOTP(db.Model):
    __tablename__ = "email_otps"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), nullable=False, index=True)
    purpose = db.Column(db.String(20), nullable=False, index=True)
    code_hash = db.Column(db.String(255), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    verified_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    def set_code(self, code: str) -> None:
        self.code_hash = generate_password_hash(code)

    def check_code(self, code: str) -> bool:
        return check_password_hash(self.code_hash, code)

