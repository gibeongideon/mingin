---
name: mt5-deploy
description: >-
  Deploy, provision, stop or audit MT5 trading bots on the VPS (68.183.91.240, user trader): add a broker
  account as a new headless Wine terminal + rpyc bridge, wire a bot config/wrapper/systemd timer, Telegram
  trade events, dry-run safely, stop bots or terminals, check positions. Encodes every trap hit so far
  (shared-bridge shutdown, pkill patterns, cached logins, server clock, OOM, symbol suffixes). Use when the
  user says "deploy", "add an account", "run X on account Y", "stop the bots", "check the VPS", "is the bot
  running", "provision a terminal", or pastes broker login details.
---

# mt5-deploy

## Layout (2026-12-03)
Every account has one Wine prefix, one Xvfb display and one rpyc port.

| Prefix | Display | Port | Account | Runs |
|---|---|---|---|---|
| .mt5d | :102 | 18815 | Switch 40080430 | book 360595, PDH 360614, ZigZag A/C, scalper 360626 |
| .mt5f | :104 | 18817 | Darwinex | |
| .mt5j | :108 | 18821 | Switch 40082926 (raw, NO suffix) | CURATED book + best (2026-12-23): book 360650 (reads the switch3 H4 file), NAS ORB 360651, REV_B 360652 (0.86 lot), ZigZag S 360636 (0.30%), scalper 360634 (0.5%). ZigZag B/V retired. Never pull deep history through 18821 (wedged it 11 min). |
| .mt5k | :109 | 18822 | Switch 40082928 (classic "s" suffix) | pure book 360629, NAS100 ORB 360632 (USTECs, 0.3% risk, from 2026-12-07), REV_B 360645 (0.86 lot), ZigZag S quarter 360649 (0.30% risk, from 2026-12-22) |
| .mt5l | :110 | 18823 | Switch 40082929 (raw) | scalper 360631, ZigZag B 360630 |

- Desk: `desk-brief.timer` Mon-Fri 13:00 UTC runs `scripts/desk.py --scope all --send` (read-only, Telegram). `scripts/forward_audit.py` audits live arms.
- Stopped (units disabled, restart by enabling): FTMO .mt5c/18814, Goat .mt5h/18819, Goat Pay Later .mt5i/18820.
- **FundingPips: NOTHING on the VPS** (removed 2026-12-25; FundingPips forbids VPS/VPN access). The real challenge 21636283 runs on the LOCAL desktop only (`deploy/local/fpc-*`, `FUNDINGPIPS-SWAPFREE.md`). Never provision a FundingPips login here.
- Units: `xvfbN.service`, `mt5-terminal-<name>.service` (oneshot, `scripts/start_mt5_<name>.sh`), and one `<bot>.timer` per bot (wrapper in `deploy/<bot>.sh`).
- Python on the VPS: `~/miniconda3/envs/envmt5/bin/python` (3.10: no nested-quote f-strings).

## Provision a new account
1. Clone a prefix that already knows the server, without bases/logs/accounts.dat: `rsync -a --exclude .../bases/ ...`. For Switch, clone `.mt5d`. Copy only `bases/servers.dat`.
2. Write `drive_c/mt5_login.ini` (Login, Password, Server, `[Experts] Enabled=1`), mode 600. Put the password ONLY here: never in the repo, memory or chat logs.
3. Patch the `Login=` line in `config/common.ini`. It is UTF-16 with a BOM: iconv to UTF-8, edit, write `\xff\xfe` plus UTF-16LE. The cached common.ini beats the startup ini.
4. Generate `start_mt5_<name>.sh` from an existing one by sed on prefix, display and port. Add the xvfb and mt5-terminal units, then `enable --now`.
5. Verify with `initialize()`: `account_info()` gives login, trade_mode (0 = demo even on a "-Live" server) and balance. Then run a **symbol census**: Switch raw accounts have NO suffix (XAUUSD); classic accounts use XAUUSDs.
6. Dry-run every bot without `--execute`/`--live`. Only then enable its timer. Add a `trade-events-<name>` notifier (Telegram) and the weekly timer.

## Traps (each one cost money or a day)
- **Never call `mt5.shutdown()`** on a shared bridge (memory: shared-bridge-shutdown-purge).
- **ExecStop `pkill -f "rpyc.*PORT"`** kills any command line containing that text, including your own ssh command. Run stop/kill steps from a script file started with `setsid nohup`. Kill Wine by `/proc/<pid>/environ` WINEPREFIX, never with a bare `pkill terminal64`.
- **The old mt5-terminal.service ExecStop killed ALL terminals.** It is now prefix-scoped (`.bak-20261130`).
- **The VPS has 4 GB of RAM.** Each terminal is about 150–250 MB. An OOM killed the Switch terminal on 2026-11-30, so stop idle terminals.
- **The server clock is NY+7, not host UTC** (memory: mt5-server-clock-vs-host-clock). Stamps match the NTP host to about 0.5 s, but a busy terminal can serve **stale ticks** (135 s on 2026-12-16).
  - Minute-precise bots refuse entries when the tick age is over 10 s (`--max-stale-s`: reversal/oil, NAS ORB, PDH).
  - `feed-lag-probe.timer` logs tick age per bridge (`python scripts/feed_lag_probe.py --report`).
- **The `--bots "magic=Name,..."` parser splits on commas.** Keep commas out of bot names.
- **Never close or modify magic-0 (manual) positions.** Report only (memory: manual-positions-user-managed). Hand trades also trip the book's guard. To re-anchor: back up the state JSON, set `initial_balance`/`phase_start`/`day_anchor` to equity and `halted=false`, between runs.
- **Before scp, diff the VPS copy against HEAD.** VPS-only edits exist.
- **`.env.notify`:** NOTIFY_ALL=0 means trade alerts go to Telegram only. Other senders set NOTIFY_NO_TELEGRAM=1.

## Audit commands
```bash
ssh trader@68.183.91.240 'systemctl --user list-timers --no-pager; free -m'
# positions per account: initialize() on each port, positions_get(), group by magic
```
Ask before stopping another account's terminal or before clearing a halt.
