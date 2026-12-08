"""Query helpers shared by the services."""

from sqlalchemy import ColumnElement
from sqlalchemy.orm import InstrumentedAttribute


def _escape_like(value: str) -> str:
    """Escape LIKE wildcards so ``%`` and ``_`` in user input match literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def contains_ignoring_case(column: InstrumentedAttribute[str], text: str) -> ColumnElement[bool]:
    """``column`` contains ``text`` as a case-insensitive substring.

    On SQLite ilike becomes lower(a) LIKE lower(b), and lower() folds ASCII only: "łoś"
    does not match "Łoś". PostgreSQL (stage 7) handles Unicode.
    """
    return column.ilike(f"%{_escape_like(text)}%", escape="\\")
