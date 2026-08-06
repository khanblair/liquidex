# Live Scan Automation — Design Note

Scope: an unattended pipeline that fetches real EUR/USD market data, runs it through the
existing Phase 1 detection + Phase 2 grading, and posts results to Discord — on a schedule,
with no human present. Extends the roadmap in `docs/liquidex_project_document.md` with real
data and a notification channel; does not implement Phase 5 (no capital is deployed here).

## Decisions

- **Instrument/timeframe**: EUR/USD, H1 reference + M15 execution — the guide's "intraday
  workhorse" recommendation and cleanest FX killzone behavior.
- **Scope**: detect + grade + notify only. No paper-trading simulation, no persisted journal
  from the automated path — chosen to keep the first unattended pipeline's failure surface
  small. Known consequence: the pipeline is stateless across runs and may re-notify the same
  setup if it's still inside the rolling fetch window on a later run (no deduplication).
- **Schedule**: four times daily (`0 22,6,12,17 * * *` UTC), aligned to the guide's Asian
  Range / London Open / NY AM / NY PM killzones, and conservative against Twelve Data's
  free-tier rate limits (2 calls per run).
- **DeepSeek model**: `deepseek-v4-pro` in thinking mode for both the Analyst and Reviewer —
  see the README's "DeepSeek model & prompting" section for the full rationale, the
  temperature/JSON-mode compatibility findings, and the resulting workflow timeout increase.
- **Prompt grounding**: the Analyst now receives real killzone-session and symbol context
  (computed from the actual fetched candle timestamps, not left to the model to guess) plus
  the raw displacement candle OHLC, and is explicitly instructed to grade conservatively
  rather than invent unstated context for factors it has no evidence for.
- **No profitability verification**: explicitly out of scope for this pipeline. See the
  README's "What this does *not* verify" section.

## Post-launch fixes (2026-07-11 code review)

A full-repo code review after this automation went live found several correctness bugs,
since fixed:

- **I-4 (session timing) was never actually enforced**, despite `EngineState`'s docstring
  claiming all four hard invalidation rules reset the engine. Fixed by making it a
  caller-supplied signal on `CRTEngine.build_candidate_setup` (`in_killzone`, default
  permissive), mirroring how `has_poi_tap` already works — `CRTEngine` has no timezone
  knowledge of its own. `Backtester` gained a matching `killzone_oracle` (default
  permissive), and `live_scan.py` now passes a real one built on `killzones.to_new_york_time`
  + `is_in_any_killzone`.
- **The EST offset was DST-unaware** (`live_scan.py`'s `_EST_OFFSET = timedelta(hours=-5)`),
  silently misclassifying killzone sessions ~8 months a year during EDT. Replaced with
  `killzones.to_new_york_time`, a proper `zoneinfo`-based UTC → America/New_York conversion —
  now the single place in the codebase that knows about the DST transition.
- **Insufficient LTF ATR history silently fell back to `atr=0.0`** in
  `Backtester._resolve_ltf_atr`, which trivially passes `detect_structure_shift`'s
  displacement-quality check instead of withholding the setup. Fixed: `atr=None` now means
  "can't compute yet," and `detect_structure_shift` always withholds on `None`.
- A handful of narrower robustness fixes: per-setup try/except in the live scanner and paper
  trading loops (one failure no longer drops every other setup in the same run — in paper
  trading, grading and outcome simulation are guarded independently so a setup degrades to
  an ungraded/untaken logged entry rather than being lost, per doc Section 4.6), a guard on
  the Discord fallback notifier so a broken webhook can't crash the process while reporting
  itself, an `IndexError` guard on the DeepSeek response parsing retry loop, and proper
  `TwelveDataError` translation for HTTP/URL errors and unparseable timestamps in the Twelve
  Data client (previously raw `urllib`/`ValueError` exceptions leaked through).

## Multi-instrument scanning (2026-07-15)

After weeks of live runs found zero EUR/USD setups (traced to the strict zero-wick-overlap
3-candle FVG requirement in `ltf_structure.py` — confirmed by instrumenting the detection
funnel against real market history, not a timeframe or displacement-threshold issue), Gold
(`XAU/USD`) was added as a second scanned instrument per the guide's Section 9.5 note that
Gold is one of the NY AM killzone's best instruments. `live_scan.INSTRUMENTS` now holds an
`InstrumentConfig` (symbol + stop buffer) per instrument, scanned sequentially in the same
run — 4 Twelve Data calls total, still well inside free-tier limits. The scanner posts one
comparison summary per run (`format_scan_summary_message`) alongside the existing per-setup
detail messages, and one instrument's fetch/backtest failure no longer blocks the other.

Re-running the same funnel diagnostic against ~3 weeks of real Gold history found the
identical bottleneck: 9/9 LTF evaluations broke structure, only 1/9 passed the displacement
gate, and 0/9 passed the FVG gate. Adding Gold diversifies *when* a qualifying setup might
appear (two markets instead of one), but the FVG requirement is a property of the rule
itself, not of EUR/USD specifically — it will not by itself guarantee visible setups.

## Root-cause fix: zero setups ever found (2026-07-26)

After weeks of live runs found zero setups on both instruments, the earlier "Multi-instrument
scanning" note above concluded the FVG gate was the sole bottleneck. That was wrong, or at
least incomplete — the guide itself states 0-2 valid setups/day is the expected baseline
(Section 12), and literal zero across 7.5+ weeks on two instruments was not consistent with
that, even accounting for this engine being a single-reference sequential state machine
rather than a discretionary trader tracking multiple concurrent POIs.

Root cause, found by instrumenting every state transition against ~7.5 weeks of real
EUR/USD and Gold H1/M15 history: `Backtester._run_ltf_window` anchored the LTF window at
`sweep.swept_at` — the sweep candle's own `open_time`. But `sweep.extreme` is, by definition,
the wick of that very HTF candle. An LTF window starting at its open feeds in the LTF
sub-candles that make up that HTF candle itself — one of which necessarily touches the
extreme it created — tripping I-3 ("price re-tests the sweep-wick extreme") almost
immediately, before any genuine post-sweep price action was ever evaluated. Measured: 70 of
74 trap-confirmed sweeps were voided within the sweep candle's own first four LTF
sub-candles (its own HTF-candle span), and `detect_structure_shift` returned non-`None` zero
times across the entire dataset. An unconditional scan of the same M15 data found a
qualifying 3-candle FVG on ~16% of random windows — confirming the FVG gate itself was never
the bottleneck; the upstream window anchor was starving it of real candidates entirely.

Fix: `Backtester.run` now infers the HTF candles' own nominal spacing
(`_infer_htf_candle_duration`, the minimum consecutive delta — robust to weekend/holiday gaps
since those are always larger, never smaller) and starts each LTF window one HTF-candle
duration after `sweep.swept_at`, skipping the sweep candle's own span before I-3 starts
checking for retests. No caller (live scanner, paper trading, backtests) needed to change —
the duration is inferred from the data already passed in. Verified on the same ~7.5-week
real-data window: EUR/USD went from 0 to 8 setups, Gold from 0 to 3, both well within the
guide's expected order of magnitude for a single-reference sequential engine over that span.

## Bug fix: TP1 could land behind entry (2026-08-06)

After the window-anchor fix started producing real live setups, a user manually checking one
found its stop and take-profit "conflicting." Root cause: `risk.compute_stop_and_targets`
sets TP1 to `reference.equilibrium` — a price fixed the moment the HTF reference candle
formed — while `entry.calculate_entry_zone` computes entry from the LTF structure-shift's FVG,
confirmed much later. Nothing cross-checked the two: if price ran past equilibrium during the
gap between reference formation and LTF shift confirmation (as happened on a real 2026-07-27
EUR/USD setup: entry 1.13985 vs. TP1 1.13847), the resulting "take profit" sat behind the
entry — an order no trader could place, since it's already a loss relative to entry.

Fix: `CRTEngine.build_candidate_setup` now checks TP1 is still ahead of the computed entry
(above for LONG, below for SHORT) before returning a setup, voiding as `"TP1_BEHIND_ENTRY"`
otherwise (not one of the guide's I-1..I-4 — this is a level-consistency check on this
module's own output, not a guide-defined invalidation rule). Verified against real data: the
one affected EUR/USD setup (2026-07-27) is now correctly voided; the two other live setups
from the same window (2026-07-29, 2026-08-02), where TP1 was already correctly ahead of
entry, are unaffected.

## Setup messages show $ P&L per outcome (2026-08-06)

Following the TP1 fix above, a request to "guarantee" a win rate and size for
account-doubling was declined — no real trading system can guarantee a win rate, and sizing
for a double-or-nothing outcome is gambling, not risk management (see the README's position
on this if that reasoning needs to be re-derived). What *is* legitimate and now shipped:
`risk.project_pnl_range` computes the dollar P&L at stop/TP1/TP2 for a given account size,
sized across the setup's graded Tier's min-max risk-per-trade range (Section 7.3) — e.g. "SL
-$0.50 to -$1.00 | TP1 +$0.15 to +$0.31". This is pure position-sizing arithmetic (the same
R-multiple math `paper_trading/outcome.py` already uses), not a probability or a forecast —
`format_setup_message` labels it explicitly as "what each outcome is worth if it happens, not
a prediction of which one will," and a VOID grade gets no projection at all rather than a
misleading one. `live_scan.ACCOUNT_SIZE_USD` (default $100) is a display assumption only —
this project places no real orders, so there is no connected account balance to read.

## Credential handling

Per this assistant's operating rules, API keys and webhook URLs are never entered into any
file, config, or secret store by the assistant itself — the user populated their local
`.env` and the GitHub repository secrets themselves. The assistant only ever *reads* already
-populated environment variables to run tests/verification, and tells the user the exact
secret names and `gh secret set` commands to run on their own machine.
