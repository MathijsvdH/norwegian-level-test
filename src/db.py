"""SQLite storage for users, test sessions and answers.

Three tables:
- users:    a name only, no accounts (out of scope)
- sessions: one row per test, with the start and final rating and the result
- answers:  every question asked, the learner's answer, whether it was right
            (NULL when the grader's verdicts disagreed), the grader's
            verdicts, and the rating before and after

Storing every answer lets a learner retake the test starting from their last
rating and see their progress, and it gives the evaluation a record of real
tests. Uses the standard-library `sqlite3`; every function opens its own short
connection, which keeps it safe to call from Streamlit's reruns.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from src import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    id            INTEGER PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id),
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    start_rating  REAL NOT NULL,
    final_rating  REAL,
    sub_level     TEXT,
    summary_json  TEXT
);
"""

ANSWERS_TABLE = """
CREATE TABLE IF NOT EXISTS answers (
    id             INTEGER PRIMARY KEY,
    session_id     INTEGER NOT NULL REFERENCES sessions(id),
    position       INTEGER NOT NULL,
    level          TEXT NOT NULL,
    grammar_area   TEXT NOT NULL,
    question_json  TEXT NOT NULL,
    chosen         TEXT NOT NULL,
    correct        INTEGER,
    rating_before  REAL NOT NULL,
    rating_after   REAL NOT NULL,
    answered_at    TEXT NOT NULL,
    verdict_json   TEXT
);
"""

OLD_ANSWER_COLUMNS = (
    "id, session_id, position, level, grammar_area, question_json, chosen, "
    "correct, rating_before, rating_after, answered_at"
)


def _migrate(conn: sqlite3.Connection) -> None:
    """Bring a database made by an older version up to date.

    The first version stored only multiple-choice answers: `correct` could not
    be NULL and there was no column for the grader's verdicts. SQLite can't
    change a column's constraint, so the table is rebuilt and the rows copied.
    """
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(answers)")}
    if "verdict_json" in columns:
        return
    conn.executescript(
        "ALTER TABLE answers RENAME TO answers_old;"
        + ANSWERS_TABLE
        + f"INSERT INTO answers ({OLD_ANSWER_COLUMNS}) SELECT {OLD_ANSWER_COLUMNS} FROM answers_old;"
        + "DROP TABLE answers_old;"
    )


def _now() -> str:
    """Current UTC time as an ISO string."""
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def connect(path: Path | None = None):
    """Open the database (creating it and its tables if needed), commit on success.

    The path defaults to `config.DB_PATH`, read at call time so it can be
    pointed at a scratch database for testing.
    """
    path = path or config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA + ANSWERS_TABLE)
        _migrate(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()


def get_or_create_user(name: str) -> int:
    """Return the id of the user with this name, creating the user if new."""
    name = name.strip()
    with connect() as conn:
        row = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
        if row:
            return row["id"]
        return conn.execute("INSERT INTO users (name, created_at) VALUES (?, ?)", (name, _now())).lastrowid


def last_rating(user_id: int) -> float | None:
    """The final rating of the user's most recent finished test, or None for a first test."""
    with connect() as conn:
        row = conn.execute(
            "SELECT final_rating FROM sessions WHERE user_id = ? AND finished_at IS NOT NULL "
            "ORDER BY finished_at DESC LIMIT 1",
            (user_id,),
        ).fetchone()
    return row["final_rating"] if row else None


def start_session(user_id: int, start_rating: float) -> int:
    """Create a new test session and return its id."""
    with connect() as conn:
        return conn.execute(
            "INSERT INTO sessions (user_id, started_at, start_rating) VALUES (?, ?, ?)",
            (user_id, _now(), start_rating),
        ).lastrowid


def save_answer(
    session_id: int,
    position: int,
    question: dict,
    chosen: str,
    correct: bool | None,
    rating_before: float,
    rating_after: float,
    grading: dict | None = None,
) -> None:
    """Store one answered question with its grading and the rating before and after it."""
    with connect() as conn:
        conn.execute(
            "INSERT INTO answers (session_id, position, level, grammar_area, question_json, chosen, "
            "correct, rating_before, rating_after, answered_at, verdict_json) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id, position, question["level"], question["grammar_area"],
                json.dumps(question, ensure_ascii=False), chosen,
                None if correct is None else int(correct),
                rating_before, rating_after, _now(),
                json.dumps(grading, ensure_ascii=False) if grading else None,
            ),
        )


def finish_session(session_id: int, summary: dict) -> None:
    """Store the final result of a test."""
    with connect() as conn:
        conn.execute(
            "UPDATE sessions SET finished_at = ?, final_rating = ?, sub_level = ?, summary_json = ? WHERE id = ?",
            (_now(), summary["rating"], summary["sub_level"], json.dumps(summary, ensure_ascii=False), session_id),
        )


def user_history(user_id: int) -> list[dict]:
    """The user's finished tests, oldest first, for the progress view."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, finished_at, final_rating, sub_level FROM sessions "
            "WHERE user_id = ? AND finished_at IS NOT NULL ORDER BY finished_at",
            (user_id,),
        ).fetchall()
    return [dict(row) for row in rows]
