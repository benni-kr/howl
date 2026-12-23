"""Engine construction without loading local environment files or starting the API."""

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, make_url

APP_SCHEMA = "howl"


def application_engine(url: str) -> Engine:
    parsed = make_url(
        url.replace("postgres://", "postgresql://", 1) if url.startswith("postgres://") else url
    )
    if parsed.get_backend_name() == "sqlite":
        return create_engine(parsed, connect_args={"check_same_thread": False})
    if parsed.get_backend_name() != "postgresql":
        raise ValueError("Expected SQLite or PostgreSQL")
    # Keep accounts and proofs outside the legacy public schema. Provision this
    # schema explicitly at cutover. Never fall back to public on a missing schema.
    return create_engine(
        parsed,
        pool_pre_ping=True,
        hide_parameters=True,
        execution_options={"schema_translate_map": {None: APP_SCHEMA}},
    )
