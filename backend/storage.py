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
    # SQLAlchemy 2.1 changed the default driver. The API ships psycopg2.
    if parsed.drivername == "postgresql":
        parsed = parsed.set(drivername="postgresql+psycopg2")
    # Keep accounts and proofs outside the legacy public schema. Provision this
    # schema explicitly at cutover. Never fall back to public on a missing schema.
    return create_engine(
        parsed,
        pool_pre_ping=True,
        hide_parameters=True,
        execution_options={"schema_translate_map": {None: APP_SCHEMA}},
    )


def prepare_application(engine: Engine) -> None:
    """Only an empty development SQLite file can bootstrap on API startup."""
    from sqlalchemy import inspect

    from backend.models import Base

    local = engine.dialect.name == "sqlite"
    inspector = inspect(engine)
    schema = None if local else APP_SCHEMA
    tables = set(inspector.get_table_names(schema=schema))
    if local and not tables:
        Base.metadata.create_all(engine)
        return
    if tables != set(Base.metadata.tables):
        raise RuntimeError("Expected the current HOWL schema. Use a fresh API database.")
    for name, table in Base.metadata.tables.items():
        if {c["name"] for c in inspector.get_columns(name, schema=schema)} != set(
            table.columns.keys()
        ):
            raise RuntimeError(f"Incompatible HOWL table: {name}")
