# Candle Range Theory (CRT): The Complete Systematic Execution Framework

## A Mechanical, Rules-Based Reference Guide for Liquidity-Driven Price Action Trading

> **Disclaimer:** This document is educational material describing a discretionary/systematic trading framework. It is not financial advice. No strategy guarantees profitability, and trading leveraged instruments carries substantial risk of loss. Backtest and forward-test on a demo account before deploying capital.

---

## Table of Contents

1. Core Philosophy & Market Model
2. Anatomy of the Reference Range
3. The Execution Sequence: Five-State Machine
4. Bullish vs. Bearish Setup Matrix
5. The Algorithmic Rule Checklist
6. Session Timing & Killzones
7. Risk Management & Target Allocation
8. Quantitative Implementation (Pseudo-code)
9. Edge Cases, Failure Modes & Advanced Nuances
10. Confluence Stacking & Setup Grading
11. Performance Journaling Protocols
12. Common Mistakes & FAQ
13. Glossary of Terms

---

## 1. Core Philosophy & Market Model

### 1.1 What CRT Actually Claims

Candle Range Theory (CRT) is a price action framework rooted in Smart Money Concepts (SMC) and ICT (Inner Circle Trader) methodology. Its central axiom:

**A single higher-timeframe (HTF) candle is not a static bar — it is a complete, self-contained trading range.**

Every HTF candle (H1, H4, Daily) contains, in miniature, the full Wyckoff market cycle:

| Wyckoff Phase | Candle Component | What Happens |
| :--- | :--- | :--- |
| **Accumulation** | Initial range / opening consolidation | Institutions build positions quietly within boundaries |
| **Manipulation** | The wick (sweep) | Price raids stops beyond the range to source counterparty liquidity |
| **Distribution** | The body (expansion) | Price expands aggressively toward the true target |

```
+-----------------------------------------------------------------------+
|                    THE HTF CANDLE AMD CYCLE                           |
+-----------------------------------------------------------------------+
|                                                                       |
|   High Wick  -->  [ MANIPULATION / THE SWEEP ]                        |
|                     * Sweeps buy stops, traps breakout buyers         |
|                     * Price closes back inside the range              |
|                                                                       |
|   Real Body  -->  [ DISTRIBUTION / EXPANSION ]                        |
|                     * Aggressive directional drive                    |
|                     * Targets the opposite liquidity pool             |
|                                                                       |
|   Low Wick   -->  [ ACCUMULATION / INITIAL RANGE ]                    |
|                     * Order-building phase                            |
|                     * Establishes the range boundaries                |
|                                                                       |
+-----------------------------------------------------------------------+
```

### 1.2 The Liquidity Engineering Premise

Why would this pattern repeat? The model rests on a market-microstructure argument:

1. **Institutions need counterparties.** A fund cannot buy billions at market without slippage. To fill large buy orders, it needs a large pool of *sell* orders (and vice versa).
2. **Retail behavior is predictable.** Retail traders cluster stop-losses just beyond obvious highs and lows, and they chase breakouts.
3. **Stop hunts manufacture liquidity.** Driving price briefly beyond a well-watched high or low triggers those stops and breakout entries — creating exactly the counterparty flow institutions need to fill positions in the *opposite* direction.
4. **The reversal reveals intent.** Once liquidity is absorbed, price snaps back inside the range and expands toward its true destination.

CRT is a template for identifying when such a "raid and reverse" has just occurred on a reference candle — and joining the reversal side rather than becoming the liquidity.

### 1.3 Fractal Application

The same AMD sequence appears on every timeframe. CRT exploits this fractality with a **multi-timeframe architecture**:

- **HTF (H4 / H1):** Defines the reference range and the setup.
- **LTF (M15 / M5 / M1):** Confirms and executes the entry with precision.

---

## 2. Anatomy of the Reference Range

### 2.1 Selecting the Reference Candle Timeframe

| Timeframe | Use Case | Character |
| :--- | :--- | :--- |
| **Daily (D1)** | Weekly swing bias, position framing | Slow, very high structural weight |
| **H4** | Swing trading and macro-intraday bias | Deep window of capital deployment |
| **H1** | The intraday workhorse | Best balance of relevance and setup frequency |
| **M30** | High-volatility windows only (NY open, CPI/NFP) | Fast, requires strict filtering |

### 2.2 Mapping the Range Mathematically

Once the reference candle closes, mark its absolute **High** and **Low**, then compute:

```
Equilibrium (EQ) = (Candle High + Candle Low) / 2

Premium Zone  = everything ABOVE EQ  -->  favor bearish setups / shorts
Discount Zone = everything BELOW EQ  -->  favor bullish setups / longs
```

```
+-------------------------------------------------------------+
|                 REFERENCE RANGE ZONING                      |
+-------------------------------------------------------------+
|  [Reference High] ----------------------------------------  |
|                                                             |
|  [Premium Zone]   --> sell zone; targets sit below          |
|                                                             |
|  [Equilibrium]    --------------- (0.5 line / TP1) -------  |
|                                                             |
|  [Discount Zone]  --> buy zone; targets sit above           |
|                                                             |
|  [Reference Low]  ----------------------------------------  |
+-------------------------------------------------------------+
```

### 2.3 Reference Candle Validation Rules

Not every candle qualifies. A valid reference range must satisfy ALL of the following:

1. **Structural Confluence (mandatory).** The candle's high or low must interact with a documented HTF Point of Interest (POI): an Order Block (OB), Breaker Block (BB), unmitigated Fair Value Gap (FVG), previous day/week high or low, or a major session high/low. A sweep in the middle of nowhere is noise.
2. **Range Expansion Threshold.** True range (High − Low) should be at least ~0.8× the 14-period ATR of that timeframe. Dojis and micro-candles indicate insufficient order engagement and are disqualified.
3. **Clean, Identifiable Extremes.** The candle should have distinct wicks. Full-body Marubozu candles signal runaway momentum, which contradicts the range-accumulation premise.
4. **Directional Context.** The setup you intend to take should align with where price sits in the *macro* premium/discount framework (e.g., hunt bullish CRTs when the HTF narrative is drawing price upward into buy-side liquidity).

---

## 3. The Execution Sequence: Five-State Machine

Treat execution as a deterministic state machine. If any state fails validation, the system resets to State 0. No exceptions, no improvisation.

```
+------------------+     +--------------------+     +-----------------------+
|     State 0:     | --> |      State 1:      | --> |       State 2:        |
|  Range Boundary  |     |  Liquidation Sweep |     |   Trap Verification   |
|  Initialization  |     |   (Stop Hunting)   |     | (HTF Close In-Range)  |
+------------------+     +--------------------+     +-----------------------+
                                                               |
                                                               v
+------------------+     +--------------------+     +-----------------------+
|   Distribution   | <-- |      State 4:      | <-- |       State 3:        |
|  (Take Profits)  |     | Entry Optimization |     |   LTF Market Shift    |
|                  |     |   & Mitigation     |     |      (MSS / BOS)      |
+------------------+     +--------------------+     +-----------------------+
```

### State 0 — Range Boundary Initialization

- A qualifying reference candle **closes**. Lock its absolute High and Low.
- Draw horizontal levels at High, Low, and Equilibrium (0.5).
- Note whether current price is in macro premium or discount to filter directional bias.
- Confirm the candle tapped a valid HTF POI (Rule 2.3-1). If not → stay in State 0.

### State 1 — The Liquidation Sweep (External Liquidity Raid)

- Price expands beyond ONE extreme of the reference range:
  - **Bullish bias:** price drives **below the Reference Low** — tripping sell-stops and baiting breakout shorts.
  - **Bearish bias:** price drives **above the Reference High** — tripping buy-stops and baiting breakout longs.
- The move should be **sharp and impulsive** — a sudden liquidity grab, not a slow grind.

### State 2 — Trap Verification (The Critical Filter)

This is the make-or-break condition that separates a manipulation trap from a genuine breakout:

- **Price must reverse and CLOSE back inside the reference range** on the timeframe being analyzed.
  - Bullish CRT: candle wicks below the Reference Low but **closes above it**.
  - Bearish CRT: candle wicks above the Reference High but **closes below it**.
- **If the candle closes outside the boundary → the setup is VOID.** The breakout is authenticated as real expansion. Delete levels, take no trade, return to State 0.

### State 3 — Lower-Timeframe Structural Confirmation

- Drop to the execution timeframe (M15 / M5 / M1).
- Wait for an aggressive **Market Structure Shift (MSS)** or **Break of Structure (BOS)** in the reversal direction.
- The shift must show **displacement** — wide-range, momentum candles that leave inefficiencies (FVGs) behind. A weak, choppy shift is a warning sign.

### State 4 — Entry Optimization & Mitigation

Do not chase the displacement leg. Wait for price to retrace and mitigate the newly created LTF structure. Valid entry triggers:

- The **0.5 (Consequent Encroachment)** of the LTF Fair Value Gap created by the displacement.
- The **OTE zone** (62%–79% Fibonacci retracement) of the displacement leg.
- The **open of the LTF Order Block / Breaker Block** that initiated the shift.

Place a limit order at the chosen level with the stop and targets defined in Section 7.

---

## 4. Bullish vs. Bearish Setup Matrix

| Phase | Bullish CRT | Bearish CRT |
| :--- | :--- | :--- |
| **Context** | Reference candle taps HTF bullish POI / support | Reference candle taps HTF bearish POI / resistance |
| **Liquidation** | Sweep of the Reference **Low** | Sweep of the Reference **High** |
| **Confirmation** | Close back **above** the Reference Low | Close back **below** the Reference High |
| **LTF Trigger** | Bullish MSS/BOS with displacement | Bearish MSS/BOS with displacement |
| **Entry** | LTF FVG / OB / OTE in discount of the leg | LTF FVG / OB / OTE in premium of the leg |
| **Stop Loss** | Just below the sweep wick low | Just above the sweep wick high |
| **TP1** | Equilibrium of the reference range | Equilibrium of the reference range |
| **TP2** | Untouched Reference **High** | Untouched Reference **Low** |

---

## 5. The Algorithmic Rule Checklist

Every rule must read **YES** before risk is deployed. Any NO → no trade.

**Setup Validity**
- [ ] Reference candle tapped a documented HTF POI
- [ ] Reference candle range ≥ 0.8 × ATR(14) of its timeframe
- [ ] Reference candle has clean wicks (not a Marubozu / doji)
- [ ] Sweep pierced exactly one extreme of the range, impulsively
- [ ] Candle closed back INSIDE the range after the sweep
- [ ] Setup direction aligns with (or is consciously graded against) HTF order flow

**Execution Validity**
- [ ] LTF MSS/BOS occurred with visible displacement
- [ ] Entry is at FVG 0.5 / OB open / OTE — not a market chase
- [ ] Setup is inside an authorized session killzone (Section 6)
- [ ] No top-tier news release within ±15 minutes of the entry window
- [ ] Risk on the trade ≤ predefined per-trade allocation

**Hard Invalidation Rules (kill the setup immediately if any occur)**
- **I-1:** The reference-timeframe candle **closes beyond** the boundary instead of wicking and closing inside.
- **I-2:** Price spends **more than 3 consecutive candles outside** the boundary during the sweep — that is sustained expansion, not manipulation.
- **I-3:** Price **re-tests the sweep-wick extreme** before the LTF structure shift completes.
- **I-4:** The setup forms **outside authorized session windows**.

---

## 6. Session Timing & Killzones

CRT setups require heavy volume to engineer manipulation. Restrict initiations to institutional liquidity windows:

| Session | EST Window | GMT Window | Best Instruments |
| :--- | :--- | :--- | :--- |
| **Asian Range Setup** | 18:00 – 21:00 | 22:00 – 01:00 | AUDUSD, NZDUSD, USDJPY |
| **London Open Killzone** | 02:00 – 05:00 | 06:00 – 09:00 | EURUSD, GBPUSD, USDCHF |
| **New York AM Killzone** | 08:00 – 11:00 | 12:00 – 15:00 | EURUSD, GBPUSD, USDCAD, Gold |
| **New York PM Killzone** | 13:00 – 15:00 | 17:00 – 19:00 | Indices (SPX, NAS100) |

**Highest-probability windows:**
- The **Asian-range-into-London-open transition** — London frequently sweeps the Asian session high/low first, then reverses (a textbook CRT on the H1).
- The **London/NY overlap (08:00–11:00 EST)** — deepest liquidity of the day; manipulations are cleanest and distributions most decisive.

**Timing confluence bonus:** Sweeps that occur precisely at HTF candle opens (e.g., the open of a new H4 candle at 01:00, 05:00, 09:00 EST) carry extra weight, since new-candle opens are where the next AMD cycle begins.

---

## 7. Risk Management & Target Allocation

### 7.1 Stop Loss

- **Bullish:** 2–3 pips (plus typical spread) **below the sweep wick low**.
- **Bearish:** 2–3 pips (plus spread) **above the sweep wick high**.
- Logic: if the wick extreme is violated, the manipulation thesis is dead — there is nothing to wait for.

### 7.2 Take Profit Hierarchy

| Target | Level | Action |
| :--- | :--- | :--- |
| **TP1** | Equilibrium (0.5) of the reference range | Close ~50% of position; move stop to breakeven |
| **TP2** | Opposite extreme of the reference range | Close the majority of the remainder |
| **TP3** | Next HTF liquidity pool / unmitigated HTF OB beyond the range | Runner only, pro-trend setups only |

### 7.3 Position Sizing by Setup Grade

| Grade | Conditions | Risk |
| :--- | :--- | :--- |
| **Tier A (pro-trend)** | HTF trend aligned + HTF POI + killzone + clean sweep | 1.0% – 2.0% |
| **Tier B (neutral)** | Most conditions met, minor confluence missing | 0.5% |
| **Tier C (counter-trend)** | Against HTF order flow | 0.25% max — or skip; exit fully at TP1 |

**Counter-trend rule:** never hold a counter-trend CRT to TP2. The macro trend statistically resumes from the range midpoint; take the full exit at Equilibrium.

---

## 8. Quantitative Implementation (Pseudo-code)

For traders automating or backtesting CRT in Python, MQL5, or Pine Script:

```python
# Candle Range Theory — Setup Detection Engine
# Multi-timeframe intraday architecture

import dataclasses
from datetime import datetime
from typing import Optional, Tuple

@dataclasses.dataclass
class Candle:
    open_time: datetime
    open_p: float
    high_p: float
    low_p: float
    close_p: float
    volume: float

@dataclasses.dataclass
class ReferenceRange:
    high_boundary: float
    low_boundary: float
    equilibrium: float
    is_valid: bool

class CRTEngine:
    def __init__(self, atr_period: int = 14, atr_multiplier: float = 0.8,
                 max_body_ratio: float = 0.85):
        self.atr_period = atr_period
        self.atr_multiplier = atr_multiplier
        self.max_body_ratio = max_body_ratio  # Marubozu filter

    def calculate_atr(self, history: list[Candle]) -> float:
        """Standard 14-period Average True Range."""
        trs = []
        for prev, cur in zip(history[:-1], history[1:]):
            tr = max(cur.high_p - cur.low_p,
                     abs(cur.high_p - prev.close_p),
                     abs(cur.low_p - prev.close_p))
            trs.append(tr)
        return sum(trs[-self.atr_period:]) / self.atr_period

    def validate_reference(self, candle: Candle,
                           history: list[Candle]) -> ReferenceRange:
        atr = self.calculate_atr(history)
        rng = candle.high_p - candle.low_p

        # Rule 1: range expansion threshold
        if rng < atr * self.atr_multiplier:
            return ReferenceRange(0, 0, 0, False)

        # Rule 2: reject Marubozu / shaved candles
        body = abs(candle.close_p - candle.open_p)
        if rng > 0 and (body / rng) > self.max_body_ratio:
            return ReferenceRange(0, 0, 0, False)

        eq = (candle.high_p + candle.low_p) / 2.0
        return ReferenceRange(candle.high_p, candle.low_p, eq, True)

    def classify_state(self, candle: Candle, ref: ReferenceRange) -> str:
        if not ref.is_valid:
            return "STATE_0_RESET"

        # Bullish manipulation check
        if candle.low_p < ref.low_boundary:
            if candle.close_p > ref.low_boundary:
                return "BULLISH_TRAP_CONFIRMED_SEEK_LTF_LONG"
            return "BREAKOUT_SUSPECTED_VOID"

        # Bearish manipulation check
        if candle.high_p > ref.high_boundary:
            if candle.close_p < ref.high_boundary:
                return "BEARISH_TRAP_CONFIRMED_SEEK_LTF_SHORT"
            return "BREAKOUT_SUSPECTED_VOID"

        return "MONITORING_CONSOLIDATION"

    def build_trade(self, bias: str, sweep_extreme: float,
                    ref: ReferenceRange, entry: float,
                    buffer_pips: float) -> Tuple[float, float, float]:
        """Returns (stop_loss, tp1, tp2)."""
        if bias == "LONG":
            sl = sweep_extreme - buffer_pips
            return sl, ref.equilibrium, ref.high_boundary
        else:
            sl = sweep_extreme + buffer_pips
            return sl, ref.equilibrium, ref.low_boundary
```

**Backtesting notes:**
- Test each reference timeframe (H4 / H1 / M30) as a separate strategy variant — win rates differ meaningfully.
- Enforce the killzone filter in code; unfiltered 24-hour CRT signals degrade sharply.
- Model realistic spread and slippage at the sweep wick — fills near wick extremes are frequently worse than mid-range fills.

---

## 9. Edge Cases, Failure Modes & Advanced Nuances

### 9.1 True Sweep vs. Sustained Expansion

The number-one failure mode: mistaking a genuine breakout for a manipulation sweep.

```
+------------------------------------------------------------------------+
|              DIFFERENTIATING SWEEPS FROM EXPANSIONS                    |
+------------------------------------------------------------------------+
|  [TRUE SWEEP]                                                          |
|  Breaks boundary --> rejects fast --> volume spikes, but cumulative    |
|                                       delta DIVERGES (no follow-through)|
|                                                                        |
|  [RUNAWAY EXPANSION — VOID]                                            |
|  Breaks boundary --> CLOSES outside --> delta accelerates with         |
|                                          sustained directional momentum |
+------------------------------------------------------------------------+
```

If your platform provides order-flow data, watch **cumulative volume delta**: a sweep prints high volume with divergence; a real breakout prints accelerating delta in the breakout direction. Without delta data, rely strictly on the close-back-inside rule plus the 3-candle rule (I-2).

### 9.2 Consecutive Sweeps (Double Purge)

Occasionally price sweeps a boundary, closes back inside, then sweeps the *same* boundary again slightly deeper before reversing. Treatment:
- The second sweep is often the higher-quality one (deeper liquidity purge).
- Re-anchor the stop below/above the **second** wick extreme.
- If a *third* sweep occurs, the model is failing — stand down (this behaves like absorption/accumulation for a real breakout).

### 9.3 Inside Candles After the Sweep

If the candle following trap confirmation is a small inside bar, the setup remains live — this is often LTF re-accumulation. The setup dies only on rules I-1 through I-4.

### 9.4 Macroeconomic News Overrides

- **The 15-Minute Rule:** if a top-tier release (FOMC, NFP, CPI) lands within 15 minutes of your entry window, cancel all pending orders.
- **Post-news CRTs:** after volatility settles, a news spike that swept a major HTF pool and closed back inside an older range often produces an exceptionally clean delayed CRT. Wait for readable structure before engaging.

### 9.5 Instrument-Specific Behavior

- **FX majors:** cleanest CRT behavior during London and NY killzones.
- **Gold (XAUUSD):** produces deep, violent sweep wicks — widen the SL buffer and reduce size.
- **Indices:** favor the NY sessions; overnight ranges (Globex) act as natural reference ranges for the cash open.
- **Crypto:** 24/7 markets dilute the session logic; anchor to the daily open and traditional-market session times, and expect noisier boundaries.

---

## 10. Confluence Stacking & Setup Grading

Score each setup before entry. The more boxes ticked, the higher the tier (Section 7.3):

| Confluence Factor | Weight |
| :--- | :--- |
| Sweep occurs at an HTF POI (OB / FVG / BB) | Essential |
| HTF order-flow (trend) alignment | High |
| Sweep takes a *named* pool (PDH/PDL, session high/low, equal highs/lows) | High |
| Inside a killzone, ideally at an HTF candle open | High |
| LTF displacement leaves a clean FVG | Medium |
| SMT / correlated-pair divergence at the sweep (e.g., EURUSD vs GBPUSD) | Medium |
| Reference range in macro discount (for longs) / premium (for shorts) | Medium |

**Anti-pattern:** taking every wick beyond every H1 candle. Without POI + narrative + timing, a sweep is just volatility — and you are the liquidity.

---

## 11. Performance Journaling Protocols

Track these per trade over a minimum 100-trade sample:

1. **Reference candle attribution** — H4 vs H1 vs M30 origin; compare win rates per timeframe.
2. **Killzone attribution** — which session produced the trade.
3. **Setup grade (A/B/C)** — verify that graded risk allocation actually correlates with outcomes.
4. **Maximum Adverse Excursion (MAE)** — how far price ran against you before working. Consistently low MAE (< ~15% of stop size) means entries can be refined tighter for better R:R.
5. **Motive efficiency** — time from entry trigger to TP1. Quality CRTs distribute fast; chronic slow grinds suggest weak setup selection.
6. **Slippage variance** — planned vs. filled entry price, tracked per broker/liquidity provider.
7. **Rule violations** — every discretionary deviation from the checklist, and its P&L consequence. This is the fastest route to discovering whether your discipline or your system is the problem.

Review the journal every 25 trades. Prune the weakest killzone/timeframe combination; concentrate risk in the strongest.

---

## 12. Common Mistakes & FAQ

**"I keep getting stopped out right at the wick extreme."**
Your entries are too early (chasing the MSS instead of waiting for mitigation) or your buffer is too tight for the instrument's spread behavior. Enter at the FVG 0.5 / OTE, not at market on the structure break.

**"The setup confirmed but price just chopped sideways."**
Check narrative. A sweep without a draw on liquidity (a clear HTF target on the other side) has no fuel. Also check the calendar — pre-news markets flatline.

**"Can I trade CRT on the 5-minute reference candle?"**
The mechanics are fractal, so technically yes — but noise dominates below M30 and spread eats the R:R. The framework is designed around H1/H4 references with LTF execution.

**"Do I need order-flow / delta data?"**
No. The close-back-inside rule plus the invalidation checklist is the self-contained retail version. Delta is an optional enhancement filter.

**"How many setups per day should I expect?"**
On a single pair with H1 references and strict killzone filtering: roughly 0–2 valid setups per day. If you are finding five, your filters are too loose.

---

## 13. Glossary of Terms

| Term | Definition |
| :--- | :--- |
| **AMD** | Accumulation, Manipulation, Distribution — the Wyckoff-derived cycle |
| **BOS** | Break of Structure — price violating a prior swing point in trend direction |
| **CRT** | Candle Range Theory |
| **EQ** | Equilibrium — the 50% midpoint of a range |
| **FVG** | Fair Value Gap — a 3-candle price inefficiency (imbalance) |
| **HTF / LTF** | Higher / Lower Timeframe |
| **Killzone** | Session window of concentrated institutional volume |
| **MAE** | Maximum Adverse Excursion — worst drawdown a trade suffers before resolving |
| **Marubozu** | A candle with little to no wick (full body) |
| **MSS** | Market Structure Shift — the first structural break against the prior direction |
| **OB** | Order Block — the last opposing candle before a displacement move |
| **OTE** | Optimal Trade Entry — the 62%–79% retracement zone of a leg |
| **POI** | Point of Interest — any institutional reference level (OB, FVG, BB, etc.) |
| **Premium / Discount** | Price above / below a range's equilibrium |
| **SMT Divergence** | Smart Money Technique — divergence between correlated instruments at a sweep |
| **Sweep / Stop Hunt** | A brief violation of a high/low that triggers resting stop orders |

---

*End of document. Trade the checklist, journal everything, and let the sample size — not a single trade — judge the system.*
