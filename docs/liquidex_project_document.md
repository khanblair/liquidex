# Project Liquidex

## An AI-Driven Agent for Refining and Executing Candle Range Theory (CRT)

**Document type:** Project Charter & Technical Blueprint
**Version:** 1.0
**Date:** July 10, 2026

> **Disclaimer:** This document describes a software/research project, not financial advice. Trading leveraged instruments carries substantial risk of loss. Nothing here guarantees profitability, and any AI component described is a decision-support and research tool, not an autonomous guarantee of edge.

---

## Table of Contents

1. Vision & Mission
2. Project Scope
3. System Architecture
4. Core Components
5. The Role of DeepSeek in Liquidex
6. Data Requirements & Sources
7. The "Perfection Loop" — How Liquidex Improves the Strategy Over Time
8. Development Roadmap
9. Technology Stack
10. Risk, Compliance & Vendor Considerations
11. Success Metrics (KPIs)
12. Sample DeepSeek Prompt Templates
13. Reference API Integration Pattern
14. Appendix: Glossary

---

## 1. Vision & Mission

**Vision:** Liquidex is an AI research and execution agent purpose-built to formalize, stress-test, and continuously refine the Candle Range Theory (CRT) trading framework — turning a discretionary price-action model into a disciplined, data-backed, self-critiquing system.

**Mission statement:** Liquidex does not exist to "predict the market." It exists to remove human inconsistency from a well-defined rule set, grade every setup objectively, and use an AI reasoning layer (DeepSeek) to find the specific conditions under which CRT works best — and, just as importantly, the conditions under which it should not be traded at all.

**Design philosophy:**
- **Rules first, AI second.** The CRT state machine (range validation → sweep → trap confirmation → LTF shift → entry) is the deterministic backbone. DeepSeek is layered on top to reason about *ambiguous, contextual* judgment calls — not to replace the mechanical rules.
- **Falsifiability.** Every claim Liquidex makes about "what works" must be backed by a logged, backtested, or forward-tested sample — never vibes.
- **Continuous self-critique.** The system is explicitly designed to argue with its own past decisions and revise its own confluence weightings.

---

## 2. Project Scope

**In scope (v1):**
- Codified CRT rule engine (reference range validation, sweep detection, trap verification, LTF MSS/BOS detection, entry zone calculation).
- Historical backtesting harness across multiple timeframes and instruments.
- DeepSeek-powered setup grading, journaling, and post-trade/post-backtest analysis.
- A structured feedback loop that adjusts confluence weightings and killzone filters based on accumulated performance data.
- Paper-trading / simulation mode.

**Out of scope (v1):**
- Live discretionary order execution without human confirmation (a human-in-the-loop approval step is required before any real capital is risked).
- Multi-strategy portfolio management (Liquidex is CRT-specific for now).
- Regulatory/broker-specific compliance automation (handled separately per jurisdiction).

**Explicitly not a goal:** building a "black box" that trades unsupervised. Liquidex's AI layer is a reasoning and grading assistant embedded inside a transparent, auditable rule engine — every decision must be traceable back to a specific rule or a specific DeepSeek-generated rationale.

---

## 3. System Architecture

```
                         +---------------------------+
                         |     MARKET DATA FEED      |
                         |  (HTF + LTF OHLCV, ticks) |
                         +-------------+-------------+
                                       |
                                       v
                         +---------------------------+
                         |     CRT RULE ENGINE        |
                         | (deterministic state       |
                         |  machine — Sections 3-9 of |
                         |  the CRT reference guide)  |
                         +-------------+-------------+
                                       |
                     Candidate setup emitted (raw, unscored)
                                       |
                                       v
                         +---------------------------+
                         |   DEEPSEEK REASONING       |
                         |   LAYER ("The Analyst")    |
                         |  - Confluence scoring       |
                         |  - Narrative/context check  |
                         |  - Setup grade (A/B/C/void) |
                         +-------------+-------------+
                                       |
                          Graded, annotated setup
                                       |
                        +--------------+--------------+
                        |                             |
                        v                             v
             +----------------------+      +-----------------------+
             |  BACKTEST / SIM      |      |  HUMAN APPROVAL GATE   |
             |  ENGINE              |      |  (paper or live mode)  |
             +----------+-----------+      +-----------+-----------+
                        |                              |
                        v                              v
             +----------------------------------------------------+
             |         JOURNAL & PERFORMANCE DATABASE               |
             |  (every setup, grade, outcome, MAE, R:R, rationale)  |
             +----------------------------+-------------------------+
                                          |
                                          v
                         +---------------------------+
                         |  DEEPSEEK REFLECTION LAYER  |
                         |  ("The Reviewer")          |
                         |  - Pattern mining over the  |
                         |    journal                  |
                         |  - Weight/filter proposals   |
                         +-------------+-------------+
                                       |
                          Proposed rule/weight changes
                                       |
                                       v
                         +---------------------------+
                         |   HUMAN REVIEW & VERSIONED |
                         |   RULESET UPDATE            |
                         +---------------------------+
                                (loop back to Rule Engine)
```

**Key architectural principle:** the loop is closed but never fully autonomous. DeepSeek proposes; the rule engine and a human reviewer dispose. This keeps the system auditable and prevents silent strategy drift.

---

## 4. Core Components

### 4.1 Market Data Feed
Ingests HTF candles (H4/H1/M30) and LTF candles (M15/M5/M1) plus, where available, order-flow/volume-delta data for the sweep-vs-expansion filter described in the CRT guide (Section 9.1). Must support both live streaming (for paper/live mode) and bulk historical pulls (for backtesting).

### 4.2 CRT Rule Engine
The deterministic core — implements the five-state machine (Range Init → Sweep → Trap Verification → LTF Shift → Entry Mitigation) and the hard invalidation rules (I-1 through I-4) exactly as codified. This component **never uses an LLM** — it is pure, testable, versioned code. This separation matters: it means every graded setup can be traced to an unambiguous mechanical trigger, with DeepSeek's contribution isolated to the scoring/reasoning layer on top.

### 4.3 DeepSeek Reasoning Layer ("The Analyst")
Consumes a raw candidate setup (structured JSON: reference range coordinates, sweep details, LTF structure, instrument, session, macro context) and produces:
- A **confluence score** across the factors in the CRT guide's grading table (POI quality, HTF trend alignment, named liquidity pool, killzone timing, LTF displacement quality, SMT divergence if available).
- A **setup grade** (Tier A / B / C / Void) with a structured rationale.
- A **plain-language narrative** explaining *why* — for the human journal and for the reflection layer to mine later.

This is the component that handles judgment calls the mechanical rule engine can't: e.g., "is this HTF POI actually significant, or just a random swing point," or "does the macro narrative support this direction."

### 4.4 Backtest & Simulation Engine
Replays historical data through the Rule Engine + DeepSeek layer to produce a distribution of graded setups and outcomes. Must support:
- Walk-forward testing (not just in-sample optimization).
- Per-timeframe, per-session, per-instrument breakdowns.
- Slippage and spread modeling at the sweep-wick extreme specifically (fills there are typically worse than mid-range).

### 4.5 Risk & Execution Module
Applies the position-sizing tiers from the CRT guide (1.0–2.0% Tier A, 0.5% Tier B, 0.25%/skip Tier C) and manages stop/target placement. In live or paper mode, orders route through a **human approval gate** by default — Liquidex proposes, the trader confirms.

### 4.6 Journal & Performance Database
Every setup — taken or not — is logged with its full context, DeepSeek's grade and rationale, and (for taken/simulated trades) MAE, time-to-target, slippage, and R:R outcome. This is the raw material for the reflection loop.

### 4.7 DeepSeek Reflection Layer ("The Reviewer")
Periodically (e.g., every 25–50 logged trades) mines the journal to answer questions like:
- Which confluence factors actually correlated with win rate in this sample, versus which were assumed important but didn't matter?
- Which killzone/timeframe/instrument combination is underperforming and should be deprioritized?
- Are Tier-A setups actually outperforming Tier-B, or is the grading rubric miscalibrated?

Output is a **proposed ruleset diff** (e.g., "reduce weight of SMT divergence; increase ATR threshold for M30 references from 0.8x to 1.0x based on the last 60 trades") — never a silent, automatic change. A human reviews and approves before the versioned ruleset updates.

---

## 5. The Role of DeepSeek in Liquidex

DeepSeek is used specifically because the reasoning tasks above are (a) high-volume, (b) require consistent structured output, and (c) don't require frontier-model reasoning depth for every call — making DeepSeek's cost profile a good fit for an agent that grades many setups per day and re-reasons over a growing journal.

### 5.1 Model Selection Strategy

DeepSeek's lineup has moved fast; as of this document, the practical choices are:

| Task | Recommended Model | Why |
| :--- | :--- | :--- |
| Real-time setup grading (structured JSON output, moderate complexity) | **DeepSeek V4 / V3.2 ("chat" / non-thinking mode)** | Fast, cheap, sufficient for applying a defined rubric to structured inputs |
| Deep reflection-loop analysis over large trade journals, weight re-calibration proposals | **DeepSeek R1 (or V4's "thinking" mode)** | Chain-of-thought reasoning materially helps with multi-step statistical/pattern reasoning across a large log |
| High-stakes pre-live-deployment ruleset review | **R1 / thinking mode**, with human sign-off required regardless | The cost of a wrong call here is much higher than the token cost difference |

**Important near-term note:** DeepSeek has announced that the legacy `deepseek-chat` and `deepseek-reasoner` model identifiers are being deprecated on **2026-07-24**, folded into the non-thinking and thinking modes of `deepseek-v4-flash` respectively. Liquidex's API integration should target the new model identifiers directly rather than the legacy aliases, since the deprecation date is imminent relative to this document.

### 5.2 Why Not Let DeepSeek Run the Whole Strategy?
Two reasons this design deliberately keeps DeepSeek *out* of the mechanical trigger logic:
1. **Determinism and auditability.** "Did the candle close back inside the range" is a fact, not a judgment call. Routing it through an LLM adds cost, latency, and a (small but real) hallucination risk for zero benefit.
2. **Cost efficiency.** Running every single candle through an LLM call would be wasteful. The rule engine cheaply filters 99% of market noise; DeepSeek is only invoked on the rare candidate setups that already pass mechanical validation.

### 5.3 Structured Output Requirement
All DeepSeek calls in Liquidex should use strict JSON-mode / structured output (via prompt instruction and schema validation on the response) so that grades and rationales can be programmatically stored, diffed, and mined later — never free-form prose that has to be re-parsed.

---

## 6. Data Requirements & Sources

| Data Type | Purpose | Notes |
| :--- | :--- | :--- |
| OHLCV, H4/H1/M30 | Reference range construction | Needs clean, gap-free historical data for backtesting |
| OHLCV, M15/M5/M1 | LTF structure shift detection | Higher volume; consider storage/compression strategy |
| Session/calendar data | Killzone filtering, news-blackout rule (±15 min) | Economic calendar feed (FOMC, NFP, CPI, etc.) |
| Volume delta / order flow (optional) | Sweep-vs-expansion divergence filter | Not all brokers/data vendors provide this; treat as an enhancement, not a dependency |
| Correlated-pair data | SMT divergence confluence factor | e.g., EURUSD vs. GBPUSD for FX; index vs. related futures |

---

## 7. The "Perfection Loop" — How Liquidex Improves the Strategy Over Time

"Perfecting" CRT does not mean discovering a fixed, final rule set — it means running a disciplined empirical loop:

1. **Log everything.** Every candidate setup, taken or skipped, graded or void, goes into the journal with full context.
2. **Grade consistently.** DeepSeek's Analyst layer applies the same rubric every time, removing the human tendency to see confluence only in hindsight ("I would have taken that one").
3. **Accumulate a sample.** No conclusions are drawn below a meaningful sample size (target: 100+ trades per timeframe/instrument bucket before adjusting weights).
4. **Reflect.** DeepSeek's Reviewer layer mines the journal for what actually correlated with outcome — explicitly checking for factors that seemed important in the original framework but underperform in this specific data (e.g., maybe SMT divergence matters far less on Gold than on FX majors).
5. **Propose, don't auto-apply.** Every proposed change is a versioned diff with supporting statistics, reviewed by a human before being merged into the live ruleset.
6. **Re-test.** Any ruleset change is walk-forward tested on out-of-sample data before being trusted in paper or live mode.
7. **Repeat.** The loop never "finishes" — markets, instruments, and volatility regimes change, and the ruleset should be expected to drift and require re-tuning.

This loop is the actual point of building an AI agent around CRT: not to have DeepSeek "know" the market, but to have a tireless, consistent, well-documented process for finding out which parts of the framework earn their place and which are dead weight.

---

## 8. Development Roadmap

**Phase 0 — Foundations (Weeks 1–2)**
- Stand up data ingestion for at least one instrument class (start with 1–2 FX majors).
- Implement the CRT Rule Engine as pure, unit-tested code (no AI yet). Validate against manually-identified historical setups.

**Phase 1 — Backtesting Harness (Weeks 3–5)**
- Build the historical replay engine.
- Run the Rule Engine alone (no DeepSeek) across a multi-year sample to establish a raw baseline (setup frequency, blind win rate before any AI grading).

**Phase 2 — DeepSeek Analyst Integration (Weeks 6–8)**
- Define the structured JSON schema for candidate setups and for graded outputs.
- Integrate DeepSeek V4/V3.2 for setup grading.
- Re-run the backtest with grading applied; compare Tier A/B/C performance against the ungraded baseline to check whether grading actually adds predictive value.

**Phase 3 — Journal & Reflection Loop (Weeks 9–11)**
- Build the journal database and the DeepSeek Reviewer prompts.
- Run the first reflection cycle after ~100 backtested trades; produce the first ruleset diff proposal.

**Phase 4 — Paper Trading (Weeks 12–16)**
- Deploy in simulated live mode with a human approval gate.
- Validate that live-market grading and journal quality match backtest expectations (watch for regime differences).

**Phase 5 — Controlled Live Deployment (Week 17+)**
- Small, defined risk allocation only.
- Continue the reflection loop on live data; treat every live trade as additional journal evidence.

---

## 9. Technology Stack (Suggested)

| Layer | Suggested Tooling |
| :--- | :--- |
| Data ingestion | Broker/data-vendor API (e.g., OANDA, Polygon, a MetaTrader bridge), stored in a time-series DB (e.g., TimescaleDB, InfluxDB) |
| Rule engine | Python (pandas/numpy for vectorized OHLCV logic), fully unit-tested |
| AI reasoning layer | DeepSeek API (OpenAI-compatible SDK, pointed at DeepSeek's base URL) |
| Backtesting | Custom event-driven backtester or an existing framework (e.g., backtrader, vectorbt) adapted to the CRT state machine |
| Journal/performance DB | PostgreSQL (structured, queryable, supports the reflection loop's analytical queries) |
| Orchestration | A simple scheduler/worker setup (e.g., cron + queue, or Airflow if scale demands it) |
| Human approval interface | Lightweight dashboard (e.g., a small internal web app) showing pending graded setups awaiting confirmation |

---

## 10. Risk, Compliance & Vendor Considerations

- **DeepSeek is a China-based provider.** For most individual/independent trading use this is a non-issue, but be aware that the direct API does not carry Western compliance certifications (e.g., SOC2/HIPAA-equivalent guarantees) — relevant mainly if Liquidex ever handles third-party client funds or sensitive personal data, not for a personal research/trading tool.
- **API reliability.** Third-party inference providers (e.g., OpenRouter, Fireworks, Together AI) can be used as fallback routing if the direct DeepSeek API experiences degraded performance during high-demand periods — worth building in a provider-fallback pattern for anything running unattended.
- **No strategy guarantee.** CRT's historical logic (liquidity engineering, stop hunts) is a reasonable market-microstructure narrative, but it is not a guaranteed edge. The entire point of Sections 7 and the perfection loop is to let the data — not the narrative — decide what's kept.
- **Human-in-the-loop for capital risk.** Maintain the approval gate for any live capital deployment for as long as the system's live track record is thin.
- **Regulatory note.** If Liquidex is ever extended toward managing funds for others, this moves from a personal tool into regulated financial-services territory — that's a materially different (and jurisdiction-specific) undertaking; consult a professional before going there.

---

## 11. Success Metrics (KPIs)

| Metric | Target / Purpose |
| :--- | :--- |
| Sample size per bucket | ≥100 trades before trusting bucket-level conclusions |
| Grading value-add | Tier A win rate meaningfully > Tier C / ungraded baseline (else grading isn't adding value) |
| MAE consistency | Track drift over time; large MAE increases signal entry-timing degradation |
| Reflection-loop cadence | One reviewed ruleset proposal per 25–50 trades |
| Rule violation rate | % of live/paper trades that deviated from the checklist — target trending toward zero |
| Cost per graded setup | Track DeepSeek token spend per setup graded; confirm it stays trivial relative to any P&L it influences |

---

## 12. Sample DeepSeek Prompt Templates

### 12.1 Setup Grading Prompt (Analyst Layer)

```
System: You are the Analyst component of Liquidex, a systematic trading
agent implementing Candle Range Theory (CRT). You do not decide whether
a setup is mechanically valid — that has already been confirmed by the
rule engine. Your job is ONLY to score confluence quality and macro
context, and return strict JSON matching the provided schema. Do not
include any text outside the JSON object.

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
  "rationale": "string, 2-4 sentences, plain language"
}

User: Here is the candidate setup context: {structured_setup_json}
Grade this setup per the CRT confluence framework.
```

### 12.2 Reflection Prompt (Reviewer Layer)

```
System: You are the Reviewer component of Liquidex. You will be given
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
    {"parameter": "string", "current_value": "string", "proposed_value": "string", "justification": "string"}
  ],
  "flags_for_human_review": ["string"]
}

User: Trade journal export: {journal_export_json}
```

---

## 13. Reference API Integration Pattern

DeepSeek's API is OpenAI-SDK-compatible, which simplifies integration:

```python
from openai import OpenAI

client = OpenAI(
    api_key="YOUR_DEEPSEEK_API_KEY",
    base_url="https://api.deepseek.com"
)

def grade_setup(setup_json: dict) -> dict:
    response = client.chat.completions.create(
        model="deepseek-v4-flash",  # non-thinking mode for fast grading
        messages=[
            {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
            {"role": "user", "content": f"Setup context: {setup_json}"}
        ],
        response_format={"type": "json_object"},
        temperature=0.2,
    )
    return response.choices[0].message.content  # parse as JSON, validate against schema

def reflect_on_journal(journal_export: dict) -> dict:
    response = client.chat.completions.create(
        model="deepseek-v4-flash",  # thinking mode for deeper multi-trade analysis
        messages=[
            {"role": "system", "content": REVIEWER_SYSTEM_PROMPT},
            {"role": "user", "content": f"Journal export: {journal_export}"}
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
    )
    return response.choices[0].message.content
```

**Practical notes:**
- Use `temperature` near 0 for grading/reflection tasks — you want consistency, not creative variance.
- Validate every response against the JSON schema before writing to the database; treat malformed output as a failed call and retry, don't silently accept partial data.
- Use context caching where the system prompt is large and repeated across many calls — this materially reduces cost at volume.
- Confirm the exact current model identifier at `api-docs.deepseek.com` before deployment, given how frequently DeepSeek has revised its model lineup.

---

## 14. Appendix: Glossary

See the companion document, *Candle Range Theory: The Complete Systematic Execution Framework*, Section 13, for the full CRT terminology glossary (AMD, BOS, EQ, FVG, MSS, OB, OTE, POI, etc.). Liquidex-specific terms:

| Term | Definition |
| :--- | :--- |
| **The Analyst** | The DeepSeek reasoning layer that grades individual candidate setups in real time |
| **The Reviewer** | The DeepSeek reasoning layer that mines the trade journal periodically to propose ruleset changes |
| **Perfection Loop** | The full log → grade → accumulate → reflect → propose → review → re-test cycle described in Section 7 |
| **Approval Gate** | The mandatory human-confirmation step before any paper or live order is placed |
| **Ruleset Diff** | A versioned, reviewed proposal to change a specific parameter or weight in the rule engine or grading rubric |

---

*End of document. Liquidex succeeds not by being right about every setup, but by being consistently honest — in its logging, its grading, and its willingness to revise — about which setups were actually worth taking.*
