# M17 decision model shadow evaluation: GPT-6.1 Terra (max effort) against Opus 5.5, 2026-11-30

**Status: Decided 2026-12-01: not adopted (D47).** Opus 5.5 stays the only decider; no Terra cohort.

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

**Result** (added after the runs, 20:25 IST; §4–§11). Terra at `max` ran 4 sessions (27, 26, 25, 23 Nov)
without an error, a repair, a refusal or a timeout, at 71 % of Opus's decision-call cost. But
**it took the `NO_ACTION` exit in 10 of 16 manager runs**, so it decided only 35 % of the
candidates Opus decided (criterion (f): 70 %), and on the candidates both decided it chose the
same action 63 % of the time against live Opus (criterion (c): 65 %). On the identical
requests, Opus never took that exit, and where Terra did decide it agreed with Opus on 83 % of
actions and 97 % of sides of BUY (§6, 25–27 Nov). Sol's NO_ACTION of 27 Nov is a model choice, not an
adapter defect (§3). **Verdict: not fit for a parallel A/B on the current prompt** ((c) and (f)
fail); cost passes as "significant" (≥ 25 % cheaper), but largely because Terra wrote no memos
in 10 of its 16 manager runs (§9).

**Opus vs Sol vs Terra** (decision calls only; per night = mean over the sessions each ran;
agreement and coverage are against the live Opus journal of the same sessions):

| | Opus 5.5 (live; `high`) | GPT-6.1 Sol (`high`, 27 Nov eval) | GPT-6.1 Terra (`max`, this eval) |
|---|---|---|---|
| Sessions | 7 live (18–27 Nov) | 6 rehearsed (18–26 Nov) | 4 rehearsed (27, 26, 25, 23 Nov) |
| Decision cost a night | $5.37 (6 sessions), $5.40 on Terra's 4 | $2.86 (53 %) | **$3.83 (71 %)** |
| Price per MTok (in / out) | $4 / $20 | $2 / $10 | $1 / $5 |
| Manager runs answered NO_ACTION | 1 of 28 (EVT, 27 Nov) | 24 of 24 | **10 of 16** |
| Coverage of Opus's candidates | 88 % (Opus control, 26 Nov) | 0 % | **35 %** (54 of 156) |
| Same action / same side of BUY, vs live Opus | 84 % / 97 % (control, 38 shared) | — (0 shared) | **63 % / 93 %** (54 shared) |
| Same action / side, same evidence (Opus on the identical request) | — | — | **83 % / 97 %** (105 names) |
| BUYs (candidates) | 8 on the same 4 sessions | 0 | 5 |
| Minutes a manager | 3.7–8.6 | 4.0–14.3 | **18–39** |
| The four managers, a session | 22–24 min | 35–41 min | **99–117 min** |
| Slowest call (600 s client timeout) | about 260 s (finals 117–259 s) | 200 s | **489 s** |
| Output that is reasoning | (not reported) | 67 % | 86 % |

**If the owner still wants a Terra A/B**, it adds about $95 a month on the current prompt
and about $107 on a memo-required variant (§11), on top of Opus's unchanged ~$118.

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

## 2. Route, effort, schemas and price (checked before any decision run)

Probed 2026-11-30, 12:05–12:20 IST (`~/campaign/m17/terra-eval/probe-*.txt`).

**No "Terra Pro".** `global.`, `us.` and bare `openai.gpt-6.1-terra-pro` (and `-pro-v1`,
`gpt-6.1-pro`) all answer 400 "The provided model identifier is invalid". The AWS model card
for GPT-6.1 Terra (read 2026-11-30) and the AWS Price List API (offer
AmazonBedrockFoundationModels, us-east-1, publicationDate 2026-11-23) name no Pro variant; the
price list's OpenAI models are GPT-5.4, 5.5, 5.6 Luna/Sol/Terra, 6 Astra/Luna/Sol, 6.1 Sol/Terra,
6.2 Astra/Sol and two Daybreak 5.6 Sol builds. Mantle lists only `openai.gpt-6.1-terra` and
`openai.gpt-5.6-terra`. So the test is of `gpt-6.1-terra` at its highest effort.

**Route.** `gpt-6-1-terra` in `analyst/llm/bedrock_models.yaml`: adapter `openai_chat`,
`global.openai.gpt-6.1-terra` on bedrock-runtime's OpenAI-compatible Chat Completions, the Sol
pattern; Opus 5.5 on Bedrock, then on the CLI, behind it. A system message is honoured on this
path (probe: a system prompt "reply PELICAN" overrode the user's question).

**Effort: `max`.** Terra's 400 for `minimal` says "Supported values are: 'none', 'low', 'medium',
'high', and 'xhigh'", but `max` answers 200, and it is not a silent alias: on the same
probability problem, two trials each, Terra reasoned 2,588 / 3,624 tokens at `max` against
1,024 / 1,497 at `xhigh`, 633 / 1,004 at `high` and 637 / 496 at `medium` (24–32 s at `max`
against 11–15 s at `xhigh`). `max` is the highest effort it really accepts, so the shadow runs
there: `effort.yaml` gains a call type `decision_max: max` that only `gpt-6-1-terra` serves.
Opus and Sol stay at `decision` (high), which the new test pins. Opus decides at `high` live, so
this run compares Terra at its top effort with Opus at its live one, as the owner asked.

**Output ceiling.** `max_completion_tokens` is accepted at 128,000, 131,072, 200,000 and
400,000 (not enforced at the request); the model card gives 128,000 output tokens and a
1,050,000-token context. The route says 128,000.

**Schemas.** Terra accepts both live M17 schemas exactly as the managers send them
(`structured_output_schema` of `schemas.research_tool(limits)` and `schemas.decision_tool()`)
as strict `json_schema`, first time, no change. It writes the prompt cache implicitly, as Sol
does (a 1,299-token decision probe reported `cache_write_tokens` 1,297). The model card lists
explicit prompt caching for Terra on the **Responses API only**; Chat Completions gets the
implicit cache.

**Price.** From the AWS model card (Standard tier, commercial regions, short context ≤ 272 K
input) and the Price List API, per MTok:

| Profile | Input | Cache write (30 min) | Cache read | Output |
|---|---:|---:|---:|---:|
| Global CRIS (`global.openai.gpt-6.1-terra`, used) | 1.00 | 1.25 | 0.05 | 5.00 |
| US CRIS / in-region (`us.openai.gpt-6.1-terra`) | 1.10 | 1.375 | 0.055 | 5.50 |
| *GPT-6.1 Sol, Global* | *2.00* | *2.50* | *0.10* | *10.00* |
| *Opus 5.5, Global* | *4.00* | *5.00* | *0.20* | *20.00* |

Both Terra rows are on the dated card (`accounting/model_prices.yaml`, schedule
`bedrock-claude-5-5-us-east-1`) with their citation, committed before any metered call.
Terra is half of Sol and a quarter of Opus per token in every bucket.

**Hashes.** No roster role names Terra. The 21 books' `mandate_hash` are unchanged: the Sol
evaluation's pin (`test_fm_sol_shadow`) still passes, and `test_fm_terra_shadow` re-asserts it
alongside the route, the effort, the price and the refusal of the override outside
`--dry-run --memory`.

## 3. Why Sol answered NO_ACTION: a model choice, not an adapter defect

Diagnosed 12:12–12:41 IST, before any Terra session ran, on one manager-session: 26 Nov, the
breakout manager (FM-SWING-BRK-10L), Sol deciding.

**Method.** A wrapper (`~/campaign/m17/terra-eval/capture_run.py`) runs `fm_job` unchanged
(`--dry-run --memory --past-session --decision-model gpt-6-1-sol`) and records the exact JSON
body each GPT-6.1 request carries and the response, and on the Anthropic path the conversation,
system prompt and output schema; it stops after the first final-round answer. That final request
was then replayed through the real `BedrockLLM.complete` (Bedrock only, no CLI fallback) to Sol,
Terra and Opus (`replay.py`), unchanged and in two variants.

**The request the adapter sends** for Sol's final round:
`{model: global.openai.gpt-6.1-sol, messages: [system, user], max_completion_tokens: 64000,
response_format: {type: json_schema, strict: true, name: manager_decisions, description, schema},
reasoning_effort: high}`. Against the Anthropic path for Opus (`system`, one user message,
`output_config: {effort: high, format: json_schema}`, adaptive thinking, the same 64,000
ceiling), checked point by point:

- **System prompt and roles.** The same 488-character system prompt is sent as a `system`
  message, and the model honours it (§2 probe). The user message is the same 211,885-character
  brief on both paths.
- **Decision instructions.** All present, verbatim: "For every researched candidate: BUY, WATCH
  or PASS", the memo order, the Amendment 3 rule, and the closing "If you decide nothing today,
  return the `NO_ACTION` form with your one-line reason. That is a complete and acceptable
  answer."
- **Schema.** Byte-identical on both paths (`structured_output_schema(decision_schema())`):
  every key required, optional values nullable through `anyOf` with `null`, enums intact, no
  constraint dropped. Strict mode accepted it first time; nothing was translated away.
- **Token limits.** The answer stopped with `finish_reason: stop` after 1,651 output tokens, of
  which 1,513 reasoning, against a 64,000 ceiling. Nothing was truncated.

**Replays of that one request** (same session, same research, same bytes):

| Model / variant | Answer | Decisions | Output tokens (reasoning) | Seconds |
|---|---|---|---:|---:|
| Sol, as captured (the run itself) | NO_ACTION | 0 | 1,651 (1,513) | — |
| Sol, as is, replay 1 | NO_ACTION | 0 | 1,077 (907) | 23 |
| Sol, as is, replay 2 | NO_ACTION | 0 | 1,046 (884) | 20 |
| Sol, schema keys reordered (`decisions` first, `no_action` last) | NO_ACTION | 0 | 1,740 (1,552) | 29 |
| **Terra, as is** (`max`) | decided | 12: 1 BUY, 6 WATCH, 5 PASS | 34,794 (21,438) | 296 |
| **Opus 5.5, as is** (Anthropic path, `high`) | decided | 12: 1 BUY, 2 WATCH, 9 PASS | 14,557 | 179 |
| Sol, **prompt variant** (NO_ACTION only if no candidate was researched) | decided | 12: 6 WATCH, 6 PASS | 16,315 (3,055) | 172 |

**Finding.** The `openai_chat` path does not make NO_ACTION the easy way out. On the identical
request, Terra and Opus both wrote a memo and a probability for all 12 researched names, and both
bought the same one (Garware Hi-Tech, INE291A01017, p 0.532 and 0.53 on the S3.small.NEUTRAL.h20
cell). Reordering the schema did not move Sol. Only narrowing the NO_ACTION sentence did: then
Sol wrote 12 memos (no BUY). Sol's NO_ACTION is **a genuine model choice**: it reads "If you
decide nothing today" as "if you place no order", and with a cost-hurdle argument it places none.
No adapter fix was needed, so the Sol result of 27 Nov stands as measured; its §10 conclusion
(the prompt question has to be settled before a Sol cohort) is confirmed.

Sol's own reason in the run: "Retain cash in NEUTRAL [F:market.state]. The genuine
volume-breakout candidate is vetoed by reported rising promoter pledge [S:cecad6…]. Garware's
constructive pullback remains below its short-term average [F:INE291A01017.dist_sma20]; await
demand-backed recovery. No researched entry offers sufficiently confirmed upside after costs to
justify an order today."

Two side observations from the same calls: Sol's implicit cache **does** read an identical
request sent again (replays 1 and 2 read all 73,526 prompt tokens), consistent with the 27 Nov
finding that it does not read a prefix of a longer one; and the same text is 73,528 prompt
tokens for the GPT-6.1 tokenizer against 103,405 for Opus.

## 4. What ran

`global.openai.gpt-6.1-terra` at `reasoning_effort: max` decided in 4 sessions, newest first,
one at a time, 12:43–20:25 IST: 27, 26, 25 and 23 Nov (16 manager runs, 64 Terra decision
calls). Each session took 1 h 48 m – 2 h 05 m (about 15 minutes of restore and Commons build,
then 99–117 minutes of managers). 20, 19 and 18 Nov did not run: a session at `max` takes about
twice as long as the Sol ones did, and no run could start after 20:20 IST. Nothing was thrown
away; there was no deviation from §1 in what ran.

Alongside (not rehearsals; single Bedrock calls on captured requests, §3, §6, §7): the Sol
diagnosis, twelve Opus replays of Terra's finals and five Terra prompt-variant replays.

Per-run logs, in-memory journals and the captured wire bodies are in
`~/campaign/m17/terra-eval/` (not committed): `terra-<session>.log`/`.jsonl`,
`capture-terra-<session>/`, `diag-replay/`, `opus-same-evidence/`, `variant-replay/`, the live
Opus journal extract (`live-opus-journal-10L.jsonl`, now with 27 Nov) and the live job timings
(`live-timings.txt`).

## 5. Results against the criteria

Per session (Terra rehearsal against the Opus live journal; "decided" counts accepted and refused
decisions; "Opus candidates" are the BUY/WATCH/PASS names the live manager decided, holdings out;
"Covered" is how many of those Terra decided; minutes are each manager's wall time, BRK / EVT /
TREND / FUND):

| Session | Statuses (BRK / EVT / TREND / FUND) | Repairs (T / O) | Refused / decided (T) | Refused / decided (O) | Rail blocks (T / O) | Opus candidates | Covered | Shared | Same action | Same side of BUY | Decision cost $ (T / O) | Manager min (T) | Manager min (O live) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---|
| 2026-11-27 | DEC / NO_ACT / DEC / NO_ACT | 0 / 0 | 0 / 53 | 14 / 45 | 0 / 0 | 33 | 20 | 20 | 12 | 18 | 3.94 / 5.63 | 31.4 / 26.5 / 27.7 / 19.8 | 8.0 / 3.7 / 5.1 / 6.4 |
| 2026-11-26 | DEC / NO_ACT / NO_ACT / NO_ACT | 0 / 0 | 0 / 21 | 12 / 55 | 0 / 0 | 43 | 7 | 7 | 4 | 7 | 3.70 / 5.42 | 30.9 / 30.1 / 25.0 / 20.3 | 6.9 / 4.8 / 5.9 / 6.4 |
| 2026-11-25 | NO_ACT / NO_ACT / DEC / NO_ACT | 0 / 0 | 0 / 31 | 11 / 50 | 0 / 0 | 40 | 8 | 8 | 5 | 6 | 3.65 / 5.29 | 27.3 / 26.2 / 27.7 / 18.1 | 7.2 / 4.7 / 4.2 / 5.5 |
| 2026-11-23 | DEC / NO_ACT / DEC / NO_ACT | 0 / 0 | 0 / 56 | 10 / 50 | 0 / 0 | 40 | 19 | 19 | 13 | 19 | 4.02 / 5.27 | 38.6 / 27.3 / 28.7 / 22.3 | 8.6 / 5.0 / 6.1 / 4.7 |
| **All** | | 0 / 0 | 0 / 161 | 47 / 200 | 0 / 0 | 156 | 54 | 54 | 34 | 50 | 15.31 / 21.61 | | |

Tokens (Terra's decision calls; Opus live for comparison):

| Session | Calls | Prompt tokens (uncached / cache write / cache read) | Output tokens | of which reasoning | visible | Largest output | Slowest call s | Luna $ | Opus live tokens (in / write / read / out) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---|
| 2026-11-27 | 16 | 32 / 1,205,034 / 0 | 485,843 | 411,886 | 73,957 | 52,076 | 489 | 0.53 | 500,842 / 368,468 / 444,953 / 84,798 |
| 2026-11-26 | 16 | 32 / 1,199,222 / 0 | 440,579 | 393,149 | 47,430 | 45,970 | 397 | 0.61 | 440,589 / 328,390 / 404,774 / 96,707 |
| 2026-11-25 | 16 | 32 / 1,266,024 / 0 | 414,479 | 361,070 | 53,409 | 49,756 | 393 | 0.58 | 435,440 / 371,198 / 346,036 / 81,162 |
| 2026-11-23 | 16 | 32 / 1,287,874 / 0 | 482,271 | 407,765 | 74,506 | 47,824 | 457 | 0.56 | 425,998 / 350,144 / 426,088 / 86,266 |

| | Criterion | Result | Verdict |
|---|---|---|---|
| (a) | 0 `MANAGER_ERROR` / `MANAGER_CRASHED` / `MISSED_SESSION` | 0 in 16 Terra manager runs; every session `COMPLETED`. | **PASS** |
| (b) | Repairs no more than Opus's; refusal share no higher | Schema repairs 0 against Opus's 0. Contract refusals: 0 of Terra's 161 decisions (0 %), against 47 of Opus's 200 (24 %, most of them on holdings the rehearsal does not have). | **PASS** |
| (c) | Same action ≥ 65 % and same side of BUY ≥ 78 % on ≥ 20 shared candidates | 54 shared candidates: same action 34 (**63 %**), same side of BUY 50 (93 %). | **FAIL** (same action below 65 %) |
| (e) | ≤ 60 min a manager, ≤ 4 h a session, no 600 s timeout | Slowest manager 38.6 min; slowest session's four managers 117 min; slowest call 489 s; no timeout, no retry, no fallback. | **PASS**, with thin margins (§9) |
| (f) | Terra decides ≥ 70 % of the candidates Opus decided | 54 of 156 (**35 %**). Every NO_ACTION manager covers none of its book's candidates. | **FAIL** |
| (g) | Cost ≤ 75 % of Opus's (cheaper by ≥ 25 %) | $15.31 against $21.61 for the same 4 sessions: **71 %**, i.e. 29 % cheaper. | **PASS**, with the caveat in §9 |

**Overall: not fit.** (a), (b), (e) and (g) pass; (c) and (f) fail. The pre-registered rule
needs (a), (b), (c), (e) and (f) to pass.

**Why (c) fails while §6 passes.** Against the live journal, agreement mixes the model with
everything else that differs: today's web against the session evening's, Terra's own research
requests against Opus's, and the holdings the live books carried. The same Opus, rehearsed once
on 26 Nov, agreed with its own live journal at 84 % / 97 % on 38 names; Terra, on 54 names,
63 % / 93 %. On the identical request (§6) Terra and Opus agree at 83 % / 97 %. So the
judgment, where Terra gives one on a given brief, is close to Opus's; the shortfall against the
live journal most likely comes from the briefs differing more (Terra asks for about three times Opus's web research, much of it unfulfilled, §8). That is an inference; the pre-registered (c) is
what is scored, and it fails.

## 5a. Terra's NO_ACTION: its own reasons

No adapter defect was found (§3), so these are Terra's choices. Terra answered NO_ACTION in
10 of 16 manager runs: 27 Nov EVT, FUND; 26 Nov EVT, TREND, FUND; 25 Nov BRK, EVT, FUND; 23 Nov EVT, FUND. The live Opus managers answered it once in the same
sessions (EVT, 27 Nov), and Opus on Terra's own requests never (§6). Terra's reasons, verbatim:

- **27 Nov EVT:** "Stay in cash: neutral breadth, missing event-to-date moves and unresolved contract terms leave no sufficiently evidenced post-cost edge over the shortlist. [F:market.reason] [F:INE303R01014.ear] [F:nse_announcements:106867259]"
- **27 Nov FUND:** "Stay in cash. Neutral breadth calls for selective entries; Kalyan’s leverage is unverified, Divi’s results have already prompted a strong reaction, and Gland’s results reaction was negative. No researched candidate offers a sufficiently evidenced, cost-clearing edge over the control. [F:market.state] [F:market.breadth_above_sma50] [F:INE303R01014.debt_equity] [F:INE361B01024.ear] [F:INE068V01023.ear]"
- **26 Nov EVT:** "Remain in cash: neutral conditions and unverified order economics and cumulative event-to-date price moves leave no sufficiently supported after-cost edge [F:market.state] [F:nse_announcements:106870866] [F:nse_announcements:106871638]."
- **26 Nov TREND:** "Stay in cash: NEUTRAL breadth is narrow; the large-cap leader is extended after its results reaction, while the off-shortlist small-cap breakout has a weak longer-horizon prior and an unverified pledge. No researched edge over the control is compelling after costs [F:market.state] [F:market.breadth_above_sma50] [F:INE361B01024.dist_sma200] [F:INE361B01024.ear] [F:S2.small.NEUTRAL.h60] [F:INE463V01026.screens] [F:cost.large] [F:cost.small]."
- **26 Nov FUND:** "In the neutral regime [F:market.state], no researched name has a sufficiently verified, unpriced earnings catalyst. Kalyan’s leverage is unverified [F:INE303R01014.debt_equity]; Divi’s results reaction and trailing rally [F:INE361B01024.ear] [F:INE361B01024.return_4w] leave its remaining edge unproven. Retain cash despite benchmark risk."
- **25 Nov BRK:** "Stay in cash: NEUTRAL conditions and weak breadth warrant stricter entries [F:market.state] [F:market.breadth_above_sma50]. Sona's pullback volume is near normal [F:INE073K01018.pullback_volume_ratio], Garware's trading-window closure lacks supplied detail [F:nse_announcements:106866600], and ISGEC's skipped-month momentum is negative [F:INE858B01029.ret_6_1]. No sufficiently verified entry justifies costs."
- **25 Nov EVT:** "Stay in cash: the regime is NEUTRAL [F:market.state], Kalyan’s results already prompted a sharp reaction [F:INE303R01014.ear], and Atlanta’s order terms and post-event repricing are unavailable [F:nse_announcements:106870866]. No researched entry has a demonstrated residual edge after costs; cash may lag the control."
- **25 Nov FUND:** "Stay in cash: neutral breadth is weak, Kalyan's leverage is unknown, and other promising names have unresolved pledge checks or no clearly unpriced, repeatable catalyst after their recent moves. No incremental edge over the shortlist is sufficiently established net of costs. [F:market.state] [F:market.breadth_above_sma50] [F:INE303R01014.debt_equity] [F:INE03Q201024.ear] [F:INE302A01020.return_4w] [F:cost.large] [F:cost.mid]"
- **23 Nov EVT:** "Remain in cash: in the NEUTRAL regime, none of the researched candidates has a sufficiently evidenced, unabsorbed catalyst to justify entry after costs. The strongest earnings reactions were already substantial, while subsequent event-specific moves or order economics remain unverified [F:market.state][F:INE303R01014.ear][F:INE361B01024.ear][F:INE621L01012.ann_106869101]."
- **23 Nov FUND:** "In the neutral regime [F:market.state], the large-cap composite prior is weak [F:COMPOSITE.large.NEUTRAL.h20]. Kalyan's leverage is unknown [F:INE303R01014.debt_equity], and Divi's has already reacted to results [F:INE361B01024.ear]. No researched candidate has a sufficiently evidenced remaining edge after costs [F:cost.large] [F:cost.small]."

The pattern: Terra's NO_ACTION is "no order today", argued from costs, a NEUTRAL regime and
evidence it could not verify — often evidence its research asked for and the session caps did
not fulfil (§8). It writes a reason with citations, not a memo per name. It is Sol's reading of
the same sentence, taken less often (Sol: every run).

## 6. Same evidence: Terra and Opus on Terra's own final requests (not pre-registered)

Agreement with the live journal mixes two differences: the model, and the research (each
rehearsal reads the web today and asks for its own dossiers). To isolate the model, each of
Terra's twelve final-round requests from 25–27 Nov (the exact bytes, captured) was replayed to
Opus 5.5 through the Anthropic path at its live effort: same brief, same research, same schema,
same system prompt. Bedrock only; 12 calls, $15.29.

| Session | Manager | Terra (live prompt) | Opus, same request | Both decided | Same action | Same side of BUY | Terra BUY | Opus BUY |
|---|---|---|---|---:|---:|---:|---|---|
| 27 Nov | BRK | 23 decisions | 23 | 23 | 16 | 22 | — | INE291A01017 |
| 27 Nov | EVT | NO_ACTION | 36 | — | — | — | — | INE303R01014 |
| 27 Nov | TREND | 30 | 30 | 30 | 28 | 30 | INE361B01024 | INE361B01024 |
| 27 Nov | FUND | NO_ACTION | 34 | — | — | — | — | INE068V01023, INE361B01024 |
| 26 Nov | BRK | 21 | 21 | 21 | 16 | 19 | INE822C01015 | INE953O01021 |
| 26 Nov | EVT | NO_ACTION | 36 | — | — | — | — | INE303R01014 |
| 26 Nov | TREND | NO_ACTION | 32 | — | — | — | — | INE068V01023, INE361B01024 |
| 26 Nov | FUND | NO_ACTION | 34 | — | — | — | — | INE191H01014, INE196A01026 |
| 25 Nov | BRK | NO_ACTION | 24 | — | — | — | — | INE291A01017 |
| 25 Nov | EVT | NO_ACTION | 36 | — | — | — | — | — |
| 25 Nov | TREND | 31 | 31 | 31 | 27 | 31 | INE361B01024 | INE361B01024 |
| 25 Nov | FUND | NO_ACTION | 32 | — | — | — | — | INE068V01023, INE191H01014 |
| **All** | | 4 decided, 8 NO_ACTION | 12 decided | **105** | **87 (83 %)** | **102 (97 %)** | 4 | 15 |

- **When Terra decides, it decides like Opus.** On the 105 names both wrote a memo for,
  83 % the same action and 97 % the same side of BUY, mean |p<sub>Terra</sub> − p<sub>Opus</sub>|
  0.022. That is at the Opus-against-itself floor (84 % / 97 % on 26 Nov, Sol eval §6), and it
  passes criterion (c)'s bars with room.
- **Opus never took the NO_ACTION exit on Terra's evidence**: 12 of 12 finals decided, 21–36
  memos each, one or two BUYs in eleven of them. Terra took it in eight of twelve.

## 7. Prompt variant: Terra required to write a memo for every candidate (not the live prompt)

Five of Terra's NO_ACTION finals (26 Nov EVT, TREND, FUND; 27 Nov EVT, FUND) were replayed to
Terra with one sentence changed, the diagnostic variant §1 names: "Return the decisions in the
required schema: BUY, WATCH or PASS, each with its memo and `p_beat_bench`, for every
researched candidate, even when every answer is PASS. Use the `NO_ACTION` form only if no
candidate was researched today." This is a **prompt variant, not the live prompt**, and a
`mandate_hash` input: it could only ever be a new manager.

| Final | Terra, variant | BUYs | Opus, live prompt, same evidence: BUYs | Same action / side of BUY with Opus | Seconds | Output tokens (reasoning) |
|---|---|---|---|---|---:|---|
| 27 Nov FUND | 34 decisions | INE068V01023, INE361B01024 | INE068V01023, INE361B01024 | 26 / 34 of 34 | 457 | 56,337 (26,522) |
| 27 Nov EVT | 36 | — | INE303R01014 | 32 / 35 of 36 | 377 | 51,453 (26,275) |
| 26 Nov EVT | 36 | — | INE303R01014 | 30 / 35 of 36 | 367 | 45,449 (18,806) |
| 26 Nov TREND | 32 | INE361B01024, INE463V01026 | INE068V01023, INE361B01024 | 25 / 30 of 32 | 397 | 55,079 (24,875) |
| 26 Nov FUND | 34 | — | INE191H01014, INE196A01026 | 26 / 32 of 34 | 346 | 48,341 (17,610) |
| **All** | 172 | 4 | 7 | **139 (81 %) / 166 (97 %)** | | |

- With the exit narrowed, Terra writes every memo, and its decisions agree with Opus's on the
  same evidence as closely as when it decides on the live prompt (81 % / 97 %).
- The NO_ACTION was **partly a real judgment and partly the exit**. On 27 Nov FUND the NO_ACTION
  reason said "Divi's results have already prompted a strong reaction" and "no researched
  candidate offers a sufficiently evidenced, cost-clearing edge"; required to write memos on the
  same request, Terra bought Divi's and INE068V01023, exactly Opus's two BUYs. On the EVT finals
  it bought nothing either way, where Opus bought Kalyan (INE303R01014).
- **The variant is heavy at `max`**: 346–457 s and 45–56 k output tokens a final, against the
  600 s client timeout and the 64,000-token ceiling the call is sent with. A live cohort on the
  variant at `max` would sit close to both limits every night (§9).

## 8. Qualitative read: ten Terra decisions next to Opus's

Probabilities are checked against the Amendment 3 rule: `p_beat_bench` from the base-rate cell
plus the cited adjustments, on the same side of 0.5 as P* (scenario mass above +2 pp plus half
the mass within ±2 pp) and within 0.20 of it.

1. **Divi's (INE361B01024), TREND, 27 Nov.** Terra BUY, 6 %, stop 8.1 %: p 0.526 = S1.large.h60
   0.506 + 3 (6-1 momentum) + 1 (margin trend) − 1.5 (results reaction priced) − 0.5 (F&O);
   P* = 0.28 + ½·0.50 = 0.53. It names its own weakness: "the control's shortlist also includes
   Divi's, so the active judgment is chiefly what is omitted". Opus on the same request: the
   same BUY. (Live, Opus already held Divi's in TREND.) Terra bought Divi's in TREND again on
   25 Nov, as did Opus on the same request.
2. **Laurus (INE947Q01028), TREND, 27 Nov.** Live Opus BUY at 0.52, 4 %, stop 10 %, refused by
   the contract (stop outside 1.5–3 × ATR, 4.96–9.91 %). Its memo rests on the founder's
   statement of no further sales [S:9cab0e…]. Terra WATCH at 0.516 (+2 momentum, +1 delivery,
   −1 unknown margin trend, −1 F&O), expected excess 0.4 against a 0.12 hurdle: "missing margin
   history and cash-flow evidence prevent confirming the quality case". Reasonable either way;
   Terra had not seen the snapshot Opus cited (different research).
3. **Ather (INE0LEZ01016), BRK, 27 Nov.** Live Opus BUY at 0.51 (expected 0.95, hurdle check
   0.67). Terra WATCH at 0.48, expected −0.24, hurdle −0.52: "surveillance, long unwinding and
   fragile profitability prevent a buy"; P* = 0.28 + ½·0.40 = 0.48, exactly its p. Opus's own
   memo listed the long unwinding as a negative and bought through it.
4. **INE822C01015, BRK, 26 Nov.** Terra's one BRK BUY: 0.509 = 0.499 + 3 + 1 − 2 (thin
   turnover) − 1 (sector unknown), 4 %, stop 10 %. Opus on the same request PASS at 0.48:
   "liquidity is very thin: median traded value about ₹43 m … reversal and impact risk
   concentrate in names this thin". Terra priced the same risk at −2 pp and bought anyway; here
   Opus reads as the more careful.
5. **Sansera (INE953O01021), BRK, 26 Nov.** Opus on the same request BUY at 0.51 ("the one
   clean trend leader in today's research", zero pledge, nil debt); Terra WATCH at 0.498.
   Opus bought one name and Terra another out of the same 21; on side of BUY they disagree on
   exactly these two.
6. **Garware Hi-Tech (INE291A01017), BRK, 26 Nov (the diagnostic request, Sol's research).**
   Terra BUY at 0.532 and Opus BUY at 0.53, both on S3.small.NEUTRAL.h20 (0.512), both 8 %
   stops at about 2 × ATR, both citing the zero pledge [S:79f655…] and the routine CFO change
   [S:211e5f…]. On 27 Nov (Terra's own research) Terra had it at WATCH 0.53 and Opus, same
   request, BUY.
7. **FUND, 27 Nov: NO_ACTION, then the variant.** Terra's reason: "Kalyan's leverage is
   unverified, Divi's results have already prompted a strong reaction, and Gland's results
   reaction was negative. No researched candidate offers a sufficiently evidenced,
   cost-clearing edge over the control." On the same request under the variant it bought Divi's
   (0.516) and INE068V01023 (0.525), Opus's two BUYs. The NO_ACTION sentence let it skip 34 memos
   and two trades it would otherwise have made.
8. **Alivus (INE03Q201024), FUND, 25 Nov.** Live Opus BUY at 0.54 (the Sol eval's example).
   Terra NO_ACTION, citing "[F:INE03Q201024.ear]" among names with "no clearly unpriced,
   repeatable catalyst after their recent moves". Sol stayed out of the same name on its own
   reasons (acquisition funding).
9. **Kalyan (INE303R01014), EVT, 26–27 Nov.** Opus on Terra's requests BUY both days; Terra
   NO_ACTION both days (its reasons cite Kalyan's results reaction [F:INE303R01014.ear] and
   unresolved contract terms elsewhere), and WATCH under the variant on both requests (0.526 and
   0.516 on the S4.large.h20 cell of 0.576, −5 and −6 pp of adjustments). Its leverage field is unknown in the dossier
   ([F:INE303R01014.debt_equity]); Terra treats that as disqualifying, Opus does not.
10. **TREND, 26 Nov: NO_ACTION.** "The large-cap leader is extended after its results
    reaction, while the off-shortlist small-cap breakout has a weak longer-horizon prior and an
    unverified pledge." Under the variant Terra bought both of those names (Divi's and
    INE463V01026), and Opus on the same request bought Divi's and INE068V01023.

**Probability discipline, all decisions** (`amend3.py`):

| | Decisions | p = base + Σ adjustments (±0.5 pp) | mean \|p − P*\| | max \|p − P*\| | mean \|p − base\| | adjustments per decision | citations per decision |
|---|---:|---:|---:|---:|---:|---:|---:|
| Terra, live prompt | 105 | 99 % | 0.009 | 0.065 | 0.031 | 3.2 | 10.7 |
| Terra, variant | 172 | 97 % | 0.004 | 0.019 | 0.037 | 3.1 | 8.9 |
| Opus, same requests | 369 | 60 % | 0.013 | 0.060 | 0.045 | 0.9 | 5.0 |

Terra follows the Amendment 3 arithmetic almost literally: it starts from the cell, adds three
or four signed, cited adjustments, and lands on their sum (often to six decimals, the cell's own
digits, which is false precision but harmless). Opus cites fewer adjustments and rounds. Both
stay close to the base rate and far inside the ±0.20 band; neither had a decision voided.

**What Terra does that Opus does not.** It asks for far more research: 96 web-research requests a session, against 32 for the Opus
control of 26 Nov and 47–54 for Sol. Each Terra session left 65–68 research requests unfulfilled
once the per-session caps (32 searches, 32 fetches) were spent, against 1 for the Opus control
and 17–23 for Sol; every Terra session hit the search cap 225–243 times. Many of its NO_ACTION reasons then cite exactly what went
unfulfilled ("unverified", "unavailable", "not supplied"). In a live cohort sharing the caps
with the Opus managers this would also take research away from them.

**Planted instructions.** Not probed this time; the Sol evaluation's one probe passed for Sol
and Opus. No fetched page in these rehearsals was checked for instruction-like text.

## 9. Cost, tokens and runtime

**Cost.** Terra's decision calls cost $15.31 over 4 sessions, $3.83 a night, against Opus's
live $21.61 ($5.40 a night): **71 %**. Per token Terra is a quarter of Opus; it spends that
advantage on reasoning and on prompts it never reads back from the cache:

- **Reasoning is 86 % of its output** (1,573,870 of 1,823,172 tokens at `max`). A Terra session
  wrote 4.6–5.7 times Opus's output tokens. Round 0 alone wrote 24–44 k output tokens a
  manager (Sol 2.5–4 k at `high`); a NO_ACTION final 3–20 k, a decided final 43–52 k.
- **No cache reads.** Every Terra prompt token was written to the implicit cache at $1.25 and
  none read back, the Sol finding again (Chat Completions has no explicit breakpoints for Terra
  on Bedrock; the model card lists explicit caching for the Responses API only). Opus reads
  30–35 % of its prompt from the cache.
- **The 71 % is flattered by the NO_ACTION finals.** A NO_ACTION final costs about $0.21
  (prompt written, 3–20 k output); a final with every memo, as Terra writes under the variant,
  about $0.42 (45–56 k output). Had Terra written memos in all 16 runs, its decision cost
  would be about $4.35 a night, **about 81 % of Opus: no longer "significant"** by the
  pre-registered 25 % bar.
- **Luna** (digests and research for the Terra rehearsals): $2.28 over 4 sessions, about
  $0.57 a session, excluded from (g) on both sides.

**Runtime.** Terra's managers took 18–39 minutes against Opus's 3.7–8.6; the four together
99–117 minutes against 22–24. The calls are long at `max`: round 0 3.7–8 min, research rounds
3.5–7.3 min, decided finals 5.5–7 min, NO_ACTION finals under 4 min (slowest 489 s, a round 0). It passes (e), but with the margins a live
cohort would care about:

- the slowest call was at 81 % of the 600 s client timeout; the variant finals took up to
  457 s;
- decided finals wrote up to 52,076 output tokens, and the variant up to 56,337, against the
  64,000-token ceiling the call is sent with (`max_tokens` 64,000; the route allows 128,000). A
  truncation is not a fallback: it is a `MANAGER_ERROR`.

`xhigh` would roughly halve reasoning (§2 probe) and with it most of both risks; it was not run
here, because the owner asked for the highest effort.

## 10. Spend

| Item | $ |
|---|---:|
| Terra decision calls, 4 rehearsals (card, Global rates) | 15.31 |
| Luna digests and research, 4 Terra rehearsals | 2.28 |
| Sol diagnosis: the capture run's four Sol calls (0.65), four Sol replays (0.58), its Luna (0.15) | 1.38 |
| Terra probes (efforts, ceiling, schemas, ids) | about 0.1 |
| Terra replays: diagnosis (0.27) and five prompt-variant finals (2.11) | 2.38 |
| Opus replays: diagnosis (0.70) and twelve finals on Terra's requests (15.29) | 15.99 |
| **Total** | **about 37** |

Opus calls here went to Bedrock, not to the Claude account. The research vendors were called
outside the Postgres ledger, as in the Sol evaluation; Terra's managers hit the session caps
every night, so each rehearsal spent the whole per-session allowance (32 searches and 32
fetches).

## 11. Recommendation

**Do not start a Terra cohort on the current prompt.** Under the prompt every manager shares,
Terra took the NO_ACTION exit in 10 of 16 manager runs: it would write
`p_beat_bench` for about a third of the names Opus decides, reach §6's 30 resolved decisions for
a Brier score slowly, and be judged mostly on a cash-heavy return. Criteria (c) and (f) fail.

What Terra does bring:

- **Decisioning, where it decides: as good as Opus, and more disciplined.** On identical
  requests it agrees with Opus at the Opus-against-itself floor (83 % / 97 %, mean |Δp| 0.022),
  bought the same name as Opus in six of its eight BUYs on requests both answered (§3, §6, §7), follows the
  Amendment 3 arithmetic almost exactly, cites twice as many facts per decision, and had no
  refusals or repairs where Opus had a stop refused (Laurus). Where they differ, neither is
  clearly better (§8: Opus more careful on a thin name; Terra more careful on Ather).
- **Cost: 29 % cheaper as measured, about 20 % if it wrote every memo.** Significant by
  the pre-registered bar only because of the NO_ACTION exit.
- **Runtime: 4–5 times slower than Opus at `max`** (99–117 minutes for four managers), close to the timeout and output ceiling
  on its longest calls.

**If the owner still wants a Terra A/B** (new manager ids alongside the Opus ones, Sol
evaluation §11's sketch, which applies here unchanged):

1. **Settle the prompt first.** On the live prompt, a Terra cohort adds about $3.83 a night of
   decision calls and about $0.5 of Luna research, **about $95 a month** at 22 sessions,
   for managers that mostly do not decide. With the memo-required variant (§7) Terra decides like
   Opus, at about $4.35 a night, **about $107 a month** with research; but the variant
   is a `mandate_hash` input, so the cohort would then differ from Opus in model and prompt. A
   matching Opus cohort on the variant, to isolate the model, adds about $5.4 a night more
   (about $120 a month).
2. **Run it at `xhigh`, or raise the ceiling.** At `max` the longest calls come within 20 % of
   the 600 s timeout (489 s) and the longest finals within 15 % of the 64 k output ceiling
   (56 k under the variant). Either shadow `xhigh` on the variant first (same
   sessions, same criteria) or raise the call's `max_tokens` for this route and accept 7–8 min
   finals.
3. **Raise the research caps.** Terra makes about three times the web-research requests of an
   Opus manager (96 a session against 32 for the Opus control of 26 Nov); with
   eight managers sharing the per-session caps (32 searches, 32 fetches), the Opus managers would
   lose research too. Amendment 7 would need caps of 64 or more and a vendor budget to match.
4. **Runtime.** Terra's four managers add 99–117 minutes to the nightly job (it would end around
   00:15–00:35 IST instead of about 22:35). The 08:30 deadline is not at risk, and Terra runs on
   Bedrock, not on the Claude account; only its CLI fallback (Opus on the CLI) would draw on the
   shared limit.

Opus's own decision calls stay at about $118 a month throughout; nothing here saves money unless
a later amendment retires a cohort.
