# FundingPips swap-free account: what to buy, what to run, what to expect

*Written 2026-12-17. The research behind it is in `V5_FINDINGS.md` §3fy, the pre-registration and outcomes in `data/v5_runs/round6/PREREG.md`, and the code in `scripts/round6_lab.py` (tests T4 and T4b; reports `data/v5_runs/round6/report_T4.txt`, `report_T4b.txt`).*

## The decision

Buy a **FundingPips 2-Step Standard $100K** challenge with:

- the **5% daily loss** option, not 3%;
- both add-ons, **Swing** and **Swap-free**.

Run two of the three strategies on it:

- the **XAU + BTC trend book**;
- the **NAS100 opening-range breakout (ORB)**.

Leave the **16:00 gold reversal (REV_B)** on Switch only.

**What to expect** (backtest 2016–2026 at FundingPips' own costs):

| | |
| --- | --- |
| Sharpe | 1.68 |
| Challenge pass rate | about **98%** |
| Median time to pass both phases | about 11 months |
| Account profit on the funded 100K | about **$13,500/yr** before the split (≈ $10,800 at an 80% split) |
| Chance of losing $10K within a year | about 1% |

The Switch portfolio account (40082928) keeps running unchanged.

## Why this setup and not a copy of the Switch account

FundingPips prices the same strategies differently from Switch in three ways:

1. **Swap-free covers forex and metals only.** Gold becomes swap-free, saving about 6.8%/yr on the gold position. BTC keeps paying **−40.1%/yr**, against −15% at Switch (measured live on FundingPips 2026-12-17; triple charge on Fridays).
2. **Swing or Swap-free raises the commission** on forex and metals from $5 to **$10 per lot**.
3. Switch's classic account charges no commission at all.

The trend book barely notices the commission: it trades rarely. Its gold swap saving and its BTC penalty roughly cancel (book Sharpe 1.107 at FundingPips swap-free vs 1.104 at Switch).

**REV_B cannot carry the commission.** It trades about 220 times a year for about 0.9bp each, and a fixed $10 per lot is 0.27bp per trade at today's $3,672 gold price, more when gold was cheaper. Its Sharpe falls from 1.47 at Switch to 0.52–1.03 at FundingPips, and to about 0.5 since 2024.

All rows below are FundingPips 2-Step Standard at 5% daily, on 100K:

| setup | Sharpe | account $/yr | pass rate | median months |
| --- | --- | --- | --- | --- |
| **Swing + Swap-free, book + NAS ORB** | **1.68** | **$13.5K** | **98%** | **11.2** |
| Swing + Swap-free, all 3 legs (commission at today's gold price) | 1.96 | $13.6K | 93% | 10.9 |
| Swing + Swap-free, all 3 legs (commission at historical gold prices) | 1.67 | $11.5K | 91% | 12.3 |
| Swing only (gold still pays swap), all 3 legs | 1.52–1.81 | $9.6–12.5K | 92–95% | 11.7–14.7 |
| No add-ons, book + NAS ORB | 1.49 | $11.1K | 96% | 13.0 |
| *Switch 40082928 today, all 3 legs (reference)* | *2.21* | *$16.8K* | *88%* | *9.0* |

**Why buy Swing at all.**

- During the challenge, weekend holding is always allowed.
- On the funded (Master) account, open trades are **auto-closed before the weekend** unless you have Swing. The book holds gold and BTC for weeks, so forced Friday closes would cost it heavily: a weekend-flat gold book loses about 45% of its edge (§3cb, `xau-weekly-cycle-disproven`).
- Swing already moves the commission to $10/lot. Once you have Swing, Swap-free costs no extra commission and saves the whole gold swap.

**REV_B later?** At today's gold price it is less damaged (the 3-leg row at 1.96). It can be added after a few months if its live record on Switch holds up. It is not part of the starting setup.

## FundingPips rules that touch the bots

These terms come from search summaries of FundingPips' help centre; their pages refuse automated reading. **Confirm them on the checkout page before paying.**

| rule | what it means for us |
| --- | --- |
| **Targets:** 8% (phase 1), 5% (phase 2) | The book's guard realises the target and stops at +8% / +5%. Each phase is a **new login**, so the configs must be repointed. |
| **Daily loss:** 3% or 5%, measured from the higher of the day's opening balance and equity, floating P&L included; resets 00:00 platform time (= 17:00 New York) | **Pick 5%.** At 5% the limit essentially never binds for this setup: the simulator's P(day < −5K) is 0.00%. |
| **Max loss:** 10% static below the starting balance, floating P&L included | The book guard halts at −8%. |
| **Minimum trading days:** 3 per phase | Met automatically. |
| **Weekends on Master:** auto-closed unless you have Swing (+10%, chosen at checkout) | Buy Swing. |
| **Swap-free add-on:** +10% of the price; forex and metals only | BTC still pays −40.1%/yr. NDX100 pays −7.33%/yr, which doesn't matter because the ORB is flat every evening. |
| **Commission:** forex and metals $5/lot standard, $10/lot with Swing or Swap-free; indices none; crypto about 0.04% of notional | Already priced into the table above. |
| **Leverage with Swing/Swap-free:** indices 1:5; crypto 1:1 on Master | **Can bind for the NAS ORB.** Its stop is one 5-minute ATR, so a typical trade at 0.20% risk is about 1× equity in notional (≈ 20% margin at 1:5). On quiet days with tight stops, the executor's current cap of **5× balance would need 100% margin**. On FundingPips, cap it at **2.5× balance** (≤ 50% margin). BTC at 1:1 is a small fraction of equity. |
| **News on Master:** no opening or closing within about ±5 minutes of high-impact news on the affected currency; those profits can be deducted | Book rebalances run at fixed hours away from releases. The **NAS ORB needs the news filter on Master** (e.g. FOMC 14:00 New York can hit its stop). |
| **Consistency:** 35% (no single day > 35% of profit), **only on the "On Demand" payout cycle** | Use the regular payout cycle. |
| **Profit concentration:** one trade idea above 60% of the evaluation target means 4 profitable days before each Master payout | Possible with the book's long gold position. Annoying, not fatal. |
| **Expert Advisors:** own code allowed (with proof of ownership) | Our bots are our own code. |

## Settings for the new account

- **Server clock: verified.** FundingPips runs UTC+2 in winter = New York + 7h, the same as Switch. The NAS ORB's "09:30 New York = 16:30 server" mapping holds unchanged (checked on FundingPips-Trial 2026-12-17).
- **Account checks: verified on the trial.** It reports **demo** and **hedging** mode, both of which the NAS ORB executor insists on. Re-check on the bought account.
- **Symbols on FundingPips:** `XAUUSD`, `BTCUSD`, `NDX100`, no suffix.
- **Risk level: about 5% volatility per strategy, about 7.5% for the account.** The simulator's best dial for book + NAS is 7.5% account volatility, with the two strategies at equal risk.
  - **Book:** start from `configs/v5_xau_btc_fp.json` and set `"vol"` to about **0.05** (it is 0.06; Switch runs 0.09). Guards stay at a 3.5% daily flatten, an 8% halt, and targets 8% / 5%. Give it a new magic number.
  - **NAS ORB:** **0.20%** of balance risked per trade (Switch uses 0.30%), with a notional cap of **2.5× balance** (Switch: 5×) because indices get only 1:5 leverage with the add-ons.
    - `scripts/v5_nas_orb_executor.py` hard-codes both (`RISK_FRAC = 0.003`, `MAX_NOTIONAL_X = 5.0`), so it needs two small command-line options first.
    - FundingPips' NDX100 is **20 contracts per lot** (Switch USTEC: 1), so lots look about 20× smaller for the same risk. The executor reads the contract size live, so the sizing stays correct.

## Go-live checklist

1. **Buy:** 2-Step Standard $100K, **5% daily**, add **Swing** and **Swap-free**, platform **MT5**.
2. **Provision:** a headless terminal and bridge for the new login on the VPS (the `mt5-deploy` skill). Password only in the VPS `mt5_login.ini`.
3. **Check on the bought account** before arming anything:
   - XAUUSD swap shows **0**; BTCUSD swap (expect about −40%/yr);
   - account is demo + hedging;
   - server clock is New York + 7h;
   - the symbols resolve.
4. **Configs:** book config (vol 0.05, new magic, port) and NAS ORB wrapper (`--symbol NDX100`, 0.20% risk, own magic and tag). Delete any old state file.
5. **Dry-run** both bots for a day (no `--execute`), then enable the timers.
6. After the first trades, **check deal history:** gold commission $10/lot, XAUUSD swap 0.
7. **Phase 2 and Master** each come with a **new login**: repoint configs and reset state. On Master, turn on the NAS ORB news filter and keep the regular payout cycle.

## The research this comes from (Round 6, 2026-12-17)

The aim was to lift the Switch portfolio (XAU + BTC book + NAS ORB + REV_B, Sharpe 2.21).

**New signals: nothing.**

- **Asset screen:** every tradable Switch symbol not studied before (1,577 shares, ETFs, coins, FX pairs and indices, 3,154 trials). 0 pass; the best was far inside chance (family p 1.000). A new trend strategy with Sharpe ~0.6 only dilutes a portfolio at 2.2.
- **Other ideas:** gold priced in euros as a second gold leg (close, t 1.43), GLD holdings flows (t 0.75), a downside-volatility scaler and a BTC overnight swap dodge also failed.

**Financing: the only lever that works.**

| change | Sharpe | extra $/yr |
| --- | --- | --- |
| Swap-free gold | 2.21 → 2.36 | +$2.6K |
| Gold via the futures CFD at Switch (GC.G7s) | 2.21 → 2.26 | +$430 |
| Wednesday-only gold rollover dodge | → 2.23 | +$143 |

- The GC.G7s finding reverses an earlier "no successor contract" verdict: Switch now rolls its futures. Parked: the Switch bot runs as it is (user, 2026-12-17).

**Switch's own swap-free (Islamic) account is not an option:**

- it is limited to residents or nationals of 48 listed countries;
- swaps are waived only for a position's first 10 days, then an unpublished flat fee applies.

## Caveats

- **These are backtests.** The XAU + BTC book's statistical status is still "real but unproven" (it fails the DSR/PBO deflation controls). The NAS ORB is a forward test (holdout Sharpe 0.35).
- **Cost data:** BTC and NAS costs in the backtest are Switch's. FundingPips' quoted spreads are equal or tighter (BTC ~4.4bp, NDX100 0.34bp), so the FundingPips numbers are slightly conservative.
- **FundingPips terms** were read through search summaries of their help centre and can change: confirm on the checkout page. Rules apply per purchase date.

## Sources

- FundingPips, [2 Step Standard](https://help.fundingpips.com/hc/en-us/articles/34501809112081-2-Step-Standard): targets, daily and max loss, weekend auto-close and Swing, consistency.
- FundingPips, [FundingPips Zero](https://help.fundingpips.com/hc/en-us/articles/34502157694865-FundingPips-Zero): swap-free commission table.
- FundingPips, [Trading Objectives](https://fundingpips.com/trading-objectives): news rule, rules by purchase date.
- FundingPips blog, [How to Trade Forex With a Prop Firm](https://fundingpips.com/blog/how-to-trade-forex-with-a-prop-firm) and [Indices trading](https://fundingpips.com/blog/indices-trading): swap-free scope (forex + metals), $10/lot, leverage.
- FundingPips, [2 Step Standard Challenge](https://fundingpips.com/2-step-standard): add-on pricing (+10%).
- Switch Markets, [Islamic trading account](https://www.switchmarkets.com/islamic-trading-account): eligibility list, 10-day limit.
- Live measurements: FundingPips-Trial (bridge 18816) and Switch 40082928 (bridge 18822) symbol and swap data, 2026-12-17.

## Live deployment (2026-12-25): REAL challenge, LOCAL desktop only

The challenge runs on this desktop, never on the VPS (FundingPips rules; user instruction).

| part | what |
| --- | --- |
| Account | FundingPips 2-Step Standard $100K, Phase 1, MT5, Swap Free + Swing, 5% daily. Gold swap DISABLED and BTC −18%/yr, verified live. |
| Terminal | desktop `~/.mt5`, bridge 127.0.0.1:18812, dedicated to this account. The master password is saved in the terminal by the user; it is never in the repo. |
| Book XAU+BTC | magic 360660, `configs/v5_xau_btc_fpc.json` (vol 0.047), `deploy/local/fpc-book.sh`, every 4h at :53 UTC plus 6 min after boot. Gold H4 from FundingPips' own feed (`data/XAUUSD_H4_fpc.csv`, 2014+). |
| NAS100 ORB | magic 360661, NDX100, 0.19% risk, notional cap 2.5×, `deploy/local/fpc-nas.sh`, Mon–Fri 13–21 UTC every 5 min. |
| ZigZag S (quarter weight) | magic 360662, `configs/v5_zigzag_fpc_s.json` (risk_frac 0.0015), `deploy/local/fpc-zigzag.sh`, hourly :02:45 plus 6 min after boot. FP-cost sim: pass 98% unchanged, P(maxDD>10K) 1.0% → 0.6%. |
| Account guard + watchdog | `scripts/fp_account_guard.py` via `deploy/local/fpc-guard.sh` every minute: −3.5% day / −8% total / +8% target closes ALL bot magics and blocks the bots. Terminal down for 3 min → restarts `mt5-terminal.service` (at most every 15 min). Wrong account → alert only. |
| Alerts | `deploy/local/trade-events-fpc.sh` every 2 min, weekly Sat 07:30 UTC (Telegram). |
| Rules hardening (2026-12-25) | **News:** every bot skips runs within 10 min of a high-impact USD event (ForexFactory calendar, `--check` exit 2; FundingPips "does not support trading news on purpose"). The guard's closes are never blocked. Each skip sends ONE Telegram message per event per bot ("<bot> skipped for news", deduped in `data/v5_runs/fpc_news_alerts.json`). **Daily reset:** sources disagree (00:00 UTC+3 / server midnight = 17:00 NY / dashboard ≈ 00:00 UTC), so the guard anchors on all three and uses the highest. **Max loss:** halt on min(balance, equity), per "equity or balance cannot drop to $90K". **Inactivity:** firm breaches after 30 days without a completed trade, without warning; Telegram alert from day 21. |
| VPS | Everything FundingPips was REMOVED from the VPS on 2026-12-25 (trial terminal .mt5e and its saved login deleted, all fp units/wrappers/configs archived in `~/removed_fundingpips_20261225/`, port 18816 dropped from bridge_watchdog/forward_audit/leaderboard/stop_slippage). FundingPips forbids VPS/VPN access. |
| Sleep | `fpc-nosleep.service` blocks sleep and lid-suspend. Keep the charger in. |

**Traps already hit:**
- `src/core/mt5_connector.py` loads `.env` (an old FTMO login) and LOGGED THE TERMINAL OUT of FundingPips during a dry run. Every wrapper exports `MT5_LOGIN=0 MT5_PASSWORD= MT5_SERVER=`. Do the same for any script run by hand.
- Gold H4 history stops at 2014-09 (about 19,500 bars); asking for 20,000 fails.
- The first H1 forex pull after login needs a few minutes of history download.

**Operations:**
- Dry run any bot: `FPC_DRY=1 deploy/local/fpc-<bot>.sh`.
- Stop everything: `systemctl --user disable --now fpc-guard.timer fpc-book.timer fpc-nas.timer fpc-zigzag.timer trade-events-fpc.timer`.
- Guard state: `data/v5_runs/fpc_guard_state.json`.
- Phase 2 / Master: new login. Repoint the login in the guard (`--login`) and the configs, set the guard `--target 0.05`, reset all state files.
- Do not hand-trade this account.
