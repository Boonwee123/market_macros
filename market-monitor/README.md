# Market Monitor — Local

A free, deterministic US equity regime monitor for swing traders. Pulls data
from FRED + Yahoo Finance, applies fixed numeric scoring rules, produces a
**−100 to +100 health gauge** + a **Risk-on / Neutral / Risk-off / Stressed**
regime call, and reads **S&P sector leadership** for confirmation. Designed to
pair with Claude Code for the narrative report.

It measures **fragility** and the **current regime**. It does NOT predict crash
dates. Informational only, not financial advice.

---

## What it does

1. `fetch_monitor.py` pulls ~30 free indicators (credit spreads, VIX, yields,
   sector ETFs, breadth, macro) on demand.
2. It applies pre-defined numeric thresholds to score each Tier-1 signal.
3. It rolls Tier-1 scores into one regime call + a −100/+100 gauge.
4. It reads the 11 S&P sector ETFs and classifies the pattern as Offensive /
   Defensive / Mixed.
5. It writes a dashboard (Markdown + JSON) to `./market_reports/`.
6. Claude Code (run in this directory) reads the dashboard and writes the
   plain-language narrative report.

### Why split it this way

LLMs hallucinate numbers. If you ask Claude "what's the VIX today?", it may
invent one. The Python script does all number-fetching with fixed rules — same
input, same output, every time. Claude only writes prose on top of the locked
data. This is what separates a reliable tool from an impressive-sounding-but-
wrong one.

---

## Files

| File | Role |
|---|---|
| `fetch_monitor.py` | The engine. Pulls data, scores it, writes the card. |
| `CLAUDE.md` | Playbook Claude Code reads automatically to write the report. |
| `requirements.txt` | Python dependencies. |
| `README.md` | This file. |
| `market_reports/` | Output directory (created on first run). |

---

## Prerequisites

- **Python 3.9+** (any recent 3.x works).
- **A free FRED API key.** Get one at:
  https://fred.stlouisfed.org/docs/api/api_key.html
  (takes 60 seconds — register, click "Request API Key").
- **(Optional) Claude Code** for narrative report generation. Install from:
  https://docs.claude.com/en/docs/claude-code
- An internet connection when running the script (Yahoo + FRED are queried live).

---

## Installation (WSL — your setup)

WSL is Linux running on Windows, so the install path is the Linux one. Files
live inside your WSL filesystem (`~/...`), not on the Windows drive (`/mnt/c/...`).
WSL filesystem reads/writes are dramatically faster, and Python tooling behaves
more predictably there.

1. **Open your WSL terminal** (Ubuntu, Debian, etc — anywhere you'd normally
   run bash).

2. **Verify Python 3 is installed:**
   ```bash
   python3 --version
   ```
   If it's missing or older than 3.9, install it (Ubuntu/Debian):
   ```bash
   sudo apt update && sudo apt install -y python3 python3-pip python3-venv
   ```

3. **Unzip this package into your WSL home directory:**
   ```bash
   cd ~
   unzip /mnt/c/Users/<YourWindowsUsername>/Downloads/market-monitor.zip
   cd market-monitor
   ```
   Adjust the path to wherever the zip actually landed in Windows. The
   `/mnt/c/...` path is how WSL sees your Windows C: drive.

4. **(Recommended) Create a virtual environment** so dependencies don't
   collide with system Python:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
   You'll need to re-run `source .venv/bin/activate` each new terminal session
   before running the script. Skip this step if you'd rather install globally.

5. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

6. **Set your FRED key** — add this line to `~/.bashrc` (or `~/.zshrc` if you
   use zsh):
   ```bash
   echo 'export FRED_API_KEY="your_actual_fred_key_here"' >> ~/.bashrc
   source ~/.bashrc
   ```
   Verify it's set:
   ```bash
   echo $FRED_API_KEY
   ```
   You should see your key printed.

---

## Running it

### Manual run (the normal way)

From the project folder:

```bash
cd ~/market-monitor
source .venv/bin/activate     # only if you set up a venv
python3 fetch_monitor.py --outdir ./market_reports
```

That's it. Takes ~10–30 seconds depending on Yahoo/FRED response times. You'll
see the dashboard printed to the terminal AND saved to:

- `market_reports/market_card.md` — rolling latest (always overwritten).
- `market_reports/market_card_YYYY-MM-DD.md` — date-stamped (history kept).
- `market_reports/market_card.json` — machine-readable, rolling latest.
- `market_reports/market_card_YYYY-MM-DD.json` — machine-readable, stamped.

If a particular indicator fails (e.g. Yahoo's DXY ticker is flaky), it appears
in the **DATA GAPS** section at the bottom of the card. **Gaps are excluded
from the score**, never filled from memory.

### Generating the narrative report with Claude Code

Once you've run `fetch_monitor.py` and have a fresh card:

1. Open Claude Code in the project directory:
   ```bash
   cd ~/market-monitor
   claude
   ```
2. Ask: `"Write today's market report."`
3. Claude Code will read `CLAUDE.md` (the playbook) and
   `market_reports/market_card.md`, and produce the narrative report.

Claude Code is told (in `CLAUDE.md`) NOT to modify any number, only to write
the prose. So the regime call, the gauge, and every dashboard figure remain
deterministic — Claude only writes the explanation.

### Without Claude Code

If you don't have Claude Code, you can also:
- Paste `market_card.md` into the Claude web app (claude.ai) along with the
  instructions in `CLAUDE.md`, OR
- Paste it into the chatbot version of the skill (`market-monitor-search` in
  your Claude skills). The chatbot version does its own web search by default,
  but if you provide a local card it'll narrate that instead.

### Scheduled run (two options for WSL)

If you want the data card refreshed automatically (e.g. before the US open),
you have two clean options. **Read both before picking** — they trade off
differently.

#### Option A — cron inside WSL (simpler, but requires WSL to be running)

cron is the native Linux scheduler. The catch: WSL2 doesn't auto-start cron
on Windows boot, and cron only runs while a WSL instance is alive. If you
close all WSL terminals, scheduled jobs may not fire.

1. **Enable cron auto-start.** Edit (or create) `/etc/wsl.conf`:
   ```bash
   sudo nano /etc/wsl.conf
   ```
   Add:
   ```ini
   [boot]
   systemd=true
   ```
   Save, exit, then from a Windows terminal: `wsl --shutdown` and reopen WSL.
   Check cron is running: `sudo systemctl status cron`. (If you're on an older
   WSL without systemd support, you'll need `sudo service cron start` manually
   each session — less reliable.)

2. **Edit your crontab:**
   ```bash
   crontab -e
   ```
   Add a daily line (e.g. 06:00 Singapore time, before the US open):
   ```cron
   0 6 * * * /home/<your_wsl_user>/market-monitor/.venv/bin/python3 /home/<your_wsl_user>/market-monitor/fetch_monitor.py --outdir /home/<your_wsl_user>/market-monitor/market_reports --fred-key "your_actual_fred_key_here" >> /home/<your_wsl_user>/market-monitor/market_reports/cron.log 2>&1
   ```
   Important notes:
   - Use **absolute paths everywhere**. cron does not inherit your shell aliases or `~`.
   - Pass the FRED key explicitly with `--fred-key`. cron does not source `~/.bashrc`, so `$FRED_API_KEY` will be empty.
   - If you didn't use a venv, replace `.venv/bin/python3` with just `/usr/bin/python3`.

3. **Test the line works** by running the full command manually first
   (paste it into your terminal). If it works there, it'll work in cron.

#### Option B — Windows Task Scheduler calling WSL (more reliable)

This is the better option if you want the job to fire even when WSL isn't
already open. Windows Task Scheduler launches `wsl.exe` which spins up WSL,
runs the script, and exits.

1. Open **Task Scheduler** in Windows (search Start menu).
2. **Create Basic Task** → name it `Market Monitor Daily` → set a daily
   trigger (e.g. 06:00).
3. **Action:** Start a program.
4. **Program/script:**
   ```
   wsl.exe
   ```
5. **Add arguments:**
   ```
   -e bash -lc "cd ~/market-monitor && source .venv/bin/activate && python3 fetch_monitor.py --outdir ./market_reports"
   ```
   The `-lc` makes bash run as a login shell so it sources `~/.bashrc` and
   picks up `FRED_API_KEY`. If you didn't use a venv, drop the
   `source .venv/bin/activate &&` part.
6. **Start in:** leave blank — the `cd` inside the command handles it.
7. Finish. Right-click the task → **Run** to test.

Output files land in `~/market-monitor/market_reports/` (Linux side). You can
read them from Windows via `\\wsl$\Ubuntu\home\<your_wsl_user>\market-monitor\market_reports\`
or by opening File Explorer and typing that path.

**Note for both options:** scheduled runs only refresh the data card. To get
the narrative report, you still need to launch Claude Code yourself afterward.

---

## Reading the output

The card opens with:

```
**VERDICT:** Regime: **Risk-off** · Gauge: **−35/100** (Risk-off (defensive
posture warranted)) · Stress: **Building**
```

### The gauge (−100 to +100)

| Range | Meaning |
|---|---|
| +50 to +100 | Strongly risk-on (watch for euphoria / stretched conditions) |
| +15 to +50 | Healthy risk-on, broadly supportive of swing-long entries |
| −15 to +15 | Neutral / steady-state. Mostly a "no edge" environment |
| −50 to −15 | Risk-off. Defensive posture warranted |
| −100 to −50 | Stressed / panicky. Capital preservation mode |

**0 = stable, growing at a steady rate.** No clear risk-on or risk-off skew.

**Direction matters more than the level.** A gauge falling from +30 to +5 in a
week is more informative than the +5 in isolation. With date-stamped history,
you can compare today's reading against yesterday's by checking the prior
`market_card_*.json`.

### How the gauge is computed

```
gauge = average_Tier1_score × 50
       − 10 if stress rate-of-change is "Building"
       − 25 if "Accelerating"
       − 10 if sector pattern is Defensive
       + 5  if sector pattern is Offensive
       force ≤ −60 if hard-stress override fired (VIX≥30 OR HY OAS≥7%)
       clamp to [−100, +100]
```

The asymmetric sector adjustment (defensive subtracts more than offensive adds)
is intentional. Stairs up, elevator down — defensive rotation in a still-risky-
looking tape is a louder warning than offensive leadership confirming a tape we
already see is risk-on.

### Tiering

- **Tier 1** = fast, leading signals that drive the regime score and gauge.
  Credit (HY OAS, HYG), volatility (VIX), breadth (RSP/SPY, SPY vs 200-DMA),
  semis leadership (SMH/SPY), risk rotation (XLY/XLP), rate trend (10Y).
- **Tier 2** = context. Shown on the dashboard but NOT scored. Includes TLT,
  IG spreads, yield curve, DXY, gold, USD/JPY, Bitcoin, money-market assets.
- **Tier 3** = backdrop. Slow / lagging. Jobless claims, unemployment, Sahm.
  Shown but never scored (lagging data shouldn't muddy a fast regime read).
- **Sectors** = 11 S&P sector ETFs. Read for pattern (Offensive / Defensive /
  Mixed) and used to adjust the gauge. NOT added to the Tier-1 score
  (XLY/XLP is already a Tier-1 signal — adding sectors back in would double-
  count).

---

## Tuning

Open `fetch_monitor.py` and edit the `CONFIG` dict near the top. All
thresholds live there. Reasonable defaults are pre-set; they are not gospel.

Common tunings:
- **VIX bands** — in a structurally low-vol decade (e.g. mid-2010s), tighten
  the "calm" band from 15 to 12.
- **HY OAS bands** — in a higher-rate regime, you may shift the "wide"
  threshold up (a 5% credit spread when risk-free rate is 5% is less
  remarkable than when risk-free is 0%).
- **Rate pressure threshold** — default ±30bps/month. Tighten if you want to
  catch smaller rate moves; loosen if you're getting false signals.
- **Gauge adjustments** — `building_penalty`, `accelerating_penalty`,
  `defensive_penalty`, `offensive_bonus`. Tune to taste.

Re-examine all thresholds **yearly** as market regimes shift.

---

## Troubleshooting

**"`pip` is not found"** — In WSL, use `python3 -m pip install -r requirements.txt`
instead, or install pip first: `sudo apt install python3-pip`.

**"FRED init failed" or "No FRED key"** — Your FRED key isn't being read by
Python. Common causes in WSL:
- You ran the script in cron and forgot that cron doesn't source `~/.bashrc`.
  Either pass `--fred-key` explicitly in the crontab, or use Option B above.
- You opened a new terminal but haven't run `source ~/.bashrc` yet.
- The key is set in your Windows env, but WSL has its own separate environment.
- Verify with: `python3 -c "import os; print(os.environ.get('FRED_API_KEY'))"`
  in the same shell where you'd run the script.

**Lots of Yahoo gaps** — Yahoo Finance occasionally rate-limits or has hiccups.
Wait a few minutes and re-run. If specific tickers are persistently failing
(e.g. `DX-Y.NYB`), they're in the `optional` list in `YF_SINGLE` — missing
optional tickers don't trigger gap warnings.

**Slow runs / sluggish file I/O** — Make sure the project lives in your WSL
filesystem (`~/market-monitor`), NOT on a `/mnt/c/...` path. Working off the
Windows drive through the WSL boundary is dramatically slower for Python.

**`claude` command not found** — Claude Code needs to be installed inside WSL,
not Windows. See https://docs.claude.com/en/docs/claude-code for the Linux
install instructions.

**Script runs but the verdict feels wrong** — read the DATA GAPS section first.
If coverage is low (e.g. 3 of 8 Tier-1 signals), the regime call is built on a
small sample. Investigate which signals are missing and why.

**Borderline regime** — if the gauge sits within ±5 of a band boundary, the
regime call is sensitive to small moves in any one indicator. Treat as a
provisional read.

---

## What this tool does NOT do

- It does NOT predict crash dates or timing. The script will refuse to compute
  such a thing, and `CLAUDE.md` tells Claude Code to refuse if asked.
- It does NOT pick stocks. It tells you about the *environment*, not which
  names to buy or sell in it.
- It is NOT a substitute for position sizing, risk management, or your own
  fundamental work. It's one input.
- It is NOT high-frequency. The fastest signals on this dashboard (VIX, credit
  spreads) move on the order of days, not minutes. Don't use it for intraday.

---

## Versioning notes

**v2 changes (this version):**

- **Bug fix:** TLT moved from Tier 1 → Tier 2. Previously TLT and the
  dedicated rate-pressure signal both voted on rates, double-counting them.
  TLT's price is mechanically a function of the 10Y yield; treating them as
  independent signals was wrong. Rates now get exactly one vote, via
  `rate_pressure`.
- **Bug fix:** FRED `week_ago` / `month_ago` is now frequency-aware. For
  monthly series (UNRATE, SAHM), "month ago" now correctly returns the prior
  monthly print, not 21 months back.
- **New feature:** 11 S&P sector ETFs tracked. Pattern classified as
  Offensive / Defensive / Mixed. Adjusts the gauge but not the Tier-1 score.
- **New feature:** −100 to +100 health gauge. Single number summarising the
  whole regime. 0 = stable, growing at steady rate; ±100 = extreme.
- **New feature:** JSON output is now date-stamped, so historical regime data
  is preserved for back-testing thresholds.
