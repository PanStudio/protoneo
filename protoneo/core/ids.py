"""Prefixed ULID identifiers.

``new_id("run")`` returns ``run_<ulid>``, where the ULID is 26 lowercase
Crockford base32 characters: a 48-bit millisecond timestamp from
``protoneo.core.clock`` followed by 80 random bits. IDs made later sort later.
Tests make IDs deterministic with ``use_id_generator(SequentialIds())``.
Turn IDs and ledger event IDs are derived, not generated, and do not use this.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, get_args

from protoneo.core import clock

__all__ = [
    "ID_PREFIXES",
    "IdGenerator",
    "IdPrefix",
    "SequentialIds",
    "encode_ulid",
    "is_id",
    "new_id",
    "random_ulid",
    "ulid_timestamp_ms",
    "use_id_generator",
]

IdPrefix = Literal["run", "src", "rep", "ens", "job", "note", "cnv", "xch"]
ID_PREFIXES: frozenset[str] = frozenset(get_args(IdPrefix))

IdGenerator = Callable[[], str]
"""Returns a 26-character ULID body (no prefix)."""

_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
_DECODE = {c: i for i, c in enumerate(_ALPHABET)}
_ULID_RE = re.compile(r"^[0-7][0-9a-hjkmnp-tv-z]{25}$")
_MAX_MS = (1 << 48) - 1
_MAX_RAND = (1 << 80) - 1

_generator: ContextVar[IdGenerator | None] = ContextVar(
    "protoneo_id_generator", default=None
)


def encode_ulid(timestamp_ms: int, randomness: int) -> str:
    """Encode a 48-bit timestamp and 80 random bits as a lowercase ULID."""
    if not 0 <= timestamp_ms <= _MAX_MS:
        raise ValueError("ULID timestamp must fit in 48 bits")
    if not 0 <= randomness <= _MAX_RAND:
        raise ValueError("ULID randomness must fit in 80 bits")
    value = (timestamp_ms << 80) | randomness
    chars = []
    for _ in range(26):
        chars.append(_ALPHABET[value & 31])
        value >>= 5
    return "".join(reversed(chars))


def ulid_timestamp_ms(ulid: str) -> int:
    """The millisecond timestamp stored in a ULID body."""
    body = ulid.lower()
    if not _ULID_RE.match(body):
        raise ValueError(f"not a ULID: {ulid!r}")
    value = 0
    for ch in body:
        value = (value << 5) | _DECODE[ch]
    return value >> 80


def random_ulid() -> str:
    """A ULID from the kernel clock and the system CSPRNG."""
    ms = int(clock.now().timestamp() * 1000)
    return encode_ulid(ms, secrets.randbits(80))


class SequentialIds:
    """Deterministic generator for tests: fixed timestamp, counting randomness."""

    def __init__(self, timestamp_ms: int = 1_767_225_600_000, start: int = 0) -> None:
        self.timestamp_ms = timestamp_ms
        self.counter = start

    def __call__(self) -> str:
        self.counter += 1
        return encode_ulid(self.timestamp_ms, self.counter)


@contextmanager
def use_id_generator(generator: IdGenerator) -> Iterator[None]:
    """Route ``new_id`` through ``generator`` inside the block."""
    token = _generator.set(generator)
    try:
        yield
    finally:
        _generator.reset(token)


def new_id(prefix: IdPrefix) -> str:
    """A new identifier such as ``run_01j...``."""
    if prefix not in ID_PREFIXES:
        raise ValueError(
            f"unknown id prefix {prefix!r}; expected one of {sorted(ID_PREFIXES)}"
        )
    generator = _generator.get() or random_ulid
    body = generator().lower()
    if not _ULID_RE.match(body):
        raise ValueError(f"id generator returned a malformed ULID: {body!r}")
    return f"{prefix}_{body}"


def is_id(value: str, prefix: IdPrefix) -> bool:
    """True if ``value`` is a well-formed identifier with ``prefix``."""
    head, sep, body = value.partition("_")
    return bool(sep) and head == prefix and bool(_ULID_RE.match(body))
