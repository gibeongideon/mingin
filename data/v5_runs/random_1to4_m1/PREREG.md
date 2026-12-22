# PREREG: random entries, 1:4 R bracket, gold M1 (2026-12-22, before any run)
User: "a tight 1:4R with random entries on the 1M timeframe, such that it either hits +4 or loses −1".
- Data: OANDA XAUUSD M1 (mid) 2015-01-01 → 2026-11. Entry at the next M1 open after a random timestamp; Mon-Fri only,
  skipping 16:30-18:30 NY (close/rollover). 20,000 random entries per cell, direction 50/50 (seed fixed).
- Bracket: stop = k × ATR14(M1) at entry, k ∈ {1, 2, 3, 5, 10}; target = 4 × stop. Stop gapped through → filled at the bar
  open (worse). Both touched in one bar → counted as a LOSS (conservative); the share is reported. Unresolved after 5
  days (7,200 bars) → closed at market.
- Cost: Goat XAUUSD spread $0.34 = 0.85bp of price per round trip, in R = 0.85bp × price / stop. Swap ignored (reported:
  the median holding time).
- Reported per cell: hit rate vs the gross break-even 1/5 = 20% and the net break-even (1 + cost_R)/5; expectancy gross and
  net in R with t; long and short separately; both halves (2015-2020, 2021-2026).
- Pass = net expectancy > 0 with t > 2 in both halves. **Expectation: 0/5.** Random entry with a symmetric fixed bracket
  has gross expectancy ≈ 0 (the price is close to a martingale, plus gold's small drift for longs), so net ≈ −cost_R,
  which is largest for the tightest stop.
