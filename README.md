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
  calling the DeepSeek API per the project doc's Section 12.1 prompt/schema, using
  `deepseek-v4-pro` in thinking mode (see "DeepSeek model & prompting" below).
- **Phase 3** — `src/liquidex/journal/`: `SqliteJournalStore` for lossless trade logging, and
  `DeepSeekReviewer`, the reflection layer that mines a journal sample and proposes (never
  auto-applies) ruleset changes. Also uses `deepseek-v4-pro` in thinking mode.
- **Phase 4** — `src/liquidex/paper_trading/`: a simulated trading session wiring Phases 1-3
  together behind a pluggable human `ApprovalGate` (CLI prompt or grade-based auto-approve).

**Not yet built**: Phase 5 (controlled live capital deployment) — the next and final phase on
the original roadmap.

DeepSeek-backed tests (`grading`/`journal` live tests) are skip-gated on a `DEEPSEEK_API_KEY`
environment variable and only run when one is present; see `.env.example`.

## Live scanner (unattended automation)

`src/liquidex/automation/` runs the pipeline unattended, on a schedule, with no human
watching in real time: **fetch real market data → detect a CRT setup → grade it → post to
Discord.** It does not place, simulate, or track any trade — see "What this does *not*
verify" below.

- **Instruments**: `live_scan.INSTRUMENTS` — currently EUR/USD and Gold (`XAU/USD`), each with
  its own sweep-wick stop buffer (`InstrumentConfig.stop_buffer`, in the instrument's own
  price units — Gold's is far wider than EUR/USD's 3 pips, per the CRT guide's Section 9.5
  note on Gold's "deep, violent sweep wicks"). Scanned sequentially in the same run.
- **Data source**: `src/liquidex/marketdata/twelvedata.py` — real OHLCV from
  [Twelve Data](https://twelvedata.com), H1 reference + M15 execution timeframes for every
  instrument.
- **Detection**: Phase 1's `run_backtest` replay engine, reused as-is, run independently per
  instrument.
- **Grading**: Phase 2's `DeepSeekAnalyst`, given real killzone-session and symbol context
  computed from the actual fetched data (see below) — not left to guess it.
- **I-4 (session timing)**: enforced as a hard invalidation, not just grading context — the
  scanner passes a real `killzone_oracle` into the backtester (`killzones.is_in_any_killzone`
  over `killzones.to_new_york_time`, a proper IANA `zoneinfo` UTC → America/New_York
  conversion that correctly handles the EST/EDT transition) so a setup that mechanically
  confirms outside every session window is voided (`"I-4"`) rather than passed through to
  grading. `CRTEngine` itself has no timezone knowledge — this is a caller-supplied signal to
  `build_candidate_setup`, exactly like `has_poi_tap`, defaulting permissive so every other
  caller (backtests, paper trading) is unaffected unless it opts in.
- **Notification**: `src/liquidex/automation/discord_notify.py` posts every setup found (with
  its grade, rationale, and a dollar P&L projection at stop/TP1/TP2 — see below) as its own
  message, plus one comparison summary at the end of every run listing each instrument's
  outcome side-by-side (e.g. "EUR/USD — no setups" / "XAU/USD — 1 setup (LONG, Grade B)"), and
  any pipeline failure — so silence never means "everything is fine," it means the scanner
  didn't run. One instrument's fetch/backtest failure, or one setup's grading failure, does
  not drop the rest of the run.
- **P&L projection**: `risk.project_pnl_range` computes the dollar amount at stake if stop,
  TP1, or TP2 gets hit, sized across the setup's graded Tier's min-max risk-per-trade range
  (Section 7.3) on `live_scan.ACCOUNT_SIZE_USD` (a display assumption — no real orders are
  placed, so there's no connected account balance). This is position-sizing arithmetic, not a
  probability: it says what an outcome is worth, never how likely it is. A VOID grade gets no
  projection.
- **Schedule**: `.github/workflows/live_scan.yml`, cron `0 22,6,12,17 * * *` UTC — four times
  a day, aligned to the CRT guide's Asian Range / London Open / NY AM / NY PM killzones
  (Section 6). Also runs on-demand via `workflow_dispatch`.

### What this does *not* verify

**DeepSeek does not verify that CRT is profitable, and nothing in this automated pipeline
tracks whether any detected setup would have won or lost.** The Analyst only grades a single
setup's *confluence quality* against the guide's rubric (structural confluence, killzone
timing, displacement quality, etc.) — that is a judgment call about setup quality, not a
statistical claim about win rate. The project's actual mechanism for that is Phase 3's
Reviewer, which mines a **journal of realized outcomes** for correlation — but the live
scanner is intentionally stateless (see `live_scan.py`'s module docstring) and does not log
to a journal, so there is currently no accumulated sample for the Reviewer to run against.
Wiring the scanner into Phase 4's paper-trading + journal (deferred when this automation was
first scoped) is the natural next step if profitability tracking is wanted.

### DeepSeek model & prompting

Both the Analyst and Reviewer use `deepseek-v4-pro` with thinking mode enabled
(`extra_body={"thinking": {"type": "enabled"}}`, `reasoning_effort="high"` for the Analyst,
`"max"` for the Reviewer) — a deliberate upgrade from the project doc's original
cost/latency-optimized `deepseek-v4-flash` non-thinking suggestion for real-time grading.
Confirmed live: thinking mode is compatible with `response_format={"type": "json_object"}`,
but does not support `temperature` (omitted entirely, not silently ignored). Tradeoff worth
knowing: a single grading call took ~45s in thinking mode during testing, versus a few
seconds in flash/non-thinking mode — the workflow's timeout is sized accordingly.

The Analyst's system prompt now explicitly grounds every scored factor in data actually
provided (real killzone session, real symbol, the actual LTF displacement candle's OHLC) and
instructs the model to score conservatively — rather than invent a plausible-sounding
number — for any factor it lacks evidence for (named liquidity pool identification, HTF
trend beyond the reference range itself, and SMT divergence remain ungrounded, since those
would need subsystems this repo doesn't build yet).

### Required GitHub repository secrets

The live scanner needs three secrets set on the repo (`Settings → Secrets and variables →
Actions`, or via `gh secret set <name>` — run these yourself; this assistant does not set
secrets on your behalf):

| Secret | Used for |
| :--- | :--- |
| `TWELVEDATA_API_KEY` | Fetching real candles for every configured instrument |
| `DEEPSEEK_API_KEY` | Grading detected setups |
| `DISCORD_WEBHOOK_URL` | Posting setup/no-setup/error notifications |

```bash
gh secret set TWELVEDATA_API_KEY --repo khanblair/liquidex
gh secret set DEEPSEEK_API_KEY --repo khanblair/liquidex
gh secret set DISCORD_WEBHOOK_URL --repo khanblair/liquidex
```

## Development

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

ruff check .
mypy src
pytest --cov=liquidex          # DeepSeek/Twelve Data live tests skip without their keys
```

## CI / Reports

- `.github/workflows/ci.yml` runs lint, type checks, and tests on every push/PR to `main`.
- `.github/workflows/pages.yml` publishes the latest test + coverage report to GitHub Pages
  on every push to `main`.
- `.github/workflows/live_scan.yml` runs the unattended live scanner (see above).
