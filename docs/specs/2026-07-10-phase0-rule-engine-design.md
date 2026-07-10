# Liquidex Phase 0 — CRT Rule Engine (Design)

Scope: implement Phase 0 of the roadmap in `docs/liquidex_project_document.md` §8 — the
deterministic Candle Range Theory (CRT) rule engine, pure Python, fully unit-tested, no AI.
Later phases (backtester, DeepSeek grading, journal/reflection, paper trading) get scaffolded
interfaces only, not implementations.

## Temporal model

The engine consumes an ordered stream of candles per timeframe (HTF for the reference range,
LTF for structure confirmation) and holds state across candles — it is not a single-candle
pure function. This matters because two invalidation rules are inherently cross-candle:

- **I-2**: sweep sustained beyond the boundary for more than 3 consecutive candles.
- **I-3**: price re-tests the sweep-wick extreme before the LTF structure shift completes.

`CRTEngine` tracks an explicit state (`RANGE_INIT`, `SWEPT`, `TRAP_CONFIRMED`, `LTF_SHIFT_CONFIRMED`,
`ENTRY_READY`, `VOID`) and carries the counters/extremes those rules need between `on_htf_candle`
/ `on_ltf_candle` calls.

## Known Phase-0 simplifications (explicit, not silent)

- **POI tap** (guide §2.3 Rule 1) requires Order Block / FVG / Breaker Block detection, which is
  its own subsystem. Phase 0 takes it as a caller-supplied `has_poi_tap: bool` on the reference
  candle input rather than detecting it. Real POI detection is Phase 1+ work.
- **LTF displacement quality** (guide §3, State 3) is defined concretely for Phase 0 as: the
  shift candle's body ≥ 1.0 × that timeframe's ATR(14), AND it leaves a Fair Value Gap (a gap
  between candle N-1's wick and candle N+1's wick in the shift direction). Both are testable;
  the guide itself does not give a numeric threshold.
- **SMT divergence / volume delta** (guide §9.1, §10) are optional enhancement inputs, not
  implemented — the guide itself marks them optional.

## Modules (`src/liquidex/`)

- `models.py` — `Candle`, `Direction`, `EngineState`, `ReferenceRange`, `Sweep`,
  `StructureShift`, `EntryZone`, `CandidateSetup` dataclasses/enums.
- `indicators.py` — `average_true_range(candles, period=14)`.
- `reference_range.py` — `validate_reference_candle(candle, atr, has_poi_tap) -> ReferenceRange`
  (guide §2.3 rules 1–3: POI tap, ATR expansion ≥0.8×, Marubozu/doji rejection).
- `sweep.py` — `detect_sweep(reference, candle) -> Sweep | None` (guide State 1).
- `trap_verification.py` — `verify_trap(reference, sweep, candle) -> TrapResult` plus I-1/I-2
  checks (guide State 2, Hard Invalidation I-1/I-2).
- `ltf_structure.py` — `detect_structure_shift(candles, direction, atr) -> StructureShift | None`
  (guide State 3) plus I-3 re-test check.
- `entry.py` — `calculate_entry_zone(shift, method) -> EntryZone` (guide State 4: FVG 0.5 / OTE /
  OB open).
- `risk.py` — `position_size_pct(tier) -> float` and `compute_stop_and_targets(direction, sweep,
  reference) -> (stop, tp1, tp2)` (guide §7).
- `killzones.py` — session windows table + `is_in_killzone(ts, session) -> bool` and I-4 check
  (guide §6).
- `engine.py` — `CRTEngine`, the stateful orchestrator wiring the above into the five-state
  machine, exposing `on_htf_candle` / `on_ltf_candle` and emitting `CandidateSetup` when entry
  conditions are met.

Future-phase stubs (interfaces only, `NotImplementedError`):
- `backtest/engine.py` — Phase 1 replay engine interface.
- `grading/analyst.py` — Phase 2 DeepSeek Analyst `Protocol` matching the JSON schema in
  `liquidex_project_document.md` §12.1.
- `journal/store.py` — Phase 3 journal record interface matching §4.6.

## Testing

`pytest` unit tests per module under `tests/`, one scenario per guide rule where practical
(valid/invalid reference candle, true sweep vs void breakout, I-1 through I-4, stop/target math,
killzone boundaries). Target: every hard invalidation rule and every state transition has at
least one test exercising it.

## CI / Pages

- `.github/workflows/ci.yml`: ruff lint + mypy + pytest with coverage, on push/PR to `main`.
- `.github/workflows/pages.yml`: on push to `main`, runs pytest with an HTML report
  (`pytest-html`) and coverage HTML, publishes both to GitHub Pages via
  `actions/upload-pages-artifact` + `actions/deploy-pages` (requires Pages source set to
  "GitHub Actions" and `pages: write` / `id-token: write` permissions).

## Repo

`github.com/khanblair/liquidex`, public, created and pushed via `gh` CLI (no GitHub MCP server
is connected in this session).
