"""Copy all QuizMind tables and rows from local phpMyAdmin MySQL to a cloud Postgres/MySQL database."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Boolean, create_engine, inspect, select, text

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

load_dotenv(ROOT_DIR / ".env")

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from config import Config  # noqa: E402

TABLE_ORDER = [
    "users",
    "quizzes",
    "questions",
    "quiz_proctor_policies",
    "attempts",
    "attempt_answers",
    "proctor_sessions",
    "proctor_events",
    "study_documents",
    "study_document_chunks",
    "email_otps",
]


def normalize_target_uri(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("mysql://"):
        return "mysql+pymysql://" + url[len("mysql://") :]
    return url


def migrate_database(source_uri: str, target_uri: str) -> dict[str, int]:
    """Create schema on target and copy missing rows in dependency order."""

    class _TargetConfig(Config):
        TESTING = True
        SQLALCHEMY_DATABASE_URI = target_uri

    app = create_app(_TargetConfig)
    with app.app_context():
        db.create_all()

    src_engine = create_engine(source_uri, pool_pre_ping=True)
    dst_engine = create_engine(target_uri, pool_pre_ping=True)

    counts: dict[str, int] = {}
    with src_engine.connect() as src_conn, dst_engine.begin() as dst_conn:
        src_insp = inspect(src_conn)
        dst_insp = inspect(dst_conn)
        src_tables = set(src_insp.get_table_names())
        dst_tables = set(dst_insp.get_table_names())

        for table_name in TABLE_ORDER:
            if table_name not in src_tables or table_name not in dst_tables:
                counts[table_name] = 0
                continue
            table_obj = db.metadata.tables.get(table_name)
            if table_obj is None:
                counts[table_name] = 0
                continue

            dst_cols = {c["name"] for c in dst_insp.get_columns(table_name)}
            src_cols = [c["name"] for c in src_insp.get_columns(table_name) if c["name"] in dst_cols]
            if not src_cols:
                counts[table_name] = 0
                continue

            existing_ids: set[int] = set()
            if "id" in dst_cols:
                existing_ids = {
                    row[0] for row in dst_conn.execute(select(table_obj.c.id)).fetchall()
                }

            selected_cols = [table_obj.c[c] for c in src_cols if c in table_obj.c]
            rows = src_conn.execute(select(*selected_cols)).mappings().all()
            bool_cols = {
                c.name for c in selected_cols if isinstance(c.type, Boolean)
            }
            to_insert = []
            for row in rows:
                if "id" in row and row["id"] in existing_ids:
                    continue
                item = {
                    col.name: (bool(row[col.name]) if col.name in bool_cols and row[col.name] is not None else row[col.name])
                    for col in selected_cols
                }
                to_insert.append(item)
            if to_insert:
                dst_conn.execute(table_obj.insert(), to_insert)
            counts[table_name] = len(to_insert)

            if dst_engine.dialect.name == "postgresql" and "id" in dst_cols:
                dst_conn.execute(
                    text(
                        "SELECT setval(pg_get_serial_sequence(:tbl, 'id'), "
                        "COALESCE((SELECT MAX(id) FROM " + table_name + "), 1), true)"
                    ),
                    {"tbl": table_name},
                )

    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Migrate local phpMyAdmin MySQL data to cloud Postgres/MySQL.")
    parser.add_argument("--source", default=Config.SQLALCHEMY_DATABASE_URI, help="Source SQLAlchemy DB URI")
    parser.add_argument(
        "--target",
        default=os.getenv("DATABASE_URL") or os.getenv("POSTGRES_URL") or "",
        help="Target cloud DATABASE_URL / POSTGRES_URL",
    )
    args = parser.parse_args()
    if not args.target:
        print("Error: Provide --target <POSTGRES_OR_MYSQL_URL> or set DATABASE_URL.", file=sys.stderr)
        return 1

    copied = migrate_database(normalize_target_uri(args.source), normalize_target_uri(args.target))
    for tbl, cnt in copied.items():
        print(f"{tbl}: +{cnt} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
