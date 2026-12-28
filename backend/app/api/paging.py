"""Query parameters shared by list routes."""

from typing import Annotated

from fastapi import Query

# The upper bound only stops absurd values from overflowing MongoDB's skip.
PageNumber = Annotated[int, Query(ge=1, le=1_000_000)]
PageSize = Annotated[int, Query(ge=1, le=50)]
