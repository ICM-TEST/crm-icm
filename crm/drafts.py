import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Draft:
    readback: str
    base: str
    empty: bool
    write: Callable[[datetime], str | None]
    subject: str
    version: tuple[str, str] | None
    exists: bool


def combined(*fingerprints: str) -> str:
    return hashlib.sha256("\n".join(fingerprints).encode("utf-8")).hexdigest()
