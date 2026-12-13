import unittest
"""The live scalp bot's features must be IDENTICAL to the research features it was validated on."""
import numpy as np
import pandas as pd

from scripts import v5_scalp_detector as R
from scripts import v5_scalp_executor as X


def _bars(n=6000, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-03-02 00:00", periods=n, freq="1min")
    c = 3000 * np.exp(np.cumsum(rng.normal(0, 3e-4, n)))
    o = np.r_[c[0], c[:-1]]
    h = np.maximum(o, c) * (1 + rng.uniform(0, 2e-4, n))
    l = np.minimum(o, c) * (1 - rng.uniform(0, 2e-4, n))
    return pd.DataFrame(dict(open=o, high=h, low=l, close=c), index=idx)


def test_features_identical():
    d = _bars()
    a1, a2 = R.atr15(d), X.atr15(d)
    np.testing.assert_allclose(a1, a2, equal_nan=True)
    np.testing.assert_allclose(R.ml_features(d, 1, a1), X.ml_features(d, 1, a2), equal_nan=True)


def test_kill_rules():
    rows = [dict(event="fill", slip_bp="4.0")] * 40
    assert X.kill_status(rows) is not None
    assert X.kill_status([dict(event="fill", slip_bp="0.5")] * 40) is None
    assert X.kill_status([dict(event="closed", R="-1.0")] * 30) is not None


class TestPSI(unittest.TestCase):
    def test_psi_same_and_shifted(self):
        from scripts.v5_scalp_executor import psi, drift_table
        rng = np.random.default_rng(1)
        a, b = rng.normal(size=50_000), rng.normal(size=20_000)
        self.assertLess(psi(a, b), 0.01)
        self.assertGreater(psi(a, b + 1.0), 0.20)
        ref = rng.normal(size=(5000, 10)); cur = ref.copy(); cur[:, :3] += 2
        _, bad = drift_table(ref, cur)
        self.assertEqual(bad, 3)
