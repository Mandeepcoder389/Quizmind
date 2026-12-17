from datetime import datetime, timezone
from app.extensions import db

class StudyDocument(db.Model):
    __tablename__ = "study_documents"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(220), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False, unique=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    page_count = db.Column(db.Integer, nullable=False, default=0)
    chunk_count = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(24), nullable=False, default="uploaded", index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    chunks = db.relationship("StudyChunk", backref="document", cascade="all, delete-orphan", order_by="StudyChunk.chunk_index")
    owner = db.relationship("User", backref="study_documents")

class StudyChunk(db.Model):
    __tablename__ = "study_document_chunks"
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer, db.ForeignKey("study_documents.id"), nullable=False, index=True)
    chunk_index = db.Column(db.Integer, nullable=False)
    page_start = db.Column(db.Integer, nullable=False, default=1)
    page_end = db.Column(db.Integer, nullable=False, default=1)
    content = db.Column(db.Text, nullable=False)
    embedding_json = db.Column(db.Text)
