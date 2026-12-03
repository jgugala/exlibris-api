from pydantic.dataclasses import dataclass

from exlibris.schemas.types import ShortText


@dataclass
class BookFilters:
    """Filters for ``GET /books``.

    Used as a class dependency (``Annotated[BookFilters, Depends()]``): FastAPI reads the
    ``__init__`` parameters as query parameters. The constraints are plain Pydantic ones,
    so services can take this class without depending on FastAPI, and being a Pydantic
    dataclass it validates on direct construction too (a blank ``author`` would
    otherwise become ``%%`` and match every book). The newer alternative
    is a Pydantic model declared with ``Annotated[BookFilters, Query()]``, which can also
    reject unknown parameters via ``extra="forbid"``.

    Status and rating filters moved to the shelf with the reading data (#27, #28).
    """

    # Case-insensitive substring of the author; blank values are rejected.
    author: ShortText | None = None
