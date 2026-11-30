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
