"""Phase 3: the DeepSeek Reflection Layer ("The Reviewer") — doc Sections 4.7 and 12.2.

``ReflectionReport`` mirrors the JSON schema in the Reviewer prompt template exactly (doc
Section 12.2), so that DeepSeek responses can be parsed straight into this shape.
``DeepSeekReviewer`` is the concrete ``Reviewer`` implementation that mines a
``JournalEntry`` sample for which confluence factors actually correlated with outcome, per
the "Perfection Loop" (doc Section 7): it only ever proposes a ruleset diff for a human to
review — it never applies any change itself.
"""

from __future__ import annotations

import dataclasses
import json
import os
from collections.abc import Sequence
from typing import Any, Literal, Protocol, cast

from openai import OpenAI

from liquidex.journal.store import JournalEntry

Confidence = Literal["low", "medium", "high"]


@dataclasses.dataclass(frozen=True, slots=True)
class ReflectionFinding:
    factor: str
    observed_effect: str
    confidence: Confidence


@dataclasses.dataclass(frozen=True, slots=True)
class ProposedChange:
    parameter: str
    current_value: str
    proposed_value: str
    justification: str


@dataclasses.dataclass(frozen=True, slots=True)
class ReflectionReport:
    sample_size: int
    findings: list[ReflectionFinding]
    proposed_changes: list[ProposedChange]
    flags_for_human_review: list[str]


class Reviewer(Protocol):
    """Mines a sample of logged ``JournalEntry`` records for the reflection loop
    (doc Section 4.7): which graded factors correlated with outcome in this sample,
    which underperformed, and what specific ruleset changes that data supports."""

    def reflect(self, entries: Sequence[JournalEntry]) -> ReflectionReport: ...


class ReflectionError(RuntimeError):
    """Raised when the DeepSeek Reviewer returns malformed output on every attempt.

    Per doc Section 13's practical notes: "treat malformed output as a failed call and
    retry, don't silently accept partial data." ``DeepSeekReviewer.reflect`` retries
    exactly once before giving up, so this is only raised after two failed attempts.
    """


REVIEWER_SYSTEM_PROMPT = """\
You are the Reviewer component of Liquidex. You will be given
an export of N logged CRT trades (mechanical setup data, DeepSeek grade
at time of entry, and realized outcome). Your task is to identify which
graded factors actually correlated with positive outcomes in THIS
sample, flag any factor that appears to have no predictive value, and
propose specific, numeric ruleset adjustments. Support every claim with
the actual counts/rates from the data provided — do not speculate
beyond the sample. Return strict JSON matching the provided schema.

Schema:
{
  "sample_size": integer,
  "findings": [
    {"factor": "string", "observed_effect": "string", "confidence": "low"|"medium"|"high"}
  ],
  "proposed_changes": [
    {"parameter": "string", "current_value": "string", \
"proposed_value": "string", "justification": "string"}
  ],
  "flags_for_human_review": ["string"]
}"""

_REVIEWER_USER_TEMPLATE = "Trade journal export: {journal_export_json}"

_MAX_ATTEMPTS = 2
"""One real attempt plus exactly one retry — mirrors ``grading.analyst``'s
``_MAX_ATTEMPTS``, per doc Section 13's "retry, don't silently accept partial data"."""


def _serialize_setup_summary(entry: JournalEntry) -> dict[str, Any]:
    """The mechanical setup context relevant to the Reviewer's correlation mining.

    Raw OHLC candle data is omitted deliberately — it bloats the prompt and isn't
    needed to answer "which confluence factors correlated with outcome."
    """
    s = entry.setup
    return {
        "direction": s.direction.value,
        "reference_range": {
            "high": s.reference.high,
            "low": s.reference.low,
            "equilibrium": s.reference.equilibrium,
        },
        "sweep": {"direction": s.sweep.direction.value, "extreme": s.sweep.extreme},
        "structure_shift": {
            "direction": s.structure_shift.direction.value,
            "fvg_high": s.structure_shift.fvg_high,
            "fvg_low": s.structure_shift.fvg_low,
        },
        "entry": {"method": s.entry.method, "price": s.entry.price},
        "levels": {
            "stop_loss": s.levels.stop_loss,
            "take_profit_1": s.levels.take_profit_1,
            "take_profit_2": s.levels.take_profit_2,
        },
    }


def _serialize_grading_summary(entry: JournalEntry) -> dict[str, Any] | None:
    grading = entry.grading
    if grading is None:
        return None
    return {
        "grade": grading.grade,
        "confluence_score": grading.confluence_score,
        "factors": dataclasses.asdict(grading.factors),
    }


def _serialize_outcome_summary(entry: JournalEntry) -> dict[str, Any] | None:
    outcome = entry.outcome
    if outcome is None:
        return None
    return {
        "taken": outcome.taken,
        "mae": outcome.mae,
        "time_to_target": outcome.time_to_target,
        "slippage": outcome.slippage,
        "r_multiple": outcome.r_multiple,
    }


def _serialize_journal_export(entries: Sequence[JournalEntry]) -> dict[str, Any]:
    return {
        "sample_size": len(entries),
        "trades": [
            {
                "logged_at": entry.logged_at.isoformat(),
                "setup": _serialize_setup_summary(entry),
                "grading_at_time_of_entry": _serialize_grading_summary(entry),
                "outcome": _serialize_outcome_summary(entry),
            }
            for entry in entries
        ],
    }


def _require_str(value: Any, *, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a string, got {value!r}")
    return value


def _require_str_list(value: Any, *, field: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be a list of strings, got {value!r}")
    return list(value)


def _parse_finding(raw: Any) -> ReflectionFinding:
    if not isinstance(raw, dict):
        raise ValueError(f"finding must be an object, got {raw!r}")

    confidence = raw.get("confidence")
    if confidence not in ("low", "medium", "high"):
        raise ValueError(
            f"finding.confidence must be one of low/medium/high, got {confidence!r}"
        )

    return ReflectionFinding(
        factor=_require_str(raw.get("factor"), field="finding.factor"),
        observed_effect=_require_str(raw.get("observed_effect"), field="finding.observed_effect"),
        confidence=cast(Confidence, confidence),
    )


def _parse_proposed_change(raw: Any) -> ProposedChange:
    if not isinstance(raw, dict):
        raise ValueError(f"proposed_change must be an object, got {raw!r}")

    return ProposedChange(
        parameter=_require_str(raw.get("parameter"), field="proposed_change.parameter"),
        current_value=_require_str(
            raw.get("current_value"), field="proposed_change.current_value"
        ),
        proposed_value=_require_str(
            raw.get("proposed_value"), field="proposed_change.proposed_value"
        ),
        justification=_require_str(
            raw.get("justification"), field="proposed_change.justification"
        ),
    )


def _parse_reflection_response(content: str | None) -> ReflectionReport:
    """Parse and validate one DeepSeek response body against the Section 12.2 schema.

    Raises ``ValueError`` on any malformed or missing field so the caller's retry loop
    treats it as a failed call, per doc Section 13.
    """
    if content is None:
        raise ValueError("response message content was empty (None)")

    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(f"response content was not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise ValueError(f"response JSON must be an object, got {data!r}")

    sample_size = data.get("sample_size")
    if isinstance(sample_size, bool) or not isinstance(sample_size, int):
        raise ValueError(f"sample_size must be an int, got {sample_size!r}")

    findings_raw = data.get("findings")
    if not isinstance(findings_raw, list):
        raise ValueError(f"findings must be a list, got {findings_raw!r}")
    findings = [_parse_finding(item) for item in findings_raw]

    proposed_changes_raw = data.get("proposed_changes")
    if not isinstance(proposed_changes_raw, list):
        raise ValueError(f"proposed_changes must be a list, got {proposed_changes_raw!r}")
    proposed_changes = [_parse_proposed_change(item) for item in proposed_changes_raw]

    flags = _require_str_list(data.get("flags_for_human_review"), field="flags_for_human_review")

    return ReflectionReport(
        sample_size=sample_size,
        findings=findings,
        proposed_changes=proposed_changes,
        flags_for_human_review=flags,
    )


class DeepSeekReviewer:
    """Concrete ``Reviewer`` calling the DeepSeek API per doc Sections 4.7, 12.2, and 13.

    The API key is only ever resolved inside ``__init__``, and only when no ``client``
    is injected — importing this module, or injecting a fake client for tests, must
    never require ``DEEPSEEK_API_KEY`` to be set.

    ``reflect()`` only ever returns a ``ReflectionReport`` for a human to review — per doc
    Section 7 ("Propose, don't auto-apply... reviewed by a human before being merged into
    the live ruleset"), this class has no mechanism to apply its own proposed changes.

    Uses ``deepseek-v4-pro`` in thinking mode at ``reasoning_effort="max"`` by default --
    this actually matches doc Section 5.1's *original* guidance for this component ("Deep
    reflection-loop analysis... DeepSeek R1 (or V4's 'thinking' mode)"; "max" effort is
    documented for "multi-step... agents", which mining a trade sample for correlations is).
    The first build of this class defaulted to ``deepseek-v4-flash`` non-thinking mode,
    mirroring doc Section 13's oversimplified sample code rather than Section 5.1's actual
    per-component guidance -- corrected here. Thinking mode does not support ``temperature``
    (confirmed against the live API), so it is omitted entirely rather than silently ignored.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-v4-pro",
        reasoning_effort: str = "max",
        client: OpenAI | None = None,
    ) -> None:
        self._model = model
        self._reasoning_effort = reasoning_effort
        if client is not None:
            self._client = client
            return

        resolved_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
        if not resolved_key:
            raise ValueError(
                "DeepSeekReviewer requires an api_key argument or a DEEPSEEK_API_KEY "
                "environment variable; neither was set."
            )
        self._client = OpenAI(api_key=resolved_key, base_url=base_url)

    def reflect(self, entries: Sequence[JournalEntry]) -> ReflectionReport:
        journal_export_json = json.dumps(_serialize_journal_export(entries))
        user_content = _REVIEWER_USER_TEMPLATE.format(journal_export_json=journal_export_json)
        messages = [
            {"role": "system", "content": REVIEWER_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ]

        last_error: ValueError | None = None
        for _ in range(_MAX_ATTEMPTS):
            response = self._client.chat.completions.create(
                model=self._model,
                messages=messages,  # type: ignore[call-overload]
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "enabled"}},
                reasoning_effort=self._reasoning_effort,
            )
            try:
                content = response.choices[0].message.content
                return _parse_reflection_response(content)
            except (ValueError, IndexError) as exc:
                last_error = exc if isinstance(exc, ValueError) else ValueError(str(exc))

        raise ReflectionError(
            f"DeepSeek Reviewer returned malformed output after {_MAX_ATTEMPTS} attempts: "
            f"{last_error}"
        )
