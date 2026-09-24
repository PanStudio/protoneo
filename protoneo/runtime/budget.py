"""Run budgets (architecture §12.2).

``max_turns`` counts committed turns, accepted or failed. Turns still in
flight are reserved against it, so a step never starts more turns than the
budget has left. Token, cost and wall limits cannot be reserved: they are
checked before each turn starts and before each step is scheduled, and a
turn in flight when a limit is crossed still commits. Wall time runs from
the run's first start, across restarts.
"""

from __future__ import annotations

from datetime import datetime

from protoneo.core.clock import now
from protoneo.core.spec import Budget, Usage

__all__ = ["BudgetGate", "budget_exceeded", "usage_from_tokens"]


def budget_exceeded(
    budget: Budget, usage: Usage, started_at: datetime | None, *, in_flight: int = 0
) -> str | None:
    """Why the budget is used up, or ``None`` while one more turn fits."""
    if budget.max_turns is not None and usage.turns + in_flight >= budget.max_turns:
        return f"max_turns {budget.max_turns} reached"
    if budget.max_tokens is not None and usage.total_tokens >= budget.max_tokens:
        return f"max_tokens {budget.max_tokens} reached ({usage.total_tokens} used)"
    if budget.max_cost_usd is not None and usage.cost_usd >= budget.max_cost_usd:
        return f"max_cost_usd {budget.max_cost_usd} reached ({usage.cost_usd:.4f} used)"
    if budget.max_wall_seconds is not None and started_at is not None:
        elapsed = (now() - started_at).total_seconds()
        if elapsed >= budget.max_wall_seconds:
            return f"max_wall_seconds {budget.max_wall_seconds} reached ({elapsed:.1f} s)"
    return None


def usage_from_tokens(tokens: dict[str, object], latency_ms: int | None) -> Usage:
    """One committed turn's usage from its token counts (``TokenUsage`` field names)."""

    def num(key: str) -> float:
        value = tokens.get(key, 0)
        return float(value) if isinstance(value, int | float) else 0.0

    return Usage(
        prompt_tokens=int(num("prompt_tokens")),
        completion_tokens=int(num("completion_tokens")),
        reasoning_tokens=int(num("reasoning_tokens")),
        total_tokens=int(num("total_tokens")),
        cost_usd=num("cost") or num("cost_usd"),
        wall_seconds=(latency_ms or 0) / 1000,
        turns=1,
    )


class BudgetGate:
    """Tracks one step's admissions against the run budget."""

    def __init__(self, budget: Budget, usage: Usage, started_at: datetime | None) -> None:
        self.budget = budget
        self.usage = usage
        self.started_at = started_at
        self.in_flight = 0
        self.tripped: str | None = None

    def admit(self) -> bool:
        """Reserve a turn. False, with ``tripped`` set, when the budget is used up."""
        reason = budget_exceeded(self.budget, self.usage, self.started_at, in_flight=self.in_flight)
        if reason is not None:
            self.tripped = self.tripped or reason
            return False
        self.in_flight += 1
        return True

    def release(self) -> None:
        self.in_flight -= 1
