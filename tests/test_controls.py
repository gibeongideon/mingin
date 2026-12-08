"""Known-answer tests for src/evaluation/controls.py (the canonical copy of every control).

1. Each copied control equals its original script's function on random data (they must never drift).
2. §3fd NAS100 survivor: OR60_atr1_EOD_v0 on OANDA M5, discovery < 2025-11-14, Switch 0.64bp -> net SR +0.85,
   2x cost +0.61 (verdict_card on the real series).
3. §3fd Phase 3: BOOK+NAS at equal risk -> SR +1.89, matched-vol paired t vs BOOK +1.85 (sleeves_daily.csv).
4. The Yahoo quarterly trap is refused by daily_bar_check.

    .venv/bin/python -m unittest tests.test_controls -v
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from src.evaluation import controls as K  # noqa: E402

SLEEVES = ROOT / "data" / "v5_runs" / "dts" / "combine" / "sleeves_daily.csv"


class CopiesEqualOriginals(unittest.TestCase):
    def test_reality_check_and_family_p(self):
        from scripts.dts_family_a import family_test
        from scripts.v5_intraday_m1 import reality_check as orig
        rng = np.random.default_rng(3)
        A = rng.normal(0.0002, 0.01, (600, 6))
        t1, m1 = K.reality_check(A, n=200, blk=5, seed=7)
        t2, m2 = orig(A, n=200, blk=5, seed=7)
        np.testing.assert_allclose(t1, t2)
        np.testing.assert_allclose(m1, m2)
        G = pd.DataFrame(A, columns=list("abcdef"))
        C = pd.DataFrame(np.full_like(A, 0.0001), columns=G.columns)
        p_orig, best_orig = family_test(G, C, "t", [])
        f = K.family_p(G, C)
        self.assertEqual(f["best"], best_orig)
        self.assertAlmostEqual(f["p"], p_orig)

    def test_maxstat_signed(self):
        from scripts.v5_exog_signals import maxstat_signed as orig
        rng = np.random.default_rng(4)
        store = {f"c{i}": rng.normal(0.01 * i, 1, 400) for i in range(4)}
        self.assertEqual(K.maxstat_signed(store, 100, 20, 5), orig(store, 100, 20, 5))

    def test_paired_t(self):
        rng = np.random.default_rng(5)
        idx = pd.bdate_range("2020-01-01", periods=500)
        a, b = pd.Series(rng.normal(0.001, 0.02, 500), idx), pd.Series(rng.normal(0.0005, 0.01, 500), idx)
        # inline copy of scripts/v5_btc_two_cell.py:86 (importing that script pulls the champion stack)
        d = a * (b.std() / a.std()) - b
        t = d.mean() / (d.std(ddof=1) / np.sqrt(len(d)))
        self.assertAlmostEqual(K.paired_t(a, b)[0], t)

    def test_intrabar_leak(self):
        rng = np.random.default_rng(6)
        c = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, 1000)))
        d = pd.DataFrame(dict(close=c, high=c * 1.005, low=c * 0.995))
        self.assertLess(K.intrabar_leak(d), 0.15)
        # forward-stamped bar: where the close sits in its range already tells tomorrow's sign
        nxt = np.r_[np.sign(np.diff(c)), 0.0]
        pos = 0.5 + 0.35 * nxt + rng.normal(0, 0.1, len(c))
        rng_w = c * 0.01
        leak = pd.DataFrame(dict(close=c, low=c - pos * rng_w, high=c + (1 - pos) * rng_w))
        self.assertGreater(K.intrabar_leak(leak), 0.15)


class KnownAnswers(unittest.TestCase):
    def test_nas100_survivor(self):
        from scripts import dts_engine as E
        from scripts.dts_family_a import HOLD_OANDA, cell_rule, index_book
        from scripts.dts_family_e import BP, NAS_CELL, sessions
        days, S = sessions("NAS100USD", "America/New_York", 570)
        g, c, _ = index_book(days, S, E.run_fast(S, cell_rule(NAS_CELL, cents=False)), BP["NAS100USD"])
        disc = g.index < HOLD_OANDA
        ok, card = K.verdict_card("NAS100 OR60_atr1_EOD_v0", g[disc], c[disc])
        self.assertAlmostEqual(K.sharpe(g[disc] - c[disc]), 0.85, delta=0.01, msg=card)
        self.assertAlmostEqual(K.sharpe(g[disc] - 2 * c[disc]), 0.61, delta=0.01, msg=card)
        self.assertTrue(ok, card)

    def test_book_plus_nas(self):
        df = pd.read_csv(SLEEVES, index_col=0, parse_dates=True)
        z = df / (df.std() * np.sqrt(252)) * 0.10
        r = z[["BOOK", "NAS"]].mean(axis=1)
        r = r * (0.10 / (r.std() * np.sqrt(252)))
        self.assertAlmostEqual(K.sharpe(r), 1.89, delta=0.01)
        self.assertAlmostEqual(K.paired_t(r, z["BOOK"])[0], 1.85, delta=0.01)

    def test_residual_alpha_hac(self):
        rng = np.random.default_rng(3)
        idx = pd.bdate_range("2010-01-01", periods=3000)
        X = pd.DataFrame({"BOOK": rng.normal(0, 0.01, 3000)}, index=idx)
        pure_beta = 0.8 * X["BOOK"] + rng.normal(0, 0.005, 3000)        # no alpha: t ~ 0
        with_alpha = pure_beta + 0.0005                                 # 12.6%/yr alpha: t large
        a0, a1 = K.residual_alpha_hac(pure_beta, X), K.residual_alpha_hac(with_alpha, X)
        self.assertLess(abs(a0["t_alpha"]), 2.5)
        self.assertGreater(a1["t_alpha"], 4)
        self.assertAlmostEqual(a1["betas"]["BOOK"], 0.8, delta=0.05)

    def test_verdict_card_blocking(self):
        idx = pd.bdate_range("2023-01-01", periods=500)                 # ~2 years: must block
        g = pd.Series(np.random.default_rng(5).normal(0.002, 0.01, 500), index=idx)
        ok, txt = K.verdict_card("short", g, pd.Series(0.0, index=idx), n_events=12)
        self.assertFalse(ok)
        self.assertIn("years of discovery (>= 5)", txt)
        self.assertIn("events (>= 30)", txt)
        self.assertIn("too-good check", txt)

    def test_quarterly_bars_refused(self):
        with self.assertRaises(AssertionError):
            K.daily_bar_check(pd.date_range("2000-01-01", periods=100, freq="QS"))
        K.daily_bar_check(pd.bdate_range("2020-01-01", periods=100))


if __name__ == "__main__":
    unittest.main()
