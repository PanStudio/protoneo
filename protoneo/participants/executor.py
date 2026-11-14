"""TurnExecutor: one participant turn, from prompt to a commit-ready outcome (§8.2).

For each attempt the executor calls the model (through the tool loop), parses
the JSON answer, lets the policy interpret it, runs the kernel draft checks
(§8.6), verifies citations (§8.7) and maps view labels back to participant
IDs. Any problem becomes a violation message, and the next attempt restates
the contract with those messages but never the rejected output.

The executor writes nothing. It returns a ``TurnOutcome`` that the runtime
commits in one transaction. A source that does not fit the model context, a
served-model mismatch, or a gateway error that persists ends the turn as
``failed`` with ``error`` set.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from protoneo.core.canonical import canonical_json, sha256_hex
from protoneo.core.errors import (
    ContextBudgetExceeded,
    ContractViolation,
)
from protoneo.core.spec import ParticipantSpec, RunSpec, Span
from protoneo.core.turns import TurnRequest
from protoneo.ledger.state import LedgerState
from protoneo.ledger.types import LedgerEventDraft
from protoneo.ledger.views import LedgerView
from protoneo.llm.gateway import LLMGateway
from protoneo.llm.gateway_litellm import ServedModelMismatch
from protoneo.llm.types import ChatMessage, JsonSchemaFormat, LLMRequest
from protoneo.participants.outcome import PendingEvent, TurnOutcome, TurnStatus
from protoneo.participants.render import (
    check_context_budget,
    render_retry,
    render_system,
    render_user,
)
from protoneo.participants.source_mode import SourcePlan, choose_source_mode
from protoneo.participants.tool_loop import ToolLoop, Transcript
from protoneo.policy.base import Policy, RenderedPrompt
from protoneo.policy.validate import resolve_drafts, validate_drafts
from protoneo.sources.render import estimate_tokens
from protoneo.sources.verify import (
    SUBSTANTIVE_KINDS,
    UNSUPPORTED_NUMBERS_KEY,
    SpanLookup,
    event_verification,
    unsupported_numbers,
    verify_citations,
)
from protoneo.store import Store
from protoneo.tools.base import Tool, ToolContext
from protoneo.tools.registry import ToolRegistry

__all__ = ["TurnContext", "TurnExecutor", "attempt_seed", "check_output", "parse_output"]


@dataclass(frozen=True)
class TurnContext:
    """Everything one turn reads. ``ledger`` is the full current state; the view is cut at
    ``req.as_of_seq``. ``spans`` hold every run source in order. ``store`` backs the tools."""

    run_id: str
    spec: RunSpec
    participant: ParticipantSpec
    ledger: LedgerState
    spans: list[Span]
    store: Store | None
    policy: Policy
    tools: ToolRegistry
    on_token: Callable[[str], None] | None = None


def attempt_seed(run_seed: int, turn_key: str, attempt: int) -> int:
    """The per-attempt sampling seed, derived from the run seed (rule 14).

    ``turn_key`` must not depend on the run ID, which is random: a seed that
    changed per run would change the cache key of every request, and a run
    could never replay from its seed plus a cassette.
    """
    return int(sha256_hex(f"{run_seed}:{turn_key}:{attempt}")[:8], 16) & 0x7FFFFFFF


def parse_output(text: str) -> dict[str, Any]:
    """The JSON object in a model's answer. Raises ``ValueError`` with the reason.

    Accepts the object alone, inside one ```json fence, or embedded in text,
    where the first balanced object that decodes wins.
    """
    body = text.strip()
    if not body:
        raise ValueError("the reply was empty")
    if body.startswith("```") and body.endswith("```") and body.count("```") == 2:
        body = body[3:-3].removeprefix("json").strip()
    try:
        value = json.loads(body)
    except json.JSONDecodeError as exc:
        found = _first_object(body)
        if found is None:
            raise ValueError(str(exc)) from exc
        return found
    if not isinstance(value, dict):
        raise ValueError(f"expected a JSON object, got {type(value).__name__}")
    return value


def _first_object(text: str) -> dict[str, Any] | None:
    """The first top-level ``{...}`` that decodes to an object.

    Only braces outside any string and outside any enclosing object start a
    candidate. A reply cut off mid-object never closes its outer brace, and taking
    a nested object instead would pass one fragment off as the whole answer.
    """
    decoder = json.JSONDecoder()
    depth, in_string, escaped = 0, False, False
    for i, ch in enumerate(text):
        if in_string:
            escaped = not escaped and ch == "\\"
            in_string = escaped or ch != '"'
            continue
        if ch == '"':
            in_string = depth > 0
        elif ch == "{":
            if depth == 0:
                try:
                    value, _ = decoder.raw_decode(text, i)
                except json.JSONDecodeError:
                    value = None
                if isinstance(value, dict):
                    return value
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
    return None


class TurnExecutor:
    """Executes one turn against an ``LLMGateway``. Build once and reuse."""

    def __init__(self, llm: LLMGateway) -> None:
        self._llm = llm

    async def execute(self, req: TurnRequest, ctx: TurnContext) -> TurnOutcome:
        if ctx.participant.kind == "human":
            raise ValueError("a human turn is answered through RunService.respond_human")
        if ctx.participant.participant_id != req.participant_id:
            raise ValueError(
                f"request is for {req.participant_id!r}, context for "
                f"{ctx.participant.participant_id!r}"
            )
        return await _Turn(self._llm, req, ctx).run()


def check_output(llm: LLMGateway, req: TurnRequest, ctx: TurnContext, output: Any) -> TurnOutcome:
    """An answer that did not come from a model, such as a human's structured response,
    checked exactly like a model's: contract, interpretation, validation and citations."""
    turn = _Turn(llm, req, ctx)
    turn.attempts = 1
    turn.violations, turn.events = turn._check(json.dumps(output))
    turn.transcript.record_attempt(1, turn.violations, None)
    return turn._finish("failed" if turn.violations else "accepted")


class _Turn:
    """The mutable state of one ``execute`` call."""

    def __init__(self, llm: LLMGateway, req: TurnRequest, ctx: TurnContext) -> None:
        self.llm, self.req, self.ctx = llm, req, ctx
        self.pid = ctx.participant.participant_id
        self.model = ctx.participant.model or ""
        self.info = llm.capabilities(self.model)
        self.view = LedgerView.build(
            ctx.ledger, viewer_id=self.pid, visibility=req.visibility,
            participants=ctx.spec.participants, seed=ctx.spec.seed,
            as_of_seq=req.as_of_seq,
        )  # fmt: skip
        self.contract = ctx.policy.contract(req, ctx.participant, ctx.spec)
        self.transcript = Transcript()
        self.attempts = 0
        self.output: dict[str, Any] | None = None
        self.violations: list[str] = []
        self.earlier: list[str] = []
        self.error: str | None = None
        self.events: list[PendingEvent] = []
        self.first_messages: list[ChatMessage] = []
        self.source_plan: SourcePlan | None = None

    async def run(self) -> TurnOutcome:
        try:
            prompt = self._prompt()
        except ContextBudgetExceeded as exc:
            self.error = f"ContextBudgetExceeded: {exc.detail}"
            return self._finish("failed")
        loop = self._loop()
        transient_retried = False
        for attempt in range(1, self.ctx.spec.budget.max_attempts + 1):
            self.attempts = attempt
            try:
                result = await loop.run(self._request(prompt, attempt), attempt, self.transcript)
            except ServedModelMismatch as exc:
                self._record_error(attempt, f"ServedModelMismatch: {exc}")
                return self._finish("failed")
            except Exception as exc:
                self._record_error(attempt, f"{type(exc).__name__}: {exc}")
                if transient_retried or not isinstance(exc, OSError):
                    return self._finish("failed")
                transient_retried = True
                continue
            self.error = None
            self.earlier = [*self.earlier, *self.violations]
            cut = result.finish_reason == "length"
            self.violations, self.events = self._check(result.content, cut=cut)
            self.transcript.record_attempt(attempt, self.violations, None)
            if not self.violations:
                return self._finish("accepted")
        return self._finish("failed")

    # Prompt and request

    def _prompt(self) -> RenderedPrompt:
        custom = self.ctx.policy.render(self.req, self.view, self.ctx.spec)
        prompt = self._default_prompt() if custom is None else custom
        # Kept before the budget check so a failed turn still records its prompt.
        self.first_messages = [
            ChatMessage(role="system", content=prompt.system),
            ChatMessage(role="user", content=prompt.user),
        ]
        check_context_budget(
            prompt, None, context_window=self.info.context_window,
            max_tokens=self.ctx.participant.inference.max_tokens, model_info=self.info,
        )  # fmt: skip
        return prompt

    def _default_prompt(self) -> RenderedPrompt:
        """The kernel prompt, with the source in the mode that fits (§8.4)."""
        ctx = self.ctx
        system = render_system(ctx.participant, ctx.policy, ctx.spec)
        bare = render_user(self.req, self.view, ctx.spec, self.contract, "")
        self.source_plan = choose_source_mode(
            ctx.spans, query=bare, context_window=self.info.context_window,
            overhead_tokens=estimate_tokens(system + "\n" + bare, self.info),
            max_tokens=ctx.participant.inference.max_tokens,
            tool_calling=self.info.tool_calling and ctx.store is not None, model_info=self.info,
        )  # fmt: skip
        self.transcript.record_source(self.source_plan.coverage())
        user = render_user(self.req, self.view, ctx.spec, self.contract, self.source_plan.text)
        return RenderedPrompt(system=system, user=user)

    def _request(self, prompt: RenderedPrompt, attempt: int) -> LLMRequest:
        messages = self.first_messages
        if self.violations:
            retry = render_retry(prompt.user, self.violations, self.contract, self.earlier)
            messages = [messages[0], ChatMessage(role="user", content=retry)]
        tags = {
            "run_id": self.ctx.run_id, "turn_id": self.req.turn_id,
            "participant_id": self.pid, "kind": self.req.kind.value, "attempt": str(attempt),
        }  # fmt: skip
        return LLMRequest(
            model=self.model, messages=messages, inference=self.ctx.participant.inference,
            seed=attempt_seed(self.ctx.spec.seed, self._turn_key(), attempt), tags=tags,
        )  # fmt: skip

    def _turn_key(self) -> str:
        """What this turn is, without the run ID: its speaker, kind and first prompt."""
        return sha256_hex(canonical_json([self.pid, self.req.kind.value, self.first_messages]))

    def _loop(self) -> ToolLoop:
        fmt = None
        if self.info.json_schema:
            fmt = JsonSchemaFormat(
                name=f"{self.req.kind.value}_output", json_schema=self.contract.schema_
            )
        tools, tool_ctx = self._tools()
        return ToolLoop(
            llm=self.llm, tools=tools, tool_ctx=tool_ctx,
            max_calls=self.ctx.spec.budget.max_tool_calls_per_turn, response_format=fmt,
            on_token=self.ctx.on_token,
        )  # fmt: skip

    def _tools(self) -> tuple[list[Tool], ToolContext | None]:
        plan_tools = self.source_plan.tools if self.source_plan is not None else ()
        allow = list(dict.fromkeys([*self.ctx.participant.tools, *plan_tools]))
        if not allow or self.ctx.store is None or not self.info.tool_calling:
            return [], None
        source_ids = list(dict.fromkeys(s.source_id for s in self.ctx.spans))
        tool_ctx = ToolContext(
            run_id=self.ctx.run_id, viewer_id=self.pid, as_of_seq=self.req.as_of_seq,
            source_ids=source_ids or list(self.ctx.spec.sources),
            view=self.view,
            criteria=list(self.ctx.spec.criteria), store=self.ctx.store,
        )  # fmt: skip
        return self.ctx.tools.available(tool_ctx, allow), tool_ctx

    # Checking one answer

    def _check(self, content: str, *, cut: bool = False) -> tuple[list[str], list[PendingEvent]]:
        try:
            self.output = parse_output(content)
        except ValueError as exc:
            if cut:
                return [_cut_off(self.ctx.participant.inference.max_tokens)], []
            return [f"Your reply was not valid JSON: {exc}"], []
        spec = self.ctx.spec
        try:
            drafts = self.ctx.policy.interpret(self.req, self.output, self.view, spec)
        except ContractViolation as exc:
            return exc.messages, []
        problems = validate_drafts(drafts, self.req, self.view, spec, speaker=self.pid)
        if problems:
            return problems, []
        checked, problems = self._verify(drafts)
        if problems:
            return problems, []
        try:
            resolved = resolve_drafts(checked, self.view)
        except ContractViolation as exc:
            return exc.messages, []
        return [], [self._pending(d) for d in resolved]

    def _verify(
        self, drafts: Sequence[LedgerEventDraft]
    ) -> tuple[list[LedgerEventDraft], list[str]]:
        lookup = SpanLookup(self.ctx.spans)
        checked: list[LedgerEventDraft] = []
        problems: list[str] = []
        for d in drafts:
            citations = verify_citations(d.citations, lookup, event_exists=self.view.is_visible)
            checked.append(d.model_copy(update={"citations": citations}))
            if self.ctx.policy.strictness == "strict":
                problems += [
                    f"{d.local_id} ({d.kind}): {_citation_problem(raw.span_id, c.status)}"
                    for raw, c in zip(d.citations, citations, strict=True)
                    if raw.span_id is not None and c.status != "verified"
                ]
        return checked, problems

    def _pending(self, d: LedgerEventDraft) -> PendingEvent:
        verification = event_verification(d.kind, d.citations)
        ext = dict(d.ext)
        if d.kind in SUBSTANTIVE_KINDS:
            missing = unsupported_numbers(d.text, self._evidence(d))
            if missing:
                ext[UNSUPPORTED_NUMBERS_KEY] = missing
                # A number the evidence does not hold is not trusted on its own (rule 6).
                if verification == "verified":
                    verification = "partially_verified"
        return PendingEvent.model_validate(
            {
                **d.model_dump(),
                "ext": ext,
                "speaker": self.pid,
                "verification": verification,
                "turn_id": self.req.turn_id,
            }
        )

    def _evidence(self, d: LedgerEventDraft) -> list[str]:
        """The cited quotes and the full text of each cited span."""
        by_id = {s.span_id: s.text for s in self.ctx.spans}
        spans = [by_id[c.span_id] for c in d.citations if c.span_id in by_id]
        return [c.quote for c in d.citations] + spans

    # Outcome

    def _record_error(self, attempt: int, error: str) -> None:
        self.error = error
        self.transcript.record_attempt(attempt, [], error)

    def _finish(self, status: TurnStatus) -> TurnOutcome:
        request_hash = sha256_hex(
            canonical_json(
                {
                    "model": self.model, "messages": self.first_messages,
                    "inference": self.ctx.participant.inference, "schema": self.contract.schema_,
                }
            )
        )  # fmt: skip
        return TurnOutcome(
            turn_id=self.req.turn_id, participant_id=self.pid, kind=self.req.kind,
            phase=self.req.phase, round=self.req.round, status=status, attempts=self.attempts,
            request_hash=request_hash, model_requested=self.model,
            model_served=self.transcript.model_served, usage=dict(self.transcript.usage),
            latency_ms=self.transcript.latency_ms, output=self.output,
            violations=list(self.violations), error=self.error,
            prompt=canonical_json(self.first_messages).encode("utf-8"),
            transcript=self.transcript.to_bytes(),
            events=self.events if status == "accepted" else [],
        )  # fmt: skip


def _cut_off(max_tokens: int) -> str:
    # Says what went wrong, so the retry writes less instead of fixing a phantom schema error.
    return (
        f"Your reply reached the output limit of {max_tokens} tokens and was cut off before "
        "the JSON object closed. Answer again in fewer words: give each list only its most "
        "important items, state each item once, and keep every text short."
    )


def _citation_problem(ref: str | None, status: str) -> str:
    if status == "missing_span":
        return f"citation span_id {ref!r} does not match any span; use a marker such as s:12"
    return (
        f"the quote cited from {ref!r} does not appear in that span; "
        "quote the span word for word or cite the span that holds the quote"
    )
