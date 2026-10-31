"""Ensembles (§11): k independent panels over the same sources, varied on purpose.

``variants`` is a pure function of the ensemble spec: each run's seed, model assignment
and panel order follow from the base seed, so an ensemble is reproducible. Every
variant is a concrete ``RunSpec`` stored with its run.
"""

from __future__ import annotations

import random
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from protoneo.core.canonical import sha256_hex
from protoneo.core.spec import RunSpec

__all__ = ["CriterionAggregate", "EnsembleResult", "EnsembleSpec", "Vary", "variants"]

Vary = Literal["seed", "models", "order"]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class EnsembleSpec(_Model):
    base: RunSpec
    k: int = Field(ge=2, le=16)
    vary: set[Vary] = {"seed", "models"}
    model_pool: list[str] | None = None
    """Routes to rotate through. ``None`` uses the AI participants' own models."""


class CriterionAggregate(_Model):
    criterion_id: str
    values: list[Any]
    """Each run's decision, in run order; ``None`` for a run without one."""
    median: Any = None
    iqr: float | None = None
    agreement: float | None = None
    alpha: float | None = None
    """Krippendorff's alpha over panel seats (units) and runs (coders), when k >= 3."""


class EnsembleResult(_Model):
    ensemble_id: str
    status: str
    run_ids: list[str]
    aggregates: list[CriterionAggregate]
    flags: list[str] = []


def _seed(base: int, index: int) -> int:
    return int(sha256_hex(f"ensemble:{base}:{index}")[:8], 16) & 0x7FFFFFFF


def variants(spec: EnsembleSpec) -> list[RunSpec]:
    """The k concrete run specs. Run 0 keeps the base seed when seeds vary."""
    base = spec.base
    ai = [i for i, p in enumerate(base.participants) if p.kind == "ai" and p.model]
    pool = list(spec.model_pool or dict.fromkeys(base.participants[i].model for i in ai))
    rng = random.Random(_seed(base.seed, -1))
    out: list[RunSpec] = []
    for index in range(spec.k):
        seed = base.seed if index == 0 or "seed" not in spec.vary else _seed(base.seed, index)
        people = list(base.participants)
        if "models" in spec.vary and len(pool) > 1:
            for slot, i in enumerate(ai):
                model = pool[(slot + index) % len(pool)]
                people[i] = people[i].model_copy(update={"model": model})
        if "order" in spec.vary and index > 0:
            rng.shuffle(people)
        meta = {**base.meta, "ensemble_index": index}
        out.append(base.model_copy(update={"seed": seed, "participants": people, "meta": meta}))
    return out
