import os
import re
import secrets
import shutil
from functools import wraps
from flask import Blueprint, Response, abort, current_app, flash, redirect, request, send_from_directory, url_for, render_template
from flask_login import login_required, current_user
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload
from app.models import Attempt, EmailOTP, Quiz, StudyDocument, User
from app.models.user import validate_password_strength
from app.services.certificates import is_certificate_eligible
from app.extensions import db

dashboard_bp = Blueprint('dashboard', __name__)
def role_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles: abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator

@dashboard_bp.get('/')
@login_required
def home():
    endpoint = {'student':'dashboard.student','teacher':'dashboard.teacher','admin':'dashboard.admin'}.get(current_user.role)
    if not endpoint: abort(403)
    return redirect(url_for(endpoint))

@dashboard_bp.get('/student')
@role_required('student')
def student():
    attempts = (Attempt.query.options(joinedload(Attempt.quiz), joinedload(Attempt.reviewer))
                .filter_by(student_id=current_user.id, status='submitted')
                .order_by(Attempt.submitted_at.desc()).all())
    reviewed_attempts = sorted(
        (
            a for a in attempts
            if (a.teacher_feedback and a.teacher_feedback.strip()) or (a.review_status and a.review_status != 'pending')
        ),
        key=lambda a: (a.reviewed_at or a.submitted_at or a.started_at),
        reverse=True,
    )
    average = round(sum(a.score / max(a.total_questions, 1) * 100 for a in attempts) / len(attempts)) if attempts else 0
    scores_by_subject = {}
    for attempt in attempts:
        scores_by_subject.setdefault(attempt.quiz.subject, []).append(
            attempt.score / max(attempt.total_questions, 1) * 100
        )
    subject_performance = sorted(
        (
            {
                'subject': subject,
                'average': round(sum(scores) / len(scores)),
                'attempts': len(scores),
            }
            for subject, scores in scores_by_subject.items()
        ),
        key=lambda item: item['average'],
    )
    quizzes = Quiz.query.filter_by(status='published').order_by(Quiz.created_at.desc()).all()
    completed_quiz_ids = {attempt.quiz_id for attempt in attempts}
    recommended_quiz = None
    recommendation_reason = 'A good place to begin your assessment practice.'
    if quizzes and subject_performance:
        focus_subject = subject_performance[0]['subject']
        recommended_quiz = next((quiz for quiz in quizzes if quiz.subject == focus_subject), None)
        if recommended_quiz:
            recommendation_reason = f'Build confidence in {focus_subject} with another focused practice session.'
    if quizzes and recommended_quiz is None:
        recommended_quiz = next((quiz for quiz in quizzes if quiz.id not in completed_quiz_ids), quizzes[0])
        if subject_performance:
            recommendation_reason = f'Keep your momentum going with {recommended_quiz.subject}.'

    in_progress_attempt = (
        Attempt.query.options(joinedload(Attempt.quiz))
        .filter_by(student_id=current_user.id, status='in_progress')
        .order_by(Attempt.started_at.desc())
        .first()
    )
    cert_eligible_ids = {a.id for a in attempts[:5] if is_certificate_eligible(a)}
    return render_template(
        'dashboard/student.html',
        available_count=len(quizzes),
        attempt_count=len(attempts),
        average=average,
        subject_performance=subject_performance,
        recent_attempts=attempts[:5],
        reviewed_attempts=reviewed_attempts[:5],
        reviewed_count=len(reviewed_attempts),
        recommended_quiz=recommended_quiz,
        recommendation_reason=recommendation_reason,
        in_progress_attempt=in_progress_attempt,
        cert_eligible_ids=cert_eligible_ids,
    )

@dashboard_bp.get('/teacher')
@role_required('teacher')
def teacher():
    from app.services.proctoring import build_report_summary
    quizzes = Quiz.query.filter_by(created_by=current_user.id).order_by(Quiz.created_at.desc()).all()
    quiz_ids = [q.id for q in quizzes]
    attempts = (
        Attempt.query.options(joinedload(Attempt.quiz), joinedload(Attempt.student), joinedload(Attempt.proctor_session))
        .filter(Attempt.quiz_id.in_(quiz_ids), Attempt.status == 'submitted')
        .order_by(Attempt.submitted_at.desc())
        .all()
    ) if quiz_ids else []
    recent_submissions = [
        {
            'attempt': a,
            'pct': round(a.score / max(a.total_questions, 1) * 100),
            'proctor': build_report_summary(a),
        }
        for a in attempts[:8]
    ]
    flagged_attempts = sum(
        1 for a in attempts
        if (s := build_report_summary(a))['has_session'] and (s['risk_level'] in ('high', 'critical') or s.get('auto_submitted'))
    )
    pending_reviews = sum(
        1 for a in attempts
        if not ((a.teacher_feedback and a.teacher_feedback.strip()) or (a.review_status and a.review_status != 'pending'))
    )
    average_score = round(sum(a.score / max(a.total_questions, 1) * 100 for a in attempts) / len(attempts)) if attempts else 0
    latest_submitted_quiz = attempts[0].quiz if attempts else (quizzes[0] if quizzes else None)
    return render_template(
        'dashboard/teacher.html',
        student_count=User.query.filter_by(role='student').count(),
        quiz_count=len(quizzes),
        attempt_count=len(attempts),
        flagged_count=flagged_attempts,
        pending_reviews=pending_reviews,
        average_score=average_score,
        recent_submissions=recent_submissions,
        latest_quiz=latest_submitted_quiz,
    )

@dashboard_bp.get('/admin')
@role_required('admin')
def admin():
    return render_template(
        'dashboard/admin.html',
        student_count=User.query.filter_by(role='student').count(),
        teacher_count=User.query.filter_by(role='teacher').count(),
        total_users=User.query.count(),
        active_users=User.query.filter_by(is_active=True).count(),
        assessment_count=Quiz.query.count(),
        draft_count=Quiz.query.filter_by(status='draft').count(),
    )

@dashboard_bp.get('/admin/users')
@role_required('admin')
def admin_users():
    search = request.args.get('q', '').strip()[:100]
    role_filter = request.args.get('role', '').strip().lower()
    status_filter = request.args.get('status', '').strip().lower()
    query = User.query
    if role_filter in {'student', 'teacher', 'admin'}:
        query = query.filter_by(role=role_filter)
    else:
        role_filter = ''
    if status_filter == 'active':
        query = query.filter_by(is_active=True)
    elif status_filter == 'inactive':
        query = query.filter_by(is_active=False)
    else:
        status_filter = ''
    if search:
        term = f'%{search}%'
        query = query.filter(
            or_(
                User.full_name.ilike(term),
                User.email.ilike(term),
            )
        )
    users = query.order_by(User.created_at.desc(), User.id.desc()).all()
    return render_template(
        'dashboard/admin_users.html',
        users=users,
        search=search,
        role_filter=role_filter,
        status_filter=status_filter,
    )

@dashboard_bp.route('/admin/users/create', methods=['GET', 'POST'])
@role_required('admin')
def admin_user_create():
    form_values = {
        'full_name': request.form.get('full_name', ''),
        'email': request.form.get('email', ''),
        'role': request.form.get('role', 'student'),
    }
    if request.method == 'POST':
        name = form_values['full_name'].strip()
        email = form_values['email'].strip().lower()
        role = form_values['role'].strip().lower()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        error = None
        if not 2 <= len(name) <= 120:
            error = 'Enter a name between 2 and 120 characters.'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(email) > 255:
            error = 'Enter a valid email address (maximum 255 characters).'
        elif role not in {'student', 'teacher', 'admin'}:
            error = 'Choose student, teacher, or administrator role.'
        elif User.query.filter(func.lower(User.email) == email).first():
            error = 'An account already uses this email address.'
        elif (pw_error := validate_password_strength(password)):
            error = pw_error
        elif password != confirm_password:
            error = 'The password confirmation does not match.'

        if error:
            flash(error, 'error')
        else:
            user = User(
                full_name=name,
                email=email,
                role=role,
                profile_setup_required=(role in {'student', 'teacher'}),
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            if role in {'student', 'teacher'}:
                flash(
                    f'{role.title()} account created. Share the initial password securely; they will be required to complete profile setup on first sign-in.',
                    'success',
                )
            else:
                flash(f'{role.title()} account created. Share the initial password securely.', 'success')
            return redirect(url_for('dashboard.admin_users'))

    return render_template(
        'dashboard/admin_user_create.html',
        form_values=form_values,
    )

@dashboard_bp.route('/admin/users/<int:user_id>/edit', methods=['GET', 'POST'])
@role_required('admin')
def admin_user_edit(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    form_values = {
        'full_name': request.form.get('full_name', user.full_name),
        'email': request.form.get('email', user.email),
        'role': request.form.get('role', user.role),
    }
    if request.method == 'POST':
        name = form_values['full_name'].strip()
        email = form_values['email'].strip().lower()
        role = form_values['role'].strip().lower()
        error = None
        if not 2 <= len(name) <= 120:
            error = 'Enter a name between 2 and 120 characters.'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(email) > 255:
            error = 'Enter a valid email address (maximum 255 characters).'
        elif role not in {'student', 'teacher', 'admin'}:
            error = 'Choose a valid account role.'
        elif user.id == current_user.id and role != 'admin':
            error = 'You cannot remove your own administrator access.'
        elif User.query.filter(
            func.lower(User.email) == email,
            User.id != user.id,
        ).first():
            error = 'Another account already uses this email address.'

        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        if not error and (new_password or confirm_password):
            if (pw_error := validate_password_strength(new_password)):
                error = pw_error
            elif new_password != confirm_password:
                error = 'The password confirmation does not match.'

        if error:
            flash(error, 'error')
        else:
            user.full_name = name
            user.email = email
            user.role = role
            if new_password:
                user.set_password(new_password)
            db.session.commit()
            flash('Account details updated.', 'success')
            return redirect(url_for('dashboard.admin_users'))

    return render_template(
        'dashboard/admin_user_edit.html',
        user=user,
        form_values=form_values,
    )

MAX_AVATAR_BYTES = 3 * 1024 * 1024
ALLOWED_AVATAR_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.gif'}


def _avatar_dir() -> str:
    folder = os.path.join(current_app.config['UPLOAD_FOLDER'], 'avatars')
    os.makedirs(folder, exist_ok=True)
    return folder


def _validate_avatar_upload(file_storage) -> tuple[bytes | None, str | None, str | None]:
    """Validate uploaded profile photo bytes and extension; return (data, ext, error)."""
    filename = (file_storage.filename or '').strip()
    if not filename:
        return None, None, None
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_AVATAR_EXTS:
        return None, None, 'Profile photo must be a PNG, JPG, WEBP, or GIF image.'
    raw = file_storage.read(MAX_AVATAR_BYTES + 1)
    if not raw:
        return None, None, 'Uploaded image file is empty.'
    if len(raw) > MAX_AVATAR_BYTES:
        return None, None, 'Profile photo must be 3 MB or smaller.'
    is_png = raw.startswith(b'\x89PNG\r\n\x1a\n')
    is_jpg = raw.startswith(b'\xff\xd8\xff')
    is_gif = raw.startswith((b'GIF87a', b'GIF89a'))
    is_webp = len(raw) >= 12 and raw[:4] == b'RIFF' and raw[8:12] == b'WEBP'
    if not (is_png or is_jpg or is_gif or is_webp):
        return None, None, 'Invalid image file. Upload a valid PNG, JPG, WEBP, or GIF photo.'
    return raw, ext, None


def _remove_avatar_file(filename: str | None) -> None:
    if not filename:
        return
    safe_name = os.path.basename(filename)
    path = os.path.join(_avatar_dir(), safe_name)
    if os.path.isfile(path):
        try:
            os.remove(path)
        except OSError:
            pass


@dashboard_bp.get('/avatars/<path:filename>')
@login_required
def avatar_file(filename):
    safe_name = os.path.basename(filename)
    if not safe_name or safe_name != filename:
        abort(404)
    file_path = os.path.join(_avatar_dir(), safe_name)
    if os.path.isfile(file_path):
        return send_from_directory(_avatar_dir(), safe_name)
    owner = User.query.filter_by(avatar_filename=safe_name).first()
    raw_initial = (owner.full_name[:1].upper() if owner and owner.full_name else 'Q')
    safe_initial = raw_initial if re.fullmatch(r'[A-Z0-9]', raw_initial) else 'Q'
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80">'
        '<rect width="80" height="80" fill="#eef2ff"/>'
        '<text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" '
        'font-family="Inter,Arial,sans-serif" font-size="34" font-weight="700" fill="#3157d5">'
        f'{safe_initial}</text></svg>'
    )
    return Response(svg, mimetype='image/svg+xml', headers={'Cache-Control': 'no-store'})


@dashboard_bp.get('/profile')
@role_required('student', 'teacher')
def profile():
    if current_user.role == 'student':
        attempts = (
            Attempt.query.filter_by(student_id=current_user.id, status='submitted')
            .order_by(Attempt.submitted_at.desc())
            .all()
        )
        avg_score = round(
            sum(a.score / max(a.total_questions, 1) * 100 for a in attempts) / len(attempts)
        ) if attempts else 0
        activity = {
            'primary_label': 'Assessments completed',
            'primary_value': len(attempts),
            'secondary_label': 'Average score',
            'secondary_value': f'{avg_score}%',
        }
    else:
        quizzes = Quiz.query.filter_by(created_by=current_user.id).all()
        published_count = sum(1 for q in quizzes if q.status == 'published')
        activity = {
            'primary_label': 'Assessments created',
            'primary_value': len(quizzes),
            'secondary_label': 'Published quizzes',
            'secondary_value': published_count,
        }
    return render_template('dashboard/profile.html', activity=activity)


@dashboard_bp.route('/profile/edit', methods=['GET', 'POST'])
@role_required('student', 'teacher')
def profile_edit():
    form_values = {
        'full_name': request.form.get('full_name', current_user.full_name or '').strip(),
        'email': request.form.get('email', current_user.email or '').strip().lower(),
        'phone': request.form.get('phone', current_user.phone or '').strip(),
        'institution': request.form.get('institution', current_user.institution or '').strip(),
        'department': request.form.get('department', current_user.department or '').strip(),
        'academic_id': request.form.get('academic_id', current_user.academic_id or '').strip(),
        'bio': request.form.get('bio', current_user.bio or '').strip(),
    }

    if request.method == 'POST':
        name = form_values['full_name']
        email = form_values['email']
        phone = form_values['phone']
        institution = form_values['institution']
        department = form_values['department']
        academic_id = form_values['academic_id']
        bio = form_values['bio']
        remove_avatar = bool(request.form.get('remove_avatar'))
        avatar_upload = request.files.get('avatar')
        new_password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        error = None
        if not 2 <= len(name) <= 120:
            error = 'Full name must be between 2 and 120 characters.'
        elif not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email) or len(email) > 255:
            error = 'Enter a valid email address (maximum 255 characters).'
        elif User.query.filter(func.lower(User.email) == email, User.id != current_user.id).first():
            error = 'Another account already uses this email address.'
        elif not phone or not re.fullmatch(r'[0-9+\-\s().]{7,30}', phone):
            error = 'Enter a valid phone number (7 to 30 characters).'
        elif not 2 <= len(institution) <= 150:
            error = 'Institution or school name must be between 2 and 150 characters.'
        elif not 2 <= len(department) <= 120:
            error = 'Department or stream must be between 2 and 120 characters.'
        elif len(academic_id) > 60:
            error = 'Student or staff ID must be 60 characters or fewer.'
        elif len(bio) > 400:
            error = 'Bio must be 400 characters or fewer.'
        elif new_password or confirm_password:
            if (pw_error := validate_password_strength(new_password)):
                error = pw_error
            elif new_password != confirm_password:
                error = 'The password confirmation does not match.'

        avatar_bytes = None
        avatar_ext = None
        if not error and avatar_upload and (avatar_upload.filename or '').strip():
            avatar_bytes, avatar_ext, avatar_error = _validate_avatar_upload(avatar_upload)
            if avatar_error:
                error = avatar_error

        if error:
            flash(error, 'error')
        else:
            current_user.full_name = name
            current_user.email = email
            current_user.phone = phone
            current_user.institution = institution
            current_user.department = department
            current_user.academic_id = academic_id or None
            current_user.bio = bio or None

            if avatar_bytes and avatar_ext:
                _remove_avatar_file(current_user.avatar_filename)
                new_filename = f'avatar_{current_user.id}_{secrets.token_hex(6)}{avatar_ext}'
                with open(os.path.join(_avatar_dir(), new_filename), 'wb') as out_f:
                    out_f.write(avatar_bytes)
                current_user.avatar_filename = new_filename
            elif remove_avatar and current_user.avatar_filename:
                _remove_avatar_file(current_user.avatar_filename)
                current_user.avatar_filename = None

            if new_password:
                current_user.set_password(new_password)

            was_setup_required = bool(current_user.profile_setup_required)
            current_user.profile_setup_required = False
            db.session.commit()
            if was_setup_required:
                flash('Profile setup completed! Your QuizMind workspace is now unlocked.', 'success')
                return redirect(url_for('dashboard.home'))
            flash('Your profile has been updated.', 'success')
            return redirect(url_for('dashboard.profile'))

    return render_template('dashboard/profile_edit.html', form_values=form_values)


@dashboard_bp.post('/admin/users/<int:user_id>/status')
@role_required('admin')
def admin_user_toggle_status(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash('You cannot deactivate your own administrator account.', 'error')
    else:
        user.is_active = not user.is_active
        db.session.commit()
        flash(
            f'Account {"activated" if user.is_active else "deactivated"}. Existing learning history was preserved.',
            'success',
        )
    return redirect(url_for('dashboard.admin_users'))


@dashboard_bp.post('/admin/users/<int:user_id>/delete')
@role_required('admin')
def admin_user_delete(user_id):
    user = db.session.get(User, user_id)
    if not user:
        abort(404)
    if user.id == current_user.id:
        flash('You cannot delete your own active administrator account.', 'error')
        return redirect(url_for('dashboard.admin_users'))

    evidence_root = current_app.config.get('PROCTOR_EVIDENCE_FOLDER', '')
    upload_root = current_app.config.get('UPLOAD_FOLDER', '')
    vector_root = current_app.config.get('VECTOR_STORE_FOLDER', '')

    # Detach reviewer references on other teachers' quiz attempts before deleting this user.
    Attempt.query.filter_by(reviewed_by=user.id).update({'reviewed_by': None}, synchronize_session=False)

    # Remove attempts submitted by this user (cascades answers & proctoring records).
    for attempt in Attempt.query.filter_by(student_id=user.id).all():
        if evidence_root:
            shutil.rmtree(os.path.join(evidence_root, f'attempt_{attempt.id}'), ignore_errors=True)
        db.session.delete(attempt)

    # Remove quizzes authored by this user along with their attempts and evidence folders.
    for quiz in Quiz.query.filter_by(created_by=user.id).all():
        for quiz_attempt in list(quiz.attempts):
            if evidence_root:
                shutil.rmtree(os.path.join(evidence_root, f'attempt_{quiz_attempt.id}'), ignore_errors=True)
        db.session.delete(quiz)

    # Remove study documents owned by this user and clean up uploaded files / vector directories.
    for doc in StudyDocument.query.filter_by(owner_id=user.id).all():
        if upload_root and doc.stored_filename:
            pdf_path = os.path.join(upload_root, os.path.basename(doc.stored_filename))
            if os.path.isfile(pdf_path):
                try:
                    os.remove(pdf_path)
                except OSError:
                    pass
        if vector_root:
            shutil.rmtree(os.path.join(vector_root, 'chroma', str(doc.id)), ignore_errors=True)
        db.session.delete(doc)

    EmailOTP.query.filter(func.lower(EmailOTP.email) == user.email.lower()).delete(synchronize_session=False)
    _remove_avatar_file(user.avatar_filename)
    deleted_label = f'{user.full_name} ({user.email})'
    db.session.delete(user)
    db.session.commit()
    flash(f'Account {deleted_label} and all associated records were deleted permanently.', 'success')
    return redirect(url_for('dashboard.admin_users'))
