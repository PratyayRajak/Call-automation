import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List


def db_connect(db_path: Path):
    return sqlite3.connect(str(db_path))


def _ensure_extra_columns(conn: sqlite3.Connection):
    existing_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(call_logs)").fetchall()
    }

    required_columns = {
        "agent_name": "TEXT DEFAULT 'Customer Support'",
        "conversation_id": "TEXT",
        "conversation_summary": "TEXT",
        "conversation_transcript": "TEXT",
        "relevance_label": "TEXT",
        "relevance_score": "REAL",
        "relevance_reason": "TEXT",
        "relevance_goal": "TEXT",
        "relevance_model": "TEXT",
        "relevance_evaluated_at": "TEXT",
    }

    for column_name, column_sql in required_columns.items():
        if column_name not in existing_columns:
            conn.execute(f"ALTER TABLE call_logs ADD COLUMN {column_name} {column_sql}")


def init_call_logs_db(db_path: Path):
    with db_connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS call_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT NOT NULL,
                call_sid TEXT,
                start_time TEXT,
                end_time TEXT,
                duration INTEGER,
                raw_twilio_status TEXT,
                final_category TEXT,
                retry_count INTEGER DEFAULT 0,
                event_timestamp TEXT NOT NULL,
                status_timeline TEXT,
                agent_name TEXT,
                conversation_id TEXT,
                conversation_summary TEXT,
                conversation_transcript TEXT,
                relevance_label TEXT,
                relevance_score REAL,
                relevance_reason TEXT,
                relevance_goal TEXT,
                relevance_model TEXT,
                relevance_evaluated_at TEXT,
                notes TEXT
            )
            """
        )
        _ensure_extra_columns(conn)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_call_logs_phone_timestamp ON call_logs (phone, event_timestamp)"
        )


def has_answered_today(db_path: Path, phone: str) -> bool:
    with db_connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT 1
            FROM call_logs
            WHERE phone = ?
              AND final_category = 'Answered'
              AND DATE(event_timestamp) = DATE('now', 'localtime')
            LIMIT 1
            """,
            (phone,),
        ).fetchone()

    return row is not None


def get_retry_count(db_path: Path, phone: str) -> int:
    with db_connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT COUNT(*)
            FROM call_logs
            WHERE phone = ?
              AND DATE(event_timestamp) = DATE('now', 'localtime')
            """,
            (phone,),
        ).fetchone()

    return int(row[0]) if row else 0


def save_call_log(db_path: Path, entry: Dict[str, Any]):
    with db_connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO call_logs (
                name,
                phone,
                call_sid,
                start_time,
                end_time,
                duration,
                raw_twilio_status,
                final_category,
                retry_count,
                event_timestamp,
                status_timeline,
                agent_name,
                conversation_id,
                conversation_summary,
                conversation_transcript,
                relevance_label,
                relevance_score,
                relevance_reason,
                relevance_goal,
                relevance_model,
                relevance_evaluated_at,
                notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                entry.get("name"),
                entry.get("phone"),
                entry.get("call_sid"),
                entry.get("start_time"),
                entry.get("end_time"),
                entry.get("duration"),
                entry.get("raw_twilio_status"),
                entry.get("final_category"),
                entry.get("retry_count", 0),
                entry.get("event_timestamp"),
                json.dumps(entry.get("status_timeline", [])),
                entry.get("agent_name", "Customer Support"),
                entry.get("conversation_id", ""),
                entry.get("conversation_summary", ""),
                entry.get("conversation_transcript", ""),
                entry.get("relevance_label", ""),
                entry.get("relevance_score", None),
                entry.get("relevance_reason", ""),
                entry.get("relevance_goal", ""),
                entry.get("relevance_model", ""),
                entry.get("relevance_evaluated_at", ""),
                entry.get("notes", ""),
            ),
        )


def _row_to_log(row: tuple) -> Dict[str, Any]:
    timeline = []
    if row[10]:
        try:
            timeline = json.loads(row[10])
        except json.JSONDecodeError:
            timeline = []

    return {
        "name": row[0],
        "phone": row[1],
        "call_sid": row[2],
        "start_time": row[3],
        "end_time": row[4],
        "duration": row[5],
        "raw_twilio_status": row[6],
        "final_category": row[7],
        "retry_count": row[8],
        "event_timestamp": row[9],
        "status_timeline": timeline,
        "agent_name": row[11],
        "conversation_id": row[12],
        "conversation_summary": row[13],
        "conversation_transcript": row[14],
        "relevance_label": row[15],
        "relevance_score": row[16],
        "relevance_reason": row[17],
        "relevance_goal": row[18],
        "relevance_model": row[19],
        "relevance_evaluated_at": row[20],
        "notes": row[21],
    }


def list_call_logs(db_path: Path, limit: int = 200) -> List[Dict[str, Any]]:
    safe_limit = max(1, min(int(limit), 1000))

    with db_connect(db_path) as conn:
        _ensure_extra_columns(conn)
        rows = conn.execute(
            """
            SELECT
                name,
                phone,
                call_sid,
                start_time,
                end_time,
                duration,
                raw_twilio_status,
                final_category,
                retry_count,
                event_timestamp,
                status_timeline,
                agent_name,
                conversation_id,
                conversation_summary,
                conversation_transcript,
                relevance_label,
                relevance_score,
                relevance_reason,
                relevance_goal,
                relevance_model,
                relevance_evaluated_at,
                notes
            FROM call_logs
            ORDER BY id DESC
            LIMIT ?
            """,
            (safe_limit,),
        ).fetchall()

    logs: List[Dict[str, Any]] = []
    for row in rows:
        logs.append(_row_to_log(row))

    return logs


def get_call_log_by_sid(db_path: Path, call_sid: str) -> Dict[str, Any] | None:
    normalized_sid = str(call_sid or "").strip()
    if not normalized_sid:
        return None

    with db_connect(db_path) as conn:
        _ensure_extra_columns(conn)
        row = conn.execute(
            """
            SELECT
                name,
                phone,
                call_sid,
                start_time,
                end_time,
                duration,
                raw_twilio_status,
                final_category,
                retry_count,
                event_timestamp,
                status_timeline,
                agent_name,
                conversation_id,
                conversation_summary,
                conversation_transcript,
                relevance_label,
                relevance_score,
                relevance_reason,
                relevance_goal,
                relevance_model,
                relevance_evaluated_at,
                notes
            FROM call_logs
            WHERE call_sid = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (normalized_sid,),
        ).fetchone()

    if not row:
        return None

    return _row_to_log(row)


def update_call_log_relevance(db_path: Path, call_sid: str, relevance: Dict[str, Any]) -> int:
    normalized_sid = str(call_sid or "").strip()
    if not normalized_sid:
        return 0

    with db_connect(db_path) as conn:
        _ensure_extra_columns(conn)
        cursor = conn.execute(
            """
            UPDATE call_logs
            SET
                relevance_label = ?,
                relevance_score = ?,
                relevance_reason = ?,
                relevance_goal = ?,
                relevance_model = ?,
                relevance_evaluated_at = ?
            WHERE call_sid = ?
            """,
            (
                relevance.get("relevance_label", ""),
                relevance.get("relevance_score", None),
                relevance.get("relevance_reason", ""),
                relevance.get("relevance_goal", ""),
                relevance.get("relevance_model", ""),
                relevance.get("relevance_evaluated_at", ""),
                normalized_sid,
            ),
        )

    return cursor.rowcount if cursor.rowcount is not None else 0


def clear_call_logs(db_path: Path) -> int:
    with db_connect(db_path) as conn:
        cursor = conn.execute("DELETE FROM call_logs")
        deleted = cursor.rowcount if cursor.rowcount is not None else 0

    return deleted
