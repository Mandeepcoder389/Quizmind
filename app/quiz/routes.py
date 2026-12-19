import csv
import io
import random
import shutil
from datetime import datetime, timezone, timedelta
from functools import wraps
from pathlib import Path
from flask import Blueprint, Response, render_template, request, redirect, url_for, flash, abort, jsonify, current_app, send_file
from flask_login import login_required, current_user
from sqlalchemy import or_
from sqlalchemy.orm import selectinload
from app.extensions import db
from app.models import Quiz, Question, Attempt, AttemptAnswer, ProctorEvent
from app.services.certificates import (
    build_certificate_bundle,
    generate_certificate_code,
    is_certificate_eligible,
    render_certificate_pdf_bytes,
    verify_certificate_code,
)
from app.services.proctoring import (
    build_report_summary,
    clear_attempt_tracker,
    finalize_proctor_session,
    get_or_create_session,
    get_quiz_policy,
    process_frame_submission,
    record_browser_event,
    save_quiz_policy,
    verify_calibration_frame,
)

quiz_bp = Blueprint('quiz', __name__, url_prefix='/quizzes')

def roles_required(*roles):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles: abort(403)
            return fn(*args, **kwargs)
        return wrapped
    return deco

def owned_quiz(quiz_id):
    quiz = db.session.get(Quiz, quiz_id)
    if not quiz: abort(404)
    if current_user.role == 'teacher' and quiz.created_by != current_user.id: abort(403)
    return quiz

def _read_assessment_form(include_questions=True):
    data = {
        'title': request.form.get('title', '').strip(),
        'subject': request.form.get('subject', '').strip(),
        'description': request.form.get('description', '').strip(),
        'duration_minutes': request.form.get('duration_minutes', '20').strip(),
    }
    try:
        duration = int(data['duration_minutes'])
    except ValueError:
        duration = 0
    data['duration_minutes'] = duration

    questions = []
    if include_questions:
        prompts = request.form.getlist('question[]')
        options = {
            key: request.form.getlist(f'option_{key}[]')
            for key in 'abcd'
        }
        correct = [
            request.form.get(f'correct_{index}', '')
            for index in range(len(prompts))
        ]
        if not any(correct):
            legacy_correct = request.form.getlist('correct[]')
            if len(legacy_correct) == len(prompts):
                correct = legacy_correct
        explanations = request.form.getlist('explanation[]')
        if not explanations:
            explanations = [''] * len(prompts)

        for index, prompt in enumerate(prompts):
            questions.append({
                'prompt': prompt.strip(),
                'options': {
                    key: options[key][index].strip() if index < len(options[key]) else ''
                    for key in 'abcd'
                },
                'correct_option': correct[index] if index < len(correct) else '',
                'explanation': explanations[index].strip() if index < len(explanations) else '',
            })

        if not prompts or len(prompts) > 100 or any(not item['prompt'] for item in questions):
            return data, questions, 'Add between 1 and 100 complete questions.'
        if any(len(options[key]) != len(prompts) for key in 'abcd') or any(
            not item['options'][key].strip()
            for item in questions
            for key in 'abcd'
        ):
            return data, questions, 'Complete all four options for every question.'
        if len(correct) != len(prompts) or any(item['correct_option'] not in ('a', 'b', 'c', 'd') for item in questions):
            return data, questions, 'Select one correct answer for every question.'
        if len(explanations) != len(prompts):
            return data, questions, 'Provide an explanation for each question or leave all explanations blank.'
        if any(len(item['prompt']) > 5000 for item in questions):
            return data, questions, 'Each question must be 5,000 characters or fewer.'
        if any(len(item['options'][key]) > 500 for item in questions for key in 'abcd'):
            return data, questions, 'Each answer option must be 500 characters or fewer.'
        if any(len(item['explanation']) > 2000 for item in questions):
            return data, questions, 'Each explanation must be 2,000 characters or fewer.'

    try:
        max_violations = int(request.form.get('max_violations', '3').strip())
    except ValueError:
        max_violations = 3
    data['proctoring_enabled'] = request.form.get('proctoring_enabled') == 'on'
    data['strict_mode'] = request.form.get('strict_mode') == 'on'
    data['max_violations'] = max(2, min(25, max_violations))

    if len(data['title']) < 4 or len(data['title']) > 180:
        return data, questions, 'Enter an assessment title between 4 and 180 characters.'
    if not data['subject'] or len(data['subject']) > 100:
        return data, questions, 'Enter a subject of 1 to 100 characters.'
    if len(data['description']) > 2000:
        return data, questions, 'Instructions must be 2,000 characters or fewer.'
    if not 1 <= duration <= 180:
        return data, questions, 'Set a time limit between 1 and 180 minutes.'
    return data, questions, None

def _question_form_values(quiz):
    return [
        {
            'prompt': question.prompt,
            'options': {
                'a': question.option_a,
                'b': question.option_b,
                'c': question.option_c,
                'd': question.option_d,
            },
            'correct_option': question.correct_option,
            'explanation': question.explanation or '',
        }
        for question in quiz.questions
    ]

@quiz_bp.get('/')
@roles_required('student')
def catalog():
    all_quizzes = (
        Quiz.query.options(selectinload(Quiz.questions))
        .filter_by(status='published')
        .order_by(Quiz.created_at.desc())
        .all()
    )
    attempts = (
        Attempt.query.filter_by(student_id=current_user.id)
        .order_by(Attempt.started_at.desc())
        .all()
    )
    completed = set()
    in_progress_by_quiz = {}
    latest_result_by_quiz = {}
    submitted_attempts = []
    for attempt in attempts:
        if attempt.status == 'submitted':
            completed.add(attempt.quiz_id)
            submitted_attempts.append(attempt)
            latest_result_by_quiz.setdefault(attempt.quiz_id, attempt)
        elif attempt.status == 'in_progress':
            in_progress_by_quiz.setdefault(attempt.quiz_id, attempt)

    subject = request.args.get('subject', '').strip()
    subjects = sorted({quiz.subject for quiz in all_quizzes}, key=str.casefold)
    if subject not in subjects:
        subject = ''
    search_query = request.args.get('q', '').strip()[:100]
    status_filter = request.args.get('status', 'all').strip().lower()
    if status_filter not in {'all', 'new', 'in_progress', 'completed'}:
        status_filter = 'all'
    sort_by = request.args.get('sort', 'newest').strip().lower()
    if sort_by not in {'newest', 'title', 'shortest'}:
        sort_by = 'newest'

    visible_quizzes = all_quizzes
    if subject:
        visible_quizzes = [quiz for quiz in visible_quizzes if quiz.subject == subject]
    if search_query:
        search_terms = search_query.casefold()
        visible_quizzes = [
            quiz for quiz in visible_quizzes
            if search_terms in quiz.title.casefold()
            or search_terms in quiz.subject.casefold()
            or search_terms in (quiz.description or '').casefold()
        ]
    if status_filter == 'new':
        visible_quizzes = [
            quiz for quiz in visible_quizzes
            if quiz.id not in completed and quiz.id not in in_progress_by_quiz
        ]
    elif status_filter == 'in_progress':
        visible_quizzes = [
            quiz for quiz in visible_quizzes if quiz.id in in_progress_by_quiz
        ]
    elif status_filter == 'completed':
        visible_quizzes = [
            quiz for quiz in visible_quizzes if quiz.id in completed
        ]

    if sort_by == 'title':
        visible_quizzes = sorted(visible_quizzes, key=lambda quiz: quiz.title.casefold())
    elif sort_by == 'shortest':
        visible_quizzes = sorted(
            visible_quizzes,
            key=lambda quiz: (quiz.duration_minutes, quiz.title.casefold()),
        )

    average_score = round(
        sum(attempt.score / max(attempt.total_questions, 1) * 100 for attempt in submitted_attempts)
        / len(submitted_attempts)
    ) if submitted_attempts else 0
    quiz_ids = {quiz.id for quiz in all_quizzes}
    status_counts = {
        'all': len(all_quizzes),
        'new': sum(
            quiz.id not in completed and quiz.id not in in_progress_by_quiz
            for quiz in all_quizzes
        ),
        'in_progress': len(quiz_ids.intersection(in_progress_by_quiz)),
        'completed': len(quiz_ids.intersection(completed)),
    }
    return render_template(
        'quiz/catalog.html',
        quizzes=visible_quizzes,
        all_count=len(all_quizzes),
        question_count=sum(len(quiz.questions) for quiz in all_quizzes),
        subject_count=len(subjects),
        completed_count=status_counts['completed'],
        in_progress_count=status_counts['in_progress'],
        average_score=average_score,
        status_counts=status_counts,
        completed=completed,
        in_progress_by_quiz=in_progress_by_quiz,
        latest_result_by_quiz=latest_result_by_quiz,
        subjects=subjects,
        selected_subject=subject,
        search_query=search_query,
        status_filter=status_filter,
        sort_by=sort_by,
    )

@quiz_bp.route('/manage', methods=['GET'])
@roles_required('teacher', 'admin')
def manage():
    query = Quiz.query.options(selectinload(Quiz.proctor_policy))
    if current_user.role == 'teacher':
        query = query.filter_by(created_by=current_user.id)
    quizzes = query.order_by(Quiz.created_at.desc()).all()
    proctor_policies = {q.id: get_quiz_policy(q) for q in quizzes}
    return render_template('quiz/manage.html', quizzes=quizzes, proctor_policies=proctor_policies)

@quiz_bp.route('/create', methods=['GET', 'POST'])
@roles_required('teacher', 'admin')
def create():
    if request.method == 'POST':
        data, questions, error = _read_assessment_form()
        if error:
            flash(error, 'error')
            return render_template(
                'quiz/assessment_form.html',
                quiz=None,
                form_values=data,
                question_values=questions,
                questions_editable=True,
            )
        quiz = Quiz(
            title=data['title'],
            subject=data['subject'],
            description=data['description'],
            duration_minutes=data['duration_minutes'],
            created_by=current_user.id,
            status='draft',
        )
        for position, item in enumerate(questions, start=1):
            quiz.questions.append(Question(
                prompt=item['prompt'],
                option_a=item['options']['a'],
                option_b=item['options']['b'],
                option_c=item['options']['c'],
                option_d=item['options']['d'],
                correct_option=item['correct_option'],
                explanation=item['explanation'],
                position=position,
            ))
        db.session.add(quiz)
        db.session.flush()
        save_quiz_policy(
            quiz,
            proctoring_enabled=data['proctoring_enabled'],
            strict_mode=data['strict_mode'],
            max_violations=data['max_violations'],
        )
        db.session.commit()
        flash('Assessment created as a draft. Review it before publishing.', 'success')
        return redirect(url_for('quiz.manage'))
    return render_template(
        'quiz/assessment_form.html',
        quiz=None,
        form_values={
            'proctoring_enabled': True,
            'strict_mode': current_app.config.get('PROCTOR_DEFAULT_STRICT_MODE', True),
            'max_violations': current_app.config.get('PROCTOR_DEFAULT_MAX_VIOLATIONS', 3),
        },
        question_values=[{
            'prompt': '',
            'options': {key: '' for key in 'abcd'},
            'correct_option': 'a',
            'explanation': '',
        }],
        questions_editable=True,
    )

@quiz_bp.route('/<int:quiz_id>/edit', methods=['GET', 'POST'])
@roles_required('teacher', 'admin')
def edit(quiz_id):
    quiz = owned_quiz(quiz_id)
    questions_editable = not quiz.attempts
    if request.method == 'POST':
        data, questions, error = _read_assessment_form(include_questions=questions_editable)
        if error:
            flash(error, 'error')
            return render_template(
                'quiz/assessment_form.html',
                quiz=quiz,
                form_values=data,
                question_values=questions if questions_editable else _question_form_values(quiz),
                questions_editable=questions_editable,
            )
        quiz.title = data['title']
        quiz.subject = data['subject']
        quiz.description = data['description']
        save_quiz_policy(
            quiz,
            proctoring_enabled=data['proctoring_enabled'],
            strict_mode=data['strict_mode'],
            max_violations=data['max_violations'],
        )
        if questions_editable:
            quiz.duration_minutes = data['duration_minutes']
            quiz.questions.clear()
            for position, item in enumerate(questions, start=1):
                quiz.questions.append(Question(
                    prompt=item['prompt'],
                    option_a=item['options']['a'],
                    option_b=item['options']['b'],
                    option_c=item['options']['c'],
                    option_d=item['options']['d'],
                    correct_option=item['correct_option'],
                    explanation=item['explanation'],
                    position=position,
                ))
        db.session.commit()
        flash('Assessment changes saved.', 'success')
        return redirect(url_for('quiz.manage'))

    policy = get_quiz_policy(quiz)
    form_values = {
        'title': quiz.title,
        'subject': quiz.subject,
        'description': quiz.description or '',
        'duration_minutes': quiz.duration_minutes,
        'proctoring_enabled': policy['proctoring_enabled'],
        'strict_mode': policy['strict_mode'],
        'max_violations': policy['max_violations'],
    }
    return render_template(
        'quiz/assessment_form.html',
        quiz=quiz,
        form_values=form_values,
        question_values=_question_form_values(quiz),
        questions_editable=questions_editable,
    )

@quiz_bp.post('/<int:quiz_id>/publish')
@roles_required('teacher', 'admin')
def publish(quiz_id):
    quiz = owned_quiz(quiz_id)
    if not quiz.questions: flash('Add questions before publishing.', 'error')
    else:
        quiz.status = 'published' if quiz.status == 'draft' else 'draft'
        db.session.commit(); flash('Examination status updated.', 'success')
    return redirect(url_for('quiz.manage'))

@quiz_bp.post('/<int:quiz_id>/delete')
@roles_required('teacher', 'admin')
def delete(quiz_id):
    quiz = owned_quiz(quiz_id)
    title = quiz.title
    attempt_ids = [attempt.id for attempt in quiz.attempts]
    attempt_count = len(attempt_ids)
    question_ids = [question.id for question in quiz.questions]
    if question_ids:
        db.session.query(AttemptAnswer).filter(
            AttemptAnswer.question_id.in_(question_ids)
        ).delete(synchronize_session=False)
        db.session.flush()
    db.session.delete(quiz)
    db.session.commit()
    evidence_root = Path(current_app.config['PROCTOR_EVIDENCE_FOLDER'])
    for attempt_id in attempt_ids:
        clear_attempt_tracker(attempt_id)
        shutil.rmtree(evidence_root / f'attempt_{attempt_id}', ignore_errors=True)
    flash(
        f'"{title}" and its {attempt_count} attempt(s) and results were permanently deleted.',
        'success',
    )
    return redirect(url_for('quiz.manage'))


@quiz_bp.post('/attempt/<int:attempt_id>/delete')
@roles_required('teacher', 'admin')
def delete_attempt(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt:
        abort(404)
    quiz = owned_quiz(attempt.quiz_id)
    student_name = attempt.student.full_name if attempt.student else 'Student'
    quiz_title = quiz.title
    db.session.delete(attempt)
    db.session.commit()
    clear_attempt_tracker(attempt_id)
    evidence_root = Path(current_app.config['PROCTOR_EVIDENCE_FOLDER'])
    shutil.rmtree(evidence_root / f'attempt_{attempt_id}', ignore_errors=True)
    flash(
        f'Removed {student_name}\'s submission for "{quiz_title}". The learner can now reattempt if published.',
        'success',
    )
    next_url = request.form.get('next', '').strip()
    if next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect(url_for('quiz.reports', quiz_id=quiz.id))

@quiz_bp.get('/<int:quiz_id>')
@login_required
def detail(quiz_id):
    quiz = db.session.get(Quiz, quiz_id)
    if not quiz: abort(404)
    if current_user.role == 'teacher': quiz = owned_quiz(quiz_id)
    elif current_user.role == 'student' and quiz.status != 'published': abort(404)
    elif current_user.role not in ('student', 'teacher', 'admin'): abort(403)
    previous = Attempt.query.filter_by(quiz_id=quiz.id, student_id=current_user.id, status='submitted').order_by(Attempt.submitted_at.desc()).first() if current_user.role == 'student' else None
    proctor_policy = get_quiz_policy(quiz)
    return render_template('quiz/detail.html', quiz=quiz, previous=previous, proctor_policy=proctor_policy)

@quiz_bp.post('/<int:quiz_id>/start')
@roles_required('student')
def start(quiz_id):
    quiz = db.session.get(Quiz, quiz_id)
    if not quiz or quiz.status != 'published': abort(404)
    if not quiz.questions: abort(400)
    attempt = Attempt(quiz_id=quiz.id, student_id=current_user.id, total_questions=len(quiz.questions))
    db.session.add(attempt)
    db.session.flush()
    if get_quiz_policy(quiz)['proctoring_enabled']:
        get_or_create_session(attempt)
    db.session.commit()
    return redirect(url_for('quiz.take', attempt_id=attempt.id))

def _ordered_questions_for_attempt(quiz, attempt):
    """Return quiz questions shuffled deterministically for this attempt."""
    questions = list(quiz.questions)
    if len(questions) > 1:
        rng = random.Random(f'qm-attempt-{attempt.id}-quiz-{quiz.id}')
        rng.shuffle(questions)
    return questions


@quiz_bp.route('/attempt/<int:attempt_id>', methods=['GET', 'POST'])
@roles_required('student')
def take(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or attempt.student_id != current_user.id: abort(404)
    if attempt.status == 'submitted': return redirect(url_for('quiz.result', attempt_id=attempt.id))
    quiz = attempt.quiz
    deadline = attempt.started_at + timedelta(minutes=quiz.duration_minutes)
    deadline_utc = deadline.replace(tzinfo=timezone.utc) if deadline.tzinfo is None else deadline
    if request.method == 'POST' or datetime.now(timezone.utc) >= deadline_utc:
        score = 0
        for question in quiz.questions:
            selected = request.form.get(f'q_{question.id}', '') if request.method == 'POST' else ''
            correct = selected == question.correct_option
            score += int(correct)
            db.session.add(AttemptAnswer(attempt_id=attempt.id, question_id=question.id, selected_option=selected if selected in ('a', 'b', 'c', 'd') else None, is_correct=correct))
        attempt.score = score; attempt.status = 'submitted'; attempt.submitted_at = datetime.now(timezone.utc)
        reason = 'timer_expired' if request.method != 'POST' else ('strict_auto_submit' if request.form.get('proctor_auto_submit') == '1' else 'submitted')
        finalize_proctor_session(attempt, reason=reason)
        db.session.commit()
        return redirect(url_for('quiz.result', attempt_id=attempt.id))
    proctor_policy = get_quiz_policy(quiz)
    proctor_session = None
    if proctor_policy['proctoring_enabled']:
        proctor_session = get_or_create_session(attempt)
        db.session.commit()
    ordered_questions = _ordered_questions_for_attempt(quiz, attempt)
    return render_template(
        'quiz/take.html',
        quiz=quiz,
        attempt=attempt,
        ordered_questions=ordered_questions,
        deadline=deadline_utc.isoformat().replace('+00:00', 'Z'),
        proctor_policy=proctor_policy,
        proctor_session=proctor_session,
        exam_focus_mode=True,
    )


def _owned_in_progress_attempt(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or attempt.student_id != current_user.id:
        abort(404)
    if attempt.status == 'submitted':
        return attempt, jsonify({'error': 'Assessment already submitted.', 'submitted': True}), 409
    if not get_quiz_policy(attempt.quiz)['proctoring_enabled']:
        return attempt, jsonify({'error': 'CameraSecure is not enabled for this assessment.'}), 400
    return attempt, None, None


@quiz_bp.post('/attempt/<int:attempt_id>/proctor/verify')
@roles_required('student')
def proctor_verify(attempt_id):
    attempt, err_resp, status_code = _owned_in_progress_attempt(attempt_id)
    if err_resp is not None:
        return err_resp, status_code
    payload = request.get_json(silent=True) or {}
    frame_data = payload.get('frame', '')
    try:
        result_data = verify_calibration_frame(attempt, frame_data)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify(result_data)


@quiz_bp.post('/attempt/<int:attempt_id>/proctor/frame')
@roles_required('student')
def proctor_frame(attempt_id):
    attempt, err_resp, status_code = _owned_in_progress_attempt(attempt_id)
    if err_resp is not None:
        return err_resp, status_code
    payload = request.get_json(silent=True) or {}
    frame_data = payload.get('frame', '')
    try:
        result_data = process_frame_submission(attempt, frame_data)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify(result_data)


@quiz_bp.post('/attempt/<int:attempt_id>/proctor/event')
@roles_required('student')
def proctor_event(attempt_id):
    attempt, err_resp, status_code = _owned_in_progress_attempt(attempt_id)
    if err_resp is not None:
        return err_resp, status_code
    payload = request.get_json(silent=True) or {}
    event_type = str(payload.get('event_type', '')).strip()
    details = payload.get('details')
    if details is not None:
        details = str(details).strip()
    try:
        result_data = record_browser_event(attempt, event_type, details=details)
    except ValueError as exc:
        return jsonify({'error': str(exc)}), 400
    return jsonify(result_data)


@quiz_bp.get('/result/<int:attempt_id>')
@roles_required('student')
def result(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or attempt.student_id != current_user.id: abort(404)
    if attempt.status != 'submitted': return redirect(url_for('quiz.take', attempt_id=attempt.id))
    answers = {a.question_id: a for a in attempt.answers}
    proctor_summary = build_report_summary(attempt)
    proctor_policy = get_quiz_policy(attempt.quiz)
    cert_eligible = is_certificate_eligible(attempt)
    cert_code = generate_certificate_code(attempt) if cert_eligible else None
    return render_template(
        'quiz/result.html',
        attempt=attempt,
        answers=answers,
        proctor_summary=proctor_summary,
        proctor_policy=proctor_policy,
        cert_eligible=cert_eligible,
        cert_code=cert_code,
    )

@quiz_bp.get('/results')
@roles_required('student')
def history():
    filter_mode = request.args.get('filter', 'all').strip().lower()
    all_attempts = (
        Attempt.query.options(
            selectinload(Attempt.quiz),
            selectinload(Attempt.reviewer),
            selectinload(Attempt.proctor_session),
        )
        .filter_by(student_id=current_user.id, status='submitted')
        .order_by(Attempt.submitted_at.desc())
        .all()
    )
    reviewed_attempts = [
        a for a in all_attempts
        if (a.teacher_feedback and a.teacher_feedback.strip()) or (a.review_status and a.review_status != 'pending')
    ]
    displayed = reviewed_attempts if filter_mode == 'feedback' else all_attempts
    avg_pct = round(
        sum(a.score / max(a.total_questions, 1) * 100 for a in all_attempts) / len(all_attempts)
    ) if all_attempts else 0
    cert_eligible_ids = {a.id for a in all_attempts if is_certificate_eligible(a)}
    return render_template(
        'quiz/history.html',
        attempts=displayed,
        total_count=len(all_attempts),
        reviewed_count=len(reviewed_attempts),
        avg_pct=avg_pct,
        filter_mode=filter_mode,
        cert_eligible_ids=cert_eligible_ids,
    )


@quiz_bp.get('/submissions')
@roles_required('teacher', 'admin')
def submissions():
    quiz_query = Quiz.query.order_by(Quiz.created_at.desc())
    if current_user.role == 'teacher':
        quiz_query = quiz_query.filter_by(created_by=current_user.id)
    teacher_quizzes = quiz_query.all()
    quiz_ids = [q.id for q in teacher_quizzes]

    selected_quiz_id = request.args.get('quiz_id', type=int)
    review_filter = request.args.get('review', '').strip().lower()
    risk_filter = request.args.get('risk', '').strip().lower()
    search_q = request.args.get('q', '').strip().lower()[:100]

    all_attempts = (
        Attempt.query.options(
            selectinload(Attempt.quiz),
            selectinload(Attempt.student),
            selectinload(Attempt.reviewer),
            selectinload(Attempt.proctor_session),
        )
        .filter(Attempt.quiz_id.in_(quiz_ids), Attempt.status == 'submitted')
        .order_by(Attempt.submitted_at.desc())
        .all()
    ) if quiz_ids else []

    proctor_summaries = {a.id: build_report_summary(a) for a in all_attempts}
    total_count = len(all_attempts)
    reviewed_count = sum(
        1 for a in all_attempts
        if (a.teacher_feedback and a.teacher_feedback.strip()) or (a.review_status and a.review_status != 'pending')
    )
    pending_count = total_count - reviewed_count
    flagged_count = sum(
        1 for a in all_attempts
        if (ps := proctor_summaries.get(a.id)) and ps['has_session'] and (ps['risk_level'] in ('high', 'critical') or ps.get('auto_submitted'))
    )

    filtered = []
    for a in all_attempts:
        if selected_quiz_id and a.quiz_id != selected_quiz_id:
            continue
        has_review = bool((a.teacher_feedback and a.teacher_feedback.strip()) or (a.review_status and a.review_status != 'pending'))
        if review_filter == 'reviewed' and not has_review:
            continue
        if review_filter == 'pending' and has_review:
            continue
        ps = proctor_summaries.get(a.id)
        is_flagged = bool(ps and ps['has_session'] and (ps['risk_level'] in ('high', 'critical') or ps.get('auto_submitted')))
        if risk_filter == 'flagged' and not is_flagged:
            continue
        if search_q:
            haystack = f'{a.student.full_name} {a.student.email} {a.quiz.title} {a.quiz.subject}'.lower()
            if search_q not in haystack:
                continue
        filtered.append(a)

    return render_template(
        'quiz/submissions.html',
        quizzes=teacher_quizzes,
        attempts=filtered,
        proctor_summaries=proctor_summaries,
        selected_quiz_id=selected_quiz_id,
        review_filter=review_filter,
        risk_filter=risk_filter,
        search_q=search_q,
        total_count=total_count,
        reviewed_count=reviewed_count,
        pending_count=pending_count,
        flagged_count=flagged_count,
    )

@quiz_bp.get('/<int:quiz_id>/reports')
@roles_required('teacher', 'admin')
def reports(quiz_id):
    quiz = owned_quiz(quiz_id)
    attempts = (
        Attempt.query.options(
            selectinload(Attempt.proctor_session),
            selectinload(Attempt.answers),
            selectinload(Attempt.student),
        )
        .filter_by(quiz_id=quiz.id, status='submitted')
        .order_by(Attempt.submitted_at.desc())
        .all()
    )
    percentages = [round(a.score / max(a.total_questions, 1) * 100) for a in attempts]
    average = round(sum(percentages) / len(percentages), 1) if percentages else 0
    highest_pct = max(percentages) if percentages else 0
    lowest_pct = min(percentages) if percentages else 0
    pass_rate = round(sum(1 for p in percentages if p >= 50) / len(percentages) * 100) if percentages else 0

    proctor_summaries = {a.id: build_report_summary(a) for a in attempts}
    proctor_policy = get_quiz_policy(quiz)
    monitored = [s for s in proctor_summaries.values() if s['has_session']]
    average_trust = round(sum(s['trust_score'] for s in monitored) / len(monitored), 1) if monitored else None
    flagged_count = sum(1 for s in monitored if s['risk_level'] in ('high', 'critical') or s.get('auto_submitted'))

    # Question-by-question item analysis across submitted attempts.
    answers_by_question = {q.id: [] for q in quiz.questions}
    for attempt in attempts:
        for ans in attempt.answers:
            if ans.question_id in answers_by_question:
                answers_by_question[ans.question_id].append(ans)

    question_analytics = []
    for idx, q in enumerate(quiz.questions, start=1):
        q_answers = answers_by_question.get(q.id, [])
        total_resp = len(q_answers)
        correct_resp = sum(1 for a in q_answers if a.is_correct)
        acc_pct = round(correct_resp / total_resp * 100) if total_resp else 0
        wrong_counts = {}
        for a in q_answers:
            if a.selected_option and a.selected_option != q.correct_option:
                wrong_counts[a.selected_option] = wrong_counts.get(a.selected_option, 0) + 1
        top_wrong = max(wrong_counts.items(), key=lambda kv: kv[1]) if wrong_counts else None
        question_analytics.append({
            'position': idx,
            'prompt': q.prompt,
            'correct_option': q.correct_option.upper(),
            'total': total_resp,
            'correct': correct_resp,
            'accuracy_pct': acc_pct,
            'top_wrong_option': top_wrong[0].upper() if top_wrong else None,
            'top_wrong_pct': round(top_wrong[1] / total_resp * 100) if (top_wrong and total_resp) else 0,
        })

    return render_template(
        'quiz/reports.html',
        quiz=quiz,
        attempts=attempts,
        average=average,
        highest_pct=highest_pct,
        lowest_pct=lowest_pct,
        pass_rate=pass_rate,
        proctor_summaries=proctor_summaries,
        proctor_policy=proctor_policy,
        average_trust=average_trust,
        flagged_count=flagged_count,
        question_analytics=question_analytics,
    )


@quiz_bp.get('/<int:quiz_id>/reports/export')
@roles_required('teacher', 'admin')
def export_reports(quiz_id):
    quiz = owned_quiz(quiz_id)
    attempts = (
        Attempt.query.options(selectinload(Attempt.proctor_session), selectinload(Attempt.student))
        .filter_by(quiz_id=quiz.id, status='submitted')
        .order_by(Attempt.submitted_at.desc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        'Attempt ID',
        'Student Name',
        'Student Email',
        'Score',
        'Total Questions',
        'Percentage',
        'Time Taken',
        'Submission Mode',
        'CameraSecure Trust %',
        'Warnings',
        'Risk Level',
        'Started At (UTC)',
        'Submitted At (UTC)',
    ])
    for attempt in attempts:
        ps = build_report_summary(attempt)
        pct = round(attempt.score / max(attempt.total_questions, 1) * 100)
        writer.writerow([
            attempt.id,
            attempt.student.full_name if attempt.student else '',
            attempt.student.email if attempt.student else '',
            attempt.score,
            attempt.total_questions,
            f'{pct}%',
            ps['duration_text'],
            ps['submission_mode'],
            ps['trust_score'] if ps['has_session'] else 'Unmonitored',
            ps['total_violations'] if ps['has_session'] else 0,
            ps['risk_level'],
            attempt.started_at.strftime('%Y-%m-%d %H:%M:%S') if attempt.started_at else '',
            attempt.submitted_at.strftime('%Y-%m-%d %H:%M:%S') if attempt.submitted_at else '',
        ])
    return Response(
        buf.getvalue(),
        mimetype='text/csv; charset=utf-8',
        headers={'Content-Disposition': f'attachment; filename="quiz_{quiz.id}_report.csv"'},
    )


@quiz_bp.get('/attempt/<int:attempt_id>/review')
@roles_required('teacher', 'admin')
def attempt_review(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt:
        abort(404)
    quiz = owned_quiz(attempt.quiz_id)
    answers = {a.question_id: a for a in attempt.answers}
    proctor_summary = build_report_summary(attempt)
    proctor_policy = get_quiz_policy(quiz)
    return render_template(
        'quiz/attempt_review.html',
        quiz=quiz,
        attempt=attempt,
        answers=answers,
        proctor_summary=proctor_summary,
        proctor_policy=proctor_policy,
    )


@quiz_bp.post('/attempt/<int:attempt_id>/feedback')
@roles_required('teacher', 'admin')
def attempt_feedback(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or attempt.status != 'submitted':
        abort(404)
    owned_quiz(attempt.quiz_id)
    status = request.form.get('review_status', 'reviewed').strip().lower()
    feedback = request.form.get('teacher_feedback', '').strip()
    if status not in {'pending', 'reviewed', 'approved', 'needs_attention'}:
        flash('Select a valid review status.', 'error')
        return redirect(url_for('quiz.attempt_review', attempt_id=attempt.id))
    if len(feedback) > 2000:
        flash('Feedback must be 2000 characters or fewer.', 'error')
        return redirect(url_for('quiz.attempt_review', attempt_id=attempt.id))

    if feedback and status == 'pending':
        status = 'reviewed'

    attempt.review_status = status
    attempt.teacher_feedback = feedback or None
    if status == 'pending' and not feedback:
        attempt.reviewed_by = None
        attempt.reviewed_at = None
    else:
        attempt.reviewed_by = current_user.id
        attempt.reviewed_at = datetime.now(timezone.utc)
    db.session.commit()

    student_name = attempt.student.full_name if attempt.student else 'the student'
    flash(f'Review and feedback saved for {student_name}.', 'success')
    next_url = request.form.get('next', '').strip()
    if next_url.startswith('/') and not next_url.startswith('//'):
        return redirect(next_url)
    return redirect(url_for('quiz.attempt_review', attempt_id=attempt.id))


@quiz_bp.get('/attempt/<int:attempt_id>/proctor-report')
@roles_required('teacher', 'admin')
def proctor_report(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt:
        abort(404)
    quiz = owned_quiz(attempt.quiz_id)
    summary = build_report_summary(attempt)
    return render_template(
        'quiz/proctor_report.html',
        quiz=quiz,
        attempt=attempt,
        summary=summary,
    )


@quiz_bp.get('/attempt/<int:attempt_id>/proctor-evidence/<int:event_id>')
@roles_required('teacher', 'admin')
def proctor_evidence(attempt_id, event_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt:
        abort(404)
    owned_quiz(attempt.quiz_id)
    event = db.session.get(ProctorEvent, event_id)
    if not event or not event.session or event.session.attempt_id != attempt.id or not event.snapshot_filename:
        abort(404)
    evidence_root = Path(current_app.config['PROCTOR_EVIDENCE_FOLDER']).resolve()
    target = (evidence_root / event.snapshot_filename).resolve()
    if evidence_root not in target.parents or not target.is_file():
        abort(404)
    return send_file(target, mimetype='image/jpeg')


@quiz_bp.get('/attempt/<int:attempt_id>/certificate')
@login_required
def certificate(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or not attempt.quiz:
        abort(404)
    is_owner = attempt.student_id == current_user.id
    is_teacher_owner = current_user.role == 'teacher' and attempt.quiz.created_by == current_user.id
    if not (is_owner or is_teacher_owner or current_user.role == 'admin'):
        abort(403)
    if not is_certificate_eligible(attempt):
        flash('Certificates are awarded when a submitted assessment scores at least 50%.', 'info')
        if is_owner:
            return redirect(url_for('quiz.result', attempt_id=attempt.id))
        return redirect(url_for('quiz.attempt_review', attempt_id=attempt.id))

    cert_code = generate_certificate_code(attempt)
    verify_url = url_for('quiz.verify_certificate', cert_code=cert_code, _external=True)
    cert = build_certificate_bundle(attempt, verify_url)
    return render_template('quiz/certificate.html', cert=cert)


@quiz_bp.get('/attempt/<int:attempt_id>/certificate.pdf')
@login_required
def certificate_pdf(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if not attempt or not attempt.quiz:
        abort(404)
    is_owner = attempt.student_id == current_user.id
    is_teacher_owner = current_user.role == 'teacher' and attempt.quiz.created_by == current_user.id
    if not (is_owner or is_teacher_owner or current_user.role == 'admin'):
        abort(403)
    if not is_certificate_eligible(attempt):
        flash('Certificates are awarded when a submitted assessment scores at least 50%.', 'info')
        if is_owner:
            return redirect(url_for('quiz.result', attempt_id=attempt.id))
        return redirect(url_for('quiz.attempt_review', attempt_id=attempt.id))

    cert_code = generate_certificate_code(attempt)
    verify_url = url_for('quiz.verify_certificate', cert_code=cert_code, _external=True)
    cert = build_certificate_bundle(attempt, verify_url)
    pdf_bytes = render_certificate_pdf_bytes(cert, verify_url)
    return send_file(
        io.BytesIO(pdf_bytes),
        mimetype='application/pdf',
        as_attachment=True,
        download_name=f'QuizMind-Certificate-{cert_code}.pdf',
    )


@quiz_bp.get('/certificates/verify/<cert_code>')
def verify_certificate(cert_code):
    record = verify_certificate_code(cert_code)
    return render_template(
        'quiz/certificate_verify.html',
        cert=record,
        queried_code=(cert_code or '').strip().upper(),
    )
