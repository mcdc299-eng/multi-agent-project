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


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r[1] for r in rows}


def _migrate_runs_table(conn: sqlite3.Connection) -> None:
    cols = _table_columns(conn, "runs")
    if "completion_status" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN completion_status TEXT DEFAULT 'open'")
    if "completed_at" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN completed_at TEXT")
    if "parent_run_id" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN parent_run_id TEXT")
    if "conversation_id" not in cols:
        conn.execute("ALTER TABLE runs ADD COLUMN conversation_id TEXT")
    # One-turn runs become single-run threads; new chats set conversation_id on insert.
    conn.execute(
        """
        UPDATE runs
        SET conversation_id = id
        WHERE conversation_id IS NULL OR TRIM(COALESCE(conversation_id, '')) = ''
        """
    )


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
                updated_at TEXT NOT NULL,
                completion_status TEXT NOT NULL DEFAULT 'open',
                completed_at TEXT,
                parent_run_id TEXT,
                conversation_id TEXT
            )
            """
        )
        _migrate_runs_table(conn)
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS decision_records (
                id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL,
                compressed_output_type TEXT NOT NULL,
                decision TEXT,
                chosen_option TEXT,
                reason TEXT NOT NULL,
                alternatives_rejected TEXT,
                risks TEXT,
                confidence TEXT NOT NULL,
                next_action TEXT NOT NULL,
                success_signal TEXT,
                stop_condition TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_decision_records_run_id
            ON decision_records (run_id, created_at ASC)
            """
        )
        conn.execute("""
            CREATE TABLE IF NOT EXISTS local_model_settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                state TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS agent_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                provider_id TEXT,
                model TEXT,
                stage TEXT NOT NULL,
                created_at TEXT NOT NULL,
                latency_ms INTEGER,
                detail TEXT
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_agent_activity_run ON agent_activity(run_id,id)")
        for table, column, definition in (
            ("provider_runs", "input_tokens", "INTEGER"),
            ("provider_runs", "output_tokens", "INTEGER"),
            ("agent_activity", "phase", "TEXT"),
            ("agent_activity", "round_index", "INTEGER"),
            ("agent_activity", "input_tokens", "INTEGER"),
            ("agent_activity", "output_tokens", "INTEGER"),
            ("agent_activity", "estimated_cost_usd", "REAL"),
        ):
            if column not in _table_columns(conn, table):
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS deliberation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
                phase TEXT NOT NULL, round_index INTEGER NOT NULL,
                provider_id TEXT NOT NULL, model TEXT, status TEXT NOT NULL,
                output TEXT, error TEXT, latency_ms INTEGER,
                input_tokens INTEGER, output_tokens INTEGER, estimated_cost_usd REAL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute("CREATE INDEX IF NOT EXISTS idx_deliberation_run ON deliberation_messages(run_id,id)")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS run_execution_state (
                run_id TEXT PRIMARY KEY, cancelled INTEGER NOT NULL DEFAULT 0
            )
        """)
        conn.commit()
