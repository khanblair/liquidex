"""Phase 2: the DeepSeek Analyst confluence-grading layer.

``SetupGrading`` mirrors the JSON schema in the Analyst prompt template exactly (doc
Section 12.1), so that DeepSeek responses can be parsed straight into this shape.
``DeepSeekAnalyst`` is the concrete ``Analyst`` implementation that calls the DeepSeek
API per the reference integration pattern in doc Section 13.
"""

from __future__ import annotations

import dataclasses
import json
import os
from typing import Any, Literal, Protocol, cast

from openai import OpenAI

from liquidex.models import CandidateSetup

Grade = Literal["A", "B", "C", "VOID"]


@dataclasses.dataclass(frozen=True, slots=True)
class ConfluenceFactors:
    poi_quality: int
    htf_trend_alignment: int
    named_liquidity_pool: bool
    killzone_timing: int
    ltf_displacement_quality: int
    smt_divergence: bool | None


@dataclasses.dataclass(frozen=True, slots=True)
class SetupGrading:
    grade: Grade
    confluence_score: int
    factors: ConfluenceFactors
    rationale: str


class Analyst(Protocol):
    """Grades a mechanically valid ``CandidateSetup`` via the DeepSeek Analyst layer.

    ``symbol``/``killzone_session`` are optional grounding context: pass them when the
    caller actually knows the instrument and the session the setup formed in (e.g. the live
    scanner does), so the Analyst scores ``killzone_timing`` against a real session instead
    of guessing one from numbers alone. Omit them (default ``None``) when that context isn't
    available -- the prompt instructs the model to grade conservatively rather than invent it.
    """

    def grade(
        self,
        setup: CandidateSetup,
        *,
        symbol: str | None = None,
        killzone_session: str | None = None,
    ) -> SetupGrading: ...


class GradingError(RuntimeError):
    """Raised when the DeepSeek Analyst returns malformed output on every attempt.

    Per doc Section 13's practical notes: "treat malformed output as a failed call and
    retry, don't silently accept partial data." ``DeepSeekAnalyst.grade`` retries exactly
    once before giving up, so this is only raised after two failed attempts.
    """


ANALYST_SYSTEM_PROMPT = """\
You are the Analyst component of Liquidex, a systematic trading
agent implementing Candle Range Theory (CRT). You do not decide whether
a setup is mechanically valid — that has already been confirmed by the
rule engine. Your job is ONLY to score confluence quality and macro
context, and return strict JSON matching the provided schema. Do not
include any text outside the JSON object.

CRT confluence factors, per the reference guide:
- poi_quality: how significant the reference range's interaction with a real point of
  interest appears from the levels given (structural confluence).
- htf_trend_alignment: whether this setup's direction aligns with the broader HTF order
  flow implied by the reference range and its position.
- named_liquidity_pool: whether the sweep plausibly took a specific, named liquidity pool
  (e.g. prior day/week high/low, equal highs/lows) rather than an arbitrary level.
- killzone_timing: how favorable the session timing is (see guide Section 6: London Open,
  NY AM, and the Asian-into-London transition are highest quality; NY PM and Asian-only
  are lower; outside any killzone is lowest).
- ltf_displacement_quality: how clean and decisive the LTF structure shift's displacement
  candle is (wide range, strong close, leaves a clear FVG) versus choppy/weak.
- smt_divergence: whether correlated-pair divergence is evidenced; use null if no
  correlated-pair data was provided (this factor is null far more often than not).

GROUNDING RULE — this is the most important instruction: only score a factor using
information actually present in the setup context below. If the context does not include
what a factor needs (no killzone_session given, no correlated-pair data given, no broader
HTF series beyond the reference range), score that factor at its lowest/most conservative
value (0, false, or null) and say so explicitly in the rationale. Never invent or assume
unstated detail — a confident-sounding guess is worse than an honest "insufficient data."

Setup context fields you may receive:
- symbol: the instrument this setup is for (may be absent).
- killzone_session: the session name the sweep occurred in, one of ASIAN_RANGE,
  LONDON_OPEN, NY_AM, NY_PM, or null if outside every killzone or not computed by the
  caller. This is real, caller-computed data — not a guess — so grade killzone_timing
  against it directly when present.
- displacement_candle: the actual OHLC of the LTF candle that produced the structure
  shift, so you can judge ltf_displacement_quality from real candle shape, not just the
  resulting FVG bounds.

Schema:
{
  "grade": "A" | "B" | "C" | "VOID",
  "confluence_score": integer 0-100,
  "factors": {
     "poi_quality": integer 0-10,
     "htf_trend_alignment": integer 0-10,
     "named_liquidity_pool": boolean,
     "killzone_timing": integer 0-10,
     "ltf_displacement_quality": integer 0-10,
     "smt_divergence": boolean | null
  },
  "rationale": "string, 2-4 sentences, plain language — note any factor graded low \
due to missing data"
}"""

_ANALYST_USER_TEMPLATE = (
    "Here is the candidate setup context: {structured_setup_json}\n"
    "Grade this setup per the CRT confluence framework."
)

_MAX_ATTEMPTS = 2
"""One real attempt plus exactly one retry — per doc Section 13's "retry, don't silently
accept partial data", not an unbounded loop that could burn tokens on a persistently
misbehaving model."""


def _serialize_setup(
    setup: CandidateSetup, *, symbol: str | None, killzone_session: str | None
) -> dict[str, Any]:
    """Curated JSON shape for ``{structured_setup_json}`` (doc Section 12.1's User turn).

    ``dataclasses.asdict`` isn't used directly because ``CandidateSetup`` embeds
    ``Direction`` enums and ``datetime``s (via ``ReferenceRange.formed_at``,
    ``Sweep.swept_at``, and the displacement ``Candle.open_time``) that aren't
    JSON-serializable. Raw timestamps are still omitted (the model doesn't need them once
    ``killzone_session`` -- the thing they'd actually be used to derive -- is given
    directly), but the displacement candle's OHLC is included so ``ltf_displacement_quality``
    can be judged from real candle shape rather than only the resulting FVG bounds.
    """
    displacement = setup.structure_shift.displacement_candle
    return {
        "symbol": symbol,
        "killzone_session": killzone_session,
        "direction": setup.direction.value,
        "reference_range": {
            "high": setup.reference.high,
            "low": setup.reference.low,
            "equilibrium": setup.reference.equilibrium,
        },
        "sweep": {
            "direction": setup.sweep.direction.value,
            "extreme": setup.sweep.extreme,
        },
        "structure_shift": {
            "direction": setup.structure_shift.direction.value,
            "fvg_high": setup.structure_shift.fvg_high,
            "fvg_low": setup.structure_shift.fvg_low,
            "displacement_candle": {
                "open": displacement.open,
                "high": displacement.high,
                "low": displacement.low,
                "close": displacement.close,
            },
        },
        "entry": {
            "method": setup.entry.method,
            "price": setup.entry.price,
        },
        "levels": {
            "stop_loss": setup.levels.stop_loss,
            "take_profit_1": setup.levels.take_profit_1,
            "take_profit_2": setup.levels.take_profit_2,
        },
    }


def _require_int_in_range(value: Any, *, low: int, high: int, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field} must be an int, got {value!r}")
    if not low <= value <= high:
        raise ValueError(f"{field} must be in [{low}, {high}], got {value!r}")
    return value


def _require_bool(value: Any, *, field: str) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"{field} must be a bool, got {value!r}")
    return value


def _parse_factors(raw: Any) -> ConfluenceFactors:
    if not isinstance(raw, dict):
        raise ValueError(f"factors must be an object, got {raw!r}")

    smt_divergence = raw.get("smt_divergence")
    if smt_divergence is not None and not isinstance(smt_divergence, bool):
        raise ValueError(f"factors.smt_divergence must be bool or null, got {smt_divergence!r}")

    return ConfluenceFactors(
        poi_quality=_require_int_in_range(
            raw.get("poi_quality"), low=0, high=10, field="factors.poi_quality"
        ),
        htf_trend_alignment=_require_int_in_range(
            raw.get("htf_trend_alignment"), low=0, high=10, field="factors.htf_trend_alignment"
        ),
        named_liquidity_pool=_require_bool(
            raw.get("named_liquidity_pool"), field="factors.named_liquidity_pool"
        ),
        killzone_timing=_require_int_in_range(
            raw.get("killzone_timing"), low=0, high=10, field="factors.killzone_timing"
        ),
        ltf_displacement_quality=_require_int_in_range(
            raw.get("ltf_displacement_quality"),
            low=0,
            high=10,
            field="factors.ltf_displacement_quality",
        ),
        smt_divergence=smt_divergence,
    )


def _parse_grading_response(content: str | None) -> SetupGrading:
    """Parse and validate one DeepSeek response body against the Section 12.1 schema.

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

    grade = data.get("grade")
    if grade not in ("A", "B", "C", "VOID"):
        raise ValueError(f"grade must be one of A/B/C/VOID, got {grade!r}")

    confluence_score = _require_int_in_range(
        data.get("confluence_score"), low=0, high=100, field="confluence_score"
    )
    factors = _parse_factors(data.get("factors"))

    rationale = data.get("rationale")
    if not isinstance(rationale, str):
        raise ValueError(f"rationale must be a string, got {rationale!r}")

    return SetupGrading(
        grade=cast(Grade, grade),
        confluence_score=confluence_score,
        factors=factors,
        rationale=rationale,
    )


class DeepSeekAnalyst:
    """Concrete ``Analyst`` calling the DeepSeek API per doc Sections 4.3, 12.1, and 13.

    The API key is only ever resolved inside ``__init__``, and only when no ``client``
    is injected — importing this module, or injecting a fake client for tests, must
    never require ``DEEPSEEK_API_KEY`` to be set.

    Uses ``deepseek-v4-pro`` in thinking mode (not the doc's originally-suggested
    ``deepseek-v4-flash`` non-thinking mode) — a deliberate departure from doc Section
    5.1's cost/latency-optimized recommendation for high-volume real-time grading, made
    because grading quality was judged more important than per-call cost here. Thinking
    mode does not support ``temperature`` (confirmed against the live API), so it is
    omitted entirely rather than silently ignored.
    """

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.deepseek.com",
        model: str = "deepseek-v4-pro",
        reasoning_effort: str = "high",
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
                "DeepSeekAnalyst requires an api_key argument or a DEEPSEEK_API_KEY "
                "environment variable; neither was set."
            )
        self._client = OpenAI(api_key=resolved_key, base_url=base_url)

    def grade(
        self,
        setup: CandidateSetup,
        *,
        symbol: str | None = None,
        killzone_session: str | None = None,
    ) -> SetupGrading:
        structured_setup_json = json.dumps(
            _serialize_setup(setup, symbol=symbol, killzone_session=killzone_session)
        )
        user_content = _ANALYST_USER_TEMPLATE.format(structured_setup_json=structured_setup_json)
        messages = [
            {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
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
                return _parse_grading_response(content)
            except (ValueError, IndexError) as exc:
                last_error = exc if isinstance(exc, ValueError) else ValueError(str(exc))

        raise GradingError(
            f"DeepSeek Analyst returned malformed output after {_MAX_ATTEMPTS} attempts: "
            f"{last_error}"
        )
