#!/usr/bin/env python3
"""
Market regime monitor — deterministic data + scoring layer.

This script does the part an LLM should NEVER do: fetch live numbers and apply
fixed numeric rules. It pulls FRED + Yahoo Finance data, computes trends and
rate-of-change, scores each indicator against pre-defined thresholds, reads
S&P sector leadership, rolls the Tier-1 signals into one regime call PLUS a
single −100 to +100 health gauge, and writes:
  - a machine-readable JSON  (market_card_YYYY-MM-DD.json + market_card.json)
  - a human/LLM-readable card (market_card_YYYY-MM-DD.md + market_card.md)

After it runs, point Claude Code at the project directory and ask it to write
the narrative report — Claude Code reads CLAUDE.md and the latest card.

It never guesses. A failed fetch is recorded as a DATA GAP and excluded from
the score; the report states its own coverage. The regime call is built ONLY
from Tier-1 signals. Tier-2 (incl. TLT) is shown but not scored. Tier-3 is
backdrop, never scored. Sectors are read for pattern only — they adjust the
gauge but do NOT feed the Tier-1 average.

Run:
    python fetch_monitor.py --fred-key YOUR_KEY --outdir ./market_reports
    # or set FRED_API_KEY in the environment and omit --fred-key

Dependencies: yfinance, fredapi, pandas
Get a free FRED key at https://fred.stlouisfed.org/docs/api/api_key.html

Bug fixes vs the previous version:
  1. TLT moved from Tier 1 → Tier 2. Previously it double-counted with the
     dedicated 10Y rate-pressure signal (TLT's price is mechanically a function
     of the 10Y yield). Now rates get exactly one vote, via rate_pressure.
  2. FRED week_ago / month_ago lookback is frequency-aware. Previously it
     stepped back N rows regardless of series frequency, so monthly series
     (UNRATE, SAHM) had "week_ago" = 5 MONTHS ago. Now we detect frequency and
     step back appropriately.
  3. JSON output is now date-stamped (in addition to the rolling latest file)
     so historical regime data is preserved for back-testing the thresholds.

New features:
  - 11 S&P sector ETFs tracked (XLK, XLY, XLC, XLI, XLF, XLB, XLE, XLRE, XLV,
    XLP, XLU). Pattern classified as Offensive / Defensive / Mixed. Reported
    but NOT added to the Tier-1 score (would double-count XLY/XLP). Pattern
    adjusts the gauge.
  - −100 to +100 gauge: avg_score × 50, with adjustments for stress rate-of-
    change and sector pattern. See compute_gauge() for the formula. 0 = stable
    healthy baseline; negative = stress; positive = risk-on.
"""

import argparse
import json
import os
import sys
import datetime as dt
from pathlib import Path

# ----------------------------------------------------------------------------
# CONFIG — everything tunable lives here. Edit thresholds to taste; they are
# reasonable defaults, not gospel. Stress direction is encoded per indicator.
# ----------------------------------------------------------------------------

# Score convention (signed): +1 risk-on, 0 neutral, -1 risk-off, -2 stressed.
# A higher number = healthier / more risk-on.

CONFIG = {
    # Lookbacks (trading days) for trend comparison on DAILY series.
    "lookback_week_days": 5,
    "lookback_month_days": 21,
    "history_days": 420,  # enough for a 200-day moving average

    # --- TIER 1: drives the regime score ---
    "vix": {"calm": 15, "elevated": 20, "stressed": 30},
    "hy_oas": {"tight": 3.5, "neutral": 5.0, "wide": 7.0},
    # Rate trend: 10Y move/month that counts as a real "rate pressure" shove (bps).
    "rate_pressure_bps": 30,

    # Regime band cutoffs on the AVERAGE Tier-1 score.
    "regime_bands": {"risk_on": 0.50, "neutral": -0.25, "risk_off": -1.00},
    "hard_stress": {"vix_level": 30, "hy_oas_level": 7.0},

    # Gauge adjustments (−100 to +100 scale).
    "gauge": {
        "scale": 50.0,                # base = avg_score × scale
        "building_penalty": -10,
        "accelerating_penalty": -25,
        "defensive_penalty": -10,
        "offensive_bonus": 5,
        "hard_stress_floor": -60,     # gauge cannot exceed this if hard stress fires
    },
}

# FRED series ids.
FRED_SERIES = {
    "hy_oas":     {"tier": 1, "id": "BAMLH0A0HYM2", "label": "High-yield credit spread (OAS %)", "bad": "up",   "freq": "daily"},
    "ig_oas":     {"tier": 2, "id": "BAMLC0A0CM",   "label": "Investment-grade spread (OAS %)",   "bad": "up",   "freq": "daily"},
    "curve_2s10s":{"tier": 2, "id": "T10Y2Y",       "label": "Yield curve 10Y-2Y (%)",            "bad": "down", "freq": "daily"},
    "curve_3m10y":{"tier": 2, "id": "T10Y3M",       "label": "Yield curve 10Y-3M (%)",            "bad": "down", "freq": "daily"},
    "dgs10":      {"tier": 1, "id": "DGS10",        "label": "10Y Treasury yield (%)",            "bad": "up",   "freq": "daily"},
    "mmf_retail": {"tier": 2, "id": "RMFSL",        "label": "Retail money-market assets ($B)",   "bad": "up",   "freq": "weekly"},
    "jobless":    {"tier": 3, "id": "ICSA",         "label": "Initial jobless claims",            "bad": "up",   "freq": "weekly"},
    "unrate":     {"tier": 3, "id": "UNRATE",       "label": "Unemployment rate (%)",             "bad": "up",   "freq": "monthly"},
    "sahm":       {"tier": 3, "id": "SAHMREALTIME", "label": "Sahm recession indicator",          "bad": "up",   "freq": "monthly"},
}

# Yahoo Finance tickers. Pairs are computed as ratios.
# NOTE: TLT moved from Tier 1 → Tier 2 (was double-counting with rate_pressure).
YF_SINGLE = {
    "vix":  {"tier": 1, "ticker": "^VIX",   "label": "VIX (fear gauge)",         "bad": "up"},
    "spy":  {"tier": 1, "ticker": "SPY",    "label": "S&P 500 (SPY)",            "bad": "down"},
    "hyg":  {"tier": 1, "ticker": "HYG",    "label": "High-yield credit ETF",    "bad": "down"},
    "tlt":  {"tier": 2, "ticker": "TLT",    "label": "Long Treasuries (TLT)",    "bad": "none"},
    "gold": {"tier": 2, "ticker": "GLD",    "label": "Gold (GLD)",               "bad": "none"},
    "btc":  {"tier": 2, "ticker": "BTC-USD","label": "Bitcoin (risk-ON proxy)",  "bad": "none"},
    "dxy":  {"tier": 2, "ticker": "DX-Y.NYB","label": "US dollar index (DXY)",   "bad": "up", "optional": True},
    "usdjpy":{"tier": 2,"ticker": "JPY=X",  "label": "USD/JPY (carry-trade)",    "bad": "down", "optional": True},
}

# Ratio pairs: rising ratio = risk-on for all three.
YF_RATIO = {
    "rsp_spy":  {"tier": 1, "num": "RSP", "den": "SPY", "label": "Breadth: RSP/SPY (equal vs cap weight)", "rising_good": True},
    "smh_spy":  {"tier": 1, "num": "SMH", "den": "SPY", "label": "Semis leadership: SMH/SPY",             "rising_good": True},
    "xly_xlp":  {"tier": 1, "num": "XLY", "den": "XLP", "label": "Risk rotation: XLY/XLP (cyc vs def)",   "rising_good": True},
}

# 11 S&P sector ETFs. NOT scored into Tier-1; tracked for pattern read only.
SECTOR_ETFS = {
    "XLK":  {"label": "Technology",              "type": "offensive"},
    "XLY":  {"label": "Consumer Discretionary",  "type": "offensive"},
    "XLC":  {"label": "Communication Services",  "type": "offensive"},
    "XLI":  {"label": "Industrials",             "type": "cyclical"},
    "XLF":  {"label": "Financials",              "type": "cyclical"},
    "XLB":  {"label": "Materials",               "type": "cyclical"},
    "XLE":  {"label": "Energy",                  "type": "commodity"},   # own-driver
    "XLRE": {"label": "Real Estate",             "type": "rate"},        # own-driver
    "XLV":  {"label": "Health Care",             "type": "defensive"},
    "XLP":  {"label": "Consumer Staples",        "type": "defensive"},
    "XLU":  {"label": "Utilities",               "type": "defensive"},
}


# ----------------------------------------------------------------------------
# Fetch helpers — every one is wrapped so a failure becomes a gap, not a crash.
# ----------------------------------------------------------------------------

def _pct_change(now, then):
    if then in (None, 0) or now is None:
        return None
    return (now - then) / abs(then) * 100.0


def _lookback_steps(freq, target_days):
    """How many rows back to step to approximate target_days, given frequency."""
    if freq == "daily":
        return target_days  # ~trading days
    if freq == "weekly":
        return max(1, round(target_days / 7))
    if freq == "monthly":
        return max(1, round(target_days / 30))
    return target_days


def fetch_fred(fred, series_id, freq="daily"):
    """Return dict with latest value + date + week/month-ago values, or None.
    Frequency-aware: monthly series get stepped back by months, not days."""
    try:
        s = fred.get_series(series_id).dropna()
        if s.empty:
            return None
        latest = float(s.iloc[-1])
        latest_date = s.index[-1].date().isoformat()
        wk_step = _lookback_steps(freq, CONFIG["lookback_week_days"])
        mo_step = _lookback_steps(freq, CONFIG["lookback_month_days"])
        wk = float(s.iloc[-wk_step - 1]) if len(s) > wk_step else None
        mo = float(s.iloc[-mo_step - 1]) if len(s) > mo_step else None
        return {"value": latest, "date": latest_date, "week_ago": wk, "month_ago": mo, "freq": freq}
    except Exception as e:
        return {"error": str(e)}


def fetch_yf_history(ticker):
    """Return a pandas Series of closes (auto-adjusted), or None."""
    import yfinance as yf
    try:
        start = (dt.date.today() - dt.timedelta(days=CONFIG["history_days"])).isoformat()
        df = yf.download(ticker, start=start, progress=False, auto_adjust=True)
        if df is None or df.empty:
            return None
        close = df["Close"]
        if hasattr(close, "columns"):
            close = close.iloc[:, 0]
        return close.dropna()
    except Exception:
        return None


def series_snapshot(close):
    """From a close Series, compute latest, week/month ago, SMA50, SMA200, plus
    % change over 1 week and 1 month (for sector relative-strength reads)."""
    if close is None or len(close) == 0:
        return None
    latest = float(close.iloc[-1])
    latest_date = close.index[-1].date().isoformat()
    wk = float(close.iloc[-CONFIG["lookback_week_days"] - 1]) if len(close) > CONFIG["lookback_week_days"] else None
    mo = float(close.iloc[-CONFIG["lookback_month_days"] - 1]) if len(close) > CONFIG["lookback_month_days"] else None
    sma50 = float(close.rolling(50).mean().iloc[-1]) if len(close) >= 50 else None
    sma200 = float(close.rolling(200).mean().iloc[-1]) if len(close) >= 200 else None
    return {
        "value": latest, "date": latest_date, "week_ago": wk, "month_ago": mo,
        "sma50": sma50, "sma200": sma200,
        "pct_1w": _pct_change(latest, wk),
        "pct_1m": _pct_change(latest, mo),
    }


# ----------------------------------------------------------------------------
# Scoring — fixed rules. Each returns (score, signal_label, detail_string).
# ----------------------------------------------------------------------------

def score_vix(snap):
    v = snap["value"]
    c = CONFIG["vix"]
    if v < c["calm"]:
        sc, sig = 1, "risk-on"
    elif v < c["elevated"]:
        sc, sig = 0, "neutral"
    elif v < c["stressed"]:
        sc, sig = -1, "risk-off"
    else:
        sc, sig = -2, "stressed"
    return sc, sig, f"VIX {v:.1f}"


def score_hy_oas(snap):
    v = snap["value"]
    c = CONFIG["hy_oas"]
    if v < c["tight"]:
        sc, sig = 1, "risk-on"
    elif v < c["neutral"]:
        sc, sig = 0, "neutral"
    elif v < c["wide"]:
        sc, sig = -1, "risk-off"
    else:
        sc, sig = -2, "stressed"
    return sc, sig, f"HY OAS {v:.2f}%"


def score_trend_vs_sma(snap, label, rising_good=True):
    """Generic: score by position vs 200-DMA and 1-month direction."""
    v = snap["value"]
    sma200 = snap.get("sma200")
    mo = snap.get("month_ago")
    sc = 0
    parts = []
    if sma200 is not None:
        above = v > sma200
        if rising_good:
            sc += 1 if above else -1
        else:
            sc += -1 if above else 1
        parts.append("above 200-DMA" if above else "below 200-DMA")
    if mo is not None:
        rising = v > mo
        sc += (1 if rising == rising_good else -1)
        parts.append("rising" if rising else "falling")
    sc = max(-2, min(2, sc))
    sig = "risk-on" if sc > 0 else ("risk-off" if sc < 0 else "neutral")
    if sc <= -2:
        sig = "stressed"
    return sc, sig, ", ".join(parts) if parts else "insufficient history"


def score_ratio(snap, rising_good=True):
    v = snap["value"]
    sma50 = snap.get("sma50")
    mo = snap.get("month_ago")
    sc = 0
    parts = []
    if sma50 is not None:
        above = v > sma50
        sc += (1 if above == rising_good else -1)
        parts.append("above 50-DMA" if above else "below 50-DMA")
    if mo is not None:
        rising = v > mo
        sc += (1 if rising == rising_good else -1)
        parts.append("rising" if rising else "falling")
    sc = max(-2, min(2, sc))
    sig = "risk-on" if sc > 0 else ("risk-off" if sc < 0 else "neutral")
    return sc, sig, ", ".join(parts) if parts else "insufficient history"


def rate_pressure(dgs10_snap):
    """Rising 10Y is a HEADWIND for long-duration / high-multiple books, but is
    NOT itself a risk-off/stress signal (rates can rise on strong growth). We
    report it as a separate flag and give it a small score weight only."""
    if not dgs10_snap or dgs10_snap.get("month_ago") is None:
        return 0, "n/a", "no data"
    move_bps = (dgs10_snap["value"] - dgs10_snap["month_ago"]) * 100.0
    thr = CONFIG["rate_pressure_bps"]
    if move_bps >= thr:
        return -1, "headwind", f"10Y +{move_bps:.0f}bps/month (rate headwind for high-multiple names)"
    if move_bps <= -thr:
        return 1, "tailwind", f"10Y {move_bps:.0f}bps/month (rate tailwind)"
    return 0, "neutral", f"10Y {move_bps:+.0f}bps/month (calm)"


# ----------------------------------------------------------------------------
# Rate-of-change / stress acceleration
# ----------------------------------------------------------------------------

def stress_acceleration(vix_snap, hy_snap):
    """Compare VIX and HY OAS now vs week and month ago. Label the SPEED."""
    flags = []
    score = 0
    for name, snap in [("VIX", vix_snap), ("HY OAS", hy_snap)]:
        if not snap:
            continue
        wk = _pct_change(snap["value"], snap.get("week_ago"))
        mo = _pct_change(snap["value"], snap.get("month_ago"))
        if wk is not None and wk > 15:
            score += 2
            flags.append(f"{name} +{wk:.0f}% w/w")
        elif mo is not None and mo > 20:
            score += 1
            flags.append(f"{name} +{mo:.0f}% m/m")
    if score >= 3:
        label = "Accelerating"
    elif score >= 1:
        label = "Building"
    else:
        label = "Stable"
    return label, flags


# ----------------------------------------------------------------------------
# Sector leadership pattern — reported, NOT scored into Tier 1.
# ----------------------------------------------------------------------------

def read_sector_leadership(sector_snaps):
    """Rank sectors by blended 1w + 1m relative performance. Classify the
    pattern as Offensive / Defensive / Mixed based on which TYPES dominate the
    leaders and laggards. Energy and Real Estate are treated as own-driver
    sectors and excluded from the pattern classification (they often move on
    oil / rates rather than risk appetite)."""
    # Build leaderboard sorted by (pct_1w + pct_1m) descending.
    ranked = []
    for tic, snap in sector_snaps.items():
        if snap is None:
            continue
        p1w = snap.get("pct_1w") or 0.0
        p1m = snap.get("pct_1m") or 0.0
        ranked.append({
            "ticker": tic,
            "label": SECTOR_ETFS[tic]["label"],
            "type": SECTOR_ETFS[tic]["type"],
            "pct_1w": p1w,
            "pct_1m": p1m,
            "blend": p1w + p1m,
        })
    ranked.sort(key=lambda r: r["blend"], reverse=True)

    # Pattern classification: look at top 3 and bottom 3 (excluding own-driver
    # sectors XLE and XLRE).
    judgeable = [r for r in ranked if r["type"] not in ("commodity", "rate")]
    if len(judgeable) < 6:
        return {"ranked": ranked, "pattern": "Unknown", "adjustment": 0,
                "rationale": "insufficient sector data"}

    leaders = judgeable[:3]
    laggards = judgeable[-3:]

    leader_off = sum(1 for r in leaders if r["type"] in ("offensive", "cyclical"))
    leader_def = sum(1 for r in leaders if r["type"] == "defensive")
    laggard_off = sum(1 for r in laggards if r["type"] in ("offensive", "cyclical"))
    laggard_def = sum(1 for r in laggards if r["type"] == "defensive")

    # Offensive pattern: cyclicals lead, defensives lag.
    if leader_off >= 2 and laggard_def >= 2:
        pattern = "Offensive"
        adj = CONFIG["gauge"]["offensive_bonus"]
        rationale = "cyclicals lead, defensives lag → risk-on confirmation"
    # Defensive pattern: defensives lead, cyclicals lag.
    elif leader_def >= 2 and laggard_off >= 2:
        pattern = "Defensive"
        adj = CONFIG["gauge"]["defensive_penalty"]
        rationale = "defensives lead, cyclicals lag → risk-off confirmation"
    else:
        pattern = "Mixed"
        adj = 0
        rationale = "no clean offensive/defensive tilt"

    return {"ranked": ranked, "pattern": pattern, "adjustment": adj,
            "rationale": rationale}


# ----------------------------------------------------------------------------
# Regime rollup + gauge
# ----------------------------------------------------------------------------

def roll_up_regime(tier1_scores, vix_level, hy_level):
    """Average Tier-1 scores → band. Hard-stress overrides force Stressed."""
    if not tier1_scores:
        return "Unknown (no Tier-1 data)", None, 0, False
    avg = sum(tier1_scores) / len(tier1_scores)
    b = CONFIG["regime_bands"]
    hs = CONFIG["hard_stress"]
    forced = (vix_level is not None and vix_level >= hs["vix_level"]) or \
             (hy_level is not None and hy_level >= hs["hy_oas_level"])
    if forced:
        regime = "Stressed"
    elif avg >= b["risk_on"]:
        regime = "Risk-on"
    elif avg >= b["neutral"]:
        regime = "Neutral"
    elif avg >= b["risk_off"]:
        regime = "Risk-off"
    else:
        regime = "Stressed"
    return regime, round(avg, 2), len(tier1_scores), forced


def compute_gauge(avg_score, stress_label, sector_pattern_adj, hard_stress_fired):
    """−100 to +100 health gauge.

    Read as a thermometer of market health:
      0   = stable, growing at a steady rate (no clear risk skew)
      +ve = risk-on
      -ve = risk-off / stress
      ±100 = extreme

    Formula:
      base = avg_score × 50
      adjustments: stress rate-of-change, sector pattern
      floor: if hard-stress override fired, gauge cannot exceed -60
      clamp to [-100, +100]
    """
    if avg_score is None:
        return None
    g = CONFIG["gauge"]
    gauge = avg_score * g["scale"]
    if stress_label == "Building":
        gauge += g["building_penalty"]
    elif stress_label == "Accelerating":
        gauge += g["accelerating_penalty"]
    gauge += sector_pattern_adj
    if hard_stress_fired:
        gauge = min(gauge, g["hard_stress_floor"])
    gauge = max(-100, min(100, gauge))
    return round(gauge)


def gauge_band(gauge):
    """Interpretive label for the gauge value."""
    if gauge is None:
        return "Unknown"
    if gauge >= 50:
        return "Strongly risk-on (watch for euphoria)"
    if gauge >= 15:
        return "Healthy risk-on"
    if gauge >= -15:
        return "Neutral / steady-state"
    if gauge >= -50:
        return "Risk-off (defensive posture warranted)"
    return "Stressed (capital preservation mode)"


# ----------------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------------

def build_card(fred_key):
    rows = []
    tier1_scores = []
    gaps = []
    vix_snap = hy_snap = dgs10_snap = None

    # ---- FRED ----
    fred = None
    if fred_key:
        try:
            from fredapi import Fred
            fred = Fred(api_key=fred_key)
        except Exception as e:
            gaps.append(f"FRED init failed: {e}")
    else:
        gaps.append("No FRED key → all FRED series skipped (spreads, curve, yields, macro).")

    for key, meta in FRED_SERIES.items():
        if not fred:
            gaps.append(f"{meta['label']} (FRED {meta['id']})")
            continue
        snap = fetch_fred(fred, meta["id"], freq=meta.get("freq", "daily"))
        if not snap or "error" in (snap or {}):
            gaps.append(f"{meta['label']} (FRED {meta['id']})")
            continue
        row = {"key": key, "tier": meta["tier"], "label": meta["label"],
               "value": snap["value"], "date": snap["date"],
               "week_ago": snap["week_ago"], "month_ago": snap["month_ago"],
               "freq": meta.get("freq", "daily")}
        if key == "hy_oas":
            hy_snap = snap
            sc, sig, det = score_hy_oas(snap)
            row.update(score=sc, signal=sig, detail=det)
            tier1_scores.append(sc)
        elif key == "dgs10":
            dgs10_snap = snap  # scored via rate_pressure
            row.update(score=None, signal="(rate trend)", detail="see rate pressure flag")
        else:
            row.update(score=None, signal="context", detail="")
        rows.append(row)

    # ---- Yahoo singles ----
    for key, meta in YF_SINGLE.items():
        close = fetch_yf_history(meta["ticker"])
        snap = series_snapshot(close)
        if not snap:
            if not meta.get("optional"):
                gaps.append(f"{meta['label']} ({meta['ticker']})")
            continue
        row = {"key": key, "tier": meta["tier"], "label": meta["label"],
               "value": snap["value"], "date": snap["date"],
               "week_ago": snap["week_ago"], "month_ago": snap["month_ago"]}
        if key == "vix":
            vix_snap = snap
            sc, sig, det = score_vix(snap)
            row.update(score=sc, signal=sig, detail=det)
            tier1_scores.append(sc)
        elif key in ("spy", "hyg"):
            # Both rising-is-good trend instruments.
            sc, sig, det = score_trend_vs_sma(snap, meta["label"], rising_good=True)
            row.update(score=sc, signal=sig, detail=det)
            if meta["tier"] == 1:
                tier1_scores.append(sc)
        else:
            row.update(score=None, signal="context", detail="")
        rows.append(row)

    # ---- Yahoo ratios ----
    for key, meta in YF_RATIO.items():
        num = fetch_yf_history(meta["num"])
        den = fetch_yf_history(meta["den"])
        if num is None or den is None:
            gaps.append(f"{meta['label']} ({meta['num']}/{meta['den']})")
            continue
        ratio = (num / den).dropna()
        snap = series_snapshot(ratio)
        if not snap:
            gaps.append(f"{meta['label']} ({meta['num']}/{meta['den']})")
            continue
        sc, sig, det = score_ratio(snap, rising_good=meta["rising_good"])
        rows.append({"key": key, "tier": meta["tier"], "label": meta["label"],
                     "value": snap["value"], "date": snap["date"],
                     "week_ago": snap["week_ago"], "month_ago": snap["month_ago"],
                     "score": sc, "signal": sig, "detail": det})
        if meta["tier"] == 1:
            tier1_scores.append(sc)

    # ---- Sector ETFs (read, not scored into Tier 1) ----
    sector_snaps = {}
    sector_rows = []
    for tic, meta in SECTOR_ETFS.items():
        close = fetch_yf_history(tic)
        snap = series_snapshot(close)
        sector_snaps[tic] = snap
        if not snap:
            gaps.append(f"Sector ETF {tic} ({meta['label']})")
            continue
        sector_rows.append({
            "ticker": tic,
            "label": meta["label"],
            "type": meta["type"],
            "value": snap["value"],
            "date": snap["date"],
            "pct_1w": snap.get("pct_1w"),
            "pct_1m": snap.get("pct_1m"),
        })
    sector_read = read_sector_leadership(sector_snaps)

    # ---- Rate pressure (separate flag, ONE rate vote total) ----
    rp_score, rp_sig, rp_det = rate_pressure(dgs10_snap)
    if dgs10_snap and rp_sig != "n/a":
        tier1_scores.append(rp_score)

    # ---- Rollup ----
    vix_level = vix_snap["value"] if vix_snap else None
    hy_level = hy_snap["value"] if hy_snap else None
    regime, avg_score, n, hard_stress_fired = roll_up_regime(tier1_scores, vix_level, hy_level)
    accel_label, accel_flags = stress_acceleration(vix_snap, hy_snap)
    gauge = compute_gauge(avg_score, accel_label, sector_read["adjustment"], hard_stress_fired)

    card = {
        "generated": dt.datetime.now().isoformat(timespec="seconds"),
        "regime": regime,
        "regime_avg_score": avg_score,
        "tier1_coverage": f"{n} Tier-1 signals scored",
        "hard_stress_fired": hard_stress_fired,
        "gauge": gauge,
        "gauge_band": gauge_band(gauge),
        "stress_rate_of_change": accel_label,
        "stress_flags": accel_flags,
        "rate_pressure": {"score": rp_score, "signal": rp_sig, "detail": rp_det},
        "sector_leadership": {
            "pattern": sector_read["pattern"],
            "rationale": sector_read["rationale"],
            "gauge_adjustment": sector_read["adjustment"],
            "ranked": sector_read["ranked"],
        },
        "rows": rows,
        "sector_rows": sector_rows,
        "data_gaps": gaps,
    }
    return card


# ----------------------------------------------------------------------------
# Rendering
# ----------------------------------------------------------------------------

def render_md(card):
    def fmt(v):
        if v is None:
            return "—"
        if isinstance(v, (int, float)):
            return f"{v:.2f}"
        return str(v)

    def fmt_pct(v):
        if v is None:
            return "—"
        return f"{v:+.2f}%"

    lines = []
    lines.append(f"# US Equity Regime Monitor — {card['generated']}")
    lines.append("")
    gauge_str = f"{card['gauge']:+d}/100" if card["gauge"] is not None else "n/a"
    lines.append(f"**VERDICT:** Regime: **{card['regime']}** · "
                 f"Gauge: **{gauge_str}** ({card['gauge_band']}) · "
                 f"Stress: **{card['stress_rate_of_change']}**")
    lines.append("")
    lines.append(f"_Avg Tier-1 score {card['regime_avg_score']}, {card['tier1_coverage']}._")
    if card["hard_stress_fired"]:
        lines.append("_Hard-stress override fired (VIX≥30 or HY OAS≥7%)._")
    if card["stress_flags"]:
        lines.append(f"_Stress flags: {', '.join(card['stress_flags'])}._")
    lines.append("")

    # --- Dashboard ---
    lines.append("## Dashboard")
    lines.append("")
    tnames = {1: "Tier 1 — drives the regime score",
              2: "Tier 2 — context (NOT scored)",
              3: "Tier 3 — backdrop (NOT scored)"}
    for tier in (1, 2, 3):
        tier_rows = [r for r in card["rows"] if r["tier"] == tier]
        if not tier_rows:
            continue
        lines.append(f"### {tnames[tier]}")
        lines.append("")
        lines.append("| Indicator | Latest (date) | Week ago | Month ago | Signal |")
        lines.append("|---|---|---|---|---|")
        for r in tier_rows:
            sig = r.get("signal", "")
            det = r.get("detail", "")
            sigcell = f"{sig}" + (f" — {det}" if det else "")
            lines.append(f"| {r['label']} | {fmt(r['value'])} ({r['date']}) | "
                         f"{fmt(r['week_ago'])} | {fmt(r['month_ago'])} | {sigcell} |")
        lines.append("")

    lines.append(f"**Rate pressure:** {card['rate_pressure']['detail']}")
    lines.append("")

    # --- Sector leadership ---
    lines.append("## Sector leadership (relative strength — NOT scored, pattern read only)")
    lines.append("")
    sl = card["sector_leadership"]
    lines.append(f"**Pattern: {sl['pattern']}** — {sl['rationale']} "
                 f"(gauge adjustment {sl['gauge_adjustment']:+d}).")
    lines.append("")
    lines.append("| Rank | Ticker | Sector | Type | 1-week | 1-month |")
    lines.append("|---|---|---|---|---|---|")
    for i, r in enumerate(sl["ranked"], 1):
        lines.append(f"| {i} | {r['ticker']} | {r['label']} | {r['type']} | "
                     f"{fmt_pct(r['pct_1w'])} | {fmt_pct(r['pct_1m'])} |")
    lines.append("")

    # --- Data gaps ---
    if card["data_gaps"]:
        lines.append("## DATA GAPS")
        lines.append("")
        for g in card["data_gaps"]:
            lines.append(f"- {g}")
        lines.append("")

    lines.append("---")
    lines.append("*Numbers are machine-fetched and rule-scored. Tier-2 and Tier-3 are "
                 "context only and excluded from the regime call. Sector pattern adjusts "
                 "the gauge but does not feed the Tier-1 average. Informational only — "
                 "not financial advice. No crash date or countdown is possible or implied; "
                 "this describes the CURRENT regime and the SPEED of change only.*")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Market regime monitor — data + scoring layer.")
    ap.add_argument("--fred-key", default=os.environ.get("FRED_API_KEY"),
                    help="FRED API key (or set FRED_API_KEY env var).")
    ap.add_argument("--outdir", default="./market_reports", help="Output directory.")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    card = build_card(args.fred_key)
    card_md = render_md(card)

    stamp = dt.date.today().isoformat()
    # Date-stamped (history) + rolling latest (convenience).
    (outdir / f"market_card_{stamp}.json").write_text(json.dumps(card, indent=2, default=str))
    (outdir / "market_card.json").write_text(json.dumps(card, indent=2, default=str))
    (outdir / f"market_card_{stamp}.md").write_text(card_md, encoding="utf-8")
    (outdir / "market_card.md").write_text(card_md, encoding="utf-8")

    print(card_md)
    if card["data_gaps"]:
        print(f"\n[note] {len(card['data_gaps'])} data gap(s) — see DATA GAPS section.",
              file=sys.stderr)


if __name__ == "__main__":
    main()
