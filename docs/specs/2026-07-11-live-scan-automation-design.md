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

## Credential handling

Per this assistant's operating rules, API keys and webhook URLs are never entered into any
file, config, or secret store by the assistant itself — the user populated their local
`.env` and the GitHub repository secrets themselves. The assistant only ever *reads* already
-populated environment variables to run tests/verification, and tells the user the exact
secret names and `gh secret set` commands to run on their own machine.
