import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path


def get_db_path() -> Path:
    configured = os.getenv("EXECUTION_CONSOLE_DB_PATH")
    if configured:
        path = Path(configured)
    else:
        path = Path(__file__).resolve().parents[1] / "data" / "execution_console.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


@contextmanager
def get_connection():
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def initialize_database() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id TEXT PRIMARY KEY,
                raw_ask TEXT NOT NULL,
                run_type TEXT NOT NULL,
                sensitivity TEXT NOT NULL,
                reframed_prompt TEXT,
                compressed_output_type TEXT,
                compression_summary TEXT,
                best_next_action TEXT,
                success_signal TEXT,
                stop_condition TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS implementation_tasks (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                target TEXT NOT NULL,
                implementation_prompt TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS artifacts (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                title TEXT NOT NULL,
                content_markdown TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS provider_runs (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                provider_id TEXT NOT NULL,
                provider_role TEXT NOT NULL,
                model TEXT,
                status TEXT NOT NULL,
                output TEXT,
                error TEXT,
                latency_ms INTEGER,
                estimated_cost_usd REAL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_provider_runs_run_id
            ON provider_runs (run_id, created_at ASC)
            """
        )
        conn.commit()
