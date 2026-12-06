import json
import os
import sqlite3
from pathlib import Path
from typing import Optional

from app.models.schemas import HistorySummary, VerificationResponse


def _get_db_path() -> Path:
    db_path = os.getenv("DATABASE_PATH", "interniq.db")
    return Path(db_path)


def init_db() -> None:
    """Create SQLite tables if they do not already exist."""
    db_path = _get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS verifications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_name TEXT NOT NULL,
                website_url TEXT NOT NULL,
                trust_score INTEGER NOT NULL,
                verdict TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def save_verification(report: VerificationResponse) -> int:
    """Persist a completed verification report and return its row ID."""
    init_db()
    payload = report.model_dump()
    with sqlite3.connect(_get_db_path()) as conn:
        cursor = conn.execute(
            """
            INSERT INTO verifications (
                company_name, website_url, trust_score, verdict, checked_at, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                report.company_name,
                report.website_url,
                report.trust_score,
                report.verdict,
                report.checked_at,
                json.dumps(payload),
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def list_history(limit: int = 15) -> list[HistorySummary]:
    """Return the most recent verification summaries."""
    init_db()
    with sqlite3.connect(_get_db_path()) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT id, company_name, website_url, trust_score, verdict, checked_at
            FROM verifications
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [HistorySummary(**dict(r)) for r in rows]


def get_verification_by_id(report_id: int) -> Optional[VerificationResponse]:
    """Fetch a stored verification report by ID."""
    init_db()
    with sqlite3.connect(_get_db_path()) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, payload_json FROM verifications WHERE id = ?",
            (report_id,),
        ).fetchone()
    if not row:
        return None
    data = json.loads(row["payload_json"])
    data["id"] = row["id"]
    return VerificationResponse(**data)


def delete_verification(report_id: int) -> bool:
    """Delete a stored verification report by ID."""
    init_db()
    with sqlite3.connect(_get_db_path()) as conn:
        cursor = conn.execute("DELETE FROM verifications WHERE id = ?", (report_id,))
        conn.commit()
        return cursor.rowcount > 0
