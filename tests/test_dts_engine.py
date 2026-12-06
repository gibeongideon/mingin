"""Known-answer tests: scripts/dts_engine.py must equal the day-trader-skill pack's own code.

1. The TSLA fixture (60 days of 5-minute bars to 2026-10-19): the vendor's history_replay gives
   59 sessions, 33 triggers, 13 target / 15 stop / 5 neither, avg R -0.062. Our engine in mode="history"
   must give the same trades, bar for bar.
2. Random sessions: ours vs the vendor's history_replay for every stop rule / target the replay supports.
3. exit.py::compute: our live-mode stop and target equal the vendor's for random ORs and entries.
"""
from __future__ import annotations

import gzip
from decimal import Decimal
import importlib.util
import json
import random
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import dts_engine as E  # noqa: E402

VENDOR = ROOT / "external" / "day-trader-skill"


def vload(folder, name):
    spec = importlib.util.spec_from_file_location("v_" + name, VENDOR / folder / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@unittest.skipUnless(VENDOR.exists(), "vendor copy missing: git clone into external/day-trader-skill")
class TestAgainstVendor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tm = vload("trader-timemachine", "timemachine")
        cls.ex = vload("trader-exit", "exit")
        fx = VENDOR / "tests" / "fixtures" / "trader-timemachine" / "TSLA-60d5m.json.gz"
        with gzip.open(fx, "rt", encoding="utf-8") as fh:
            res = json.load(fh)["chart"]["result"][0]
        _, bars, _ = cls.tm.parse_bars(res, cls.tm.parse_now("2026-10-19 10:50"))
        days = cls.tm.split_sessions(bars)
        cls.sessions, _ = cls.tm.full_sessions(days, "2026-10-19")

    @staticmethod
    def to_array(sessions):
        S = np.zeros((len(sessions), E.SESSION_BARS, 6))
        for d, (_, D) in enumerate(sessions):
            for i, b in enumerate(D):
                S[d, i, :5] = (b["o"], b["h"], b["l"], b["c"], b.get("v") or 0)
        return S, [d for d, _ in sessions]

    def compare(self, sessions, rule_v, rule_e, last=77):
        h = self.tm.history_replay(sessions, rule_v, last)
        S, dates = self.to_array(sessions)
        ours = E.run_sessions(S, dates, rule_e)
        self.assertEqual(len(ours), h["triggered"])
        for a, b in zip(ours, h["trades"]):
            self.assertEqual(a["date"], b["date"])
            self.assertAlmostEqual(a["entry"], b["entry"], places=6)
            self.assertAlmostEqual(a["stop"], b["stop"], places=6)
            self.assertAlmostEqual(a["target"], b["target"], places=6)
            self.assertEqual(a["outcome"], b["outcome"])
            self.assertAlmostEqual(round(a["R"], 2), b["R"], places=6)
        return h, ours

    def test_tsla_fixture_known_answer(self):
        rule_v = {"setup": "orb", "or_minutes": 15, "stop_rule": "or_mid", "target_r": 1.0}
        h, ours = self.compare(self.sessions, rule_v, E.Rule(mode="history"))
        self.assertEqual((h["sessions"], h["triggered"], h["target"], h["stop"], h["close"]), (59, 33, 13, 15, 5))
        self.assertEqual(h["avg_R"], -0.062)
        self.assertAlmostEqual(round(float(np.mean([round(t["R"], 2) for t in ours])), 3), -0.062)

    def test_random_sessions_all_rules(self):
        rng = random.Random(7)
        sessions = []
        for d in range(120):
            p, D = rng.uniform(20, 400), []
            for i in range(78):
                o = round(p, 2)
                c = round(max(1.0, o * (1 + rng.gauss(0, 0.004))), 2)
                hi = round(max(o, c) * (1 + abs(rng.gauss(0, 0.002))), 2)
                lo = round(min(o, c) * (1 - abs(rng.gauss(0, 0.002))), 2)
                D.append({"o": o, "h": hi, "l": lo, "c": c, "v": rng.randint(1, 9999)})
                p = c
            sessions.append((f"2025-{1 + d // 28:02d}-{1 + d % 28:02d}", D))
        for stop_rule, pct in (("or_mid", 0), ("or_low", 0), ("pct", 0.8)):
            for tr in (1.0, 2.0, 1.5):
                rv = {"setup": "orb", "or_minutes": 15, "stop_rule": stop_rule, "target_r": tr, "stop_pct": pct}
                re_ = E.Rule(stop_rule=stop_rule, stop_param=pct, target_r=tr, mode="history")
                self.compare(sessions, rv, re_)
        rv = {"setup": "orb", "or_minutes": 30, "stop_rule": "or_mid", "target_r": 2.0}
        self.compare(sessions, rv, E.Rule(or_minutes=30, target_r=2.0, mode="history", until_slot=70), last=70)

    def test_exit_compute_matches(self):
        rng = random.Random(11)
        for _ in range(500):
            ol = round(rng.uniform(10, 500), 2)
            oh = round(ol * (1 + rng.uniform(0.002, 0.03)), 2)
            e = round(oh * (1 + rng.uniform(0.0001, 0.01)), 2)
            for tr in (1.0, 2.0):
                v = self.ex.compute(Decimal(str(e)), "or_mid", None, "r", Decimal(str(tr)), or_high=Decimal(str(oh)), or_low=Decimal(str(ol)))
                s = E.cents_away((oh + ol) / 2, True)
                t = E.half_up(e + tr * (e - s))
                self.assertAlmostEqual(float(v["stop"]), s, places=6)
                self.assertAlmostEqual(float(v["target"]), t, places=6)


if __name__ == "__main__":
    unittest.main()


class TestFastKernel(unittest.TestCase):
    """run_fast (numba, used by the grid search) must equal one_session (verified against the vendor above)."""

    def test_kernel_equals_reference(self):
        rng = np.random.default_rng(3)
        nd = 150
        S = np.zeros((nd, E.SESSION_BARS, 6))
        for d in range(nd):
            p = rng.uniform(20, 300)
            for i in range(E.SESSION_BARS):
                o = round(p, 2)
                c = round(max(1.0, o * (1 + rng.normal(0, 0.004))), 2)
                S[d, i, :5] = (o, round(max(o, c) * (1 + abs(rng.normal(0, 0.002))), 2),
                               round(min(o, c) * (1 - abs(rng.normal(0, 0.002))), 2), c, rng.integers(1, 9999))
                p = c
        for cents in (True, False):
            for orm in (5, 15, 30, 60):
                for stop, sp in (("or_mid", 0), ("or_low", 0), ("atr", 1.0), ("atr", 2.0), ("pct", 0.7)):
                    for tr in (1.0, 2.0, 3.0, float("inf")):
                        for vx in (0.0, 1.5):
                            for lg in (True, False):
                                r = E.Rule(or_minutes=orm, stop_rule=stop, stop_param=sp, target_r=tr,
                                           min_volume_x=vx, long=lg, cents=cents)
                                f, sl, en, rk, R, _ = E.run_fast(S, r)
                                for d in range(nd):
                                    ref = E.one_session(S[d], r)
                                    self.assertEqual(bool(f[d]), ref is not None, (r, d))
                                    if ref is not None:
                                        self.assertEqual(sl[d], ref["slot"])
                                        self.assertAlmostEqual(R[d], ref["R"], places=9)
                                        self.assertAlmostEqual(rk[d], ref["risk"], places=9)


@unittest.skipUnless(VENDOR.exists(), "vendor copy missing")
class TestTimeMachinePort(unittest.TestCase):
    """Our numpy Time Machine vs the pack's TSLA reel numbers (10,000 replays: target 29.4 %, stop 25.5 %)."""

    def test_tsla_probabilities_within_mc_error(self):
        from scripts import dts_timemachine as TM
        tm = vload("trader-timemachine", "timemachine")
        fx = VENDOR / "tests" / "fixtures" / "trader-timemachine" / "TSLA-60d5m.json.gz"
        with gzip.open(fx, "rt", encoding="utf-8") as fh:
            res = json.load(fh)["chart"]["result"][0]
        _, bars, _ = tm.parse_bars(res, tm.parse_now("2026-10-19 10:50"))
        sessions, _ = tm.full_sessions(tm.split_sessions(bars), "2026-10-19")
        P = np.array([[[b["o"], b["h"], b["l"], b["c"]] for b in D] for _, D in sessions])
        mc = TM.simulate(TM.ratios(P), 364.18, 358.32, 370.04, 8, 77, replays=10000, seed=1)
        self.assertAlmostEqual(mc["p_target"], 0.294, delta=0.015)
        self.assertAlmostEqual(mc["p_stop"], 0.255, delta=0.015)
