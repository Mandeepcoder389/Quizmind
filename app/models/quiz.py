from datetime import datetime, timezone
from sqlalchemy import inspect, text
from app.extensions import db

class Quiz(db.Model):
    __tablename__ = 'quizzes'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text)
    subject = db.Column(db.String(100), nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=20)
    status = db.Column(db.String(20), nullable=False, default='draft', index=True)
    created_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    creator = db.relationship('User', foreign_keys=[created_by], backref='created_quizzes')
    questions = db.relationship('Question', backref='quiz', cascade='all, delete-orphan', order_by='Question.position')
    attempts = db.relationship('Attempt', backref='quiz', cascade='all, delete-orphan')
    proctor_policy = db.relationship('QuizProctorPolicy', backref='quiz', uselist=False, cascade='all, delete-orphan')

class Question(db.Model):
    __tablename__ = 'questions'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False, index=True)
    prompt = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.String(500), nullable=False)
    option_b = db.Column(db.String(500), nullable=False)
    option_c = db.Column(db.String(500), nullable=False)
    option_d = db.Column(db.String(500), nullable=False)
    correct_option = db.Column(db.String(1), nullable=False)
    explanation = db.Column(db.Text)
    position = db.Column(db.Integer, nullable=False, default=1)

class Attempt(db.Model):
    __tablename__ = 'attempts'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    score = db.Column(db.Integer, nullable=False, default=0)
    total_questions = db.Column(db.Integer, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    submitted_at = db.Column(db.DateTime(timezone=True))
    status = db.Column(db.String(20), nullable=False, default='in_progress', index=True)
    review_status = db.Column(db.String(30), nullable=False, default='pending', index=True)
    teacher_feedback = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey('users.id'))
    reviewed_at = db.Column(db.DateTime(timezone=True))
    answers = db.relationship('AttemptAnswer', backref='attempt', cascade='all, delete-orphan')
    student = db.relationship('User', foreign_keys=[student_id], backref='quiz_attempts')
    reviewer = db.relationship('User', foreign_keys=[reviewed_by])
    proctor_session = db.relationship('ProctorSession', backref='attempt', uselist=False, cascade='all, delete-orphan')

class AttemptAnswer(db.Model):
    __tablename__ = 'attempt_answers'
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('attempts.id'), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey('questions.id'), nullable=False)
    selected_option = db.Column(db.String(1))
    is_correct = db.Column(db.Boolean, nullable=False, default=False)


class QuizProctorPolicy(db.Model):
    __tablename__ = 'quiz_proctor_policies'
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey('quizzes.id'), nullable=False, unique=True, index=True)
    proctoring_enabled = db.Column(db.Boolean, nullable=False, default=True)
    strict_mode = db.Column(db.Boolean, nullable=False, default=True)
    max_violations = db.Column(db.Integer, nullable=False, default=3)
    sample_interval_ms = db.Column(db.Integer, nullable=False, default=1800)
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


class ProctorSession(db.Model):
    __tablename__ = 'proctor_sessions'
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey('attempts.id'), nullable=False, unique=True, index=True)
    camera_consent = db.Column(db.Boolean, nullable=False, default=False)
    camera_ready = db.Column(db.Boolean, nullable=False, default=False)
    trust_score = db.Column(db.Integer, nullable=False, default=100)
    risk_level = db.Column(db.String(20), nullable=False, default='low', index=True)
    frames_analyzed = db.Column(db.Integer, nullable=False, default=0)
    face_present_frames = db.Column(db.Integer, nullable=False, default=0)
    total_violations = db.Column(db.Integer, nullable=False, default=0)
    no_face_count = db.Column(db.Integer, nullable=False, default=0)
    multi_face_count = db.Column(db.Integer, nullable=False, default=0)
    looking_away_count = db.Column(db.Integer, nullable=False, default=0)
    tab_switch_count = db.Column(db.Integer, nullable=False, default=0)
    fullscreen_exit_count = db.Column(db.Integer, nullable=False, default=0)
    low_light_count = db.Column(db.Integer, nullable=False, default=0)
    spoof_or_obstructed_count = db.Column(db.Integer, nullable=False, default=0)
    last_status = db.Column(db.String(40), nullable=False, default='pending')
    last_message = db.Column(db.String(255), nullable=False, default='Awaiting camera calibration')
    baseline_face_area = db.Column(db.Float)
    baseline_center_x = db.Column(db.Float)
    baseline_center_y = db.Column(db.Float)
    baseline_brightness = db.Column(db.Float)
    last_frame_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
    events = db.relationship(
        'ProctorEvent',
        backref='session',
        cascade='all, delete-orphan',
        order_by='ProctorEvent.created_at.desc()',
    )


class ProctorEvent(db.Model):
    __tablename__ = 'proctor_events'
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.Integer, db.ForeignKey('proctor_sessions.id'), nullable=False, index=True)
    event_type = db.Column(db.String(40), nullable=False, index=True)
    severity = db.Column(db.String(16), nullable=False, default='medium', index=True)
    confidence = db.Column(db.Float, nullable=False, default=0.8)
    details = db.Column(db.String(500), nullable=False)
    metrics_json = db.Column(db.Text)
    snapshot_filename = db.Column(db.String(255))
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)


def ensure_attempt_review_columns() -> None:
    """Add teacher review and feedback columns to attempts table if missing."""
    inspector = inspect(db.engine)
    if 'attempts' not in inspector.get_table_names():
        return
    existing = {col['name'] for col in inspector.get_columns('attempts')}
    ts_type = 'TIMESTAMP WITH TIME ZONE' if db.engine.dialect.name == 'postgresql' else 'DATETIME'
    alter_specs = (
        ('review_status', "VARCHAR(30) NOT NULL DEFAULT 'pending'"),
        ('teacher_feedback', 'TEXT'),
        ('reviewed_by', 'INTEGER'),
        ('reviewed_at', ts_type),
    )
    missing = [(name, col_type) for name, col_type in alter_specs if name not in existing]
    if not missing:
        return
    with db.engine.begin() as conn:
        for name, col_type in missing:
            conn.execute(text(f'ALTER TABLE attempts ADD COLUMN {name} {col_type}'))
