#!/usr/bin/env python3
"""Bridge watchdog (2026-12-21): restart a dead MT5 terminal + rpyc bridge and say so on Telegram.

Why: the 40080430 terminal (.mt5d/18815) was OOM-killed on 2026-12-18 20:12 UTC and stayed down 2.8 days;
its unit is a oneshot, so nothing restarted it. On restart, MT5 LiveUpdate relaunched the terminal as
`terminal64.exe /portable` WITHOUT `/config:C:\\mt5_login.ini`, so it never logged in and the bridge hung.

Every 5 minutes, for each terminal in TERMINALS:
  HARD fail = no terminal64.exe process in the prefix, or the port is not listening.
  SOFT fail = the probe (initialize + account_info + terminal_info.connected, 75 s timeout) fails.
  Restart after 2 consecutive HARD or 3 consecutive SOFT checks. At most one restart per terminal per 20 min.
  After 3 restarts that did not bring the bridge back, stop trying and alert once a day (needs a human).
Restart = kill every process whose WINEPREFIX is the prefix, `wineserver -k`, reset-failed/stop/start the unit,
then poll up to 4 min. If the terminal came back WITHOUT /config (the LiveUpdate relaunch), kill and start once more.
Never calls mt5.shutdown(). Never touches positions.
    python scripts/bridge_watchdog.py            # one check of every terminal (the timer runs this)
    python scripts/bridge_watchdog.py --dry      # report decisions, restart nothing, send nothing
    python scripts/bridge_watchdog.py --probe 18815
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
STATE = ROOT / "data" / "v5_runs" / "bridge_watchdog_state.json"
HOME = Path.home()
PY = sys.executable

# unit, prefix, port, label. Only terminals that are MEANT to run (2026-12-21). Disabled accounts are left alone.
TERMINALS = [
    ("mt5-terminal-switch", ".mt5d", 18815, "Switch 40080430 (monitor)"),
    ("mt5-terminal-switch2", ".mt5j", 18821, "Switch 40082926 (ZigZag)"),
    ("mt5-terminal-switch3", ".mt5k", 18822, "Switch 40082928 (BOOK)"),
    ("mt5-terminal-switch4", ".mt5l", 18823, "Switch 40082929 (raw)"),
    # FundingPips trial (.mt5e / 18816) removed from the VPS 2026-12-25: the REAL FundingPips challenge runs LOCAL only.
    ("mt5-terminal-darwinex", ".mt5f", 18817, "Darwinex demo"),
    # ("mt5-terminal-pepper", ".mt5m", 18824, "Pepperstone demo"),  # 2026-12-21: no bot uses it and it is not logged in;
    #   left out so the watchdog does not spend RAM reviving it. Re-add if it gets a bot.
]
# The BOOK (40082928) is the priority: its terminal + display get oom_score_adj -900 every run (needs passwordless
# sudo), so if RAM runs out the kernel kills forward-test bots (+900) and other terminals (+600) first (2026-12-21).
PROTECT_UNITS, PROTECT_ADJ = ("mt5-terminal-switch3", "xvfb11"), -900
HARD_N, SOFT_N = 2, 3
COOLDOWN_S, GIVE_UP_AFTER, GIVE_UP_REALERT_S = 20 * 60, 3, 24 * 3600


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def say(msg: str) -> None:
    print(f"{now()}  {msg}", flush=True)


# --------------------------------------------------------------------------- process / port facts
def prefix_pids(prefix: str) -> dict[int, str]:
    """pid -> cmdline for every process whose WINEPREFIX is this prefix."""
    want = f"WINEPREFIX={HOME / prefix}"
    out = {}
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            env = (d / "environ").read_bytes().split(b"\0")
            if want.encode() in env:
                out[int(d.name)] = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
        except (OSError, PermissionError):
            continue
    return out


def terminal_cmd(prefix: str) -> str | None:
    """The real terminal64.exe command line (not the start.exe launcher), or None."""
    for cmd in prefix_pids(prefix).values():
        if "terminal64.exe" in cmd and "start.exe" not in cmd:
            return cmd
    return None


def listening(port: int) -> bool:
    r = subprocess.run(["ss", "-ltn"], capture_output=True, text=True)
    return f"127.0.0.1:{port} " in r.stdout


def probe(port: int, timeout: int = 75) -> tuple[bool, str]:
    try:
        r = subprocess.run([PY, __file__, "--probe", str(port)], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return False, f"probe timed out after {timeout}s"
    try:
        d = json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return False, "probe error: " + (r.stderr.strip().splitlines() or ["no output"])[-1][:160]
    ok = bool(d.get("init")) and d.get("login") and d.get("connected")
    return bool(ok), f"init={d.get('init')} login={d.get('login')} connected={d.get('connected')}"


def _probe_main(port: int) -> None:
    from mt5linux import MetaTrader5
    m = MetaTrader5(host="localhost", port=port)
    ok = m.initialize()
    ai, ti = m.account_info(), m.terminal_info()
    print(json.dumps({"init": bool(ok), "login": int(ai.login) if ai else None,
                      "connected": bool(ti.connected) if ti else False}))


# --------------------------------------------------------------------------- restart
def kill_prefix(prefix: str) -> int:
    pids = prefix_pids(prefix)
    for p in pids:
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass
    time.sleep(8)
    for p in prefix_pids(prefix):
        try:
            os.kill(p, signal.SIGKILL)
        except OSError:
            pass
    subprocess.run(["wineserver", "-k"], env={**os.environ, "WINEPREFIX": str(HOME / prefix)},
                   capture_output=True, timeout=60)
    time.sleep(3)
    return len(pids)


def start_unit(unit: str) -> None:
    for verb in ("reset-failed", "stop", "start"):
        subprocess.run(["systemctl", "--user", verb, f"{unit}.service"], capture_output=True, timeout=180)


def restart(unit: str, prefix: str, port: int) -> tuple[bool, str]:
    notes = []
    n = kill_prefix(prefix)
    notes.append(f"killed {n} process(es) in {prefix}")
    start_unit(unit)
    relaunched = False
    t0 = time.time()
    while time.time() - t0 < 240:
        time.sleep(20)
        cmd = terminal_cmd(prefix)
        login_ini = (HOME / prefix / "drive_c" / "mt5_login.ini").exists()
        if cmd and login_ini and "/config" not in cmd and not relaunched and time.time() - t0 > 90:
            # LiveUpdate relaunched the terminal without its login config: start it properly once more
            notes.append("terminal came back without /config (LiveUpdate relaunch) -> restarted again")
            kill_prefix(prefix)
            start_unit(unit)
            relaunched, t0 = True, time.time()
            continue
        if cmd and listening(port):
            ok, why = probe(port)
            if ok:
                notes.append(f"bridge OK after {time.time() - t0:.0f}s: {why}")
                return True, "; ".join(notes)
    ok, why = probe(port)
    notes.append(f"still failing after restart: {why}")
    return ok, "; ".join(notes)


# --------------------------------------------------------------------------- main loop
def mem_line() -> str:
    try:
        m = {k: int(v.split()[0]) // 1024 for k, v in (l.split(":", 1) for l in open("/proc/meminfo"))}
        return f"RAM available {m['MemAvailable']} MB of {m['MemTotal']} MB"
    except (OSError, KeyError, ValueError):
        return "RAM unknown"


def protect_book(dry: bool) -> None:
    for unit in PROTECT_UNITS:
        cg = subprocess.run(["systemctl", "--user", "show", f"{unit}.service", "-p", "ControlGroup", "--value"],
                            capture_output=True, text=True).stdout.strip()
        try:
            pids = Path(f"/sys/fs/cgroup{cg}/cgroup.procs").read_text().split() if cg else []
        except OSError:
            pids = []
        todo = [p for p in pids if Path(f"/proc/{p}/oom_score_adj").exists()
                and Path(f"/proc/{p}/oom_score_adj").read_text().strip() != str(PROTECT_ADJ)]
        if todo and not dry:
            for p in todo:
                subprocess.run(["sudo", "-n", "tee", f"/proc/{p}/oom_score_adj"], input=str(PROTECT_ADJ),
                               capture_output=True, text=True, timeout=10)
            say(f"book protection: set oom_score_adj {PROTECT_ADJ} on {len(todo)} process(es) of {unit}")


def alert(subj: str, body: str, dry: bool) -> None:
    say(f"ALERT {subj} | {body}")
    if dry:
        return
    try:
        from scripts.v5_notify import notify
        notify(subj, body, tag="ActionNeeded")
    except Exception as e:  # never let a notify failure stop the watchdog
        say(f"notify failed: {e!r}")


def main() -> int:
    if "--probe" in sys.argv:
        _probe_main(int(sys.argv[sys.argv.index("--probe") + 1]))
        return 0
    dry = "--dry" in sys.argv
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    try:
        protect_book(dry)
    except Exception as e:  # protection must never stop the health checks
        say(f"book protection failed: {e!r}")
    for unit, prefix, port, label in TERMINALS:
        s = st.setdefault(unit, {"hard": 0, "soft": 0, "restarts": 0, "last_restart": 0, "gave_up_alert": 0})
        cmd = terminal_cmd(prefix)
        hard = cmd is None or not listening(port)
        if hard:
            why = "no terminal process" if cmd is None else f"port {port} not listening"
            s["hard"] += 1
        else:
            ok, why = probe(port)
            s["hard"] = 0
            s["soft"] = 0 if ok else s["soft"] + 1
            if ok:
                if s["restarts"]:
                    say(f"{label}: healthy again ({why})")
                s["restarts"] = 0
                say(f"{label} [{port}]: OK  {why}")
                continue
        say(f"{label} [{port}]: FAIL hard={s['hard']} soft={s['soft']}  {why}")
        if s["hard"] < HARD_N and s["soft"] < SOFT_N:
            continue
        if s["restarts"] >= GIVE_UP_AFTER:
            if time.time() - s["gave_up_alert"] > GIVE_UP_REALERT_S:
                alert(f"[bridge-watchdog] {label} STILL DOWN - needs a human",
                      f"{label} (port {port}, {unit}) failed {s['restarts']} automatic restarts.\n"
                      f"Last check: {why}\n{mem_line()}\n"
                      f"Bots on this account cannot trade or manage exits.\n"
                      f"Check: systemctl --user status {unit}; tail the terminal log in ~/{prefix}", dry)
                if not dry:
                    s["gave_up_alert"] = time.time()
            continue
        if time.time() - s["last_restart"] < COOLDOWN_S:
            say(f"{label}: in restart cooldown")
            continue
        if dry:
            say(f"{label}: WOULD RESTART {unit} (dry run)")
            continue
        say(f"{label}: restarting {unit} ({why})")
        s["last_restart"] = time.time()
        STATE.write_text(json.dumps(st, indent=1))
        ok, notes = restart(unit, prefix, port)
        s["hard"] = s["soft"] = 0
        s["restarts"] = 0 if ok else s["restarts"] + 1
        alert(f"[bridge-watchdog] {label} was down - restart {'OK' if ok else 'FAILED'}",
              f"{label} (port {port}) was down: {why}.\n{notes}\n{mem_line()}\n"
              + ("Bots on this account are trading again. Check any trade that missed its exit while it was down."
                 if ok else f"Will retry after {COOLDOWN_S // 60} min (attempt {s['restarts']}/{GIVE_UP_AFTER})."), dry)
    if not dry:
        STATE.write_text(json.dumps(st, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
