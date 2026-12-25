"""Database configuration for HOWL persistence."""

from __future__ import annotations

import os
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy.orm import Session, sessionmaker

from backend.base import Base as Base
from backend.storage import application_engine

# Tests and local benchmarks must never read a developer's .env file.
if os.environ.get("HOWL_LOAD_DOTENV", "1") != "0":
    load_dotenv()

engine = application_engine(os.getenv("DATABASE_URL", "sqlite:///./howl.db"))
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
