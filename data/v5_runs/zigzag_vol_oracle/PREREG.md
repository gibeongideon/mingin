# PREREG: volatility forecasting for the ZigZag — ORACLE FIRST (control #5) (2026-12-22, before any run)
User: "try volatility forecasting". Book side already closed by oracle (§3cg: perfect forward-risk foresight +0.085
dSharpe t +0.68 on the champion; §3ab range estimators = 2022+ artifact). The ZigZag side was never oracle-tested, and the
one ZigZag lift that works (downside-vol taper) is a vol signal.

Base = live arm S (thr .60, 3 ATR trail, TP 4.3R, hold 120, breaker, taper + LIN), CME 2012-26 ($0.25) + Switch 2018-26
($0.34). PERFECT-FORESIGHT cells (they use the future; no model):
- O1 SIZE: extra multiplier = trailing 48-bar realised vol / FORWARD 48-bar realised vol, clipped [0.5, 2], on top of
  the incumbent weights (risk ∝ 1/true coming vol).
- O2 TAPER: the taper reads FORWARD 120-bar downside vol vs the trailing rolling-2000 median of 120-bar downside vol,
  instead of trailing downside vol (half size when the coming downside vol is high).
- O3 STOP: stop and trail distance use the FORWARD 24-bar mean true range instead of ATR14 (stops sized to the
  volatility the trade will actually meet).
Gate (control #5): dSharpe ≥ +0.20 with matched-vol t ≥ 2.5 vs the incumbent, in BOTH sources. If no cell clears it,
vol forecasting for the ZigZag is CLOSED without fitting a model. If one clears, the next step (separate prereg) fits
HAR-RV / GARCH / HistGB / a foundation model to that target and measures what share of the oracle each captures.
