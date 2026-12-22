# GDELT news as a NEW input: does machine-coded world news predict gold next day or the 16:00 reversal? (PREREG 2026-12-22, before any data is pulled)

## Why
- §3gk's accuracy screen: only per-trade targets and gold next-day can pay at IC ≤ ~0.07, and price-derived features never reached that.
- News is the one new DATA type not yet tried with timestamps. COT, macro/FRED, IV/real yields and the FF calendar were closed for other reasons: no actuals, no history.

## Data
- GDELT 2.0 Events, the 15-minute export files: the `DATEADDED` stamp is the point-in-time publish time.
- Sample: the :00 file of every hour, 2017-01-01 .. 2026-12-22. That is a uniform 25% sample; shares and means are unbiased under it.
- Streamed: only hourly aggregates and the URL slugs of finance/geopolitics headlines are kept (`data/gdelt/`, git-ignored).
- The DOC 2.0 API refused this IP (rate-limit page on every try), so it is not used.

## Features
Each feature is computed per window and turned into a surprise: (x − trailing 60-window mean) / trailing 60-window sd, using prior windows only.

| # | Feature |
|---|---|
| F1 | Material-conflict share (QuadClass 4 articles / all) |
| F2 | Goldstein mean (article-weighted) |
| F3 | Global AvgTone (article-weighted) |
| F4 | US-actor AvgTone |
| F5 | Middle-East material-conflict share (IS, IR, IZ, SY, LE, YM, SA, GZ, WE, JO) |
| F6 | Russia/Ukraine material-conflict share (RS, UP) |
| F7 | URL slug share containing fed / federal-reserve / powell / fomc |
| F8 | Slug share: inflation / cpi / prices |
| F9 | Slug share: war / missile / attack / strike / invasion |
| F10 | Slug share: tariff / sanction / sanctions |

## Targets and point-in-time cutoffs
| Target | Window | Return | IC* (§3gk) |
|---|---|---|---|
| X: XAU book sleeve, next day | 24h ending 21:00 UTC on day d (before the server-day roll in both DST regimes) | sleeve net return of the next weekday | 0.070 |
| R: REV_B trade | 24h ending 19:00 UTC on day d (before the 16:00 NY entry in both DST regimes) | REV_B return on day d | 0.058 |
| G: GOLD_D1 close-to-close, next day | as X | | informational only |

## Model
- Discovery 2017-01..2021-12; out-of-sample 2022-01..2026-11.
- Ridge (alpha 10, standardised) on F1–F10, fit on discovery, frozen. Univariate Spearman ICs are reported per feature.

## Stage A pass, per target X and R (all required)
1. The OOS Spearman IC of the frozen ridge is ≥ IC* and its t ≥ 2.0.
2. The dial 1 ± 0.5·clip(z(pred)) lifts the A+NAS+REV_B portfolio out of sample: matched-vol paired t ≥ 1.65.
3. Family control: the OOS max |IC| over 10 features × 2 targets beats 1,000 block permutations (20-day blocks of news days shuffled against returns) at p ≤ 0.05.

## Stage B: LLM tagging of the saved headline slugs
- A cloud open-weight model or an API tags event type, surprise and gold/USD direction.
- Runs if Stage A shows ANY OOS IC with t ≥ 2 on any target, or on the user's request. Same pass bar.
- If Stage A is flat everywhere, the GDELT channel is closed at the machine-coded level, and Stage B is reported as optional with that prior.
