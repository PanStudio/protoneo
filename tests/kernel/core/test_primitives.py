"""Canonical JSON, IDs, clock, errors and event names."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum

import pytest
from pydantic import BaseModel

from protoneo.core import events
from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.clock import fixed_clock, now, now_iso, use_clock
from protoneo.core.errors import (
    ConfidentialityViolation,
    ContractViolation,
    NotFound,
    ProtoNeoError,
)
from protoneo.core.ids import (
    SequentialIds,
    encode_ulid,
    is_id,
    new_id,
    ulid_timestamp_ms,
    use_id_generator,
)


class _Color(StrEnum):
    RED = "red"


class _M(BaseModel):
    b: int
    a: set[str]


def test_canonical_json_is_sorted_compact_and_typed() -> None:
    value = {"b": [1, 2.5, True, None], "a": {"é": "x"}, "c": _Color.RED}
    assert canonical_json(value) == '{"a":{"é":"x"},"b":[1,2.5,true,null],"c":"red"}'
    assert canonical_json(_M(b=1, a={"z", "y"})) == '{"a":["y","z"],"b":1}'
    assert canonical_json(0.1) == repr(0.1)


def test_canonical_json_rejects_what_it_cannot_keep_stable() -> None:
    with pytest.raises(ValueError):
        canonical_json(float("nan"))
    with pytest.raises(TypeError):
        canonical_json({1: "x"})
    with pytest.raises(TypeError):
        canonical_json(object())


def test_sha256_hex_accepts_str_and_bytes() -> None:
    assert sha256_hex("abc") == sha256_hex(b"abc")
    assert sha256_hex("abc").startswith("ba7816bf")


def test_new_id_shape_and_order() -> None:
    first = new_id("run")
    assert is_id(first, "run") and not is_id(first, "src")
    with fixed_clock(datetime(2026, 1, 1, tzinfo=UTC), tick=timedelta(milliseconds=1)):
        ids = [new_id("job") for _ in range(5)]
    assert ids == sorted(ids)
    with pytest.raises(ValueError):
        new_id("bogus")  # type: ignore[arg-type]


def test_injected_id_generator_is_deterministic() -> None:
    with use_id_generator(SequentialIds()):
        a = [new_id("src"), new_id("rep")]
    with use_id_generator(SequentialIds()):
        b = [new_id("src"), new_id("rep")]
    assert a == b
    assert ulid_timestamp_ms(a[0].split("_", 1)[1]) == 1_767_225_600_000


def test_ulid_encoding_round_trips_timestamp() -> None:
    body = encode_ulid(123456789, 42)
    assert len(body) == 26 and ulid_timestamp_ms(body) == 123456789
    with pytest.raises(ValueError):
        encode_ulid(1 << 48, 0)


def test_clock_is_utc_and_injectable() -> None:
    assert now().tzinfo is not None
    at = datetime(2026, 3, 1, 12, tzinfo=UTC)
    with fixed_clock(at) as clock:
        assert now() == at
        clock.advance(timedelta(seconds=5))
        assert now_iso() == "2026-03-01T12:00:05.000000+00:00"

    def _boom() -> datetime:
        raise AssertionError("clock read")

    with use_clock(_boom), pytest.raises(AssertionError):
        now()
    naive = datetime(2026, 1, 1)  # noqa: DTZ001
    with use_clock(lambda: naive), pytest.raises(ValueError):
        now()


def test_errors_render_problem_json() -> None:
    problem = NotFound("run run_x missing").to_problem(instance="/api/v1/runs/run_x")
    assert problem["type"] == "urn:protoneo:error:not-found"
    assert problem["status"] == 404
    assert problem["instance"] == "/api/v1/runs/run_x"
    cv = ContractViolation(["missing field stance", "bad span"])
    assert isinstance(cv, ProtoNeoError)
    assert cv.messages == ["missing field stance", "bad span"]
    assert cv.to_problem()["messages"] == cv.messages
    uris = {
        c.type_uri
        for c in (ProtoNeoError, NotFound, ConfidentialityViolation, ContractViolation)
    }
    assert len(uris) == 4


def test_durable_event_names_match_constants() -> None:
    constants = {
        v for k, v in vars(events).items() if k.isupper() and isinstance(v, str)
    }
    assert constants == events.DURABLE_EVENT_TYPES
    assert len(events.DURABLE_EVENT_TYPES) == 21
