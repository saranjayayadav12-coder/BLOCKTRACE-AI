"""Declarative SQLAlchemy 2.x base class for future domain models."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared SQLAlchemy ORM base class for BLOCKTRACE AI."""
