#!/usr/bin/env python3
"""IDEA INTAKE: has this idea (or its family) already been tested here, can it be executed, and what must the
pre-registration say? Run BEFORE writing any research code (RULES.MD: anti-repetition search + executability gate).

Searches, with every keyword (case-insensitive; a hit needs ALL --all words or ANY of the plain words):
  * memory index    ~/.claude/projects/<repo>/memory/MEMORY.md   (one line per verdict, the fastest map)
  * RANK.MD rows    (the laws, bounds and live findings)
  * V5_FINDINGS     '### ' section titles and the "Do not re-open" list
Classifies each hit DEAD / LIVE / LEAD / LAW from its own words, then a symbol census check on Switch
(spread bp, swap/carry, trade_mode) for every --symbol. Verdict:
  NO-GO           a DEAD hit matches and no --new-angle is given (quote it, stop)
  GO-WITH-PREREG  otherwise; --write <study> creates data/v5_runs/<study>/PREREG.md from the template
The agent still has to READ the cited sections: this tool finds them, it does not judge them.

    .venv/bin/python scripts/idea_intake.py ict sweep liquidity
    .venv/bin/python scripts/idea_intake.py --all weekend flat book --symbol XAUUSDs --symbol BRENTs
    .venv/bin/python scripts/idea_intake.py gold london breakout --new-angle "book-lift yardstick, not standalone" --write gold_london_orb
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
MEM = Path.home() / ".claude" / "projects" / ("-" + str(ROOT).strip("/").replace("/", "-").replace("_", "-")) / "memory" / "MEMORY.md"
CENSUS = ROOT / "data" / "v5_runs" / "symbol_census" / "switch_census.csv"

DEAD = re.compile(r"disproven|dead|fails?\b|failed|closed|no edge|no survivor|refuted|artifact|backwards|"
                  r"do not re-?open|don.t|killed|kills?\b|sub-?cost|worthless|tautology|leak|fake|0/\d+|coin flip|ruins?", re.I)
LIVE = re.compile(r"\blive\b|deployed|running|champion|forward test", re.I)
LEAD = re.compile(r"\blead\b|promising|qualified|revived|survivor|passes|real\b", re.I)
LAW = re.compile(r"control #|\blaw\b|rule|bound|=\s*control", re.I)


def classify(text: str) -> str:
    if DEAD.search(text):
        return "DEAD"
    if LAW.search(text):
        return "LAW"
    if LIVE.search(text):
        return "LIVE"
    if LEAD.search(text):
        return "LEAD"
    return "INFO"


def sources() -> list[tuple[str, str]]:
    out = []
    if MEM.exists():
        out += [("memory", ln.strip()) for ln in MEM.read_text().splitlines() if ln.startswith("- [")]
    rank = ROOT / "RANK.MD"
    if rank.exists():
        out += [("RANK", ln.strip()) for ln in rank.read_text().splitlines() if re.match(r"\|\s*\d+\s*\|", ln)]
    v5 = ROOT / "V5_FINDINGS.md"
    if v5.exists():
        lines = v5.read_text().splitlines()
        for i, ln in enumerate(lines, 1):
            if ln.startswith("### ") or ln.lstrip().startswith(("5. Do **not**", "6. Do **not**", "7. Do **not**",
                                                                  "8. Do **not**", "9. Do **not**")):
                out.append((f"V5_FINDINGS:{i}", ln.strip()))
    return out


def search(words: list[str], require_all: bool) -> list[tuple[str, str, str]]:
    hits = []
    for src, text in sources():
        low = text.lower()
        found = [w for w in words if w.lower() in low]
        if (require_all and len(found) == len(words)) or (not require_all and found):
            hits.append((src, classify(text), text, len(found)))
    hits.sort(key=lambda h: (-h[3], h[1] != "DEAD"))
    return [(s, c, t) for s, c, t, _ in hits]


def census(symbols: list[str]) -> list[str]:
    if not symbols:
        return []
    c = pd.read_csv(CENSUS)
    out = []
    for s in symbols:
        row = c[c.name.str.upper() == s.upper()]
        if row.empty:
            near = c[c.name.str.upper().str.startswith(s.upper()[:4])].name.head(6).tolist()
            out.append(f"  {s}: NOT on Switch (classic census). Near: {near}")
            continue
        r = row.iloc[0]
        out.append(f"  {s}: spread {r.spread_bp:.2f}bp, carry {r.carry_pct_yr:+.2f}%/yr ({r.swap_mode_name}), "
                   f"trade_mode {r.trade_mode} {'FULL' if r.trade_mode == 4 else 'NOT TRADABLE'}, min notional {r.min_notional:,.0f}")
    return out


PREREG = """# PREREG — {study} (written {date}, BEFORE any result is seen)

**Idea.** {idea}
**New angle vs the closed work it resembles.** {angle}

## Oracle ceiling first (control #5)
Hindsight-trade the label/target with perfect foresight at venue cost. If the oracle cannot clear cost, stop.

## Event set and cells (fixed now; the trial count is the family size)
- Cells: <list every cell>   -> family size K = <n>
- Instruments / data source (single provenance, census symbol): <...>
- Discovery: <start> .. <end>.  HOLDOUT: last 12 months, opened ONCE, logged here.

## Costs (deterministic, never inside the bootstrap)
- Venue: Switch census bp / Goat (user rule 2026-11-28) / real shares. 2x cost must survive.

## Controls (src/evaluation/controls.py)
- family_p (gross bootstrap, net statistic), both halves, drift/hold baseline, random-filter or placebo control,
  matched-vol paired t for any overlay, fixed event set for any exit test, intrabar_leak / daily_bar_check on data.
- Book yardstick: scripts/sleeve_test.py (matched-vol t >= 1.65 vs BOOK+NAS earns a slot).

## Pass bar
Family p < 0.05 AND both halves > 0 AND 2x cost > 0 AND beats drift/hold AND holdout > 0
(AND sleeve_test t >= 1.65 for a deployment proposal).

## Hits found by idea_intake
{hits}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("words", nargs="+")
    ap.add_argument("--all", action="store_true", help="require ALL words in a hit")
    ap.add_argument("--symbol", action="append", default=[])
    ap.add_argument("--new-angle", default="")
    ap.add_argument("--write", default="", help="study folder name for a PREREG.md stub")
    a = ap.parse_args()
    hits = search(a.words, a.all)
    print(f"IDEA INTAKE: {' '.join(a.words)}  ({len(hits)} hits)")
    for src, cls, txt in hits[:25]:
        print(f"  [{cls:<4}] {src:<18} {txt[:170]}")
    if len(hits) > 25:
        print(f"  ... {len(hits) - 25} more (narrow with --all)")
    for ln in census(a.symbol):
        print(ln)
    dead = [h for h in hits if h[1] == "DEAD"]
    if dead and not a.new_angle:
        verdict = "NO-GO"
        why = f"{len(dead)} DEAD hit(s); read them. To proceed, state what is materially different with --new-angle."
    else:
        verdict = "GO-WITH-PREREG"
        why = "no closed family matched" if not dead else f"closed family matched; new angle: {a.new_angle}"
    print(f"VERDICT: {verdict} - {why}")
    if a.write and verdict != "NO-GO":
        d = ROOT / "data" / "v5_runs" / a.write
        d.mkdir(parents=True, exist_ok=True)
        f = d / "PREREG.md"
        if f.exists():
            print(f"  {f} exists; not overwritten")
        else:
            f.write_text(PREREG.format(study=a.write, date=pd.Timestamp.today().date(), idea=" ".join(a.words),
                                       angle=a.new_angle or "(none: no closed family matched)",
                                       hits="\n".join(f"- [{c}] {s}: {t[:200]}" for s, c, t in hits[:15]) or "- none"))
            print(f"  wrote {f.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
