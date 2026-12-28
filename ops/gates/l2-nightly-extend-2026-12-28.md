# OPS-L2: nightly L2 catch-up, pre-merge checks (2026-12-28)

**Verdict: built and green, NOT merged and NOT deployed.** Check (c) found that the M17 Commons
change once L2 is current. The owner's rule for that case is to stop and decide.

What is built: job `l2_extend` (weekdays 18:50, retry 20:25 IST) rebuilds every
L2 `prices_adjusted` partition whose L1 has newer bars, from its own first date, through
`materialize_isin`. No fetch, no second adjustment path.

All checks compared the live L2 with a shadow L2 extended by this branch, for session 2026-12-24.

## a. Bars: pass

- 3,551 partitions, 2,857 stale and rebuilt, 0 failed, 115,323 new bars (all NSE).
- On dates the live L2 already holds, all eight value columns are identical. No bar was lost or
  inserted inside an old span, and no first date moved.
- Every new bar equals the L1 close times its factor, and no new bar carries a factor other than 1.
- Not extended: 60 names with L1 bars and no partition (the fill's job), and 1 retired partition.

## b. Implied splits: pass

None newly appears. The 40 partitions with implied splits already carried the same ones.
The share-basis guard, dry-run on both lakes, gives the same 52 quarantines and 13 admissions.

## c. Inputs of the running tests

**Both momentum paper books: identical.** Signal, regime, ranking and the orders of a rebalance from
an empty book match byte for byte (hash seed fixed, because the signal is listed in set order).

**M17 Commons: different, for two reasons.**

1. **A rights-issue name comes back.** INE0LXG01040 (Ola Electric, rights 2:25, ex 2026-10-13) is
   excluded today and would enter the universe (1,564 to 1,565 names).
   - Why: `analyst/commons/sources.py` (`_plan`) flags a rights issue or demerger only when it is ex
     *after* the name's last L2 bar. Ola's L2 ends 2026-10-01. Once L2 is current, nothing is after
     it, so the flag never fires.
   - Which is right: the written rule (M17.11) says exclude. But it is applied unevenly today:
     23 other universe names with such an action in the last year are included, because their L2
     already runs past it. Ola was excluded in every Commons build from S0 to 2026-12-24.
   - Looking ahead, extending L2 every evening would switch the exclusion off for every future
     rights issue and demerger, so a demerger's price drop would read as a real fall.
2. **30 names get a corrected price.** Where L2 has no bar, the Commons take the first NSE row by
   series name, so a block-deal row (`BL`) wins over the normal close (`EQ`).
   - Example, Reliance on 2026-12-24: block price 1,225.20, close 1,228.80. The 1-week return is
     shown as -1.51 %; the right value is -1.22 %.
   - Which is right: the shadow. This is an existing Commons bug that a current L2 hides.
   - Size: up to 45 name-sessions, 38 names, on 22 sessions since S0. The largest gap is 14 %.

Effect on 2026-12-24: the shortlist holds the same 40 names, with places 12 and 13 swapped. Screens
S1 to S5 are the same lists in the same order. Percentile ranks and breadth move in the third or
fourth decimal. The "L2 ends before ..." gap line drops from 1,563 to 39 names, as intended.

With Ola's partition left as it is live, the universe and the shortlist order are the same as today;
what remains is the price correction (2) and that gap line.

## d. Run time

| Run | Partitions | Time |
|---|---|---|
| Full catch-up | 2,857 | 5 min 28 s |
| Normal one-session night | 2,757 | 5 min 40 s (box busy with other checks) |
| Nothing new | 0 | 1.5 s |

Peak memory 1.3 GB. The one-session run ended byte-identical to the full catch-up. The job stops
itself after 35 minutes.

## Forecasts it would unblock

Of the 23 decisions deferred on 2026-12-24, 22 have both closes in the shadow L2. The other,
INE035801013 (decided 2026-12-02), moved to the trade-to-trade series (`BE`). L2 holds `EQ` bars
only, so a name in that series cannot be scored by this fix.

## M17 record

The 21 mandate hashes are identical on `origin/main` and this branch. No M17 record was written: the
fix is not live. The repo has no supported way to journal a Commons fix (the 2026-11-25 one is a
runbook row), so on deploy this needs a row in `ops/runbooks/m17-fund-managers.md` and a
clarifying note in the pre-registration, covering both the scoring delay from 2026-11-18 and any
Commons change accepted below.

## Decision for the owner

- **A (recommended): deploy, but leave out a name whose rights issue or demerger is newer than its
  L2** until the Saturday refresh rebuilds it, as happens now. The universe stays as the managers
  have seen it since S0. Small extra change in the platform job. Forecasts on a left-out name wait.
- **B: deploy as built.** Ola enters, and the exclusion stops working for future events.
- **C: do not deploy.** Forecasts keep getting stuck and need one-off rebuilds.

A and B both correct the block-deal prices from the first night, mid-window. §7 allows that as a
journaled Commons fix; the decisions already made stand.
