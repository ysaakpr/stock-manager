# Human Decisions Queue

Append-only. Each entry is a decision an agent is not permitted to make
([AGENTIC_CONTEXT.md](AGENTIC_CONTEXT.md) §3), written to be decidable without reading any
transcript.

**To answer one:**

```bash
./orch answer <task-id> --decision "your call, in a sentence"
```

That records the decision, marks the entry ANSWERED, and returns the task to the build queue
so the next wave picks it up. Nothing else is needed.

---

## Already decided (2026-08-08)

Ratified at setup, recorded as [AGENTIC_CONTEXT.md](AGENTIC_CONTEXT.md) §2 B1–B4. Agents treat
these as settled and will not re-ask.

| # | Decision |
|---|---|
| B1 | Verify + sample now; the full 10-year backfill waits for a one-word go (task M1.13) |
| B2 | Golden CA suite validates against yfinance adjusted closes **and** hand-computed expectations |
| B3 | `uv` with a pinned Python 3.12; Postgres in docker-compose |
| B4 | No Anthropic key and no Kite credentials yet — both sit behind interfaces with stubs |

Second round, after M0.1 and M8.2 reported:

| # | Decision |
|---|---|
| D1 | **M1.13 pre-authorized.** The full 10-year NSE backfill runs unattended as soon as M1.9–M1.12 are DONE and the dry-run plan verifies. A 403 hard stop parks rather than retries. |
| D2 | **`platform/` → `dataplatform/` ratified** (EXECUTION_PLAN §12). All 71 path strings in TASK_GRAPH.yaml swept, so no agent resolves the old name from a footnote. |
| D3 | **Broker re-auth interlock built now, in M5** — new task M5.15, `AUTH_REQUIRED` alongside `SKIPPED_DATA_RED`, rather than retrofitting the daily loop at M8. |
| D4 | **Detached unattended runs authorized** — `./orch run --permission-mode bypassPermissions`. Standing guards are the `.claude/settings.json` deny list and the §6 invariants. |

## Answered

### D5 — The repo is public. Confirm that is intentional. → **ANSWERED: yes, intentionally public.**

**Raised:** 2026-08-10, by a read-only security audit of the working tree and full git history.
**Answered:** 2026-08-10 — *"D5 is intentional."* Option 1 below. No action on visibility; the
secret-scanning gate is now **mandatory**, not advisory.

**The finding.** `origin` is `git@github.com:ysaakpr/stock-manager.git` and GitHub reports
`"private": false`. Local `main` is fully pushed, so all 36 commits are world-readable now. The
`60874b6 "first commit"` message is misleading — it is an ordinary commit on top of the full chain,
not a squash, so the entire development history is published, not a flattened snapshot.

**Why it needed a human.** [AGENTIC_CONTEXT.md](AGENTIC_CONTEXT.md) §2 B7 stated *"Local repo, no
remote"*, and `.claude/settings.json` denies `git push` and `git remote add`. Every autonomous agent
has therefore been building under a ratified threat model of "nothing leaves this machine" that did
not match reality. The remote was added outside the agent sandbox. B7 has been corrected to state the
truth; this entry records the decision behind it.

**Good news:** the audit found **no secret** anywhere — not in the working tree, not in any of the 228
blobs in history, not in dangling objects. `.env` was never tracked and `.env.example` holds no real
values. Nothing needs rotating today. This is a decision about posture, not an incident.

**The call you're being asked to make:**

1. **Public, intentionally** — fine, and the hardening tasks proceed on that assumption: the repo stays
   readable by anyone, so the secret-scanning gate becomes mandatory before any real credential (M6.8's
   Anthropic key, M8.3's Kite credentials) ever exists on this machine.
2. **Should be private** — make it private, then decide separately whether the published history matters
   enough to do anything about. It contains no secrets, so most likely it does not.

**Decision (2026-08-10): option 1 — public, intentionally.**

What this settles for every agent, permanently:

- **The threat model is "everything committed is published."** Not "published if someone looks" —
  published, immediately, irrevocably. `git push` is the publication event.
- **Rotation, never redaction.** A credential that reaches a commit is compromised the moment it is
  pushed and can only be rotated at the provider. Deleting it in a later commit changes nothing.
  See [ops/runbooks/secret-leak.md](ops/runbooks/secret-leak.md).
- **The scanning gate is mandatory and must exist before the first real credential does.** Both
  M6.8 (Anthropic key) and M8.3 (Kite credentials) introduce live secrets onto this machine; neither
  may start until a pre-commit hook, a `make check` scan, and a CI scan are all in place and
  demonstrated to fail on a planted fake. Self-attested "I reviewed my own diff" is not a control.
- **Kite is the highest-severity credential in the system** — it can move real money. Treat any
  suspected exposure of it as an incident, not a cleanup.
- **This applies to `BUILD_STATE.json` too**, now that it is tracked (commit `64651a4`). It is
  machine-written build state that is published on every push: no agent may write a credential,
  token, DSN, or raw error payload that could embed one into it.

## Open

### D6 — M6.1: narrow the acceptance criteria to drop the dead GDELT DOC API → **ANSWERED: option 2.**

**Raised:** 2026-08-10, by read-only investigation into M6.1's unsatisfiable acceptance bullet.
**Answered:** 2026-08-10 by the owner.

> **DECISION — option 2.** The `gdelt_doc_api` row is declared **out of scope** for M6.1 and stays
> non-VERIFIED carrying its `candidate_alternatives`; the register already permits exactly that
> (`source_register.py:54-64`, `:245-246`), so no new status is invented and nothing is deleted to
> make a bullet pass. In exchange M6.1 owes the evidence its own spec promised: **every curated RSS
> feed gets its own register row, VERIFIED, before M6.1 can be DONE.** There is no RSS row today.
>
> **Binding on the build:**
> - M6.1 emits **unresolved** organisation text. It must NOT resolve entities to ISIN — **M6.2 owns
>   resolution** under a tighter contract (alias table, labelled-sample precision/recall). A
>   half-resolved entity field next to the ISIN-only-joins invariant is worse than an unresolved one.
> - Dropping the DOC API is not a weakening: EXECUTION_PLAN names no vendor and no article-level
>   granularity (§134 "News / geopolitical", §277 *"where available"*). GDELT was an implementation
>   choice by the task author, not a ratified requirement.
> - **Acknowledged one-way door:** RSS bodies are never fetched by design (headlines + links only,
>   per licence), so article text cannot be backfilled later. If M6.3's evidence bundle needs more
>   than a headline, that is a new decision and a new source, not a re-run of this one.
> - M6.1 is **not** on the T0 mechanical decision path — BC3 triggers from M3.8 via M5.11 — so
>   invariant #7 does not depend on this task.

**The finding — the source is not the problem, the contract is.** M6.1 owns *two* source-register
rows, not one:

| Row | Status | Live re-probe, 2026-08-10 |
|---|---|---|
| `gdelt_v2_event_files` (`source_register.yaml:881–914`) | **VERIFIED** | 200 OK; a 15-min GKG file downloaded and parsed, 2.99 MB, 27 columns |
| `gdelt_doc_api` (`:916–952`) | **FAILED** | 429, reconfirmed at the API's own stated 5 s spacing. Body: *"All high-traffic users should switch to our ngrams dataset"* |

The 429 is a permanent global throttle, not a blip — and it is the row the register itself calls
skippable (`candidate_alternatives`, `:946–951`: the event-files path *"needs no API at all"*).
Nobody hammered the throttle to find out, per the §8 rule against evading rate limits.

What is actually unsatisfiable is the acceptance bullet **"both source register rows flip to
VERIFIED"** — it demands VERIFIED on a row whose own schema and validator never required it.
`source_register.py:54–64` defines exactly three states (`VERIFIED`, `FAILED`,
`BLOCKED_CREDENTIAL`) and the validator at `:245–246` already permits a non-VERIFIED row that
carries `candidate_alternatives`. **No schema change is needed. The fix belongs in TASK_GRAPH.yaml.**

**Two further gaps found in the same contract:**

1. **There is no RSS row in the register at all**, though `rss.py` and `rss_feeds.yaml` are M6.1
   deliverables. The "both rows" bullet was written when only the two GDELT rows existed; RSS
   verification was never specified. Pre-existing gap, independent of the GDELT failure.
2. M6.1's spec (`:1408`, the `entities` column) implies ISIN resolution happens during ingestion.
   It must not — that is M6.2's job, which already has a tighter contract for it
   (`analyst/monitor/linkage.py`, alias table, labelled-sample precision/recall). M6.1 should emit
   **unresolved, source-native** org text.

**Why this is safe to narrow rather than a weakening.** Neither EXECUTION_PLAN's §1 decisions nor
the §6 invariants name GDELT, require article-level granularity, or name any vendor. The
requirement is *"News / geopolitical"* — vendor-agnostic (§134), and §277 hedges *"news replay from
timestamped stores **where available**"*, unlike the unconditional language used for prices.
GDELT was the task author's implementation choice, not a plan requirement.

**Criticality — high graph position, low data criticality.** 11 tasks sit behind M6.1, including
the M6 **and** M8 gates. But M6.1 is **not on the T0 mechanical decision path**: the ISIN-native,
PIT-clean trigger for break condition BC3 is M3.8 (NSE/BSE official announcements + keyword index)
wired into T0 by M5.11 — both predate M6.1 and do not depend on it. M6.4 triggers T1 *"on a T0 flag
or filing event"*, never on a GDELT signal. News enters only as evidence-bundle content shown to
the LLM, downstream of ratified break conditions and deterministic rails (#6). **Invariant #7 ("no
future data in a decision") is already satisfied without M6.1.** So parking buys safety we already
have, while stalling two milestone gates.

**Also relevant: RSS carries the India signal, GDELT largely does not.** GDELT's GKG is a global
firehose — sampled rows were Australian and US local crime, zero India-finance content, and the
schema has **no ticker or ISIN field**, only fuzzy free-text org names. Moneycontrol, ET Markets and
Livemint all return 200 with India-listed company names dense in plain text. PIB works but serves
some Hindi-language items, so normalization must handle or filter non-English.

**The call — pick one:**

1. **Minimal unblock** — drop the DOC API bullet only; RSS register rows deferred to a fast-follow
   task. *Trivial. Leaves gap 1 open past M6.1's DONE.*
2. **Full honest fix (recommended).** DOC API explicitly out of scope with its FAILED status
   standing; each RSS feed gets its own VERIFIED register row **before** M6.1 is DONE; `entities`
   stored unresolved with ISIN resolution named as M6.2's. *Small — four feeds to verify, same
   shape as the 15+ existing register entries. No schema change, no invariant exposure, supersedable
   without migration.*
3. **RSS-primary reframing** — as 2, but RSS becomes the declared primary source and GDELT is
   opportunistic (a GDELT failure logs and skips, never fails the pipeline). Better matches where
   the signal actually is, but rewrites the task's title/spirit, which is more surface than the
   failure requires.
4. **Defer/park M6.1** — not recommended. Stalls 11 tasks and both gates for no compensating
   safety, since the decision-critical path never needed it.

**Recommendation: option 2.** It closes both real gaps on sources confirmed live today, with no
schema change and no invariant exposure.

### D7 — Drop Business Standard from M6.1's curated RSS set → **ANSWERED: drop it.**

**Raised:** 2026-08-10. **Answered:** 2026-08-10 by the owner.
`business-standard.com/rss/markets-106.rss` returns **403 (WAF block)**
against the same user agent that gets 200 from Moneycontrol, ET Markets, Livemint and PIB.

> **DECISION.** Business Standard is **removed** from M6.1's curated feed set — not parked as a
> non-VERIFIED row, not substituted. Moneycontrol, ET Markets, Livemint and PIB are the set.
>
> - **A 403 from a WAF is a refusal, and §8 forbids working around it.** Rotating user agents or
>   otherwise evading anti-bot measures to acquire a fourth feed is prohibited, and risks an IP ban
>   mid-build for marginal signal. If this feed is ever wanted it comes back through a licence or a
>   partner arrangement, as a new decision — never through evasion.
> - PIB serves **Hindi-language items**; M6.1's normalisation must handle or explicitly filter
>   non-English rather than assume English.

**The call:** confirm dropping it, versus spending effort on UA/header tuning to get past the WAF.

**Recommendation: drop it.** Three working India-finance feeds already cover the need, and evading
an anti-bot measure for a fourth is precisely what AGENTIC_CONTEXT §8 forbids. This is a config
change to the curated set, not a blocker.

### For the record — GDELT BigQuery and NewsAPI: probed, not pursued

**No decision needed now.** Both were probed live and both are human-gated under §3 (items 4 and 9):
GDELT via BigQuery returns 401 and needs a GCP project **plus a billing account** (query cost is
normally within free tier, but the account itself is the gate); NewsAPI.org returns 401
`apiKeyMissing` and needs a paid key for anything beyond non-commercial dev use. Option 2 requires
neither. Logged only so nobody later reaches for them silently — revisit if a task genuinely needs
article-level global news volume that RSS + GDELT masterfiles cannot provide.

### D8 — M3.9 was never blocked. Confirm the acceptance rewrite, and whether to split the task. → **ANSWERED: yes to both.**

**Raised:** 2026-08-10. **Answered:** 2026-08-10 by the owner. **Blocks ~34 dependents** — the
largest single unblock in the graph.

> **DECISION.** Both parts approved as recommended.
>
> 1. **Acceptance rewrite: option 2.** `TASK_GRAPH.yaml:858-862`'s third bullet is replaced with
>    the offline fixture assertion specified below — three indices, literal `Decimal` levels on a
>    known date, `None`-not-zero for `'-'`. **No acceptance criterion in this repo may require a
>    network fetch at verify time**; that is what made this one unsatisfiable, and rule B8 already
>    said so.
> 2. **Split approved.** M3.9 becomes a constituents task and a TRI task, so that no single task
>    owns one VERIFIED and one FAILED source row. A task that can be neither honestly done nor
>    honestly blocked is a bookkeeping defect, and this repo has already paid for one of those.
>
> **Consequences, binding on whoever builds it:**
> - The register row is corrected to the real path `POST /BackPage/getTotalReturnIndexString`
>   (no `.aspx`) with the `cinfo` string envelope. That correction is what actually unblocks the
>   graph; it must not wait on the parser being finished.
> - Ingest **daily** TRI even though nothing downstream needs daily levels — 25 years is one
>   request, and re-fetching later is the expensive path.
> - The three observed parser traps below (newest-first rows, CAPS index names, regenerating
>   `RequestNumber`) are part of the build contract, not folklore.
> - `TASK_GRAPH.yaml` and `source_register.yaml` are task-owned config: they are edited by the
>   build sub-agent under the split tasks, not by hand in this file's commit.

`nifty_tri_history` is marked `FAILED` because the register recorded a **stale URL path**, not
because the source is gated. Corrected path, probed live 2026-08-10 (4 POSTs, ≥2.5s apart, no 403
and no 429):

| index | HTTP | bytes | rows | earliest | latest |
|---|---|---|---|---|---|
| NIFTY 50 | 200 | 177,036 | 1,239 | 01 Apr 2021 | 30 Mar 2026 |
| NIFTY IT | 200 | 168,505 | 1,239 | 01 Apr 2021 | 30 Mar 2026 |
| NIFTY CPSE | 200 | 170,170 | 1,239 | 01 Apr 2021 | 30 Mar 2026 |
| NIFTY 50, max depth | 200 | 880,867 | 6,213 | **02 Apr 2001** | 30 Mar 2026 |

`POST https://niftyindices.com/BackPage/getTotalReturnIndexString` — no `.aspx` — body
`{"cinfo": "{'name':'NIFTY 50','startDate':'...','endDate':'...','indexName':'NIFTY 50'}"}`,
**no session cookie, no Referer**. 25 years of all three indices is available in one request each.

**Three defects in the current acceptance text (lines 858–862), not one:**

1. *"spot-checked against a published value"* requires a **live fetch at verify time**, which
   collides with ratified rule B8 (fixtures are checked in, `AGENTIC_CONTEXT.md:66`) and with the
   no-network guard at `dataplatform/ingest/fetcher.py:27-29`. As written it cannot pass offline.
2. It says **"NIFTY-TRI" singular**, but the ratified reference-case fixture
   (`AGENTIC_CONTEXT.md:70`) needs **NIFTY 50 + NIFTY IT + NIFTY CPSE**.
3. It is silent on depth. The binding constraint is **10 years**, set by M4.10's verify line
   (`TASK_GRAPH.yaml:1063`) — not the case fixture's 5-year horizon.

**Data-requirement verdict: nothing needs daily TRI *levels*.** M4.6's acceptance (`:988-990`)
never mentions TRI; M4.10 wants a period return (`:1060`); M6.6's drawdown profile is
portfolio-side and must trace to journal entries (`:1508`); the only TRI-aware code in the tree
stores benchmark *names* as strings (`analyst/cases/policies.py:176-181`). Periodic return / XIRR
plus a drawdown profile is sufficient. **Ingest daily anyway** — 25 years costs one request.

**The call, part 1 — which acceptance rewrite.** Recommended (difficulty b, no data migration, no
new invariant risk), replacing lines 858–862's third bullet with an assertion that is fully
verifiable **offline against a frozen fixture**: TRI parses from
`tests/fixtures/nifty_indices/2026/` for all three indices over 2021-04-01..2026-03-31, asserting
(i) 1,239 rows per index with identical date sets; (ii) strictly increasing dates after
normalisation, no duplicate, no gap against the M1.7 trading calendar; (iii) the literal `Decimal`
levels **33655.43 / 41606.83 / 11793.29** on 2026-03-30; (iv) every level is `Decimal` and
positive, and `NTR_Value` is `None` — never `Decimal 0` — where the source publishes `'-'`.
Full option set (1: mechanical single-index; 2: recommended; 3: adds a TRI ≥ price-index
cross-check but depends on an unverified historical-snapshot fetch; 4: split-aware) is in the
options memo.

**The call, part 2 — split M3.9 into a constituents task and a TRI task?** **Recommended: yes.**
Not for parallelism — 16 of the dependents reconverge at M4.8 — but because **one task currently
owns one VERIFIED row and one FAILED row, so it can be neither done nor blocked honestly.** The 34
dependents divide 5 constituents-only, 9 TRI-only, 16 both, and M7.1/M7.3 need neither (they reach
M3.9 only through the M3.10 gate edge). Cost of the split: 2 dependency lines and 1 task block.

**Three parser traps worth knowing before anyone builds this** (all observed, not inferred): rows
arrive **newest-first**; index names must be sent in **CAPS** and echo back title-cased; and a 5th
key `RequestNumber` **regenerates on every request** — hash the payload as-is and determinism dies,
which invariant "same inputs → byte-identical journal" would catch only after it hurt.

---

### D9 — A 200 with the wrong body is written straight into L0. Fix in the shared layer? → **ANSWERED: yes to both.**

**Raised:** 2026-08-10. **Answered:** 2026-08-10 by the owner. This is the **generalizable** half of
D8 and it outlives M3.9.

> **DECISION.** Both parts approved.
>
> 1. **An executable `expect` hook is added to `CrawlPolicy`**, asserted before the L0 write, as
>    **its own M1-series task** — not bolted onto M3.9. It reopens M1.2's module and changes the
>    shared path every ingestion source runs through, so it earns its own contract, tests and
>    review rather than being reviewed as an afterthought inside a parser task.
> 2. **A read-only re-probe sweep of the whole source register is commissioned** — every `FAILED`
>    and `BLOCKED_CREDENTIAL` row. It is an `explore` dispatch: no code, no PR, findings only.
>
> **Why the sweep, stated plainly:** *two of two* investigated FAILED rows were bookkeeping, not
> dead sources (M6.1's contract, M3.9's stale URL). Until re-probed, **no FAILED row in this
> register may be cited as a reason a task cannot proceed** — including by the planner. A stale
> register row silently stalled ~34 tasks once already.
>
> **The trap the `expect` hook must avoid, recorded so it is not rediscovered:** a content-type
> check does **not** work. The *working* niftyindices TRI response and the 92 KB block page are
> both `text/html; charset=utf-8`. Only a parse/shape assertion discriminates.
> `ops/gates/source-verification.md` §5 previously taught the content-type fix and has been
> corrected.
>
> **Known rows sharing the hole:** `bse_announcements` (returns `{}` at HTTP 200),
> `screener_company_fundamentals`, both BSE bhavcopies, both niftyindices CSVs.
>
> **Why this is urgent rather than tidy:** L0 is immutable under invariant #1. A bad payload
> written there can never be cleaned up, only quarantined.

`Fetcher.fetch` writes to L0 on **any 2xx with zero payload inspection**:
`dataplatform/ingest/fetcher.py:402` calls `_request(...)`, `:403` calls `_l0.put(...)`, and there
is **nothing between them**. The register's `parse_check` field is **prose, not executable**;
`fetch_succeeded` only checks that the body string is non-empty
(`dataplatform/ingest/source_register.py:175-182`), and the register validator runs against the
YAML, never against a live payload. And because L0 is immutable by invariant #1, **a bad write
cannot be cleaned up** — only quarantined.

**Do not reach for a content-type check.** The working niftyindices response is
`text/html; charset=utf-8`, identical to the block page — so a content-type guard rejects every
good response. `ops/gates/source-verification.md` §5 item 1 taught exactly that wrong fix and has
been corrected in place today.

**Same hole, other rows:** `bse_announcements` (returns `{}` at 200),
`screener_company_fundamentals`, both BSE bhavcopy rows, and both niftyindices CSV rows.

**The call:** add a `validator`/`expect` hook to `CrawlPolicy`
(`dataplatform/ingest/policy.py:168-191`), invoked between `fetcher.py:402` and `:403`, raising a
fetch-level `PayloadShapeError` before anything reaches L0 — **as its own M1-series task**
(recommended) rather than smuggled into M3.9. It reopens M1.2's module, which is why it wants its
own task entry and its own gate rather than riding along on an M3 task.

Two sub-questions bundled here: **(a)** when a row flips `FAILED → VERIFIED`, must a real fetcher
run re-derive `sample_bytes` / `sample_sha256` / `parse_check` (recommended — otherwise VERIFIED
just means "an agent edited a YAML file"), and **(b)** given two of two investigated `FAILED` rows
turned out to be **bookkeeping errors rather than dead sources** (M6.1's contract, M3.9's stale
URL), should the remaining `FAILED` / `BLOCKED_CREDENTIAL` rows be **re-probed before anyone treats
them as real constraints**? Recommended: yes, as one scoped sweep task.

---

### D10 — Wave A merge order is not optional, and one fix only lands when two branches meet

**Raised:** 2026-08-10. Three repair branches exist locally, none pushed. Read this before merging any
of them.

**Merge order:**

1. **`polly/m5.4-finish` first** (7 commits). It is the branch that makes `make check` green — it
   fixes the 6 static-analysis failures that commit `60874b6` introduced. This matters beyond its own
   task: `make check` currently dies at `ruff format` *before* reaching the secret scan, so until
   M5.4 lands, the scan does not run inside `make check` at all.
2. **`polly/secrets-hardening` and `polly/m0.3-rework` together.** Neither is independently complete:

| Merged alone | What you get |
|---|---|
| M0.3 only | A container stack that works, and a test suite that **still silently skips 136 tests** and exits 0 — the M0 gate's exact signature. The skip-guard fix lives in `dataplatform/config.py` + `tests/integration/**`, which the secrets branch owns. |
| secrets only | A suite that fails loudly on a misconfigured DSN, against a stack whose migration-at-start and loopback-bind fixes are on the other branch. |

**Known merge conflict:** both branches modify `Makefile` (secrets adds the scan step; M0.3's earlier
work touched targets) and `ops/BACKLOG.md`. Small and textual, but expect to resolve them by hand.

> **CORRECTION, 2026-08-10, later the same day.** The compose item below was first recorded here as a
> *deferrable* post-merge task. That was wrong, and the correction matters more than the original
> entry. An independent review demonstrated it against the real template: with
> `POSTGRES_PASSWORD=pw@evil.example.com:5432/otherdb`, the interpolated DSN parses to
> `host='evil.example.com'` — **the container sends its username and a prefix of its password to an
> off-box host of the password's choosing.** `pw/slash` yields `host='trading'`; `pw%40enc`
> authenticates with a silently different password. That is not a misparse to tidy up later, it is a
> credential-exfiltration path that arms itself the moment a real password is set. It is now a
> **BLOCKING, must-fix-before-merge** item, tracked as a Wave-A integration task rather than a
> follow-up, and no branch should be merged until it is closed and verified.

**Post-merge integration task — do NOT skip it.** The secrets branch replaced the single interpolated
DSN with discrete `postgres_host/port/user/password/db` settings passed as psycopg keyword arguments,
so no character is ever URI grammar. That closes a **silent misparse** on the host path: a password
containing `/` made the old DSN parse as `host='trading', user=None, password=None`, and `%41`
silently became `A` — connecting as the wrong user rather than failing. But
`ops/docker-compose.yml` still hands the container **one interpolated `DATABASE_URL`**, so the
in-container path keeps exactly the weakness the host path just shed. The fix is for compose to pass
the discrete `POSTGRES_*` variables instead.

It could not be done inside either branch: `ops/**` belongs to M0.3, whose `config.py` has no
discrete fields, so making the change there would have broken that branch's own 138-test
verification. It is a genuine two-branch dependency, deferred deliberately rather than forgotten.
Until it lands, **a container password containing `/`, `%`, `@` or a space is still unsafe** even
though the host-side path is fixed.

**Enforcement, now closed on the secrets branch — but with one gap that remains open.** The B1 finding
was that all three pre-publication controls were inert: `orch set-state DONE` ran format/lint/types and
never called `make check`; `.pre-commit-config.yaml` was never installed (no `.git/hooks/pre-commit`
existed anywhere); and `make check` reached the scan only on a tree that already passed formatting. The
secrets branch fixes all three — the scan is now the **first** step of `make check` and the first,
unconditional entry in `orch`'s check list, and the `# pragma: allowlist secret` bypass is disabled in
every invocation. Verified by planting a pragma-carrying token inside a deliberately malformatted file:
it still died at the scan, never reaching `ruff format`.

**Still open, and stated accurately here because an earlier report of it was wrong:** nothing scans
**commit messages**, anywhere. `orch` itself does not create commits — but **the agent does**
(`git commit` is allow-listed and `orchestrator/prompts.py:100` instructs it), and `orch`'s scan runs
*after* that commit already exists. Since repo policy forbids rewriting history, a secret in a commit
message is caught only once it is permanently unrewritable. A `commit-msg` hook now exists but is
local and opt-in (`make hooks`), so it does nothing for the autonomous path. Invariant #13 names commit
messages explicitly, so this gap is real. All 6 of the secrets branch's own commit messages were
manually scanned and are clean.

---

### D11 — The build system can record DONE over a red gate → **ANSWERED: fix all four parts, before Wave B.**

**Raised:** 2026-08-10, from `BUILD_STATE.json` (tracked as of `64651a4`) and `ops/gates/M0.md`.
**Answered:** 2026-08-10 by the owner.

**The evidence, four observations that are one problem:**

1. **Four tasks are recorded DONE over a failing gate.** C.3, M0.4, M1.4 and M1.11 carry
   `state: DONE` with `reason: "make check failed with exit 2"`.
2. **`orch`'s DONE path never runs the tests.** It runs format, lint, types, and (since the secrets
   work) an unconditional secret scan. **No pytest.** "DONE" currently means "compiles and is
   well-formatted".
3. **R2 — the gate auditor cannot record a failure.** `./orch set <id> FAILED` is refused by design
   by `orchestrator/state.py` (`ops/gates/M0.md:456`). The audit role has no write path for the one
   artifact it exists to produce, so a failed gate lands in Markdown that no dependency walk reads.
4. **Together these let the build stack on rubble, and it already did.** M0.3 had a commit and a
   FAILED gate; every dep-walk read the commit and treated it as satisfied. **M0.4-M0.7 were built
   on top of it.** That is why Wave A existed.

> **DECISION — all four parts, sequenced BEFORE Wave B.**
>
> **(a) DONE must mean green.** `orch`'s DONE verification runs the full `make check` including
> pytest and **refuses the transition** on failure. Accepted cost: every state transition gets
> slower, and this will likely **turn several currently-DONE tasks red**. That is the point, not a
> regression.
>
> **(b) Fix R2.** The gate auditor gets a legitimate write path for `FAILED`, so a failed gate is
> recorded in machine-readable state rather than prose.
>
> **(c) Reconcile the four mis-recorded tasks** — as a read-only `explore` **first**. Re-run their
> gates at their commits and find out what is actually true before writing any state.
>
> **(d) Ratify the commit-early mandate** into `AGENTIC_CONTEXT.md` §7 so it binds every builder,
> not only the ones briefed ad hoc. **Done in this commit.**
>
> **Scope note:** (a), (b) and (c) touch `orchestrator/` — the build system, not product code — but
> they are still code, so they are built by sub-agents under normal task discipline, not hand-edited.

---

### D12 — The source register cannot say "we are declining this source on policy grounds" → **ANSWERED (polly, under the owner's delegation of 2026-10-06): option 1 — see D19.**

**Raised:** 2026-08-10, from the D9(b) register sweep. **Status: ANSWERED 2026-10-06 (delegated, via D19).** Cited by
`source_register.yaml` (`screener_company_fundamentals`) and by `M3.9.b`.

**The finding.** `screener_company_fundamentals` is recorded `BLOCKED_CREDENTIAL`. The sweep found
the register's export URL was itself a guess; the real form action is
`POST /user/company/export/{id}/`, and **`/user/*` is robots-disallowed** — recorded in the
register's own robots evidence for screener.in (fetched 200 at 2026-08-08T18:08:22). So the row is
blocked by **policy**, not by a missing credential.

**Why the label matters.** The status enum is `VERIFIED | FAILED | BLOCKED_CREDENTIAL`
(`source_register.py:54-64`). None of those says "we are choosing not to take this data." A row
labelled BLOCKED_CREDENTIAL invites a future reader — human or agent — to supply a credential and
proceed, which §8 forbids. The label actively points at the prohibited action.

This is the same shape as D6: **a vocabulary too narrow to express the truth forces dishonest
bookkeeping.** D6 was resolved by discovering the register already permitted what was needed. Here
it does not.

**Options.**
1. **Add a status** (`BLOCKED_POLICY` or `DECLINED`). Says the true thing; costs a schema change to
   the enum, the validator, and every reader/report that switches on status.
2. **Keep `BLOCKED_CREDENTIAL` + mandatory prose.** Zero code cost; keeps a label that points at the
   forbidden action, and prose is not machine-readable — nothing can gate on it.
3. **Use `FAILED`.** Wrong: nothing failed. It would also put a policy decision in the same bucket
   the re-probe sweep exists to re-examine, guaranteeing someone re-probes a source we declined.
4. **Delete the row.** Loses the evidence and the reasoning; the next sweep rediscovers screener.in
   and re-reaches the same wall.

**Recommendation: option 1.** The register's whole purpose is machine-readable source truth, and
"declined on policy grounds" is a permanent state that must survive re-probe sweeps untouched —
which requires it to be a status, not a sentence. Note this row is `M7.1`'s input, so the decision
should land before M7.1 is built.

---

### D13 — Momentum sleeve policy for paper mode → **ANSWERED (owner, 2026-09-06): "all on + redeploy".**

Evidence: `ops/gates/M9-momentum-v2-report.md` (ten configurations over 2016-09 → 2026-08; redeploying
sale proceeds the next session adds ~2 pp of XIRR wherever it is on, at a few points more drawdown
and more turnover) and `ops/gates/M10-fundamentals-signal-report.md` (per-regime comparison, where
momentum v2 all-on is the best risk-adjusted arm and GROWTH the only fundamentals signal that earns
in risk-off). The ratified parameters are `backtest.policies.momentum_v2.PAPER_RATIFIED_2026_09_06`
(12-1 ranking, top-20 with a top-30 sell band, 200-session regime filter, inverse-vol weights,
redeploy next session; volatility target off pending a read of its cost). Paper only — a real-money
version is a separate ratification (AGENTIC_CONTEXT §3.2, B9). The paper-trading job that runs this
configuration daily is not yet built: paper mode today is the M5.13 harness with injected triggers
and the scheduler registers no analyst session job; building it is the next decision.

### D14 — Start the BSE bhavcopy campaign on the server, beside M10.4 → **ANSWERED (owner, 2026-09-06): go.**

*Not to be confused with **D14 (2026-10-06)** below — a separate, delegated decision that reused the number.*

The owner asked for the BSE fetch to start on the server in parallel with the Integrated Filing
campaign. That is the B1 go for M3.1's full BSE history run ("joins M1.13's go"): 536 sessions of
`bse_bhavcopy` from 2024-07-08 (the UDiFF cutover — the legacy era has no ISIN and is refused) to
yesterday, at the register's 2.5 s spacing against `www.bseindia.com`. That is a different host from
the NSE campaigns, so the one-budget-per-host rule holds with both running. Driver:
`ops/run_bse_campaign.sh`; follow with `ops/remote.sh logs bse`.

Sizing the run found that `write_prices_raw` would have overwritten every NSE `prices_raw`
partition from the cutover onward with BSE rows — one file per date, no exchange in the path — and
on the server, where the price L1 has no L0 behind it, unrecoverably. Fixed before the first fetch:
a partition now holds both exchanges and a write replaces only its own exchange's rows
(`tests/unit/test_l1_prices_raw_exchanges.py`; ops/BACKLOG.md, M3.1). Not covered by this go: the
BSE scrip master, BSE corporate actions and the legacy-era bhavcopy — none has a fetch wired yet.

---

## Delegated decisions — run of 2026-10-06

The owner instructed (2026-10-06, ~18:45 IST): *"apart from the real money trading and kite, do the
end to end task without awaiting on me for anything."* The decisions below were therefore **taken
by polly under the owner's delegation of 2026-10-06**, choosing the option the repo's own gate notes
recommend wherever one exists. M8.3 / M8.4 (Kite, live capital, graduation) are explicitly out of
scope and untouched. Each is the owner's to reverse.

**Numbering:** this run's D14 is a different decision from the owner's D14 of 2026-09-06 above
(the BSE bhavcopy campaign). Cite it as **D14 (2026-10-06)**; D15–D21 are unambiguous.

**Review caveat:** only the `claude` CLI is installed, so every PR in this run is reviewed by an
independent *fresh* Claude Code session given only the diff and its contract — not cross-vendor.

### D14 (2026-10-06) — The 1,357 stray pre-ISIN `prices_raw` partitions → **ANSWERED (polly, delegated 2026-10-06): re-derive from L0.**

1,357 pre-ISIN `prices_raw` partitions (2006-01-02 → 2011-06-21) were written into the primary lake
at 13:49 IST on 2026-10-06 (`ops/gates/l1-widen-2026-10-06.md` §0). Taken: **re-derive** them from
L0 (`pre_isin_promote promote`), then the BSE 2006→2011 promotion, `l2_fill --rebuild-invalidated`,
and `session_attributes`. Basis: the recommendation in `ops/gates/l1-widen-2026-10-06.md` §5.
Nothing in L0 is touched (AGENTIC_CONTEXT §3.10).

### D15 — Daily paper-trading session job for the D13 configuration → **ANSWERED (polly, delegated 2026-10-06): GO, paper only.**

D13 ratified `PAPER_RATIFIED_2026_09_06` for paper mode and named the daily job that runs it as "the
next decision". Taken: **register it in the scheduler, paper mode only**. Task M13.1. A real-money
version remains a separate ratification (AGENTIC_CONTEXT §3.2).

### D16 — M6.8 live-model drill: API key or `ClaudeCliLLM` → **ANSWERED (polly, delegated 2026-10-06): accept `ClaudeCliLLM`.**

No `ANTHROPIC_API_KEY` exists on this machine. Taken: **`ClaudeCliLLM` (`claude -p` on the
subscription) counts as "the real model"** for M6.8; the M6.8 spec is amended accordingly in
TASK_GRAPH.yaml (autonomy NEEDS_SECRET → AUTO).

### D17 — Shareholding pattern: the live payload lacks pledge in the shape the parser expects → **ANSWERED (polly, delegated 2026-10-06): pledge optional.**

Taken: **pledge is optional**. BC3 runs only where pledge is present and reports an explicit
`not_applicable` status otherwise — never silent. Per-filing XBRL pledge sourcing is logged in
`ops/BACKLOG.md`. Basis: unblocks the feed now without inventing data. Task M13.3.

### D18 — Stranded branch `m12/swing-duration-window` → **ANSWERED (polly, delegated 2026-10-06): rebase and open a PR.**

The branch carries 12 unique commits (the M12.3 duration grid). Taken: **rebase it and open a PR
for owner review**. Basis: the work is complete and gate-reported on the branch. Opening a PR is not
merging it.

### D19 — D12: the register cannot mark a source declined on policy grounds → **ANSWERED (polly, delegated 2026-10-06): D12 option 1.**

Taken: the option D12 recommends — **add a status** for a source declined on policy grounds — so
`screener_company_fundamentals` stops wearing `BLOCKED_CREDENTIAL`. Task M13.6.

### D20 — EXECUTION_PLAN §12 rows 17 (macro) and 18 (market-structure snapshots) → **ANSWERED (polly, delegated 2026-10-06): ratified.**

Both are already built and merged (M11; the 2026-10-06 data-widening push). Taken: **ratified**,
recording shipped reality. Both §12 rows now read RATIFIED, and a dated row records the act.

### D21 — `ops/gates/ai-analyst-plan-2026-09-07.md` (untracked proposal) → **ANSWERED (polly, delegated 2026-10-06): commit as a proposal only.**

Taken: **committed as a proposal — not ratified, not built**. Basis: scope control; it is too large
to start without the owner. The file carries a header saying so.

D22–D24 below were taken in the same run, during review of PRs #68 and #69. They were recorded in
the orchestrator's untracked decision log on 2026-10-06 and are entered here on 2026-10-08. Each
was **taken by the orchestrating agent (polly) on the owner's behalf on 2026-10-06**, under the
owner's instruction quoted above ("do the end to end task without awaiting on me for anything"), and is **pending the owner's ratification**.

### D22 — Three pre-2011 L2 steps with no sourced terms → **ANSWERED (polly, delegated 2026-10-06, pending ratification): quarantine the pre-event prices.**

M13.4 (PR #68) curated seven unexplained pre-2011 L2 steps. Three have terms that appear in no local
L0 object: EIH (`INE230A01023`, 2006-09-12), JM Financial (`INE780C01023`, 2008-09-08) and Shah
Alloys (`INE640C01011`, 2006-02-13). `manual_actions.yaml` forbids inferring a ratio, so they get no
factor. The independent review asked for more than an allowlist. Taken: **quarantine**. Each step is
a WARN finding (`UNSOURCED`), never a silent GREEN. Every bar of each ISIN dated before its step
session is withheld from every backtest and decision read (`PriceQuarantine`, on by default in
`QueryService` and the backtest readers). The step session is kept as the first bar of the new
basis. This holds **until a source states the terms**. Then the action is curated with its citation
and the window is dropped. Basis: "fail loud" and "red data means no trading" (AGENTIC_CONTEXT §6
#10). Task M13.4.

### D23 — Paper-session regime input must be the backtest's TRI series → **ANSWERED (polly, delegated 2026-10-06, pending ratification): same series or the job ships disabled.**

The D13 regime filter reads the **published NIFTY 50 TRI** for the session itself. When the job was
built, `tri_refresh` landed that series only on Saturdays, so every live session would have been
red. The same-evening `nse_index_close_snapshot` was considered as a substitute. Taken: use it
**only if** it is verified to be the identical series the backtest uses; otherwise **ship the job
registered but disabled** behind a default-off flag. The check (PR #69, read-only, 3,159
overlapping sessions) found it is the *price* index: 0 of 3,159 closes match the TRI. So it was
**not** substituted, and the job shipped with `PAPER_SESSION_ENABLED=false`. The same-evening TRI
refresh (`tri_evening`, M13.7, PR #73) later supplied the identical series. Switching the regime to
the price index would remain an owner ratification, with momentum v2 re-run on it first. Tasks
M13.1, M13.7.

### D24 — Paper-session timing departures from the ratified backtest → **ANSWERED (polly, delegated 2026-10-06, pending ratification): accepted under D13.**

The forward paper session (PR #69) cannot reproduce the backtest's calendar exactly. Taken:
**accept** these three departures as paper-mode behaviour under D13 and document them:

1. A book that starts mid-month **opens invested**. It does not wait in cash for the next
   first-of-month.
2. The rebalance is the first session of the month the book *decides*, so a **red first-of-month
   moves the rebalance to the next green session**.
3. **Orders staged for a session the book did not decide (a red day) lapse unfilled**, where a real
   broker would have filled them.

Basis: PR #69 review nit 6. How a halted day's lapse should compare with real broker fills is
still open for M8 (`ops/BACKLOG.md`). Task M13.1.

### D25 — M16 primary selection floor → **ANSWERED (polly, on the owner's behalf 2026-10-09, pending ratification): ₹10 crore.**

M16.4 (the strategy-exploration campaign) may not start until the pre-registration's primary
selection floor is confirmed (`ops/studies/preregistration-m16-2026-10-08.md` §4). Taken by polly
**on the owner's behalf on 2026-10-09**, under the owner's standing instruction "never await on
me", and **pending the owner's ratification**: the walk-forward chooses its winner at the
**₹10 crore** median-daily-turnover floor, as pre-registered. The ₹1 crore ranking is still
computed and reported beside it, informational only; it is not the selection basis. A8's 8-holding
minimum is left exactly as ratified (the owner has not decided otherwise), so A1 runs under it and
the report shows every arm's refused sells. Recorded before any M16 run as the pre-registration's
Amendment 3. Basis: §4's own three reasons (the floor where the fill model's slippage is
defensible, round 2's only deciding floor, and the only result reachable for real money). Naming
₹1 crore instead after M16 figures exist would be a re-choice, and the report would have to say
so. Task M16.4.

### D26 — The api.bseindia.com 403 block → **ANSWERED (owner, 2026-10-12): "Ignore BSE for now".**

`api.bseindia.com` has answered this deployment with HTTP 403 since 2026-09-24 (it returned empty
arrays 2026-09-08..09-23 first); `www.bseindia.com`, which serves the BSE bhavcopy, still works.
Every BSE source on that host fails nightly: `bse_announcements`, `bse_corp_actions` and
`bse_scrip_master`, and with them the BSE legs of `announcements_capture` and `ca_refresh`. The
owner said on 2026-10-12: **"Ignore BSE for now."** Nothing works around the block — no user-agent
rotation, no proxy, no faster retry (AGENTIC_CONTEXT §8); the fetcher keeps hard-stopping on the
spike and the failures stay recorded in `sync_state` and `job_run`. The NSE legs of the same jobs
continue, and a red BSE source blocks neither the paper session nor the M17 desk. Recorded
2026-10-23 as the basis of the BSE entries in `dataplatform/status/accepted_deviations.yaml`, which
show these failures as ACCEPTED warnings on the console and alert them at warning, not critical —
display and alerting only; no gate reads it. A new failure mode on these sources, or any non-BSE
failure, stays an error. Task M18.1.

### D27 — Old cross-feed corporate-action disagreements → **ANSWERED (owner, 2026-10-24): "agree".**

The `ca_reconciliation` check had 194 open ERROR flags, and its alert said the check was red
every day, so a new disagreement between the NSE and BSE corporate-action feeds would add one to a
number nobody reads. The owner agreed to the recommendation: the open ERROR flags raised before
2026-10-07 that nobody has adjudicated show as ACCEPTED (amber) while they await a human
(M2.3 — a cross-feed disagreement is adjudicated, never resolved by code), **except** the 11
EX_DATE_MISMATCH flags (#133 fixes them) and the dividend RATIO_MISMATCH flags caused by the
one-dividend-per-feed-per-day key (being fixed separately), which stay red. The set is frozen by
fingerprint — computed read-only on 2026-10-24: 31 of the 192 flags raised before 2026-10-07 —
so any new disagreement stays red; the acceptance is reviewed by 2027-01-31. Display and
alerting only (`dataplatform/status/accepted_deviations.yaml`, `d27-*`). Task M18.2.

### D28 — Source failures still being retried → **ANSWERED (owner, 2026-10-24): "agree".**

Two sources fail a few units a week for a reason outside the platform: `nse_xbrl_filing` (NSE
answers 404, or an empty body, for a filing its index already lists) and
`gdelt_v2_event_files` (GDELT's manifest names an export file that does not exist). Each is retried.
The owner agreed: such a failure shows as ACCEPTED (amber) while it is still retryable and less
than 7 days past its first attempt, and red after that. The matcher is those two sources and those
error shapes only (`d28-*` in `dataplatform/status/accepted_deviations.yaml`). Display and alerting
only. Task M18.2.

### D29 — Pause the api.bseindia.com sources until the block lifts → **ANSWERED (owner, 2026-10-24): "agree".**

`api.bseindia.com` has refused this deployment (HTTP 403) since 2026-09-24 (D26). Every night the
BSE legs of `announcements_capture`, `ca_refresh` and the scrip-master snapshot still asked, tripped
the fetcher's 403 hard stop, and recorded another failure; `bse_ca_sweep` would do the same monthly.
The owner agreed to pause the three sources on that host — `bse_announcements`, `bse_corp_actions`,
`bse_scrip_master` — until the block lifts. `bse_bhavcopy` comes from `www.bseindia.com`, which
still works, and keeps running.

What the pause is: a `paused` record (reason, since 2026-10-24, this decision) on each register row,
whose `status` stays VERIFIED. Every job leg skips a paused source before any request, and logs it;
the fetch policy refuses one as a backstop; a job whose only problem is a paused leg succeeds; the
status pages show PAUSED (grey, with the reason) rather than red; the gap report explains a paused
source's days from the pause date as PAUSED, as the source-era rule does; and `identity_refresh`
holds — logs, keeps in `identity_reconciliation`, does not fail on — conflicts on the BSE exchange,
whose windows nothing can write while the scrip master is paused. What it never does: count a paused
source as fresh or published for any gate (`is_green`, "red data means no trading", paper and M17
gating) — a paused dataset is simply missing. Lifting it is the owner's decision, never a workaround
(AGENTIC_CONTEXT §8): delete the `paused` records and restart the scheduler
(`ops/runbooks/daily-eod.md`). Task M18.2.

### D30 — The application on Amazon Bedrock, the pre-registered M17 models (Opus via Mantle, Sonnet via the Global inference profile), the Claude CLI as per-call backup, effort per call type → **RATIFIED 2026-11-01 (owner, chat: "Amendment 5: can go to prod"), after owner decisions 2026-10-30 08:05, ~09:00 IST and afternoon, and 2026-10-31 morning — Sonnet via the Global profile, deploy approved — chat).**

The owner decided on 2026-10-30 that the application's model calls — the M17 desk's and every
other analyst path's (`LLM_PROVIDER`, `M17_LLM_PROVIDER`) — go to Claude on Amazon Bedrock first,
with the Claude CLI subscription as the backup, and that effort is pinned per call type. For the M17
test it is written up for confirmation as pre-registration Amendment 5
(`ops/studies/preregistration-m17-ai-fund-managers-2026-10-09.md` §8), ratified by the owner on
2026-11-01 with the digest changes and the hash column below.
What it is:

- **Per-role models, set in the roster** (`analyst/fundmanager/roster.yaml` `models:`; a model
  change is config only, no module has a default of its own) — **the pre-registered models**, each
  falling back to itself on the Claude CLI:
  - **decisions** on `claude-opus-5-5`, via Bedrock's Mantle endpoint in us-east-1
    (`anthropic.claude-opus-5-5`);
  - **Commons digests** and **web research** on `claude-sonnet-5-5`, via bedrock-runtime and the
    **Global cross-region inference profile** (`global.anthropic.claude-sonnet-5-5`, adapter
    `anthropic_runtime`): Mantle does not serve Sonnet 5.5 in us-east-1. The Global profile may
    route a request to any AWS commercial region (data residency); what it carries is public
    filings, market data and web pages, and the managers' research questions.
  - **DeepSeek stays as unused capability** (`deepseek.v3.2`, the `openai_chat` adapter, its
    price): on 30 filings it was less faithful than the stored Sonnet digests, to save about $8 a
    month.
  Each digest records the provider and model id that actually wrote it. No rule, rail, contract or
  schema field changes.
- **Text-length limits stated (2026-10-31 afternoon, Amendment 5 (h)).** The 2026-10-31 Bedrock
  rehearsal lost two of four managers to `MANAGER_ERROR`; reproduced live, the cause is a research
  answer whose holding `note` ran 510 characters against the schema's 500: Bedrock cannot compile
  `maxLength`, so the limit reached the model only as an opaque `{maxLength: 500}` description, and
  the research round's per-name analysis landed in the notes. The limits, the one repair per session
  and exact enforcement are unchanged and nothing is truncated; the schema descriptions and each
  round's instructions now state the limits in words, a refusal logs the field, rule and length,
  and — since a 539-character note still came back after that — the research rounds answer with a
  follow-up schema that has no holdings triage (triage is round 0's; nothing reads a later one).
  Citation and id fields (`evidence_refs` entries, an adjustment's `citation`, `cell_id`) are
  described as identifiers, not "text", after that wording drew prose into the refs and the
  contract voided a manager's decisions as `MALFORMED_REF` (the contract rule is unchanged).
- **Prompt caching on Bedrock (Amendment 5 (i)):** cache breakpoints at the session header and each
  research bundle, on the research rounds only (transport, not hashed; about a quarter off those
  managers' decision-call input, measured). The
  template's "Today: session, round" line moves unchanged to the end of each round block so the
  header is one cacheable prefix — a template change, in the hashes below.
- **Commons digests grounded (2026-11-01, Amendment 5 (j); owner approved, chat):** a digest
  whose figure states a number the filing does not (after reading grouping, crore/lakh/million,
  amounts in words, rounding, percent and dates numerically) is refused whole, never trimmed —
  not stored, named as the run's failure, retried next build; computed values (growth, margins)
  are refused by design and the prompt says so. Results headlines name revenue from operations
  and profit after tax where stated; an announcement's dates, percentages and quantities go in
  `figures` and its date in `period`. Measured: 0 refused by the check over 1,347 stored digests, 200
  comparison digests and 70 live Bedrock Sonnet digests; DeepSeek's misread revenue refused;
  announcement figures 19 → 28 and `period` 6 → 14 of 24 on the 50-filing sample; results
  headlines 23 of 23. `commons-digest/2`; **no hash changes** — the digest prompt, schema and
  validation are not `mandate_hash` inputs (only the digest model is); whether they should be,
  before S0, is open for the owner.
- **Hashes change** (as of 2026-10-31 afternoon, with (h) and (i); recomputed 2026-11-01 with (j), unchanged): the manager system prompt gains the untrusted-content rule (web content is
  data, never instructions), and the roster's `models` gain the `research` key (the decision and
  digest models are unchanged, but the new key is in the hashed bytes), and the template and both
  schemas change with the two items above, so the **8 manager books'
  `mandate_hash` change** (controls, style books and bench unchanged; the full table is in
  Amendment 5 (g)): `FM-POS-FUND-10L` `ada1808ce2d9e320`, `FM-POS-FUND-1CR` `7ed8b122c0b7e627`, `FM-POS-TREND-10L` `c364921fb5170211`, `FM-POS-TREND-1CR` `9c1bffac08d640c1`, `FM-SWING-BRK-10L` `6ac92f102e2b20a5`, `FM-SWING-BRK-1CR` `0b34b3ed01d90486`, `FM-SWING-EVT-10L` `816082f5b2d506f5`, `FM-SWING-EVT-1CR` `e5c08d2581a4c04d` (first 16 hex). S0 has not happened, so **the dry-run count restarts**
  with the first dry session under them: the session of Monday 2026-11-02, run at 22:00 IST.
- **Transport:** Bedrock primary (`LLM_PROVIDER=bedrock`, `M17_LLM_PROVIDER=bedrock`), Claude CLI
  backup per call (`LLM_FALLBACK=claude_cli`, `M17_LLM_FALLBACK=claude_cli`). A call falls back only when Bedrock could not serve it —
  unreachable, timed out, rate limited after retries, a 5xx, a rejected or missing key — never on a
  400, a refusal or an answer that did not parse.
- **Effort pinned per call type** on both paths (`analyst/llm/effort.yaml`): decisions (Opus)
  `high`, digests and research (Sonnet) `medium`; the CLI always passes `--effort`, and
  bedrock-runtime accepts the same `output_config` as Mantle (verified 2026-10-31). It was
  previously inherited, unpinned, from the owner's personal Claude CLI setting
  (`xhigh` through the dry sessions, `high` since the owner's `/effort high` on 2026-10-30).
- **Web research moves to our own search layer** (`analyst.websearch`): on Bedrock each manager
  query or URL is a bounded Bedrock tool loop over our `web_search` / `web_fetch` (Brave, Tavily,
  Firecrawl; one vendor per call, one fallback at most; per-vendor, monthly and per-session caps;
  NSE/BSE/niftyindices and private addresses never fetched), producing the same Commons snapshot
  as before; the CLI's own web tools answer a request only when Bedrock is unavailable, and the
  snapshot records which path ran. `M17_WEB_RESEARCH=claude_cli` is the no-code rollback.
  The research model is the roster's `research` (Sonnet 5.5, via the Global profile); the default of
  `M17_WEB_RESEARCH` stays `claude_cli`, so turning the search layer on is the deploy's explicit
  `M17_WEB_RESEARCH=websearch`.
- **Recorded per call:** the provider that answered, and the fallback reason when there was one, in
  each `FM_CALL` journal line; every call is a `token_usage` row (the console's Model cost panel).
- **Cost measured:** Bedrock calls are billed per token to AWS and priced at the us-east-1 list
  rate on the dated card (Opus 5.5 in-region $4.40 / $22.00, Sonnet 5.5 Global $2.00 / $10.00
  per MTok in / out); CLI calls remain estimates. Expected: $0.007–0.012 a Sonnet digest — $8–15 a
  month at the dry sessions' mean of 57 digests a session, $1.6–7.5 a session in results season;
  the decisions at most about $20 a session (the 2026-10-30 dry session's CLI token counts at the
  Bedrock rate); research about 30–36 Sonnet tool loops a session. Amendment 5 (f) has the working.

Open with it: whether to set a monthly Bedrock budget (§9's cap was deferred while the cost was a
subscription) — not decided yet, and not a blocker for S0. Activation for
the desk is the `.env` change `M17_LLM_PROVIDER=bedrock`, `M17_WEB_RESEARCH=websearch` (with
`AWS_BEARER_TOKEN_BEDROCK`, `BEDROCK_REGION` and the vendor keys) and a scheduler restart, approved
by the owner and made with the merge on 2026-10-31; `LLM_PROVIDER` for the other analyst paths is
unchanged by that deploy. The effort levels, the untrusted-content rule and the roster's models
(and with them the new manager hashes) take effect on merge for every provider; a desk rolled back
to the CLI runs the same models there. Ratified 2026-11-01 (owner, chat); the hashes above are the ones S0 starts from. Ratification is
not the go for S0: S0 still needs M17.8's counted clean dry sessions — on Bedrock, those of Monday
2026-11-02 and Tuesday 2026-11-03 among them — and a separate owner go. Task M17.

### D31 — XBRL filings whose NSE index lists the XBRL file as 0 Bytes → **ANSWERED (owner, 2026-11-01): accept, permanent.**

The triage of the 53 `nse_xbrl_filing` failures older than D28's 7-day window (PR #150,
`ops/BACKLOG.md` M14.3) found 22 of them — 13 filings by ADANIENT, ADANIGREEN, UPL, JSWENERGY and
CLEANMAX — whose row in NSE's own integrated-filing index lists the XBRL attachment as `0 Bytes`
beside a multi-megabyte inline-XBRL HTML: the document was never produced, and the archive answers
404. The owner accepted them, permanently, by that recorded evidence rather than by a list. The
runner now appends the index's statement to the 404 it records (`fundamentals_backfill.
zero_byte_evidence`), and the scheduled job re-records the 22 older failures with it once, from the
stored index pages and with no request (`fundamentals_requeue.yaml`,
`xbrl-zero-byte-evidence-2026-11-01`). Such a failure shows as ACCEPTED (amber) with the reason;
a filing the index states with any other size, or a 404 without the statement, stays an error.
Display and alerting only (`d31-*` in `dataplatform/status/accepted_deviations.yaml`). Task M14.3.

### D32 — XBRL filings disseminated 2025-07-03 or 2025-07-04 that answer 404 → **ANSWERED (owner, 2026-11-01): accept, permanent.**

The same triage found that every filing disseminated on those two days answers 404 (24 failures,
13 filings), while the days either side publish: an outage at the source. The owner accepted them
permanently: a 404 for a filing dated 2025-07-03 or 2025-07-04 shows as ACCEPTED (amber) with the
reason; any other failure on those dates, or a 404 on any other date, stays an error. Display and
alerting only (`d32-*`). **Not accepted, by the same decision:** the 7 other 404s and the 5 stored
bodies that are empty or truncated. They get one scheduled re-check each through the nightly
`fundamentals_forward` job (`xbrl-recheck-2026-11-01`, on its first run on or after 2026-11-02,
journaled in `fundamentals_requeue_log`) — a truncated one is downloaded again beside the stored
copy, since a retry no longer re-parses the same broken bytes — and stay errors unless it
succeeds. Task M14.3.

### Share-basis changes the feeds miss are handled without a human → **ANSWERED (owner, 2026-11-01 ~19:45 IST): "one time manual addition is fine, but what about repeating this tomorrow. I wont look at the data, system should have a way."**

AvenuesAI consolidated Re 1 -> Rs 10 on 2026-10-13. NSE's book-closure file stated the terms and
the record date and left the ex-date blank, NSE's CA API (queried by ex-date) never returned it,
the BSE feed is blocked (D26), and the reissue spanned a seven-day suspension, so the stitched L2
series stepped x9.40 with nothing flagging it. Phase 1 (PR #159) curated it by hand. The owner's
ruling asks for a mechanism, and this is it (task M2.3; `ops/runbooks/ca_backfill.md`, "The
share-basis guard"):

* **Derived ex-date, one rule.** A split or consolidation whose source states the terms and a
  record date but no ex-date gets ex-date = record date (`T1_RECORD_DATE`), only when the record
  date is a trading session on or after 2023-01-27 (all stocks T+1). Never before: T+2 rules
  varied. The rule's name is kept on the row (L1 `pr_ca_broadcasts.ex_date_derived`, the CA
  feed's `CorporateAction.ex_date_rule`, the curated YAML's `ex_date_derived`, the guard's
  admitted factor), so a derived date never passes for a stated one.
* **Admitted automatically** only when the exchange states the terms (bc line, or the identity
  master's face values for both ISINs of a reissue) **and** L1's own close-to-close step across
  the event agrees within 0.8-1.25 after the stated factor. Never from price alone.
* **Otherwise fail closed.** A step across a reissue, a 6-30 day gap at a clean split multiple, or
  stated terms the price contradicts, that nothing explains: the ISIN's bars before the step are
  withheld from every decision-facing reader (the D22 mechanism), with an ERROR on
  `/status/quality` naming the ISIN, the step and the reason. It clears itself on the first run
  after a corporate-action row explains the step.
* **Scheduled**: `share_basis_guard`, 19:40 IST weekdays (before the paper session and M17) and
  11:30 IST Saturday (after `ca_refresh`).

Recorded here as the owner's decision; no D-number assigned and no accepted deviation added by
the agent. The agent's proposal to show the first run's historical flags as amber was ratified
by the owner on 2026-11-02 as D33, below.

### D33 — The share-basis flags of the guard's first historical sweep → **ANSWERED (owner, 2026-11-02): show as Warning, with a remark; new ones stay ERROR.**

PR #160's first full-history sweep (2026-11-01 21:01 IST) raised 47 `l2_continuity` ERRORs of
the `SHARE_BASIS` class (finding kind `share_basis_step`) and 5 `share_basis_guard` ERRORs (3
`reissue_face_value_disagrees`, 2 `stated_terms_disagree`): 52 quarantine windows on 47 ISINs,
about steps dated 2011-08-25 .. 2026-08-17, almost all relistings after years-long suspensions
and none held by any book. The owner's ruling, 2026-11-02:

* a flag about a step dated **before 2026-11-01** comes from that first historical sweep, not
  from a break with the plan, so it shows as **Warning** (ACCEPTED, amber);
* each carries a remark saying it comes from the first sweep, that its pre-step bars are
  quarantined (withheld from decisions), and that it clears automatically if a corporate-action
  record later explains the step;
* a flag dated **on or after 2026-11-01** stays **ERROR**;
* the quarantine itself is unchanged; this only changes how Ops displays the flags.

The match is the class and the date bound, never the check alone: `l2_continuity` flags of kind
`share_basis_step`, and `share_basis_guard` flags of kinds `stated_terms_disagree` /
`reissue_face_value_disagrees`, each with a logical (step) date before 2026-11-01. Any other
ERROR either check raises, on any date, stays red, and each check's `quality:<check>:red` alert is
a warning only while every open ERROR flag of it is in the set. No review date (the owner set
none). Display and alerting only (`d33-*` in `dataplatform/status/accepted_deviations.yaml`);
nothing that withholds a bar or gates a session reads it. Task M2.3.

### D34 — The XBRL filings the one-time re-check of 2026-11-02 still could not fetch → **ANSWERED (owner, 2026-11-02): accept, permanent.**

D32 gave the 7 other 404s and the 5 empty or truncated bodies one scheduled re-check each
(`xbrl-recheck-2026-11-01`). It ran at 2026-11-02 02:00 IST, and `fundamentals_requeue_log`
records the outcomes. AONESTEELS IF202489 published on the re-check, and KPRMILL IF205418,
SUDARCOLOR IF205837 and PARADEEP IF206642 had already landed. Five filings still failed:

* **404 again** (7 units): UPL IF91762 and IF91762-FY (filed 2025-05-19), ALLCARGO IF93702 and
  IF93702-FY (2025-05-25), ADANIENT IF98124 and IF98124-FY (2025-06-11), and HCG IF108019
  (2025-08-01; its index states 16.93 KB). NSE's index links each document, but its archive does
  not serve it.
* **Truncated again**: LAURUSLABS IF121347 (2025-10-23). The re-download at 02:01 IST was
  byte-identical to the first capture: 65,258 bytes against the index's 273.41 KB, cut at the
  same unclosed token. The archive itself holds a short file.

The owner accepted them permanently. Because these are a small fixed group, the match keys on the
filing (the sync_state unit), its filing date, and the error shape together:
* `d34-xbrl-recheck-404` accepts a plain 404 for those seven units only;
* `d34-xbrl-recheck-truncated` accepts IF121347's not-well-formed body only.

The same unit failing any other way, or another filing with the same error, stays an error. For
this, the gap matcher gained a `units` criterion, and `/status/gaps` now hands the judge each
entry's unit. The triage's class J (the LAURUSLABS truncation) is this entry; it is not counted
again. Display only. Task M14.3.

### D35 — The synthetic Apr→Mar `-FY` entry of a company whose year is not Apr–Mar → **ANSWERED (owner, 2026-11-02): accept.**

For every March-quarter record, our integrated-index parser adds an annual entry asking for the
Apr→Mar year (the `-FY` unit). When the company's financial year ends in December, June or
September, no document states an Apr→Mar year, so the refusal is correct and no data is missing.
The quarter is its own entry. The 2026-11-02 triage (class B) found 68 of these.

The match is the error's shape:
* a `-FY` unit asking for Apr→Mar;
* every column the document offers ends on that 31 March and starts on 1 January, 1 July or
  1 October;
* the filing is dated 2025-04-21..2026-05-15.

This matches **67** rows. ICICIPRULI IF150750-FY is the 68th. Its year column starts on
2025-01-04, which is 1 April with the day and month swapped. The triage calls that a date typo
(class C), so it stays an error, as do all of class C. Next year's synthetic entries (Apr–May 2027)
fall outside the window and stay red until reviewed, or until the runner stops making the entry
for such companies. Task M14.3.

### D36 — An index entry whose document reports another period → **ANSWERED (owner, 2026-11-02): accept.**

In 13 filings (triage class D) the attached document is another period's:
* a year-old quarter (AARTIDRUGS, SURAJEST, MMTC, KOHINOOR);
* the previous half-year on a Q4 entry (CGPOWER, CGCL);
* VENKEYS' next quarter on a Jan–Mar entry.

These are correct refusals, and 12 of the 13 are covered by the company's corrected filing. The
match is the shape: the document offers a single column, that column does not end on the date the
entry asks for, and the filing is dated 2025-05-05..2025-09-16. It matches all **13**. KOHINOOR
IF111008 is accepted as a correct refusal although the triage found no corrected filing for it.
Task M14.3.

### D37 — Dhunseri Tea's results filed under Dhunseri Ventures → **ANSWERED (owner, 2026-11-02): accept.**

NSE's index files these documents under DVL (Dhunseri Ventures, INE477B01010), but the documents
are DTIL's (Dhunseri Tea, INE341R01014). Storing them would put one company's results under
another's ISIN, so the refusal is correct (triage class F3). The match is the error naming index
symbol DVL, ISIN INE477B01010 and document symbol DTIL, on filings dated up to 2025-05-23. It
matches all **69**. Task M14.3.

### D38 — Paid-up capital stated in scientific notation → **ANSWERED (owner, 2026-11-02): accept.**

ARE&M (IF142122, IF142124) and LT (IF155701, IF155701-FY) state `paid_up_equity_capital` as
`1.83025364E+15` / `1.37563219E+16`, an impossible magnitude. These are correct refusals; each
quarter is carried by the company's revised filing (triage class I). The parser is deliberately
not taught scientific notation. The match is that error for that concept, on filings dated
2026-02-11..2026-05-05: **4** rows. Task M14.3.

### D39 — Old index errors whose document landed under its other entry → **ANSWERED (owner, 2026-11-02): accept the covered ones.**

Between 2018 and 2023, the results feed often asked a document for a period it does not hold:
* the period stated a year stale;
* the old `_WEB` layout carrying two Jan–Mar quarters under an Annual entry;
* the quarter one behind;
* an annual-only document under a Quarterly entry.

These are triage classes K (1,080) and L (236). The ruling was to accept them only where the
matcher can prove nothing was lost, and it can. The new `same_document_published` criterion reads
the document's name from the error and accepts the row only when another `nse_xbrl_filing` row was
PUBLISHED from that same L0 document. Two entries do this:
* `d39-xbrl-old-index-period` (K shapes, filed before 2021) matches **989** of 1,080;
* `d39-xbrl-old-annual-only-document` (L, filed before 2024) matches **223** of 236.

The other 91 K and 13 L rows have no published sibling, so they stay errors. The shapes exclude the
old half-year case (class M: a Jul–Sep entry offered Apr–Sep), which stays an error even when the
document is published elsewhere. Task M14.3.

**Not accepted by D34–D39.** These stay errors on `/status/gaps`:
* class A (287), the Q4 quarter labelled as a half-year;
* class C (6) and the ICICIPRULI `-FY` row;
* class E (182);
* F1 (23);
* F2 (89);
* G (14), including ASHAPURMIN and GILLETTE;
* H (6);
* M (117);
* the uncovered K/L rows (104);
* the 710 `MissingPayloadError` rows.

Classes A and G (INDBANK) are re-parsed by the reuse-only re-queue. These entries were checked
against the live rows to match none of them. Surfacing historical per-filing failures on
`/status/sources` waits until after S0 (`ops/BACKLOG.md`).

---

### XBRL class A (Q4 labelled a half-year) and class G (INDBANK's ISIN typo) → **ANSWERED (owner, 2026-11-02): relabel only on a strict check; accept INDBANK's one-character typo only.**

From the full-history triage of the `nse_xbrl_filing` parse failures (2026-11-02). The owner's
rulings:

* **Class A — relabel the verified filings.** A Q4 document whose quarter column states
  October→March under `TypeOfReportingPeriod = Half Yearly` is stored as the January→March quarter,
  **with the document's own stated values**, only when its revenue from operations *and* profit
  after tax both equal the same document's year-to-date column minus the quarters the company had
  filed **on or before** this filing's date, within rounding only (one rounding unit of its own
  filing per figure). Never a computed FY − 9M number: the arithmetic only gates the relabel. Every
  relabelled filing carries a provenance row (`fundamentals_period_relabel`, migration 0024): rule
  `Q4_RELABEL_FY_MINUS_9M_CHECK` and the check result. A filing that fails or cannot be checked stays
  refused, its error naming the check that failed. Offline count on 2026-11-02: **121 of 287** pass
  (the triage's looser 0.2% tolerance counted 132–135; the difference is 7 filings with no revenue
  at all, where revenue cannot corroborate, and 7 whose difference is a restatement, not rounding).
* **Class G — keep refused, one exception.** INDBANK's `INE841801017` (B typed as 8) is accepted
  only because it differs from the entry's ISIN in exactly one character, the document's symbol and
  BSE code are the entry ISIN's in D2, and no other ISIN in the identity master is within one
  character of it. ASHAPURMIN (Orient Ceratech's ISIN) and GILLETTE (P&G Hygiene's) stay refused.
* **Re-queue.** Both are re-parsed from their complete L0 documents once, by the reuse-only
  re-queue `xbrl-owner-rulings-2026-11-03` (122 filings, its own raised bound), in the
  `fundamentals_forward` run of Tue 3 Nov 02:00 IST, behind the E/F1 list. It makes no request.
  No rebuild from L0 over the window: it would destroy the D31/D32 evidence. Task M14.3.

---

### D40 — Run V2 + S+refill forward as a second paper book beside D13 → **ANSWERED (owner, 2026-11-07): "go with your recommendations… merge the PR and deploy the (a) and then do the (b)".**

M14.10 (`ops/gates/M14.10-nifty500-walk-forward-report.md`, PR #173) left **D13 as ratified**. Its
walk-forward chose S+refill, which failed the ₹1 cr verification condition. The arm it did not
choose, **V2 + S+refill** (momentum-turn early re-entry with rank-ordered, sector-refilled buys), met
all three conditions after the fact. The report called that post-hoc and recommended a forward paper
book beside D13 under its own pre-registration as the only honest test. On Sat 7 Nov 2026 the owner
chose that path. Item (a) of the recommendations is this book; (b) is a later, separate task.

Taken:
* **A second, separate paper book**, `momentum_v2_turn_srefill_paper_2026_11_09`, with parameters
  `PAPER_CANDIDATE_V2_SREFILL_2026_11_07`. Those are D13's plus exactly the M14.10 arm's three
  switches.
* Run by the same `paper_session` job, after D13 and independently of it.
* First session Mon 9 Nov 2026. It **opens parked**, mirroring D13 after its 2 Nov risk-off
  rebalance, so V2 can fire on its first qualifying session. Exits stay monthly.
* Compared with D13 on XIRR ÷ max drawdown over the same sessions.
* No pass/fail claim before 9 May 2027.

What is unchanged:
* D13 and its paper book.
* Paper only. A real-money version is a separate ratification (AGENTIC_CONTEXT §3.2).
* **Adopting the candidate in place of D13 stays the owner's decision.**

Pre-registration, including the opening-state rule and the trial-count caveat:
`ops/studies/preregistration-paper-v2-srefill-2026-11-07.md`. Task M14.11.


---

### D41 — Start M17's live stream: S0 = Tue 17 Nov 2026 → **ANSWERED (owner, 2026-11-16 22:25 IST): "Go for s0".**

M17.8's five counted dry sessions under the Amendment 6 mandate hashes passed
(`ops/gates/M17-dry-run-2026-11-13.md`, PR #177). The one Commons defect that report raised for S0,
anomaly A1 (the filing digests skipped the previous session's announcements after a clean run), was
fixed and deployed first (PR #178). On Mon 16 Nov 2026 at 22:25 IST the owner gave the go.

Taken:
* **S0 = 2026-11-17**, the first session after the go, recorded in the pre-registration's §9
  (`ops/studies/preregistration-m17-ai-fund-managers-2026-10-09.md`).
* `M17_DRY_RUN = False` in `dataplatform/scheduler/registry.py`, merged without restarting the
  scheduler, so tonight's 22:00 scheduled run still writes the `m17-dry` stream.
* After 21:45 IST on S0, `backtest.fm_job --start 2026-11-17 --session 2026-11-17` journals `M17_S0`
  and the 21 mandate hashes, then runs the first live session. The scheduler is restarted after it,
  so the evenings from Wed 18 Nov run live (ops/runbooks/m17-fund-managers.md, "Starting S0").

What is unchanged:
* The mandates, prompts and roster. The 21 hashes S0 starts from are Amendment 6's. A changed hash
  after S0 is a new manager with a new id (§7).
* Paper only. Every book is a `SimBroker` account; a real-money version is decision #8.
* The scoring window is S0 to S0 + 62. Nothing is claimed before it closes.

**Note, 2026-11-18: S0 moves to Wed 18 Nov 2026.** The 2026-11-17 start
(`fm_job --start 2026-11-17 --session 2026-11-17`, run by the 21:50 IST timer) aborted before
opening any book: the backup LLM CLI (`claude`) was not on the start timer's PATH
(`LLMCredentialError`). No `M17_S0` was journaled and the scheduler was not restarted, so the 17 Nov
22:00 run was still the `m17-dry` stream. The start script was fixed and re-armed, so S0 is the next
session, **2026-11-18** (`fm_job --start 2026-11-18 --session 2026-11-18` at 21:50 IST, then the
scheduler restart); Thu 19 Nov 22:00 is the first scheduled live session. The go, the mandates and
the 21 hashes are unchanged.

### D42 — CORALFINAC's 2017-09-06 dividend: NSE says Re 1, BSE says Rs 0.20 → **ANSWERED (owner, 2026-11-16): "Dividend Amount: ₹0.20 per equity share".**

The last cross-feed dividend conflict of D27. Coral India Finance & Housing (INE558D01021) went
ex-dividend on 2017-09-06. NSE's record states "Re 1/- Per Share" and BSE's "Rs 0.20". The
company's board had recommended "10% dividend (Re. 1/- per Equity Share of Face Value of Rs. 10/-
each)" on 2017-05-23. A 1:5 sub-division (₹10 shares into ₹2 shares) then went ex on 2017-08-03,
before the book closure of 8–14 Sep 2017, so each ₹2 share received 10% of ₹2 = ₹0.20. NSE's
record kept the pre-split figure; its record of the next year (ex 2018-07-20) states "Re 0.20 Per
Share" on the same ₹2 basis. Booking Re 1 would credit five times the cash paid per share.

Taken:
* A `superseded_dividends` row in `dataplatform/corpactions/manual_actions.yaml`, the mechanism of
  BEML's 2026-11-01 ruling with the feeds the other way round: BSE's ₹0.20 record is booked once and
  NSE's Re 1 kept beside it as evidence, never booked. The row cites the issuer's 2017-05-23
  intimation from NSE's announcement file in L0, the split and book-closure lines, and quotes this
  ruling (`owner_ruling`), so the reconciliation note names it.
* The ca_reconciliation flag for that day closes at the next CA finalize, the Saturday ca_refresh of
  2026-11-21, which also recomputes the ISIN's factor chain and its L2. Nothing is reconciled or
  rebuilt by hand. D27's one remaining fingerprint expires after 2026-11-21 (`review_by`), so from
  22 Nov a re-raised flag is red. Task DQ-CA.
* 2026-11-21: D27 entries removed after the flag closed. The ca_refresh of 10:00 IST resolved
  flag 37098 (fingerprint `69102f228404b6f9cbe237d4bf3d38b1`) and left both 2017-09-06 dividend
  rows reconciled; no open ca_reconciliation ERROR flag remained. `d27-ca-reconciliation-backlog`
  and `d27-ca-reconciliation-alert` are deleted from `accepted_deviations.yaml`, so the check
  accepts nothing and any re-raised flag is red. Task DQ-CA.

### D43 — Digest opinion filter: the board-process phrase → **ANSWERED (owner, 2026-11-16): option A.**

The Commons digest filter (`analyst/commons/digests.py`, `_OPINION_TERMS`) refuses any digest whose
text contains "recommend…". Indian filings state appointments and fees "on the recommendation of
the Nomination and Remuneration Committee", so the filter refused factual digests that quoted it
(4–5 of the 20 longest announcements in the 2026-11-01 measurement, Amendment 5 (j)). Option A:
skip only that phrase and its Audit Committee twin, and nothing else.

Taken:
* Before the opinion check, the phrases "on", "upon" or "based on" the recommendation(s) of the
  Nomination and (or &) Remuneration Committee, or of the Audit Committee, are cut out of the text,
  in any case and spacing (`_BOARD_PROCESS`). The cut leaves a separator, so the words on either
  side never join into a term.
* Every other "recommend…" is still refused ("brokers recommend buying", "we recommend",
  "recommended a target price", the Risk Management Committee's recommendation). So is every other
  opinion term, and so is a digest that quotes the phrase *and* states an opinion.
* `DIGEST_VERSION` names the validation, so it moves to `commons-digest/3` for digests made from
  the deploy. Stored digests are never re-digested.
* Not a `mandate_hash` input (pre-registration Amendment 5 (g)/(j)). The 21 M17 hashes were
  recomputed with the change and are unchanged. A dated note under Amendment 5 (j) records the
  ruling. Task M17.8.

### D44 — XBRL class F2 (company renames), and the other refused classes → **ANSWERED (owner, 2026-11-16): "go with your recommended way" — accept the renames on identity evidence, keep every other class refused.**

The data-lake status report of 2026-11-06 (§4.3, PR #170) left 503 XBRL filings refused and not
accepted. Class F2 is 89 legacy results-index filings (2018–2023) whose document states the
company's old symbol under an index entry that states the new one:

| Pair (index ← document) | Count |
|---|---|
| SEPC ← SHRIRAMEPC | 34 |
| ZFCVINDIA ← WABCOINDIA | 21 |
| PATANJALI ← RUCHI | 13 |
| KEEPLEARN ← DALALSTCOM | 10 |
| RBA ← BURGERKING | 5 |
| ESSENTIA ← INTEGRA | 5 |
| MOTHERSON ← blank | 1 |

**F2 — accepted where D2 proves the rename.** D2's symbol-change records hold none of these six
renames: NSE's `symbolchange.csv` omits them, and the master knows only each ISIN's current symbol.
So the proof is D2's other identity source, the exchange's same-session statement
(`identity/session.py`; both bhavcopy eras print the ISIN on every row).

A filing is accepted only when both hold:
* NSE's own bhavcopy of the last session on or before its filing date lists the document's symbol
  under exactly the entry's ISIN and no other;
* D2 does not place that symbol under another ISIN that day.

The ISIN still comes from the index (invariant #2), and the document is stored with its own
stated values. A symbol D2 does hold a window of is decided by D2 alone, so DTIL under Dhunseri
Ventures (D37) stays refused. The rule is general, so a rebuild from L0 re-derives what the
re-queue publishes.

The 89 are re-parsed once from their complete L0 documents by the reuse-only re-queue
`xbrl-f2-renames-2026-11-20` (no request, raised bound 89), in the `fundamentals_forward` run of
Fri 20 Nov 02:00 IST. To allow it, the re-queue register now accepts legacy results-index units in
a `reuse_only` re-queue.

Offline simulation, 2026-11-19:
* **71 publish:** SEPC 30, ZFCVINDIA 20, PATANJALI 13, RBA 5, KEEPLEARN 3.
* **13 stay refused because the rename cannot be proven.** Their errors now say why: DALALSTCOM 7
  and INTEGRA 5 (NSE's bhavcopy of the session does not list the symbol), and the MOTHERSON
  document, which states no symbol.
* **5 stay refused for another reason.** They pass the identity proof but ask the document for a
  period it does not hold: SEPC 1045992/1045994/1045996/1045998 and ZFCVINDIA 1062166. Their
  sibling entries over the same documents publish.

**Every other class — kept refused (question closed).** These stay errors on `/status/gaps`, shown
as they are and not accepted:
* A 166 (Q4 labelled a half-year that failed the strict check);
* M 117 (old half-year);
* K/L 104 (no published sibling);
* G 13 (a different issuer's ISIN);
* C 7 (date typos, including the ICICIPRULI `-FY` row);
* H 6 (entity-identifier scheme);
* the one multi-entity PANACHE filing.

Their red is the owner's informed choice, not an open question. The 710 `MissingPayloadError`
filings are a separate item (a re-fetch is owner-gated) and are not part of this ruling. Task
M14.3.

### D45 — M17 anomaly A5: a special (Muhurat) session is not a decision session → **ANSWERED (owner, 2026-11-23): "all yes" to the recommendation.**

The M17.8 dry-run report (`ops/gates/M17-dry-run-2026-11-13.md`, anomaly A5) found an unwritten
rule. NSE held its one-hour Diwali Muhurat session on Sun 8 Nov 2026, and L1 has bars for it. The
desk did not decide on it and journaled nothing for it. The Fri 6 Nov `FM-SWING-BRK` order for
`INE068V01023` filled at the **Mon 9 Nov open (₹3,147.00)**, not at the Muhurat open. The report
recommended that the owner confirm this and that it be written down.

Ruled:
* A special or ceremonial session, such as NSE's Diwali Muhurat session, is **not** an M17 decision
  session. The desk decides nothing on it, and no order fills at it.
* An order staged on the decision session before it fills at the **next regular session's open**.
* Special sessions are not sessions in the pre-registration's count (S0 to S0 + 62).

What it changes: no code. The desk already works this way. Its calendar is
`TradingCalendar.expected_sessions`, which leaves out Muhurat and declared special sessions, and
`LakeM17World`'s session checks and fill market both read it. The rule is now written down:
* in `ops/runbooks/m17-fund-managers.md` ("Special sessions");
* in a dated note in the pre-registration's §4
  (`ops/studies/preregistration-m17-ai-fund-managers-2026-10-09.md`);
* in the test that pins it, `tests/unit/test_fm_special_sessions.py`.

The mandates, prompts, roster, rails and the 21 mandate hashes are unchanged. It does not affect the
dry run's count either: the five counted sessions were the five regular sessions. Task M17.8.

### D46 — Hand-link the filing history of the 27 NIFTY 500 names still on an old or bond ISIN → **ANSWERED (owner, 2026-11-23): "yes".**

PR #172 (DQ-ISIN, 10 Nov) re-keyed NSE's board-meeting, announcement and shareholding feeds through
`isin_lineage` and recovered 102 of the 129 NIFTY 500 names that had no results date in the M17
dossiers. 27 were left, because no lineage edge exists to walk:

* **23 reissued before the NSE ISIN era** (the bhavcopy printed no ISIN before 2011-06-22): APOLLOHOSP,
  ASTRAL, AUROPHARMA, BALKRISIND, BRITANNIA, COROMANDEL, EIDPARRY, EMAMILTD, ENGINERSIN, HAVELLS,
  HINDZINC, KEC, KOTAKBANK, LICHSGFIN, LUPIN, MMTC, NATIONALUM, ONGC, PFOCUS, REDINGTON, SUNPHARMA,
  SUPREMEIND, TVSMOTOR.
* **4 that file under a debenture ISIN**: HUDCO, IREDA, IRFC, TATACAP.

Ruled: link them by hand, each only where L0/L1 evidence proves it.

What it changes (task M18.1, `dataplatform/identity/link_filing_history.py`):
* **The 23:** one MANUAL `isin_lineage` edge each, old ISIN → the ISIN the symbol traded as from the
  reissue (`dataplatform/identity/pre_era_lineage.yaml`, provenance "owner ruling 2026-11-23").
  Proof, for every entry: one issuer code, serial + 1; every L1 filing under the old ISIN names the
  symbol; the old ISIN is in no master row, window, edge, L1 price row or `EQUITY_L` capture; the
  symbol trades as the successor alone from the first ISIN-era session; the effective date is the
  successor's first NSE session in L1, 4–6 sessions after the stored pre-era split for 21 of them
  (HAVELLS and TVSMOTOR have no stored split, so their date is the first session L1 already keys to
  the successor). For ASTRAL, BRITANNIA, HAVELLS and KOTAKBANK the successor is the retired middle of
  an L1 edge already stored. It is registered DELISTED from its L1 EQ bars (`lineage_backfill`, as a
  rebuild would register it), and the chain carries the filings on to the live ISIN.
* **The 4:** not reissues, so no lineage edge. A new curated table `filing_aliases.yaml` maps the
  filed bond ISIN to the issuer's equity for the filing resolver alone, from the equity's first NSE
  session. Proof: same issuer code; the equity is the issuer code's only ACTIVE equity and carries the
  symbol; NSE printed the bond under that symbol; every filing under it names the symbol.
* All 27 passed. None was refused.
* `filing_rekey` moved only these names' rows: 205 board meetings, 464 announcements and 3
  shareholding rows. 5 more shareholding rows are counted `duplicate` (the master lists the company
  under both ISINs with identical figures).

**M17 (pre-registration §7).** The filing feeds are Commons data the managers read. They are not a
`mandate_hash` input. §7 allows a Commons fix mid-window, journaled with the session range it
affected. It is recorded in `ops/runbooks/m17-fund-managers.md` ("Commons fixes mid-window").
Sessions S0 (2026-11-18) to 2026-11-24 were decided without these names' filings; from the
2026-11-25 session on, the dossiers carry them. Decisions already made stand. The 21 mandate hashes,
prompts, rails, roster and paper books are unchanged.

**Side effect, by design.** NSE's corporate-action feed also states these companies' original ISIN, so
those rows were held back at ingest. With the edges in place, `ca_refresh` files them against the
survivor (`filed_against_isin` = the old ISIN), as it already does for 290 reissues. Until now these
names had only BSE's rows, and BSE is blocked since 2026-09-24, so their dividends since then were
missing. No split or bonus falls in that gap.

**2026-11-27 — owner go: "download old".** None of the 27 had fundamentals before 2025. The old
results index pages already in L0 name 2,101 pre-2025 filings for 26 of them (TATACAP listed
2025-10-13 and has none). This is a one-shot fetch through the existing job, `fundamentals_lineage_backfill`:
a second batch in `fundamentals_lineage_backfill.yaml` with the 26 live ISINs, driven only on
Mon 2026-11-30 at 10:00 IST and Tue 2026-12-01 at 10:00 (resume), on the same leases, polite rate
and 17:45 deadline. The filing resolver walks the 23 MANUAL edges and the 3 bond aliases; a bond-ID
filing dated before its equity's first session is skipped (`before_equity`), never fetched (none is,
in the stored index). Sized request-free from L0: 2,101 entries, 610 with no XBRL document,
1,491 filings over 1,195 distinct documents. Part (b), the shareholding master's other IDs for four
of the names, stays open.

### D47 — M17 decision model after the GPT-6.1 Sol and Terra shadow evaluations → **ANSWERED (owner, 2026-12-01): "go with your recommended approach".**

Two shadow evaluations asked whether an OpenAI model on Bedrock could decide for the M17 managers
in place of, or alongside, Claude Opus 5.5. Each re-ran past sessions as `fm_job --dry-run
--memory` rehearsals, persisted nothing, and was judged against criteria committed before its
first decision run:
* **GPT-6.1 Sol** at `high`, 6 sessions, 18–26 Nov (`ops/studies/m17-sol-decision-shadow-eval-2026-11-27.md`,
  PR #191);
* **GPT-6.1 Terra** at `max`, 4 sessions, 23–27 Nov (`ops/studies/m17-terra-decision-shadow-eval-2026-11-30.md`,
  PR #192).

Ruled:
* **Opus 5.5 remains the sole M17 decision model.** The roster, prompts, rails and the 21 mandate
  hashes are unchanged.
* **Sol is not adopted.** It answered `NO_ACTION` in all 24 manager runs, so it made no decision that
  could be compared or scored (0 % of Opus's candidates), at 53 % of Opus's decision cost ($2.86 against
  $5.37 a night).
* **Terra is not adopted.** It answered `NO_ACTION` in 10 of 16 manager runs, decided 35 % of Opus's
  candidates (bar 70 %) and agreed on 63 % of actions with live Opus (bar 65 %), at 71 % of Opus's
  decision cost ($3.83 a night). Where it did decide, it matched Opus on the same evidence (83 % same
  action, 97 % same side of BUY).
* **Neither gets a parallel cohort.** No new manager ids, no Amendment 7.
* **The shadow-test tooling is kept for the next candidate model.** This means:
  * `fm_job`'s `--decision-model`, `--past-session` and `--journal-out` flags, each refused unless
    `--dry-run --memory` is set;
  * the `openai_chat` cache-write bucket and reasoning-token log field;
  * the hash pin `tests/unit/test_fm_sol_shadow.py`;
  * a byte pin on the live Luna digest and research requests, `tests/unit/test_luna_request_pinned.py`.
* **The `gpt-6-1-sol` and `gpt-6-1-terra` routes stay as capability, like `deepseek-v3-2`.** They stay
  routed in `bedrock_models.yaml`, priced in `model_prices.yaml` and mapped in `effort.yaml`, and no
  roster role or caller names them.

What it changes: the two studies and the tooling land on main in one PR, and #191 and #192 are
closed unmerged. Nothing live changes: the Luna digest and research requests are byte-identical to
main's, and every live role keeps its effort. If a candidate is shadowed again, the order both studies
give still applies: settle the prompt first, because the narrowed `NO_ACTION` sentence is a
`mandate_hash` input, then run a shadow, and only then consider an A/B. Task M17.

---

## Coming up

Not yet open — each becomes an entry below the moment its dependencies complete and it becomes
the actual blocker. Listed here so nothing is a surprise.

| Task | Decision you'll be asked for | Blocks |
|---|---|---|
| M8.3 | Whether to run the tiny-capital live-order sessions yourself (Kite credentials + real money). **Read `ops/compliance/sebi-algo-memo.md` Q1 first** — Kite's terms 2(e) say the APIs are not intended for fully automated trading without manual intervention, which is a question about the product's shape, not just this gate. | M8 gate |
| M8.4 | Graduation: fund a case with real money, or not (decision #8 — discretionary, always yours) | — |

---

### [M1.13] Execute 10-year NSE backfill

- **Status:** ANSWERED 2026-09-03 01:00 UTC
- **Opened:** 2026-09-02 14:31 UTC
- **Unblocks:** M1.14

**Decision needed:** The 10-year NSE backfill published 2469/2471 sessions; 2 sessions (2020-07-13, 2021-02-16) fail permanently because those NSE bhavcopy files are corrupt at source (a 2-digit-year timestamp and a 'DUMMY' ISIN row) and the parsers correctly reject them — does criterion 2's '100% of missing days explained' accept these two FAILED days as explained-by-enumerated-cause (gap report at 99.95% fully_explained), or must they be recovered before M1.13 is DONE?

**Why an agent can't decide this:** Backfill is otherwise complete (all 10 years in L1, 5.68M rows; delisted spot-check passes; 403 tripwire never fired). The 2 failures are deterministic across 4 fetch/parse attempts each, so retry cannot heal them. Every agent-side fix is unsafe or forbidden: relaxing the legacy date parser to accept 2-digit years or the ISIN regex to admit 'DUMMY' weakens validators that guard the date and ISIN-identity invariants (AGENTIC_CONTEXT §6, CLAUDE.md 'fail loud'), which §7 forbids doing to pass a gate; and I cannot re-source clean upstream files. Redefining the acceptance criterion from fully_explained to explained-by-cause is a change to what the M1.14 gate means, which is the owner's call, not mine.

**Options:**

- A: Relax the date/ISIN validators to admit the two bad files (rejected — weakens §6 invariants)
- B: Accept the 2 enumerated-cause FAILED days as explained (99.95%); treat FAILED-with-cause as satisfying criterion 2; backfill is otherwise complete
- C: Require manual re-sourcing of clean cm13JUL2020 and cm16FEB2021 files before DONE

**Agent recommendation:** B — the two files are corrupt upstream, not a platform defect; the gap report enumerates each with its exact cause and sync_state history, which is precisely the auditability criterion 2 exists to provide, and trading a core data invariant for a green box (A) is the opposite of what the criterion protects. See ops/gates/M1-backfill-report.md.

**Your decision:** Accept the 2 enumerated-cause FAILED days as explained (option B): cm13JUL2020 (malformed 2-digit-year) and cm16FEB2021 (DUMMY ISIN) are corrupt at NSE's source and correctly rejected by the fail-loud parsers; 99.95% coverage satisfies criterion 2. Do not weaken the date/ISIN validators.

---

### [M6.9] GATE M6 — Monitoring depth audit

- **Status:** ANSWERED 2026-09-03 01:01 UTC
- **Opened:** 2026-09-02 18:45 UTC
- **Unblocks:** M8.3

**Decision needed:** The M6 StubLLM gate audit is complete and PASSES (three boxes evidenced in ops/gates/M6.md); closing the milestone gate mechanically needs the M6.8 Anthropic credential. Provide the key to complete M6.8 (which lets 'orch gate M6' exit 0), or accept the StubLLM gate with the live-model quality as a standing open item?

**Why an agent can't decide this:** M6.9's verify is 'orch gate M6', which fails any in-scope task not DONE. M6.8 is NEEDS_SECRET and cannot be DONE without an Anthropic key (B4), so the verify can never exit 0 and 'orch set M6.9 DONE' refuses. M6.8 is not a defect (FAILED would retry a credential-blocked task); per AGENTIC_CONTEXT §1 a missing-credential block is a PARKED exit. Same limitation stucks M1.14/M1.13. Not an agent's call to patch the build system's gate semantics or self-approve DONE past a failing verify.

**Options:**

- A: Provide an Anthropic API key -> M6.8 runs the live drill + quality/cost review, gate M6 then closes green.
- B: Accept the StubLLM gate now; treat M6.8 live-model quality as a standing open item and adjust cmd_gate so human-reserved tasks (NEEDS_SECRET/NEEDS_GO/HUMAN_GATE, or PARKED) report as open items rather than gate failures (also unblocks M1.14).
- C: Leave M6.9 parked until the key exists.

**Agent recommendation:** B — the three StubLLM boxes are fully evidenced (ops/gates/M6.md) and the plan's own M6.9 acceptance is 'three boxes under StubLLM; live-model gap named as an open item', which is satisfied now; the credential is a real but separate live-quality step, and cmd_gate counting a legitimately human-reserved task as a hard failure is the actual blocker, shared with M1.14.

**Your decision:** Fix gate semantics (option B): human-reserved tasks (NEEDS_SECRET/HUMAN_GATE/NEEDS_GO) report as open items, not gate failures — implemented in cmd_gate. M6 StubLLM audit passes all 3 boxes (ops/gates/M6.md); M6.8 live-model drill remains a standing open item pending an Anthropic key.

---

### [M10.4] Fundamentals backfill runner + PIT ingest (XBRL)

- **Status:** ANSWERED 2026-09-03 17:00 UTC
- **Opened:** 2026-09-03 14:41 UTC
- **Unblocks:** M10.5

**Decision needed:** Correct M7.3's XBRL path (built on fabricated fixtures) so real NSE filings ingest, before the M10.4 fundamentals backfill can land real facts?

**Why an agent can't decide this:** The M10.4 runner is built and unit-verified (8 tests green, ruff+mypy clean) and both Source Register URLs verified live (index 200/json, xbrl 200/xml). But running it against the live feed exposes two M7.3 defects: (1) discovery._nature rejects the real feed's consolidated='Non-Consolidated' (fixtures used 'Standalone'); (2) real NSE XBRL identifies the entity by NSE symbol via scheme http://www.nseindia.com/NSESymbol and carries NO ISIN element, but M7.3's parser assumes the entity identifier IS the ISIN (uses it as Filing.isin/FundamentalFact.isin, ISIN_PATTERN-validated, and cross-checks the index ISIN) — so every real filing raises ParseError. Fixing this means resolving symbol->ISIN via the D2 master (invariant #2) or trusting the index ISIN, re-freezing M7.3's fixtures from real filings, and updating M7.3's tests; that changes M7.3's parser contract (also consumed by M7.4), so it is beyond M10.4's blast radius (AGENTIC_CONTEXT §7). No safe default: silently trusting a symbol-as-ISIN would violate invariant #2.

**Options:**

- A: Reopen/fix M7.3 (discovery accepts Non-Consolidated + Un-Audited synonyms; parser reads the entity identifier as an NSE symbol and resolves to ISIN via the index/D2 master; re-freeze fixtures from a real filing + update tests), then resume M10.4 unchanged
- B: Absorb the M7.3 parser+fixture fix into M10.4, expanding its scope and risking M7.4 which also consumes the parser
- C: Ship M10.4 trusting the index ISIN without any symbol cross-check (weakest identity guarantee, borderline invariant #2)

**Agent recommendation:** A, because the defect is M7.3's (its fabricated fixtures never matched the real NSE feed) and its fix is consumed by M7.4 too; keeping it in M7.3 with real re-frozen fixtures fixes it once, correctly, for every consumer, and the M10.4 runner then needs no change.

**Your decision:** Fix M7.3 properly (option A) — "Fix the M7 XBRL and rebuild this for the real filing data." Done: 15 real NSE filings and 2 real index responses captured and frozen under `tests/fixtures/xbrl/` (replacing the fabricated ones), the parser rewritten around the format's actual column model, and M7.4/M10.4 re-pointed at it. The M10.4 runner needed no logic change beyond skipping announcements that carry no XBRL document. Two further defects the rebuild surfaced and fixed: the feed's hyphenated `Un-Audited` was read as "did not say", and `pit_fundamentals.read_latest` collapsed a fourth quarter and a full year ending the same day into one fact. Detail in `ops/gates/M7-xbrl-rebuild.md`. Follow-up 2026-09-03: the live dry-run and a decade-wide era sample then exposed five more format generations the rebuilt fixtures did not cover (a third taxonomy, undeclared column contexts, no contexts at all, BSE-scrip-code identity, company renames) plus two defects in the M10.4 runner itself (the two periods of one chunk shared a checkpoint, losing every Annual filing; a missing L0 payload crashed a resume). All fixed and verified against the fetched bytes — `ops/gates/M10-fundamentals-backfill-live.md`. The campaign execution stays NEEDS_GO.

---
