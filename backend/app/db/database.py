"""SQLite database initialization and connection helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'other',
    status TEXT NOT NULL DEFAULT 'active',
    sensitivity_tier INTEGER NOT NULL DEFAULT 2,
    ai_processing_allowed INTEGER NOT NULL DEFAULT 0 CHECK (ai_processing_allowed IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    sha256 TEXT NOT NULL UNIQUE,
    source_type TEXT NOT NULL,
    external_id TEXT,
    document_date TEXT,
    sender TEXT,
    recipient TEXT,
    page_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'imported',
    storage_path TEXT NOT NULL,
    imported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_texts (
    id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    version INTEGER NOT NULL DEFAULT 1,
    page_number INTEGER NOT NULL,
    method TEXT NOT NULL,
    quality_score REAL,
    needs_review INTEGER NOT NULL DEFAULT 0 CHECK (needs_review IN (0, 1)),
    text_content TEXT NOT NULL,
    UNIQUE(document_id, version, page_number)
);

CREATE TABLE IF NOT EXISTS provider_runs (
    id TEXT PRIMARY KEY,
    provider_name TEXT NOT NULL,
    model_name TEXT,
    prompt_version TEXT,
    schema_version TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    estimated_cost_usd REAL,
    duration_ms INTEGER,
    status TEXT NOT NULL,
    error_message TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS document_claims (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    document_id TEXT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    claim_type TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    normalized_value TEXT,
    page_number INTEGER,
    line_hint TEXT,
    confidence REAL,
    origin_category TEXT NOT NULL CHECK (origin_category IN ('direct', 'derived', 'ai_recommendation')),
    review_status TEXT NOT NULL DEFAULT 'pending' CHECK (review_status IN ('pending', 'confirmed', 'rejected', 'superseded')),
    provider_run_id TEXT REFERENCES provider_runs(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    description TEXT,
    origin_category TEXT NOT NULL CHECK (origin_category IN ('direct', 'derived', 'ai_recommendation')),
    status TEXT NOT NULL DEFAULT 'open',
    priority TEXT NOT NULL DEFAULT 'medium',
    due_date TEXT,
    source_claim_id TEXT REFERENCES document_claims(id) ON DELETE SET NULL,
    rationale TEXT,
    confirmed_by_user INTEGER NOT NULL DEFAULT 0 CHECK (confirmed_by_user IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_dependencies (
    predecessor_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    successor_task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    dependency_type TEXT NOT NULL DEFAULT 'blocks',
    PRIMARY KEY (predecessor_task_id, successor_task_id)
);

CREATE TABLE IF NOT EXISTS task_actions (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    action_type TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT,
    reason TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_attachments (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    event_type TEXT NOT NULL,
    title TEXT NOT NULL,
    starts_at TEXT,
    ends_at TEXT,
    timezone TEXT NOT NULL DEFAULT 'Europe/Berlin',
    all_day INTEGER NOT NULL DEFAULT 0 CHECK (all_day IN (0, 1)),
    source_claim_id TEXT REFERENCES document_claims(id) ON DELETE SET NULL,
    export_to_ics INTEGER NOT NULL DEFAULT 0 CHECK (export_to_ics IN (0, 1)),
    status TEXT NOT NULL DEFAULT 'active'
);

CREATE TABLE IF NOT EXISTS contacts (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    role TEXT,
    organization TEXT,
    name TEXT,
    phone TEXT,
    email TEXT,
    address TEXT,
    source_claim_id TEXT REFERENCES document_claims(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS contradictions (
    id TEXT PRIMARY KEY,
    case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,
    claim_a_id TEXT NOT NULL REFERENCES document_claims(id) ON DELETE CASCADE,
    claim_b_id TEXT NOT NULL REFERENCES document_claims(id) ON DELETE CASCADE,
    summary TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    resolution_note TEXT
);
"""


def connect(database_path: Path) -> sqlite3.Connection:
    """Open a SQLite connection with foreign keys and WAL mode enabled."""
    database_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(database_path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create all MVP tables if they do not already exist."""
    conn.executescript(SCHEMA_SQL)
    contact_columns = {row[1] for row in conn.execute("PRAGMA table_info(contacts)")}
    for column, definition in (
        ("document_id", "TEXT REFERENCES documents(id) ON DELETE CASCADE"),
        ("fax", "TEXT"),
    ):
        if column not in contact_columns:
            conn.execute(f"ALTER TABLE contacts ADD COLUMN {column} {definition}")
    conn.commit()
