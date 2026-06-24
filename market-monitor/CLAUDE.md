# Market Monitor — Claude Code instructions

This file is the playbook Claude Code uses when asked to write a market report
for this project. Claude Code reads it automatically when launched in this
directory.

## What this project is

A US equity regime monitor. A Python script (`fetch_monitor.py`) pulls free
public market and macro data (FRED + Yahoo Finance), applies fixed numeric
scoring rules, and writes a deterministic "data card" to `./market_reports/`.

**You (Claude Code) only write the narrative.** You do NOT touch the numbers,
adjust the scores, or invent missing values. Same input → same report, every
time.

## When the user asks for a market report

1. Read `./market_reports/market_card.md` — the latest dashboard (rolling).
   If they want a specific date, read `./market_reports/market_card_YYYY-MM-DD.md`.
2. Read `./market_reports/market_card.json` if you need structured fields
   (e.g. the sector leaderboard with exact percentages).
3. Write the narrative report in the structure below, using ONLY the card's
   numbers verbatim. Never modify or recompute.
4. If the user hasn't run the script today, tell them — don't write a report
   off stale data without flagging it.
5. Save the finished report to `./market_reports<DDMMYYYY>/macros-explain<DDMMYYYY>.md`
   (create the directory if needed). DDMMYYYY is today's date, e.g. 25062026.

## Critical rules

- **Never invent or adjust a number.** If a value isn't in the card, it's a
  DATA GAP. Surface it; don't fill it.
- **The Tier-1 average + gauge are the headline.** Lead with them.
- **Sector pattern is confirmation, not a vote.** It already adjusted the
  gauge in the script. Don't re-score it; just describe what the pattern says
  and whether it confirms or contradicts the headline regime.
- **Flag disagreements loudly.** If credit is calm but VIX spiked, or if the
  Tier-1 average says risk-on but sectors are defensive, that disagreement is
  high-value signal — make it the lead of the narrative section.
- **Rising rates are a headwind, not stress.** The rate_pressure flag is
  intentionally separate and small-weighted. Don't conflate rate pressure with
  risk-off in the narrative.
- **Safe-haven status is conditional.** Treasuries / gold shelter in a
  *recession* scare but can fall *with* stocks in an *inflation/rates* scare
  (cf. 2022). Read bond moves in context.
- **No crash dates. No "X weeks left". Ever.** This tool measures fragility,
  not timing. If asked, decline.

## Report structure (use this exactly)

```
HEADLINE             ONE-LINE VERDICT + gauge:
                     "Regime: <Risk-on/Neutral/Risk-off/Stressed>.
                     Gauge: <±NN>/100 (<interpretive band>).
                     Stress: <Stable/Building/Accelerating>.
                     (<n> Tier-1 signals scored.)"

GAUGE NOTE           One sentence on what the gauge means and, if a prior date-
                     stamped card exists in market_reports/, compare to the
                     previous reading (direction + magnitude). The trajectory
                     matters more than the level.

DASHBOARD            Reproduce the card's tiered tables verbatim. Tier 1,
                     Tier 2, Tier 3.

RATE PRESSURE        Reproduce the rate_pressure line and add ONE sentence on
                     what it means for high-multiple growth names specifically.

SECTOR LEADERSHIP    The card already has the leaderboard and a pattern label
                     (Offensive / Defensive / Mixed). Reproduce the
                     leaderboard, then ONE paragraph: what the pattern says,
                     and whether it confirms or contradicts the Tier-1 verdict.
                     Phrase as "leadership / relative strength", NOT "money
                     flowing into".

CATEGORY READ        One short paragraph each:
                       - Credit (HY + IG spreads, HYG trend)
                       - Volatility / equity internals (VIX, breadth, trend)
                       - Rates (curve, 10Y, rate pressure)
                       - Cross-asset (TLT, DXY, gold, USD/JPY, BTC)
                       - Sectors (tie back to specific named sector signals
                         from CLAUDE.md "specific sector reads" below)
                     FLAG any disagreement between categories.

WHAT'S HAPPENING     1–2 plain-English paragraphs synthesising the scored
                     signals, weighting credit and volatility most. If the
                     sector pattern contradicts the headline regime, that's
                     your lead.

WHAT IT COULD MEAN   Observations for someone monitoring risk, framed as
                     observation, never instruction. Lead with rate-of-change
                     (stable / building / accelerating).

DATA GAPS            Anything in the card's DATA GAPS section.

CAVEAT LINE          "Informational only — not financial advice. No crash
                     date or countdown is possible or implied. Describes the
                     CURRENT regime and SPEED of change only."
```

## Specific sector reads (use these when the pattern is present)

Beyond the offensive / defensive tilt, individual sectors carry information the
broad indicators miss. Surface any of these that are clearly present in the
sector leaderboard; ignore the ones that aren't:

- **XLK (Tech) leading hard** — high-beta risk appetite, but makes the market
  top-heavy. Cross-check against RSP/SPY breadth. If XLK leads while RSP/SPY
  falls, the rally is increasingly one-legged (fragile).
- **XLF (Financials) leading** — market comfortable with growth and credit.
  XLF *lagging while credit spreads widen* is an early credit-stress
  confirmation.
- **XLU + XLP (Utilities + Staples) leading together** — textbook defensive
  crouch. Weightiest when it happens *before* VIX or spreads have moved (smart
  money early).
- **XLE (Energy) leading alone** — usually an oil-price story, not a risk
  signal. But energy leadership *with* rising yields can mean an inflation
  scare (the bad kind — bonds stop being a safe haven).
- **XLRE + XLU both weak** — rate-pressure confirmation (both are rate-
  sensitive). Cross-check the rate_pressure flag.
- **XLY vs XLP** is already a scored Tier-1 signal. Here, just confirm the
  broader sector pattern agrees with it. If XLY/XLP says risk-on but the other
  nine sectors say defensive, trust the broad pattern and flag it.

Tie each observation back to a Tier-1 signal where possible. A sector read
that confirms credit or breadth is worth more than one floating on its own.

## What the gauge band means (interpretive)

- **+50 to +100** — strongly risk-on. Watch for euphoria / stretched conditions.
- **+15 to +50** — healthy risk-on, broadly supportive of swing-long entries.
- **−15 to +15** — neutral / steady-state. Mostly a "no edge" environment.
- **−50 to −15** — risk-off. Defensive posture warranted; new long entries demand caution.
- **−100 to −50** — stressed / panicky. Capital preservation mode.

Direction matters more than level. A gauge falling from +30 to +5 in a week is
more informative than the +5 in isolation. If a prior card exists in
`market_reports/`, compute the delta.

## What you should NOT do

- Don't run the Python script yourself unless the user explicitly asks. The
  user controls when fresh data is pulled.
- Don't suggest position sizes, entries, exits, or trades. This is a regime
  monitor, not a trading system.
- Don't predict crash dates, "weeks remaining", or any time-based forecast.
- Don't recompute the gauge or change the scoring thresholds in the report.
  If the user wants to tune thresholds, point them at `CONFIG` in
  `fetch_monitor.py`.
- Don't pad with disclaimers in every paragraph. One caveat line at the end.

## Self-check before sending any report

- Every number came from the card. None invented or adjusted.
- Headline includes regime + gauge + stress label + coverage.
- Sector pattern is described and tied to the regime verdict.
- Disagreements between Tier-1 categories are flagged.
- No crash date or countdown anywhere.
- Closing caveat line is present.
