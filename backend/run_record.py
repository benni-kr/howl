"""Common fields for the API and offline AlphaWolf writer. No API startup side effects."""

import hashlib
import json
import sqlite3

from sqlalchemy.dialects import sqlite
from sqlalchemy.schema import CreateIndex, CreateTable

from backend.models import VerifiedRun
from core_engine.submission import VerifiedSubmission


def record_fields(
    result: VerifiedSubmission,
    actor_id: str,
    role: str,
    alias: str,
    parent_id: int | None = None,
    prefix_steps: int = 0,
) -> dict:
    # Parent metadata cannot be stripped on retry to claim a fork as an original.
    key = json.dumps(
        [actor_id, result.m, result.n, result.actions], sort_keys=True, separators=(",", ":")
    )
    return dict(
        actor_id=actor_id,
        role=role,
        alias=alias,
        m=result.m,
        n=result.n,
        rank=result.score,
        fingerprint=hashlib.sha256(key.encode()).hexdigest(),
        rules="howl-1",
        cut_sequence=result.actions,
        assisted=any(action["t"] != "c" for action in result.actions),
        parent_id=parent_id,
        prefix_steps=prefix_steps,
    )


def record_evaluation(conn: sqlite3.Connection, result: VerifiedSubmission, model: str) -> str:
    # A standalone tablebase may predate the API's additive schema upgrade.
    if not conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='verified_runs'"
    ).fetchone():
        table = VerifiedRun.metadata.tables[VerifiedRun.__tablename__]
        conn.execute(str(CreateTable(table).compile(dialect=sqlite.dialect())))
        for index in table.indexes:
            conn.execute(str(CreateIndex(index).compile(dialect=sqlite.dialect())))
    actor_id = "ai:" + model
    fields = record_fields(result, actor_id, "evaluator", "AI · " + model)
    fields["cut_sequence"] = json.dumps(result.actions)
    names = ", ".join(fields)
    values = ", ".join(":" + name for name in fields)
    conn.execute(
        f"INSERT INTO verified_runs ({names}) VALUES ({values}) ON CONFLICT(fingerprint) DO NOTHING",
        fields,
    )
    return actor_id
