import click
from flask.cli import with_appcontext
from app.extensions import db
from app.models import User, Quiz, Question
from app.models.user import validate_password_strength

@click.command("init-db")
@with_appcontext
def init_db_command():
    db.create_all()
    click.echo("Database tables are ready.")

@click.command("create-user")
@click.option("--name", prompt="Full name")
@click.option("--email", prompt="Email")
@click.option("--role", type=click.Choice(["teacher", "admin"], case_sensitive=False), prompt="Role")
@click.password_option()
@with_appcontext
def create_user(name, email, role, password):
    email = email.strip().lower()
    if User.query.filter_by(email=email).first():
        raise click.ClickException("An account with this email already exists.")
    if pw_error := validate_password_strength(password):
        raise click.ClickException(pw_error)
    user = User(full_name=name.strip(), email=email, role=role.lower())
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    click.echo(f"{role.title()} account created successfully.")

@click.command("seed-practice-quizzes")
@click.option("--teacher-email", help="Email of the teacher who will own the draft assessments.")
@with_appcontext
def seed_practice_quizzes(teacher_email):
    from app.services.practice_quiz_bank import PRACTICE_QUIZZES
    _seed_quiz_packs(PRACTICE_QUIZZES, teacher_email)


@click.command("seed-college-quizzes")
@click.option("--teacher-email", help="Email of the teacher who will own the draft assessments.")
@with_appcontext
def seed_college_quizzes(teacher_email):
    from app.services.college_quiz_bank import COLLEGE_QUIZ_PACKS
    _seed_quiz_packs(COLLEGE_QUIZ_PACKS, teacher_email)


def _seed_quiz_packs(packs, teacher_email):
    teacher_query = User.query.filter_by(role="teacher")
    if teacher_email:
        teacher_query = teacher_query.filter_by(email=teacher_email.strip().lower())
    teacher = teacher_query.order_by(User.id).first()
    if not teacher:
        raise click.ClickException(
            "Create a teacher account first, or pass the email of an existing teacher with --teacher-email."
        )

    created = 0
    skipped = 0
    question_count = 0
    for data in packs:
        existing = Quiz.query.filter_by(title=data["title"], subject=data["subject"]).first()
        if existing:
            skipped += 1
            continue
        quiz = Quiz(
            title=data["title"],
            description=data["description"],
            subject=data["subject"],
            duration_minutes=data["duration_minutes"],
            created_by=teacher.id,
            status="draft",
        )
        for position, item in enumerate(data["questions"], start=1):
            options = item["options"]
            quiz.questions.append(
                Question(
                    prompt=item["prompt"],
                    option_a=options["a"],
                    option_b=options["b"],
                    option_c=options["c"],
                    option_d=options["d"],
                    correct_option=item["correct_option"],
                    explanation=item["explanation"],
                    position=position,
                )
            )
        db.session.add(quiz)
        created += 1
        question_count += len(data["questions"])

    db.session.commit()
    click.echo(
        f"Created {created} draft assessments with {question_count} questions; skipped {skipped} existing assessments."
    )


def register_cli(app):
    app.cli.add_command(init_db_command)
    app.cli.add_command(create_user)
    app.cli.add_command(seed_practice_quizzes)
    app.cli.add_command(seed_college_quizzes)
