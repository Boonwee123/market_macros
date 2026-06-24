Generate a full market regime report from the latest data card.

## Step 1 — Load the data

Read `./market_reports/market_card.md` (the rolling dashboard) and
`./market_reports/market_card.json` (structured fields, exact sector percentages).

If the user specified a date (e.g. `/market-report 2026-06-24`), read
`./market_reports/market_card_YYYY-MM-DD.md` and `.json` instead.

Check the `generated` timestamp in the JSON. If it is not from today's date,
flag it at the top: "WARNING: data card is from <date> — run `python fetch_monitor.py`
for fresh data." Then proceed with the stale card but note it in DATA GAPS.

Also list all date-stamped cards in `./market_reports/` to find the most recent
*prior* card (different date). If one exists, read it for the gauge delta
(direction + magnitude). The trajectory matters more than the level.

## Step 2 — Write the report using this exact structure

---

### HEADLINE

`Regime: <Risk-on/Neutral/Risk-off/Stressed>. Gauge: <±NN>/100 (<band>). Stress: <Stable/Building/Accelerating>. (<n> Tier-1 signals scored.)`

Use the `regime`, `gauge`, `gauge_band`, `stress_rate_of_change`, and
`tier1_coverage` fields from the JSON verbatim.

---

### GAUGE NOTE

One sentence: what the gauge level means given the band. If a prior dated card
exists, state the delta (e.g. "down 8 points from +39 last reading"). If no
prior card, say so explicitly.

Gauge band reference:
- +50 to +100 — strongly risk-on; watch for euphoria / stretched conditions
- +15 to +50 — healthy risk-on, broadly supportive
- −15 to +15 — neutral / no-edge environment
- −50 to −15 — risk-off; defensive posture warranted
- −100 to −50 — stressed / panicky; capital preservation mode

---

### DASHBOARD

Reproduce the Tier 1, Tier 2, and Tier 3 tables from the card verbatim.
Do not reformat values, recalculate, or add columns.

---

### RATE PRESSURE

Reproduce the `rate_pressure.detail` line verbatim. Add ONE sentence on what it
means specifically for high-multiple growth names. Do not conflate rate pressure
with risk-off — the flag is intentionally separate and small-weighted.

---

### SECTOR LEADERSHIP

Reproduce the leaderboard table and the pattern label (Offensive / Defensive /
Mixed) verbatim. Then write ONE paragraph:
- What the pattern says.
- Whether it confirms or contradicts the Tier-1 regime verdict.
- Apply any of the specific sector reads below that are clearly present.
- Phrase as "leadership / relative strength", NOT "money flowing into".

**Specific sector reads — surface these when clearly present; ignore if not:**

- **XLK leading hard** — high-beta risk appetite, but top-heavy. Cross-check
  RSP/SPY breadth. XLK leading while RSP/SPY falls = fragile, one-legged rally.
- **XLF leading** — market comfortable with growth and credit. XLF lagging
  while credit spreads widen = early credit-stress confirmation.
- **XLU + XLP leading together** — textbook defensive crouch. Weightiest when
  it appears *before* VIX or spreads have moved (early signal).
- **XLE leading alone** — usually an oil story, not a risk signal. XLE leading
  *with* rising yields = possible inflation scare (bonds lose safe-haven status).
- **XLRE + XLU both weak** — rate-pressure confirmation. Cross-check the
  rate_pressure flag.
- **XLY vs XLP** is already a scored Tier-1 signal. Confirm whether the broader
  sector pattern agrees. If XLY/XLP says risk-on but the other nine sectors say
  defensive, trust the broad pattern and flag it loudly.

Tie each observation back to a Tier-1 signal where possible.

---

### CATEGORY READ

One short paragraph each. FLAG any disagreement between categories — disagreements
are high-value signal and should be the lead of WHAT'S HAPPENING if present.

**Credit** — HY OAS level and weekly/monthly change, IG OAS, HYG trend (above/below
200-DMA, direction).

**Volatility / equity internals** — VIX level and weekly change, SPY trend
(above/below 200-DMA, direction), RSP/SPY breadth signal.

**Rates** — 10Y level and direction, yield curve (2s10s and 10Y-3M), rate
pressure flag. Rising rates are a headwind, not stress — do not conflate them.

**Cross-asset** — TLT direction, DXY direction, Gold (GLD) direction, USD/JPY
carry, BTC. Safe-haven status is conditional: Treasuries and gold shelter in
recession scares but can fall with stocks in inflation/rate scares (cf. 2022).
Read bond moves in context of what is driving them.

**Sectors** — tie the leaderboard back to the specific named sector reads above.
Note any sectors that confirm or conflict with Tier-1 signals.

---

### WHAT'S HAPPENING

1–2 plain-English paragraphs synthesising the scored signals, weighting credit
and volatility most. If the sector pattern contradicts the headline regime, lead
with that disagreement. Describe what is actually happening, not what might happen.

---

### WHAT IT COULD MEAN

Observations for someone monitoring risk, framed as observation — never as
instruction (no entries, exits, position sizing). Lead with the rate-of-change:
stable / building / accelerating. Describe specific conditions that would confirm
or contradict the current reading.

---

### DATA GAPS

List anything from the card's `data_gaps` array. If the array is empty, write
"None." If data is stale, note it here too.

---

### CAVEAT

*Informational only — not financial advice. No crash date or countdown is
possible or implied. Describes the CURRENT regime and SPEED of change only.*

---

## Critical rules — enforce these throughout

- **Never invent or adjust a number.** If a value is not in the card, it is a
  DATA GAP. Surface it; do not fill it.
- **Never suggest position sizes, entries, exits, or trades.** Regime monitor
  only.
- **Never predict crash dates, "weeks remaining", or any timed forecast.**
- **Never re-score or recompute the gauge.** The script already ran. If the user
  wants to change thresholds, point them at `CONFIG` in `fetch_monitor.py`.
- **One caveat line at the end.** Do not pad paragraphs with repeated disclaimers.
- **Do not run `fetch_monitor.py`** unless the user explicitly asks.

## Self-check before output

- [ ] Every number came verbatim from the card — none invented or adjusted.
- [ ] Headline has regime + gauge + stress label + coverage count.
- [ ] Gauge note states delta if a prior card exists; says "no prior card" if not.
- [ ] Sector pattern is described and tied to the regime verdict.
- [ ] Any disagreements between Tier-1 categories are flagged.
- [ ] No crash date or countdown anywhere.
- [ ] Single caveat line at the end.

## Step 3 — Save the report to a file

After outputting the report, save the full report text to:

`./market_reports<DDMMYYYY>/macros-explain<DDMMYYYY>.md`

Where `<DDMMYYYY>` is today's date formatted as day (2 digits) + month (2 digits) + year (4 digits).
For example, 25 June 2026 → directory `market_reports25062026/`, file `macros-explain25062026.md`.

First create the directory if it does not exist using `mkdir -p ./market_reports<DDMMYYYY>`.
Then use the Write tool to save the file. Confirm to the user that the file was saved and state the full path.
