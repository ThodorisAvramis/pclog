import sqlite3
import csv
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

DB_PATH = Path.home() / ".pclog" / "jobs.db"


@contextmanager
def get_connection():
    """
    Open a connection to the database, creating it if it doesn't exist.
    Commits on success, rolls back on error, and always closes.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # lets us access columns by name
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db():
    """Create the jobs table if it doesn't already exist."""
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                device      TEXT    NOT NULL,
                issue       TEXT    NOT NULL,
                status      TEXT    NOT NULL DEFAULT 'open',
                notes       TEXT,
                created_at  TEXT    NOT NULL,
                resolved_at TEXT
            )
        """)


def add_job(device: str, issue: str, notes: str | None = None) -> int:
    """Insert a new repair job. Returns the new job's ID."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO jobs (device, issue, notes, created_at) VALUES (?, ?, ?, ?)",
            (device, issue, notes, now),
        )
        return cursor.lastrowid


def get_job(job_id: int) -> sqlite3.Row | None:
    """Fetch a single job by ID. Returns None if not found."""
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()


def list_jobs(show_all: bool = False) -> list[sqlite3.Row]:
    """Return jobs. By default only open ones; pass show_all=True for everything."""
    query = "SELECT * FROM jobs"
    if not show_all:
        query += " WHERE status = 'open'"
    query += " ORDER BY id DESC"
    with get_connection() as conn:
        return conn.execute(query).fetchall()


def resolve_job(job_id: int, notes: str | None = None) -> bool:
    """
    Mark a job as resolved. Resolution notes are added after any
    intake notes, never in place of them.
    Returns True if a row was updated, False if the job wasn't found.
    """
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    resolution = f"Resolution: {notes}" if notes else None
    with get_connection() as conn:
        cursor = conn.execute(
            """
            UPDATE jobs
            SET status = 'resolved',
                resolved_at = ?2,
                notes = CASE
                    WHEN ?1 IS NULL THEN notes
                    WHEN notes IS NULL OR notes = '' THEN ?1
                    ELSE notes || char(10) || ?1
                END
            WHERE id = ?3 AND status = 'open'
            """,
            (resolution, now, job_id),
        )
        return cursor.rowcount > 0


def export_to_csv(filepath: str) -> int:
    """
    Export all jobs to a CSV file.
    Returns the number of rows written.
    """
    jobs = list_jobs(show_all=True)
    if not jobs:
        return 0

    # The BOM (utf-8-sig) lets Excel recognise UTF-8, so non-English text displays correctly.
    with open(Path(filepath).expanduser(), "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=jobs[0].keys())
        writer.writeheader()
        writer.writerows([dict(job) for job in jobs])

    return len(jobs)
