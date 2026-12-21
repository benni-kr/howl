"""Model metadata shared with offline writers, without loading API configuration."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
