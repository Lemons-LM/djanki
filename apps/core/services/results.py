"""Standard success results for core write services."""

from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class WriteResult(Generic[T]):
    """A successful write command's typed value.

    Expected domain failures continue to raise their typed domain exceptions; a
    ``WriteResult`` makes successful model, collection and no-payload outcomes uniform.
    """

    value: T
