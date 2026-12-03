# Importing the package imports every model module, so all tables are registered on
# Base.metadata, which Alembic autogenerate and the tests' create_all read. A model
# missing here is silently left out of both. Add new model modules here.
from exlibris.models.base import Base, TimestampMixin, UTCDateTime
from exlibris.models.book import Book
from exlibris.models.shelf import ReadingStatus, ShelfEntry
from exlibris.models.user import User

__all__ = [
    "Base",
    "Book",
    "ReadingStatus",
    "ShelfEntry",
    "TimestampMixin",
    "User",
    "UTCDateTime",
]
