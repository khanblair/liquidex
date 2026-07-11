# Liquidex

An AI-driven research and execution agent for formalizing, backtesting, and continuously
refining the **Candle Range Theory (CRT)** trading framework.

See [`docs/liquidex_project_document.md`](docs/liquidex_project_document.md) for the full
project charter and [`docs/candle_range_theory_comprehensive_guide.md`](docs/candle_range_theory_comprehensive_guide.md)
for the CRT reference framework this engine implements.

> This is a research/software project, not financial advice. See the disclaimers in the docs
> above.

## Status: Phases 0-4 complete

This repository implements Phases 0-4 of the roadmap in
[`docs/liquidex_project_document.md`](docs/liquidex_project_document.md) Section 8:

- **Phase 0** — `src/liquidex/`: a deterministic, pure-Python, fully unit-tested CRT rule
  engine (`engine.py`) — no AI, no live data, no order execution. See
  [`docs/specs/2026-07-10-phase0-rule-engine-design.md`](docs/specs/2026-07-10-phase0-rule-engine-design.md)
  for the design and its explicit simplifications.
- **Phase 1** — `src/liquidex/backtest/`: a historical replay engine over synthetic or
  CSV-loaded candles, with injectable POI/swing-point oracles (real detection is out of
  scope; see the module docstrings).
- **Phase 2** — `src/liquidex/grading/`: `DeepSeekAnalyst`, the confluence-grading layer,
  calling the DeepSeek API per the project doc's Section 12.1 prompt/schema.
- **Phase 3** — `src/liquidex/journal/`: `SqliteJournalStore` for lossless trade logging, and
  `DeepSeekReviewer`, the reflection layer that mines a journal sample and proposes (never
  auto-applies) ruleset changes.
- **Phase 4** — `src/liquidex/paper_trading/`: a simulated trading session wiring Phases 1-3
  together behind a pluggable human `ApprovalGate` (CLI prompt or grade-based auto-approve).

**Not yet built**: Phase 5 (controlled live capital deployment) — the next and final phase on
the original roadmap.

DeepSeek-backed tests (`grading`/`journal` live tests) are skip-gated on a `DEEPSEEK_API_KEY`
environment variable and only run when one is present; see `.env.example`.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
mypy src
pytest --cov=liquidex          # DeepSeek live tests skip without DEEPSEEK_API_KEY
```

## CI / Reports

- `.github/workflows/ci.yml` runs lint, type checks, and tests on every push/PR to `main`.
- `.github/workflows/pages.yml` publishes the latest test + coverage report to GitHub Pages
  on every push to `main`.
