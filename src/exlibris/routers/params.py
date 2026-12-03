"""Path and query parameter types shared by the routers."""

from typing import Annotated

from fastapi import Path, Query

# Ids are positive; the upper bound keeps them within SQLite's 64-bit INTEGER, so
# out-of-range values fail with 422, not 500.
BookId = Annotated[int, Path(ge=1, le=2**63 - 1)]
# Pagination: skip is bounded like BookId so an out-of-range offset fails with 422.
Skip = Annotated[int, Query(ge=0, le=2**63 - 1)]
Limit = Annotated[int, Query(ge=1, le=100)]
