# Liquidex

An AI-driven research and execution agent for formalizing, backtesting, and continuously
refining the **Candle Range Theory (CRT)** trading framework.

See [`docs/liquidex_project_document.md`](docs/liquidex_project_document.md) for the full
project charter and [`docs/candle_range_theory_comprehensive_guide.md`](docs/candle_range_theory_comprehensive_guide.md)
for the CRT reference framework this engine implements.

> This is a research/software project, not financial advice. See the disclaimers in the docs
> above.

## Status: Phase 0

This repository currently implements **Phase 0** of the roadmap: a deterministic, pure-Python,
fully unit-tested CRT rule engine — no AI, no live data, no order execution. See
[`docs/specs/2026-07-10-phase0-rule-engine-design.md`](docs/specs/2026-07-10-phase0-rule-engine-design.md)
for the design and its explicit Phase-0 simplifications.

Interfaces for later phases (backtesting, DeepSeek grading, journaling) are scaffolded under
`src/liquidex/{backtest,grading,journal}/` but not implemented yet.

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
mypy src
pytest --cov=liquidex
```

## CI / Reports

- `.github/workflows/ci.yml` runs lint, type checks, and tests on every push/PR to `main`.
- `.github/workflows/pages.yml` publishes the latest test + coverage report to GitHub Pages
  on every push to `main`.
