# PREREG: Sleeve hunt H (written 2026-12-08, BEFORE any result is seen)

**Question.** Which intraday-flat candidates EARN A SLOT in the live book? The test is MARGINAL lift over
BOOK+NAS at equal risk, not standalone Sharpe. Gold first, then the other assets.

**New angle vs the closed work.**
- §3di (gold/BTC ORB, killed by 2× cost), §3fa (PDH panel; USDJPY t +5.15 but "no combined book passed") and §3fd E (ORB transfer) all judged candidates standalone, or against BOOK alone.
- This study changes the yardstick to the book that is LIVE today: BOOK+NAS.

**idea_intake (2026-12-08).** london, asia and "pdh panel": no closed family. "orb gold": §3di (killed at 2× cost), so the 2× cost leg below is binding.

## Base and window
- Base = equal-risk BOOK+NAS, from `data/v5_runs/dts/combine/sleeves_daily.csv` (each sleeve at 10% vol).
- DISCOVERY 2016-01-01 .. 2025-11-13. HOLDOUT 2025-11-14 .. 2026-11-12, opened once by this script.
- Holdout status is honest. These holdouts are already SPENT and cannot pass on a holdout:
  - every PDH-panel leg (round 2 used the full history)
  - the NY OR60 cell on XAUUSD, BTCUSD and US30USD (§3fd E, exploratory)
- A spent cell can at most become a LEAD.

## Candidates: 40 cells, family K = 40
All candidates are long only, flat by the session close, at venue cost in bp of price.
- **ORB, NY open (09:30 NY):** XAUUSD, BTCUSD, SPX500USD, US30USD × {OR30, OR60} × stop 1 ATR(14 session bars), hold to the close. 8 cells.
- **ORB, London open (08:00 London):** XAUUSD, DE30EUR, UK100GBP × {OR30, OR60}. 6 cells.
- **ORB, Tokyo open (09:00 Tokyo):** XAUUSD × {OR30, OR60}. 2 cells.
- **PDH long leg** (frozen §3ey rule, `v5_pdh_panel` cache, its own cost table): all 24 panel instruments. 24 cells.
  - XAUUSD PDH equals the existing PDH sleeve (correlation 0.43 to BOOK); it is included so its marginal value on BOOK+NAS gets measured.
- The scalp detector (§3fc) is NOT included: no daily return series is saved. That is a follow-up.

## Statistic and family test (`src/evaluation/controls.py`)
- Per candidate c: D_c = vol_match(eqrisk(BOOK, NAS, c), base) − base, daily, net of the candidate's cost.
- Statistic: √T·mean/sd of D_c, i.e. the matched-vol paired t. Family null: `reality_check` on the recentred D matrix (stationary bootstrap, block 5, 1,000 draws, seed 19).
  - The bootstrap is recentred, so the cost cannot shift the null; it only lowers the observed t.
- 2× cost: the same t with the candidate's cost doubled.

## Pass bar (per candidate)
- Family p < 0.05 (max-stat over all 40), AND
- 2× cost t > 0, AND
- both halves of discovery give t > 0, AND
- holdout lift > 0 (clean cells only).

Spent-holdout cells that meet the first three are LEADS. At most 2 survivors become forward-test proposals (separate deployment decisions).
