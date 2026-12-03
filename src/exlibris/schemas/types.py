"""Field types shared by the book and shelf schemas."""

from typing import Annotated

from pydantic import Field, StringConstraints

# ISBN-10 (nine digits plus a digit or "X") or ISBN-13. Checksums are not validated.
# [0-9] rather than \d, which also matches non-ASCII digits such as "٣".
ISBN = Annotated[str, Field(pattern=r"^([0-9]{9}[0-9X]|[0-9]{13})$", examples=["9780306406157"])]
# Non-blank text, stripped of surrounding whitespace. ShortText matches the String(255)
# columns (title, author); LongText is for the review, which clients clear with null.
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
LongText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)]
# strict: reject JSON booleans and floats (true would otherwise become 1). The upper bound
# on pages keeps values within SQLite's 64-bit INTEGER, so they fail with 422, not 500.
Pages = Annotated[int, Field(gt=0, le=100_000, strict=True)]
Rating = Annotated[int, Field(ge=1, le=5, strict=True)]
# A primary key sent in a request body. Bounded like the BookId path parameter, so an
# out-of-range id fails with 422 instead of overflowing SQLite's INTEGER.
Id = Annotated[int, Field(ge=1, le=2**63 - 1, strict=True)]
