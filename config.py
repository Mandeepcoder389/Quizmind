import os
from urllib.parse import quote_plus

class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-this-secret")
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_NAME = os.getenv("DB_NAME", "quizmind_ai")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    SQLALCHEMY_DATABASE_URI = (
        f"mysql+pymysql://{quote_plus(DB_USER)}:{quote_plus(DB_PASSWORD)}@"
        f"{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}
    AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").strip().lower()
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1")
    DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    MAX_CONTENT_LENGTH = 20 * 1024 * 1024
    UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(os.path.dirname(__file__), "uploads"))
    AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "90"))
    AI_WORKFLOW_MAX_ATTEMPTS = int(os.getenv("AI_WORKFLOW_MAX_ATTEMPTS", "2"))
    OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")
    GEMINI_EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "models/gemini-embedding-001")
    DOCUMENT_CHUNK_SIZE = int(os.getenv("DOCUMENT_CHUNK_SIZE", "1200"))
    DOCUMENT_CHUNK_OVERLAP = int(os.getenv("DOCUMENT_CHUNK_OVERLAP", "180"))
    VECTOR_STORE_FOLDER = os.getenv("VECTOR_STORE_FOLDER", os.path.join(os.path.dirname(__file__), "vector_store"))
    PROCTOR_ENABLED = os.getenv("PROCTOR_ENABLED", "true").lower() == "true"
    PROCTOR_SAMPLE_INTERVAL_MS = int(os.getenv("PROCTOR_SAMPLE_INTERVAL_MS", "1500"))
    PROCTOR_EVIDENCE_FOLDER = os.getenv(
        "PROCTOR_EVIDENCE_FOLDER",
        os.path.join(os.path.dirname(__file__), "proctor_evidence"),
    )
    PROCTOR_DEFAULT_MAX_VIOLATIONS = int(os.getenv("PROCTOR_DEFAULT_MAX_VIOLATIONS", "3"))
    PROCTOR_DEFAULT_STRICT_MODE = os.getenv("PROCTOR_DEFAULT_STRICT_MODE", "true").lower() == "true"
    GOOGLE_CLIENT_ID = (os.getenv("GOOGLE_CLIENT_ID") or os.getenv("CLIENT_ID") or "").strip()
    GOOGLE_CLIENT_SECRET = (
        os.getenv("GOOGLE_CLIENT_SECRET")
        or os.getenv("SECRET_ID")
        or os.getenv("CLIENT_SECRET")
        or ""
    ).strip()
    GOOGLE_REDIRECT_URI = (os.getenv("GOOGLE_REDIRECT_URI") or os.getenv("REDIRECT_URI") or "").strip()
    SMTP_EMAIL = os.getenv("SMTP_EMAIL", "").strip()
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
    SMTP_PORT = int((os.getenv("SMTP_PORT", "587") or "587").strip())
    OTP_EXPIRY_MINUTES = int(os.getenv("OTP_EXPIRY_MINUTES", "5"))
    OTP_REQUIRED = os.getenv("OTP_REQUIRED", "true").lower() == "true"
