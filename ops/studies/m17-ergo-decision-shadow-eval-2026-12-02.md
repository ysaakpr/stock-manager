# M17 decision model shadow evaluation: Amazon Ergo-1.0 against Opus 5.5, 2026-12-02

**Status: Ran 2026-12-02 (analysed 2026-12-03). Verdict: not fit for a parallel cohort on the
live settings.** Recommendation in §10; no decision taken.

**Question.** Is Amazon Ergo-1.0 on Amazon Bedrock fit to be the **decision** model of the M17 AI
fund managers, against Claude Opus 5.5 (the live decider)? Owner request 2026-12-02: "Try aws
ergo as the decision model against opus." This is an evaluation only. No live manager, roster
model, `mandate_hash` or the main checkout changes; every Ergo rehearsal is `fm_job --dry-run
--memory` and persists nothing, and every replay is a single Bedrock call on a recorded request.

It reuses the method, flags, scripts and criteria of the Sol (2026-11-27) and Terra (2026-11-30)
evaluations (`ops/studies/m17-sol-decision-shadow-eval-2026-11-27.md`,
`ops/studies/m17-terra-decision-shadow-eval-2026-11-30.md`; D47).

All times IST.

**Result.** Tier 1 (the primary, paired replay) ran in full: 17 recorded final-round requests,
Ergo at `high` against Opus 5.5 on the identical bytes. **On the live settings Ergo fails
criteria (a) and (f).** Seven of its 17 finals ran past the 64,000-token output ceiling every
live Bedrock call is sent with and came back incomplete (in the live job, each would be a
`MANAGER_ERROR`), and two more answered `NO_ACTION`, so it wrote a memo and a probability for
**38 %** of the names Opus decided (bar: 70 %). Where it did decide, it agreed with Opus on
**71 %** of actions and **91 %** of sides of BUY (185 names; bars 65 % / 78 %: pass), at **31 %**
of Opus's cost for the same finals (pass). Re-run at a 128,000-token ceiling (a deviation),
nothing truncated, but three of those seven answered `NO_ACTION`, so coverage reached only
**60 %**: still a fail. Under the write-every-memo prompt variant (not the live prompt, 128k),
Ergo covered 100 % at 77 % / 93 % agreement and 36 % of Opus's cost.

**Tier 2 did not test Ergo.** The six full rehearsals (1 Dec, 30, 27, 26, 25, 23 Nov) were started
without `--decision-model amazon-ergo-1-0`: the wrapper takes the switch as an extra argument and
the chain that launched them did not pass it (every log reads `args=`, no
`fm_world.rehearsal_decision_model` line, and every decision call is
`global.anthropic.claude-opus-5-5`). They are therefore **an Opus 5.5 control**: Opus rehearsed
against its own live journal over six sessions, with research off Firecrawl. That is a useful
noise floor (§6) but **no Tier-2 criterion is scored for Ergo**. The 6 × 4 "DECIDED" managers are
Opus's.

**Opus vs Sol vs Terra vs Ergo** (decision calls; agreement and coverage are with Opus on the
same request where stated, otherwise with the live Opus journal):

| | Opus 5.5 (live; `high`) | GPT-6.1 Sol (`high`, 27 Nov) | GPT-6.1 Terra (`max`, 30 Nov) | Amazon Ergo-1.0 (`high`, this eval) |
|---|---|---|---|---|
| Price per MTok (in / cache write / cache read / out) | $4 / 5 / 0.20 / 20 | $2 / 2.50 / 0.10 / 10 | $1 / 1.25 / 0.05 / 5 | **$1 / 1.25 / 0.03 / 3** |
| Decision cost a night | $5.44 live (6 sessions, 23 Nov–1 Dec) | $2.86 (53 %) | $3.83 (71 %) | **not measured** (Tier 2 ran Opus); finals at **30–31 %** of Opus's on the same requests (36 % under the variant); about $1.7–2.5 a night estimated (§8) |
| Answers that were not decisions | 1 NO_ACTION of 28 live; 0 of 17 on these requests | 24 of 24 NO_ACTION | 10 of 16 NO_ACTION | **9 of 17**: 7 truncated at 64k + 2 NO_ACTION; at 128k, 5 NO_ACTION |
| Coverage of Opus's candidates | 81 % (Opus rehearsal vs its live journal, 6 sessions, this eval) | 0 % | 35 % vs live | **38 %** same requests, live settings; **60 %** at 128k; 100 % variant |
| Same action / side of BUY | 76 % / 90 % (that control, 200 names); 84 % / 97 % (26 Nov control) | — | 63 % / 93 % vs live; **83 % / 97 %** same requests | **71 % / 91 %** same requests (185 names; 289 at 128k, same rates); 77 % / 93 % variant |
| BUYs on the 17 requests | 24 | — | — | 16 at 64k; 28 at 128k; 33 variant |
| Final-round call | 179–416 s | — | 5.5–7 min (decided) | **39–151 s** at 64k; up to 221 s at 128k |
| Minutes a manager | 4.1–9.6 live (30 Nov, 1 Dec) | 4.0–14.3 | 18–39 | not measured |
| Output that is reasoning | — | 67 % | 86 % | 63 % (finals, 128k); output 1.8× Opus's on the same requests |
| Spend of this eval | | | | Ergo ≈ $18, Opus ≈ $37 (of it $32 the unintended Tier-2 control), Luna $2.02, Firecrawl 0 credits |

**If the owner still wants an Ergo A/B** (a parallel cohort under new manager ids), it needs a
per-route 128,000-token request ceiling, the write-every-memo prompt and a real Ergo Tier 2 first;
it would add about **$50–65 a month** (estimated, §10) on top of Opus's unchanged ~$118.

## 1. Pre-registered pass criteria

Written and committed on 2026-12-02 **before the first Ergo decision run** (route probes only
before it; §2). Nothing below is changed after a run; anything learned later goes in later
sections as a deviation.

**The model and effort.** `global.amazon.ergo-1.0` (route `amazon-ergo-1-0`) on bedrock-runtime's
OpenAI-compatible Chat Completions, `reasoning_effort: high`, the effort Opus 5.5 decides at live:
a like-for-like test. Terra showed `max` slower and no better. One extra session at `xhigh` is
optional, only if time allows after the main runs, and is reported separately.

**What runs, in two tiers, one batch at a time** (`uptime` and the running `fm_job`/backfill/
campaign processes checked before each). Logs under `~/campaign/m17/ergo-eval/`. No run in
flight after **21:15 IST** (the live job runs at 22:00 IST and shares the Claude account limit).

- **Tier 1, paired replay (primary).** The recorded final-round decision requests are replayed
  byte for byte (`replay.py`, through the real `BedrockLLM.complete`, Bedrock only) to Ergo:
  the 16 Terra manager-session finals of 23, 25, 26 and 27 Nov
  (`~/campaign/m17/terra-eval/capture-terra-<session>/0{04,08,12,16}-…manager_decisions.json`)
  and the one recorded Sol final (26 Nov BRK, `capture-diagsol-2026-11-26/004`): 17 requests.
  The Opus 5.5 answers to the same 17 requests are the Terra evaluation's replays where they
  exist (13: 25–27 Nov and the Sol final); Opus is replayed only for the 4 finals of 23 Nov.
  No web research runs in Tier 1. It is run twice:
  - **T1-live**: the live prompt, as recorded (scored).
  - **T1-variant**: the diagnostic **write-every-memo prompt variant** of the Terra evaluation §7
    (the NO_ACTION sentence narrowed to "only if no candidate was researched today"). **Not the
    live prompt**, a `mandate_hash` input; compared with Opus's live-prompt answers on the same
    evidence. Reported, not scored.
- **Tier 2, full rehearsals (secondary).** `run.sh` (the Terra wrapper:
  `python -m backtest.fm_job --dry-run --memory --no-wait --past-session --session <D>
  --decision-model amazon-ergo-1-0 --journal-out <file>`, wire bodies captured), from the branch
  `m17/ergo-shadow-eval`, `DATA_ROOT=/home/ubuntu/stock-manager/data`, newest first: **Tue 1 Dec,
  Mon 30 Nov, Fri 27 Nov** (all three confirmed counted live sessions in the live journal: four
  `-10L` primaries each), then 26, 25, 23 Nov if time and the credit cap allow. Digests and
  research stay on GPT-5.6 Luna. Books are empty, as in every `--memory` rehearsal. No Tier-2 run
  starts after 20:20 IST.
  - **Early abort:** if the first Tier-2 session (1 Dec) is NO_ACTION in all four manager runs,
    no further Tier-2 session is started.
  - **Firecrawl:** the eval may use at most **150 Firecrawl credits** in total. The Tier-2 runs
    are pointed off Firecrawl through existing settings in the run's environment only
    (`WEBSEARCH_SEARCH_VENDORS=brave,tavily`, `WEBSEARCH_FETCH_VENDORS=tavily`,
    `FIRECRAWL_API_KEY=` blank, which the settings read as "not configured"); no code changes.
    This is a **deviation** from the live research path (live fetches go to Firecrawl first) and
    is stated as such. Remaining credits are read with the free `GET /v2/team/credit-usage`
    before and after each run (at most two reads a run); a Tier-2 run is not started if the
    reading shows the cap could be crossed.

**Compared against.** Tier 1: Opus 5.5 on the identical request. Tier 2: the Opus 5.5 live journal
of the four `-10L` primaries for the same sessions.

| | Criterion | Pass if |
|---|---|---|
| (a) | Runtime failures | Tier 1: every Ergo replay returns a schema-valid answer **from Ergo** (no exception, no truncation, no fallback to Opus). Tier 2: 0 `MANAGER_ERROR`, `MANAGER_CRASHED` or `MISSED_SESSION` across all Ergo manager runs. |
| (b) | Repairs and refusals | Tier 2: Ergo's schema repairs, summed over the sessions run, are no more than Opus's live repairs for the same sessions; **and** Ergo's contract refusals as a share of its decisions (`FM_DECISION_REFUSED` / (`FM_DECISION` + `FM_DECISION_REFUSED`)) are no higher than Opus's live share. Counts reported. (A replay has no repair loop or contract check; Tier 1 counts only answers that would need a repair, against Opus's on the same requests.) |
| (c) | Agreement | On the **shared candidates** (an ISIN both decided, Ergo's action BUY, WATCH or PASS; in Tier 2 also not held live: live action not HOLD, TRIM or SELL), pooled: **same action ≥ 65 %** and **same side of BUY ≥ 78 %**. A refused decision counts as decided. Fewer than 20 shared candidates is **INCONCLUSIVE**, not a pass. Scored on Tier 1 (Ergo vs Opus on the same request) and, separately, on Tier 2 (vs live Opus). |
| (e) | Runtime | No Ergo call reaches the 600 s client timeout (both tiers); in Tier 2 every Ergo manager finishes in **≤ 60 min** and every session's four managers in **≤ 4 h**. Per-manager minutes are stated against Opus's live ones. |
| (f) | Decision coverage | Of the candidates Opus decided (BUY, WATCH or PASS; holdings excluded), pooled, Ergo decides **≥ 70 %** with a memo and a `p_beat_bench` (accepted or refused). A `NO_ACTION` answer covers none of its book's candidates. Tier 1: against Opus on the same request; Tier 2: against the live journal. |
| (g) | Cost | Ergo's decision calls priced on the dated card at the Global CRIS rates, against Opus's priced the same way: Tier 1, the same 17 finals (Opus's replays); Tier 2, every `FM_CALL` of the four managers (repairs included) against Opus's live decision calls for the same sessions. **PASS if Ergo costs ≤ 75 %** of Opus (at least 25 % cheaper). Scored on Tier 2 if at least one Tier-2 session completes, otherwise on Tier 1. Reported either way; above 100 % it is reported as *more* expensive. Digests and research (Luna) excluded on both sides and reported separately. |

**Overall.** Ergo is fit for a parallel cohort only if (a), (b), (c), (e) and (f) pass on Tier 1
**and** none of (a), (e) or (f) fails on Tier 2 (when Tier 2 ran). Tier 2's (c) and (b) are
scored against the same bars and reported, but do not by themselves decide fitness, because the
Opus-against-its-own-live-journal floor on rehearsals is 84 % / 97 % with different web research
(Sol eval §6), and a rehearsal's empty books make refusals non-comparable in count. This differs
from the Terra rule only in naming the tier each criterion is decided on, which the owner's
two-tier design requires. (g) answers the cost question; a FAIL on (g) alone means "no
significant saving", not "unfit". Any FAIL is reported as such.

**Also read, not scored.**

- A qualitative read of 8–10 Ergo decisions next to Opus's on the same name and session:
  evidence citations, reasoning, probabilities against the Amendment 3 rule (`p_beat_bench`
  from the base-rate cell plus the cited adjustments, on the same side of 0.5 as P* and within
  0.20 of it), and any decision Ergo makes that Opus missed, or the reverse.
- Reasoning tokens against visible output (Chat Completions reports `reasoning_tokens`), per
  call and per session, and any call whose output runs away.
- Rail refusals and staged orders (Tier 2), wall time per manager against Opus's.
- Explicit prompt caching through the OpenAI-compatible path, if it can be checked cheaply (§2).

**Known limits, stated before the runs** (the Sol and Terra evaluations', plus this one's).

- **Tier 1 re-uses Terra's (and one Sol) research.** The briefs the replays carry are those
  Terra's (and Sol's) own research rounds produced; Opus and Ergo both answer them. That is the
  point (same evidence), but it is not the research Ergo itself would have asked for.
- **Tier 2 research is today's web and not via Firecrawl** (above). The live Opus managers read
  the web on the session's evening, fetching through Firecrawl.
- **Empty books** in Tier 2; holdings are left out of (c) and (f).
- **The Commons moved** since the earlier sessions (D46 lineage fix, #190 pre-2025 fundamentals).
- **Cost:** a single replayed final writes its prompt to the cache and reads nothing; the live
  Opus loop reads 30–35 % of its prompts from the cache. Tier 1's cost ratio compares finals
  replayed the same way on both sides.

## 2. Route, effort, schemas and price (checked before any decision run)

Probed 2026-12-02, 10:41–10:47 IST (`~/campaign/m17/ergo-eval/probe-*.txt`).

**Route.** `amazon-ergo-1-0` in `analyst/llm/bedrock_models.yaml`: adapter `openai_chat`,
`global.amazon.ergo-1.0` on bedrock-runtime's OpenAI-compatible Chat Completions
(`chat_endpoint: runtime_openai`), the Luna/Sol/Terra pattern; Opus 5.5 on Bedrock, then on the
CLI, behind it. The model card (read 2026-12-02; launched 2026-12-01) lists US Geo and Global
cross-region inference only, no in-region id; `global.` and `us.` both answer 200. A system
message is honoured on this path (probe: "reply PELICAN" overrode the user's question).

**Effort.** The 400 for `minimal` and for `none` lists "low, medium, high, xhigh and max"; all
five answer 200. The route decides at `decision` (high), which `test_fm_ergo_shadow` pins
alongside Opus's unchanged `high`. On the probability problem the Terra evaluation used, Ergo
reasoned 32,224 / 9,609 tokens at `high` (75 / 25 s) and 24,912 / 10,335 at `xhigh` (61 / 28 s):
far more reasoning than Terra at the same effort (633 / 1,004 at `high`), at about 400 output
tokens a second.

**Output ceiling.** `max_completion_tokens` is accepted at 128,000, 131,072, 200,000 and 400,000
(not enforced at the request); the card and the control plane give 131,072. The route says
128,000. Reasoning is counted inside it.

**Schemas.** Ergo accepts both live M17 schemas exactly as the managers send them
(`structured_output_schema` of `schemas.research_tool(limits)` and `schemas.decision_tool()`) as
strict `json_schema`, first time, no change.

**Prompt caching on Chat Completions.** Implicit only. The first ~9.5 k-token request wrote the
cache (`cache_write_tokens` 9,528); an **identical** request read all of it (`cached_tokens`
9,528); a request sharing that prefix but a different last line wrote it again and read nothing.
An Anthropic-style `cache_control: {type: ephemeral}` on a content part is accepted (200) but
changes nothing (the next same-prefix request again wrote, and read 0). So, as with Sol and
Terra, the managers' growing conversations would re-write their prompts every round on this
path; the card's "explicit prompt caching" was not reachable here and was not pursued further.

**Price.** From the AWS model card and the AWS Price List API (offer **AmazonBedrock**, us-east-1,
publicationDate 2026-12-01T17:54:12Z, OnDemand terms effective 2026-12-01), per MTok:

| Profile | Input | Cache write (30 min) | Cache read | Output |
|---|---:|---:|---:|---:|
| Global CRIS (`global.amazon.ergo-1.0`, used) | 1.00 | 1.25 | 0.03 | 3.00 |
| US CRIS (`us.amazon.ergo-1.0`) | 1.10 | 1.375 | 0.033 | 3.30 |
| *GPT-6.1 Terra, Global* | *1.00* | *1.25* | *0.05* | *5.00* |
| *Opus 5.5, Global* | *4.00* | *5.00* | *0.20* | *20.00* |

Both Ergo rows are on the dated card (`accounting/model_prices.yaml`, schedule
`bedrock-claude-5-5-us-east-1`) with their citation, committed before any metered decision call.
Ergo's input and cache-write rates are Terra's; its output is 60 % of Terra's and 15 % of Opus's.

**Hashes.** No roster role names Ergo. The 21 books' `mandate_hash` are unchanged
(`test_fm_sol_shadow`, `test_fm_terra_shadow` and the new `test_fm_ergo_shadow` all assert the
S0 hashes), and the Luna request pin (`test_luna_request_pinned`) passes.

## 3. What ran

All 2026-12-02, one batch at a time, logs and answers in `~/campaign/m17/ergo-eval/` (not
committed). `uptime` and the running `fm_job`/backfill/campaign processes were checked before
each batch; nothing else ran; nothing was in flight after 17:07 IST.

| When (IST) | Batch | What | Outcome |
|---|---|---|---|
| 10:48–11:46 | **T1-live** (`tier1-asis.log`, `t1/`) | 17 finals to Ergo at the live 64,000-token ceiling; Opus replays for the 4 finals of 23 Nov | 8 decided, 2 NO_ACTION, **7 truncated** at 64k; Opus 4 of 4 decided |
| 11:46–11:53 | T1-variant at 64k (`tier1-variant.log`) | write-every-memo variant at the live ceiling | the first two finals both truncated at 64k; **stopped** during the third (deviation 1) |
| 11:53–12:34 | "Tier 2" 1 Dec (`ergo-2026-12-01.*`) | full rehearsal | **ran on Opus**, not Ergo (deviation 3) |
| 12:34–12:48 | **T1-live at 128k** (`tier1-ceiling-asis.log`, `t1c/`) | the 7 truncated finals once more at a 128,000-token ceiling | 4 decided, 3 NO_ACTION, 0 truncated (deviation 2) |
| 12:48–13:38 | **T1-variant at 128k** (`tier1-variant128.log`, `t1v/`) | all 17 finals, write-every-memo variant, 128k ceiling | 17 decided, 508 decisions, 0 errors (deviation 1) |
| 13:38–17:06 | "Tier 2" 30, 27, 26, 25, 23 Nov | full rehearsals | **ran on Opus** (deviation 3) |

**Deviations from §1.**

1. **The variant ran at 128k, not 64k.** Its first two finals at the live ceiling were both cut
   off at 64,000 tokens (152 s and 154 s), so the batch was stopped and run on all 17 finals at
   128,000, where it can say something about the decisions rather than the ceiling.
2. **A 128k re-run of the seven truncated live-prompt finals** (`replay_ceiling.py`: `replay.py`
   with `max_tokens=128000`, which the route's own 128,000 clamp allows). Not pre-registered, not
   the live setting; reported beside, never instead of, the scored 64k result.
3. **Tier 2 decided on Opus, not Ergo.** `run.sh <session> <label> [fm_job args]` passes the
   decision-model switch only as an extra argument; the chain scripts called `run.sh <session>
   ergo` without it. Evidence: every log's start line reads `args=`; no
   `fm_world.rehearsal_decision_model` line; every `FM_CALL` is `claude-opus-5-5` /
   `global.anthropic.claude-opus-5-5`; captured bodies are `anthropic-*`. The runs are kept and
   read as an **Opus control** (§6). No Ergo Tier-2 result exists, so the early-abort rule, the
   Tier-2 parts of (a), (b), (c), (e), (f), and (g)'s Tier-2 scoring were never exercised; (g) is
   scored on Tier 1, as §1 provides when no Tier-2 session completes.
4. **Research for the Tier-2 runs was off Firecrawl** (as pre-registered): Brave/Tavily search,
   Tavily fetch. Firecrawl stayed at 709 credits from 10:40 to 17:06 IST (`fc-credits.log`).

## 4. Tier 1: Ergo and Opus on the identical request

Each row is one recorded final: Ergo's answer at the live 64k ceiling, its 128k re-run where the
first was cut off, and Opus 5.5 (live prompt, `high`) on the same bytes. Research is Terra's own
(Sol's for the one row marked). "Cov." = names Opus decided that Ergo decided too (scored
answer: the 64k one); agreement columns use the answer shown (128k where 64k truncated).
BUYs abbreviated to the ISIN's last six characters.

| Final | Ergo @64k | Ergo @128k | Opus | Cov. | Shared | Same | Side | Ergo BUY | Opus BUY | s (E / O) | Ergo out (reasoning) | $ (E / O) |
|---|---|---|---:|---:|---:|---:|---:|---|---|---|---|---|
| 23 Nov BRK | 29 | — | 29 | 29/29 | 29 | 23 | 26 | K01018, J01018, B01024 | V01023, K01018 | 151 / 416 | 63,225 (35,162) | 0.48 / 1.64 |
| 23 Nov EVT | NO_ACTION | — | 34 | 0/34 | 0 | — | — | — | B01024 | 39 / 317 | 11,123 (11,052) | 0.28 / 1.34 |
| 23 Nov TREND | **ERROR** | 25 | 27 | 0/27 (24 @128k) | 24 | 21 | 22 | H01014, B01024, A01014 | H01014, B01024, V01029 | 121 / 209 | 49,148 (29,922) | 0.34 / 0.97 |
| 23 Nov FUND | **ERROR** | 36 | 14 | 0/14 (14) | 14 | 8 | 11 | 201024, A01020, K01011 | H01014, A01020 | 167 / 244 | 69,833 (40,934) | 0.46 / 1.20 |
| 25 Nov BRK | 24 | — | 24 | 24/24 | 24 | 18 | 23 | A01017, B01029 | A01017 | 137 / 299 | 57,787 (32,876) | 0.42 / 1.29 |
| 25 Nov EVT | NO_ACTION | — | 36 | 0/36 | 0 | — | — | — | — | 80 / 388 | 27,673 (27,476) | 0.34 / 1.48 |
| 25 Nov TREND | 31 | — | 31 | 31/31 | 31 | 15 | 27 | 201024, H01014, B01024, Q01028, O01021 | B01024 | 147 / 320 | 62,319 (34,997) | 0.40 / 1.24 |
| 25 Nov FUND | 32 | — | 32 | 32/32 | 32 | 24 | 27 | 201024, H01025, A01020 | V01023, H01014 | 139 / 340 | 58,475 (39,635) | 0.40 / 1.30 |
| 26 Nov BRK (Sol research) | 12 | — | 12 | 12/12 | 12 | 11 | 12 | A01017 | A01017 | 91 / 179 | 38,108 (23,729) | 0.24 / 0.71 |
| 26 Nov BRK | 21 | — | 21 | 21/21 | 21 | 16 | 20 | — | O01021 | 125 / 260 | 52,350 (27,411) | 0.37 / 1.15 |
| 26 Nov EVT | **ERROR** | NO_ACTION | 36 | 0/36 | 0 | — | — | — | R01014 | 56 / 231 | 15,094 (14,983) | 0.29 / 1.17 |
| 26 Nov TREND | **ERROR** | 32 | 32 | 0/32 (32) | 32 | 23 | 29 | H01014, B01024, Q01028 | V01023, B01024 | 221 / 294 | 89,895 (53,595) | 0.49 / 1.20 |
| 26 Nov FUND | **ERROR** | NO_ACTION | 34 | 0/34 | 0 | — | — | — | H01014, A01026 | 48 / 395 | 15,352 (15,278) | 0.28 / 1.42 |
| 27 Nov BRK | 7 (6 names) | — | 23 | 6/23 | 6 | 2 | 5 | — (A01017 BUY + duplicate, §7) | A01017 | 129 / 299 | 53,980 (43,733) | 0.39 / 1.32 |
| 27 Nov EVT | **ERROR** | NO_ACTION | 36 | 0/36 | 0 | — | — | — | R01014 | 71 / 256 | 23,614 (23,507) | 0.31 / 1.19 |
| 27 Nov TREND | 30 | — | 30 | 30/30 | 30 | 23 | 29 | B01024, Q01028 | B01024 | 151 / 280 | 63,564 (29,483) | 0.39 / 1.14 |
| 27 Nov FUND | **ERROR** | 34 | 34 | 0/34 (34) | 34 | 22 | 31 | 201024, B01024, H01025 | V01023, B01024 | 161 / 394 | 66,355 (35,281) | 0.42 / 1.39 |

Seconds, output and cost for an ERROR row are its 128k re-run's; the scored 64k cost counts each
truncated call as its prompt written to the cache (estimated at Ergo's measured 2.06 characters
a token) plus 64,000 output tokens, since a cut-off call returns no usage ($2.90 of the $6.62).

**Totals.**

| | Live settings (64k): **scored** | Live prompt, 128k (deviation 2) | Variant, 128k (deviation 1; not the live prompt) |
|---|---|---|---|
| Answers: decided / NO_ACTION / truncated | 8 / 2 / **7** | 12 / **5** / 0 | 17 / 0 / 0 |
| Coverage of Opus's 485 decided names | **185 (38 %)** | 289 (60 %) | 485 (100 %) |
| Shared: same action / same side of BUY | 185: **132 (71 %) / 169 (91 %)** | 289: 206 (71 %) / 262 (91 %) | 485: 373 (77 %) / 450 (93 %) |
| Mean \|p<sub>Ergo</sub> − p<sub>Opus</sub>\| | 0.030 | 0.028 | 0.027 |
| BUYs (Opus 24) | 16 | 28 | 33 |
| Cost, Ergo / Opus (same 17 finals) | **$6.62 / $21.14 = 31 %** | $6.31 / $21.14 = 30 % | $7.54 / $21.14 = 36 % |
| Ergo output (of it reasoning) | — (7 calls returned none) | 817,895 (519,054, 63 %); Opus 445,101 | 1,226,339 (684,082, 56 %) |
| Finals over 64,000 output tokens | 7 cut off | 3 of the 12 that answered (69,833–89,895) | **12 of 17** (up to 91,339) |
| Seconds a final, Ergo / Opus | 39–151 / 179–416 | up to 221 | 138–213 |

**The 64k failures.** Every Bedrock call the live job makes is sent with `max_tokens` =
`BEDROCK_MAX_TOKENS` (64,000, a process-wide setting), clamped to the route's
`max_output_tokens` (128,000 for Ergo). Ergo's reasoning counts against it, and Ergo reasons
heavily at `high`: 23–54 k reasoning tokens on a final, plus about 1 k visible tokens a memo. A
final with 25–36 memos lands at 50–90 k. Seven of 17 finals stopped at 64,000; the adapter
refuses an incomplete answer, which in the live job is a `MANAGER_ERROR` for that book. It is
**not only length**: three of the seven, re-sent unchanged at 128k, answered `NO_ACTION` in
15–24 k tokens, so the same request sometimes runs past 64 k and sometimes ends in a short
refusal to trade. The ceiling would have to rise for Ergo before any cohort; raising the global
`BEDROCK_MAX_TOKENS` would also change every live Opus and Luna request (the Luna request pin
would move), so the clean form is a per-route request ceiling for `amazon-ergo-1-0` in
`bedrock_models.yaml` (a small adapter change: today the route value is only a clamp). That is
part of any adoption, not a fix this evaluation could score: even at 128k, (f) fails.

**NO_ACTION.** On the live prompt Ergo took the `NO_ACTION` exit on 2 of 17 finals at 64k, and
on 5 of 17 once the truncated ones could finish (23, 25, 26, 27 Nov EVT and 26 Nov FUND); Opus
on the same requests never did. Its reasons are Terra's: "No researched setup combines a fresh
recurring catalyst, clean delivered participation and sufficient unpriced upside after costs …
remain in cash in the NEUTRAL regime [F:market.state]" (23 Nov EVT). On 27 Nov BRK it did
neither: it wrote 7 entries for the 23 researched names and silently skipped the rest. Under the
variant all 17 decided, at 100 % coverage.

## 5. Results against the criteria

| | Criterion | Tier 1 (scored on live settings) | Tier 2 | Verdict |
|---|---|---|---|---|
| (a) | Every answer schema-valid, from Ergo, no truncation | **7 of 17 truncated** at the 64,000-token ceiling (0 exceptions otherwise, 0 fallbacks to Opus). At 128k: 0 of 17 (deviation). | Not run on Ergo | **FAIL** |
| (b) | Repairs and refusals no worse than Opus | Answers that would need a repair: 0 schema failures on both sides; but 3 of Ergo's 29 decided answers (all runs) carried a placeholder or invented entry (§7), Opus 0 of 17. Contract refusals: not measurable in a replay. | Not run on Ergo | **PASS on the pre-registered Tier-1 measure** (0 vs 0 schema repairs); refusal share **not measured**; the placeholder entries are a quality defect the contract would have to catch |
| (c) | ≥ 65 % same action, ≥ 78 % same side, ≥ 20 shared | 185 shared: **71 % / 91 %** (at 128k: 289, 71 % / 91 %) | Not run on Ergo | **PASS** (Tier 1) |
| (e) | No 600 s timeout; per-manager time | Slowest Ergo call 151 s (64k), 221 s (128k), 213 s (variant); every Ergo final faster than Opus's on the same request (179–416 s). Per-manager minutes not measured. | Not run on Ergo | **PASS** at call level; manager and session time **not measured** |
| (f) | Ergo decides ≥ 70 % of Opus's candidates | **185 of 485 (38 %)**: 7 truncated finals and 2 NO_ACTION cover nothing; 27 Nov BRK covers 6 of 23. At 128k: 289 (60 %). Variant: 100 %. | Not run on Ergo | **FAIL** |
| (g) | Ergo ≤ 75 % of Opus's cost | Same 17 finals: **$6.62 against $21.14, 31 %** (69 % cheaper); 30 % at 128k, 36 % under the variant | Not run on Ergo (§1: then scored on Tier 1) | **PASS**, with the caveat in §8 |

**Overall: not fit.** (a) and (f) fail on Tier 1, the tier §1 decides on; (b), (c), (e) and (g)
pass there. Tier 2 never ran Ergo, so its gating parts are not met either. Even with the ceiling
raised (not the live setting), (f) fails at 60 %.

## 6. Tier 2 as run: an Opus 5.5 control (not Ergo)

Six full rehearsals with Opus deciding (deviation 3), research via Brave/Tavily, compared with
the Opus live journal of the same sessions by the Terra study's `compare.py`. Books empty, as
always in `--memory`.

| Session | Statuses (BRK / EVT / TREND / FUND) | Repairs (R / live) | Refused / decided (R) | Refused / decided (live) | Live candidates covered | Same action | Same side | $ (R / live) | Manager min (R) | Luna $ | BUYs (R / live) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---:|---|
| 2026-12-01 | DEC ×4 | 0 / 0 | 2 / 57 | 7 / 64 | 39/51 | 31 | 36 | 5.35 / 5.64 | 10.0 / 6.5 / 9.2 / 6.1 | 0.31 | 6 / 2 |
| 2026-11-30 | DEC ×4 | 0 / 0 | 0 / 52 | 14 / 54 | 35/41 | 29 | 34 | 4.92 / 5.41 | 9.2 / 10.3 / 9.4 / 4.3 | 0.31 | 5 / 1 |
| 2026-11-27 | DEC ×4 | 0 / 0 | 0 / 57 | 14 / 45 | 27/33 | 18 | 23 | 5.13 / 5.63 | 8.9 / 6.8 / 11.1 / 6.5 | 0.32 | 4 / 3 |
| 2026-11-26 | DEC ×4 | 0 / 0 | 0 / 49 | 12 / 55 | 35/43 | 27 | 33 | 5.16 / 5.42 | 9.9 / 8.1 / 8.1 / 5.5 | 0.34 | 5 / 2 |
| 2026-11-25 | DEC ×4 | 0 / 0 | 0 / 47 | 11 / 50 | 33/40 | 23 | 27 | 5.30 / 5.29 | 10.5 / 8.2 / 9.9 / 5.4 | 0.36 | 4 / 3 |
| 2026-11-23 | DEC ×4 | 0 / 0 | 0 / 57 | 10 / 50 | 31/40 | 24 | 27 | 6.12 / 5.27 | 10.3 / 14.5 / 6.0 / 4.8 | 0.38 | 5 / 0 |
| **All** | 24 of 24 decided | 0 / 0 | 2 / 319 | 68 / 318 | **200/248 (81 %)** | **152 (76 %)** | **180 (90 %)** | 31.98 / 32.66 | 4.3–14.5 | 2.02 | 29 / 11 |

What it says:

- **The noise floor is lower than the Terra study assumed.** Opus against its own live journal,
  rehearsed with today's web and empty books, covers 81 % and agrees 76 % / 90 % (26 Nov alone,
  Sol eval: 88 %, 84 % / 97 %). On the same request, Ergo's 71 % / 91 % sits five points below
  Opus-vs-itself on same action and level on side of BUY; Terra's same-request 83 % / 97 % sat
  above it.
- **Opus itself buys more when rehearsed** (29 BUYs against 11 live): empty books leave room the
  live books, holding names, did not. A rehearsal BUY count is not comparable with the live one.
- Research off Firecrawl did not starve it: every manager decided, and the four managers took
  32–36 minutes a session against 22–26 live.

## 7. Qualitative read: Ergo next to Opus on the same request

Probabilities against the Amendment 3 rule (`amend3.py`: P* = scenario mass above +2 pp plus half
the mass within ±2 pp; `p_beat_bench` on the same side of 0.5 and within 0.20):

| | Decisions | p = base + Σ adjustments (±0.5 pp) | mean \|p − P*\| | max \|p − P*\| | p on the other side of 0.5 from P* | adjustments / decision | evidence refs / decision | inline citations in the rationale |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Ergo, live prompt (64k + 128k) | 313 | 63 % | 0.033 | 0.20 | **3** | 2.9 | 8.4 | 1.3 |
| Ergo, variant | 508 | 62 % | 0.015 | **0.24** | 0 | 3.6 | 10.2 | — |
| Opus, same 17 requests | 485 | 67 % | 0.013 | 0.09 | 0 | 0.9 | 5.1 | 3.5 |

Ergo lists more evidence references but cites fewer facts inside its rationale (95 of its first
186 rationales had no inline `[F:…]`/`[S:…]` at all), uses larger signed adjustments (+4/+5 pp
is common) and sits further from its own scenario P*. Three WATCH decisions on 23 Nov TREND put p
at 0.49 against a P* of 0.525; one variant entry is 0.24 from its P*. Ten decisions:

1. **Divi's (INE361B01024), BRK, 23 Nov.** Ergo BUY 0.55, 7 %, stop 6.35 %: composite large cell
   0.478 + 5 (delivered volume) + 4 (earnings surprise) + 2 (13-week leadership) − 3 (extension,
   short-covering futures) − 1 (NEUTRAL). Opus WATCH 0.50 on the same cell: "Good momentum, but
   the entry is extended … the futures move is short covering rather than new longs." Ergo names
   the same negatives and buys through them with +11 pp of positives.
2. **Laurus (INE947Q01028), TREND, 25 and 26 Nov.** Ergo BUY 0.54 (8 %) and 0.52 (6 %); Opus WATCH
   0.50 both days: "the margin trend is unknown … promoter-sale clarification … volatility is
   expanding." Ergo's own memo lists "incomplete growth and margin fields" and buys anyway. Live
   Opus bought Laurus on 27 Nov and the contract refused its stop (Terra study §8), so the name is
   contested; Ergo is the more aggressive reader of missing data.
3. **Alivus (INE03Q201024), TREND and FUND, 25 Nov.** Ergo BUY 0.57 and 0.55; Opus PASS 0.44
   ("Sector is unknown … a large block sale by Nirma leaves an overhang") and WATCH 0.51. Ergo
   chose a different, higher cell (S4.unranked h60 0.531 against Opus's composite 0.445) and
   treated "several institutional buyers absorbed the block" as a positive. Live Opus bought Alivus
   in FUND on 25 Nov (Terra study §8, item 8), so here Ergo matches the live decision and the replayed Opus
   does not.
4. **Gland (INE068V01023), BRK 23 Nov, FUND 25 Nov, TREND 26 Nov.** Opus BUY each time (0.53,
   0.52, 0.52; "margin expansion with flat sector-relative valuation, plus a fresh USFDA EIR, is
   underpriced after a negative results-day reaction"); Ergo WATCH (0.53, 0.51, 0.51): "the
   absence of a meaningful pullback or volume confirmation delays entry." The one name Opus
   repeatedly bought that Ergo would not.
5. **PVR INOX (INE191H01014).** Ergo and Opus cross over: 25 Nov TREND Ergo BUY 0.56 / Opus WATCH;
   25 Nov FUND Ergo PASS 0.50 / Opus BUY 0.52; 26 Nov TREND Ergo BUY 0.53 / Opus PASS 0.46. Same
   facts (two rating-outlook upgrades, low results-day delivery, lease leverage unverified), opposite
   readings on different books. Neither model is consistent across books on this name.
6. **Sansera (INE953O01021), BRK 26 Nov.** Opus BUY 0.51, 5 %, "the one clean trend leader in today's
   research"; Ergo WATCH 0.52 (+5 momentum, −1 shallow rest): "a proper breakout or deeper
   supported rest should offer a better entry." On 25 Nov TREND the roles reverse (Ergo BUY 0.55,
   Opus WATCH 0.50).
7. **Garware Hi-Tech (INE291A01017), BRK 26 Nov, Sol's research (the Terra study's diagnostic
   request).** Ergo BUY, Opus BUY, Terra BUY: all three models on the same name from the same
   brief; 11 of 12 actions the same.
8. **27 Nov BRK: a broken answer.** Ergo wrote 7 entries for 23 researched names: Garware BUY 0.52
   and, again, Garware WATCH 0.50 with thesis "Placeholder." and rationale "Duplicate placeholder
   to be removed." It spent 43,733 reasoning tokens and returned a draft. Opus decided all 23.
9. **Invented ISINs.** At 128k, 23 Nov TREND carried `IN506V010220` PASS, "Placeholder invalid
   ISIN."; under the variant, 23 Nov BRK carried `FILLERFILLG0` PASS, rationale "Filler. This filler
   makes the response invalid. Ensure there is no filler." Neither identifier is in the brief.
   ISIN is the only join key in this system; the contract would refuse these entries, but a
   decider that pads its answer with made-up identifiers is a defect Opus did not show in 17
   answers.
10. **NO_ACTION, 26 Nov FUND (at 128k).** "In the NEUTRAL regime [F:market.state], no researched
    candidate combines a verified recurring earnings inflection, acceptable leverage and governance
    evidence, and a sufficiently unpriced catalyst to clear costs." Opus on the same request bought
    PVR INOX and INE196A01026; under the variant Ergo bought Gland and INE731H01025, neither of
    Opus's two.

**What Ergo does that Opus does not:** it buys more (28 against 24 at 128k, 33 under the variant),
mostly persistent large- and small-cap leaders at p 0.52–0.57 that Opus held at WATCH for missing
margin or pledge data; and it is fast (half Opus's time on the same final). **What Opus does that
Ergo does not:** it answers every request with a memo per name, keeps inside the Amendment 3 band
with room, and has not once padded or duplicated an entry.

## 8. Cost, tokens and runtime

- **Per final, Ergo is about a third of Opus** (31 % at 64k with the truncated calls estimated,
  30 % at 128k, 36 % under the variant). Prompts are the same size for both tokenizers (3.09 M
  against 3.06 M tokens over the 17 finals; GPT-6.1's was about 30 % smaller); Ergo writes 1.8×
  Opus's output on the live prompt (2.8× under the variant) at 15 % of the output price.
- **No prefix cache on this path.** An identical request reads Ergo's implicit cache; a longer
  conversation sharing its prefix does not, and `cache_control` is ignored (§2). In the manager
  loop each round's prompt would be written again at $1.25, where Opus reads 30–35 % of its prompts
  at $0.20. So the full-loop ratio is likely above the finals' 31 %. Not measured, because Tier 2
  ran Opus; scaling Opus's live $5.44 a night by 31–45 % gives **about $1.7–2.5 a night** for
  Ergo's decision calls.
- **Reasoning dominates and varies.** 63 % of Ergo's live-prompt output is reasoning. On the
  probe problem it reasoned 9.6 k and 32 k tokens at `high`, 6.7 k and 39 k at `medium`: effort
  does not bound it, and the same final can end at 15 k or run past 64 k (§4).
- **Runtime is Ergo's strength**: about 400 output tokens a second; finals 39–221 s against Opus's
  179–416 s on the same requests; nothing near the 600 s client timeout.

## 9. Spend

| Item | $ |
|---|---:|
| **Ergo**: probes (≈0.4), T1-live at 64k (6.62, of it 2.90 estimated for the 7 cut-off calls), the 3 variant calls at 64k before the stop (≈1.2, estimated), T1-live at 128k (2.60), T1-variant at 128k (7.54) | **≈ 18.4** |
| **Opus 5.5 on Bedrock**: 4 replays of the 23 Nov finals (5.15); the six Tier-2 rehearsals that ran on Opus by mistake (31.98) | **≈ 37.1** |
| **Luna** (digests and research of the six Tier-2 rehearsals) | **2.02** |
| **Total** | **≈ 57.5** |
| **Firecrawl** | **0 credits** (709 before, 709 after every run) |
| Tavily (fetch and part of search for Tier 2) | at least 74 credits (14 → 88 of 1,000 before the last session; not read after it) |

The other 13 Opus replays were reused from the Terra evaluation (no new spend). All Opus calls
went to Bedrock, not the Claude account.

## 10. Recommendation

**Do not start an Ergo cohort.** On the live settings it cuts off 41 % of its finals at the
output ceiling and declines to decide on another 12 %, so it writes a probability for about a
third of the names Opus decides. Where it decides, its judgment is close to Opus's (71 % / 91 %,
just under Opus's own 76 % / 90 % rehearsal floor on same action), and it is a third of the
price per final and twice as fast. But it is the least reliable answerer of the three challengers
tested: neither the Sol nor the Terra evaluation recorded a truncated answer.

If the owner still wants an Ergo A/B (new manager ids alongside the Opus ones, as in the Sol and
Terra studies), it needs, in this order:

1. **A per-route request ceiling of 128,000 for `amazon-ergo-1-0`** (route setting plus a small
   adapter change, leaving `BEDROCK_MAX_TOKENS` and every live Opus/Luna request unchanged; the
   Luna pin must still pass). Without it a third or more of its nights end in `MANAGER_ERROR`.
2. **The write-every-memo prompt**, because even at 128k it takes `NO_ACTION` on 5 of 17
   finals. That prompt is a `mandate_hash` input: the cohort would differ from Opus in model and
   prompt; a matching Opus cohort on the variant to isolate the model adds about $5.4 a night.
3. **A real Tier 2 first**: one or two full Ergo rehearsals (`run.sh <session> ergo
   --decision-model amazon-ergo-1-0`), to measure the loop's cost without a prefix cache, the
   minutes per manager, and the contract's handling of duplicate and invented entries.

Cost of such a cohort, estimated: about **$2.0–2.6 a night** of Ergo decision calls on the variant
plus about $0.35 of Luna research, **about $50–65 a month** at 22 sessions, on top of Opus's
unchanged ~$118. Nothing here saves money unless a later amendment retires a cohort.
