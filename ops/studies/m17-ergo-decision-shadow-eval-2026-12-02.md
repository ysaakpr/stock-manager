# M17 decision model shadow evaluation: Amazon Ergo-1.0 against Opus 5.5, 2026-12-02

**Status: pre-registered; runs pending.**

**Question.** Is Amazon Ergo-1.0 on Amazon Bedrock fit to be the **decision** model of the M17 AI
fund managers, against Claude Opus 5.5 (the live decider)? Owner request 2026-12-02: "Try aws
ergo as the decision model against opus." This is an evaluation only. No live manager, roster
model, `mandate_hash` or the main checkout changes; every Ergo rehearsal is `fm_job --dry-run
--memory` and persists nothing, and every replay is a single Bedrock call on a recorded request.

It reuses the method, flags, scripts and criteria of the Sol (2026-11-27) and Terra (2026-11-30)
evaluations (`ops/studies/m17-sol-decision-shadow-eval-2026-11-27.md`,
`ops/studies/m17-terra-decision-shadow-eval-2026-11-30.md`; D47).

All times IST.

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

Probed 2026-12-02, 10:40–10:55 IST (`~/campaign/m17/ergo-eval/probe-*.txt`).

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
