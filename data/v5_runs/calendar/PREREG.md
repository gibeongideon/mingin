# §3fm Event / calendar sleeves — PRE-REGISTRATION (written 2026-12-13, before any result)

Goal: an uncorrelated sleeve for BOOK+NAS (needs corr <= ~0.07 and matched-vol lift t >= 1.65).
Data: Databento CME H1 (close_adj), daily close = last bar with hour <= 20 UTC. FOMC statement dates
scraped from federalreserve.gov (2011-2026, incl. unscheduled), file fomc_statement_dates.txt.
Discovery 2011-01-01..2022-12-31. Holdout 2023-01-01..end, opened ONCE (HOLDOUT_LOG).

Cells (long only, position held close t-1 -> close t on the event day, vol-targeted 10%/asset vol):
- C1 TOM_IDX   ES+NQ, last trading day of month + first 3 of next
- C2 PREHOL_IDX ES+NQ, trading day before a market holiday (next session > 1 business day away)
- C3 FOMC_IDX  ES+NQ, FOMC statement day
- C4 PREFOMC_IDX ES+NQ, day before + statement day
- C5 OPEX_IDX  ES+NQ, Mon-Fri of the week holding the 3rd Friday
- C6 TOM_GC    gold, TOM window
- C7 FOMC_GC   gold, FOMC statement day
- C8 TOM_ZN    10y note, TOM window
- C9 FOMC_ZN   10y note, FOMC statement day

Costs: index 1.5bp/side, gold 2bp/side, ZN 1.5bp/side, financing 3%/yr on held notional.
Controls: family_p (gross bootstrap null, net stat); PLACEBO = 500 random day-sets with the SAME count
per year from the same asset (the drift control) -> percentile of observed gross mean; halves;
sleeve_lift vs BOOK+NAS 2016-2022.
Pass = net t >= family null95 AND placebo pctile >= 95 AND both halves net > 0. Then holdout + sleeve test.
