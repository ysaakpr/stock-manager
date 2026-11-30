# M17 decision model shadow evaluation: GPT-6.1 Terra (max effort) against Opus 5.5, 2026-11-30

**Question.** Does OpenAI GPT-6.1 Terra on Amazon Bedrock, at its highest reasoning effort, bring
a significant cost saving or better decisions as the **decision** model of the M17 AI fund
managers, against Claude Opus 5.5 (the live decider)? Owner request 2026-11-30: "test using
GPT-6.1 Terra Pro, higher reasoning mode, see if it brings any significant cost or decisioning
capabilities". This is an evaluation only. No live manager, roster model, `mandate_hash` or the
main checkout changes; every Terra run is `fm_job --dry-run --memory` and persists nothing.

It builds on the Sol shadow evaluation of 2026-11-27
(`ops/studies/m17-sol-decision-shadow-eval-2026-11-27.md`, PR #191): the same rehearsal switches
(`--decision-model`, `--past-session`, `--journal-out`), the same comparison against the live
journal, the same hash pin.

All times IST.

## 1. Pre-registered pass criteria

Written and committed on 2026-11-30 **before the first Terra decision run**. Nothing below is
changed after a run; anything learned later goes in later sections as a deviation.

**The model.** "GPT-6.1 Terra Pro" does not exist for this account (§2): the test runs
`global.openai.gpt-6.1-terra` at `reasoning_effort: max`, the highest effort it accepts.

**What runs.** The live sessions since S0, confirmed from the live journal: Fri 27, Thu 26,
Wed 25, Mon 23, Fri 20, Thu 19 and Wed 18 Nov 2026 (27 Nov is a counted live session: three
managers DECIDED, EVT answered NO_ACTION). Newest first, one at a time, so a time cut-off still
leaves the recent sessions done. Each is `python -m backtest.fm_job --dry-run --memory --no-wait
--past-session --session <D> --decision-model gpt-6-1-terra --journal-out <file>` from the branch
`m17/terra-shadow-eval`, with `DATA_ROOT=/home/ubuntu/stock-manager/data`, wrapped by a script
that records the exact wire bodies of the decision calls (`~/campaign/m17/terra-eval/`). The four
managers decide on Terra; digests and web research stay on GPT-5.6 Luna. The books are empty, as
in every `--memory` rehearsal. No run starts after 20:20 IST, and none is in flight after
21:15 IST (the live job runs at 22:00 IST and shares the Claude account limit).

**Compared against.** The Opus 5.5 live journal of the four `-10L` primaries for the same sessions.

| | Criterion | Pass if |
|---|---|---|
| (a) | Runtime failures | 0 `MANAGER_ERROR`, `MANAGER_CRASHED` or `MISSED_SESSION` across all Terra manager runs. |
| (b) | Repairs and refusals | Terra's schema repairs, summed over the sessions run, are no more than Opus's live repairs for the same sessions; **and** Terra's contract refusals as a share of its decisions (`FM_DECISION_REFUSED` / (`FM_DECISION` + `FM_DECISION_REFUSED`)) are no higher than Opus's live share for the same sessions. Counts reported as well. |
| (c) | Agreement | On the **shared candidates** (an ISIN both runs decided in the same session and book, Terra's action BUY, WATCH or PASS, and not held live: live action not HOLD, TRIM or SELL), pooled: **same action ≥ 65 %** and **same side of BUY ≥ 78 %**. A refused decision counts as decided. Fewer than 20 shared candidates is **INCONCLUSIVE**, not a pass. |
| (e) | Runtime | Every Terra manager finishes in **≤ 60 min**; every session's four managers in **≤ 4 h**; no Terra call hits the 600 s client timeout. |
| (f) | Decision coverage | Of the candidates the live Opus manager decided (BUY, WATCH or PASS, holdings excluded), pooled over all sessions run, Terra decides **≥ 70 %** with a memo and a `p_beat_bench` (accepted or refused). A `NO_ACTION` manager covers none of its book's candidates. Without coverage the Brier criterion of the pre-registration (§6) can never be scored. For scale: the Opus control of 27 Nov covered 38 of 43 (88 %) of its own live decisions. |
| (g) | Cost | Terra's decision calls (every `FM_CALL` of the four managers, repairs included), priced on the dated card at the Global CRIS rates, against Opus's live decision calls for the same sessions priced the same way. **"Significant" means cheaper by ≥ 25 %**: PASS if Terra costs ≤ 75 % of Opus. The ratio is reported either way; above 100 % it is reported as *more* expensive. Digests and research (Luna) are excluded on both sides and reported separately. |

(d), Sol's cost bar (≤ 60 %), is replaced by (g).

**Overall.** Terra is fit for a parallel A/B only if (a), (b), (c), (e) and (f) all pass. (g)
answers the owner's cost question; a FAIL on (g) alone means "no significant saving", not
"unfit". Any FAIL is reported as such.

**Early-abort rule.** If the first two sessions run (27 and 26 Nov) are NO_ACTION in all eight
manager runs and no adapter defect has been found (§3), the remaining runs are not started.
The time goes instead to one session run twice, Terra and Opus, under a **diagnostic prompt
variant** that requires a memo for every researched candidate, labelled as a variant and never
as the live prompt.

**Also read, not scored.**

- A qualitative read of 8–10 Terra decisions next to Opus's on the same name and session:
  evidence citations, reasoning, probabilities against the Amendment 3 rule (`p_beat_bench`
  against the base-rate cell plus the cited adjustments), and any decision Terra makes that
  Opus missed, or the reverse.
- Reasoning tokens against visible output, per session, and any call whose output runs away.
- Rail refusals and staged orders, and wall time per manager against Opus's.

**Known limits, stated before the runs** (the Sol evaluation's, unchanged).

- **Fresh web research.** Each rehearsal's research runs today, so the Terra managers read the
  web as of 30 Nov; the live Opus managers read it on the session's evening. This alone moved
  Opus against itself to 84 % same action / 97 % same side on 26 Nov (Sol eval §6) and
  75 % / 88 % on 2026-11-04.
- **Empty books.** The live books held names after 18 Nov; the rehearsal holds nothing. Holdings
  are left out of (c) and (f), and refusals are compared as a share in (b).
- **The Commons moved.** The lineage fix of 2026-11-25 (D46) and the pre-2025 fundamentals
  backfill of 30 Nov (#190) give some names more filing history than the live sessions had.
- **The cost comparison favours the rehearsal slightly**: the live prompts carry holdings and
  their dossiers.
- **The research vendors are live** and outside the Postgres budget ledger; Firecrawl has
  answered 402 since 25 Nov (Sol eval §9).
