"""D1: the machine-readable Source Register — typed loader and validator.

`source_register.yaml` mirrors EXECUTION_PLAN.md §4.1 and is the single place the crawl policy
engine (M1.2) and every parser task read their endpoint, headers and era ranges from. This
module gives that file a schema and, more importantly, enforces the three rules C.1 exists to
guarantee:

  1. every §4.1 row is covered by at least one entry, and every entry carries evidence;
  2. no entry claims VERIFIED without a real, successful, parsed fetch recorded against it;
  3. every host an entry talks to has a robots.txt record saying what it permits.

A fourth status, `DECLINED` (HUMAN_DECISIONS D12, taken by D19), records a source we have chosen
not to take on policy grounds. It is permanent: nothing schedules it, `policy.resolve_policy`
refuses to build a fetch policy for it, the status API reports it as declined rather than red, and
a re-probe sweep (`reprobe_candidates`) never selects it.

It never fetches anything. The live sweep that produced the evidence is a one-off recorded in
`ops/gates/source-verification.md`; re-verification belongs to M1.2's fetcher, which has the
rate limiting, backoff and 403 hard stop this module deliberately does not reimplement.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterator, Sequence
from datetime import date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Final, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

REGISTER_PATH: Final[Path] = Path(__file__).with_name("source_register.yaml")

# The §4.1 table, verbatim, in table order. A row that gains no entry is a hole in the plan's
# coverage, so this list — not the YAML — is the authority for "did we cover everything".
PLAN_ROWS: Final[tuple[str, ...]] = (
    "NSE equity OHLCV (≤ ~08-Jul-2024)",
    "NSE equity OHLCV (UDiFF, ≥ Jul-2024)",
    "NSE delivery % (sec_bhavdata_full)",
    "BSE equity OHLCV",
    "Corporate actions",
    "Symbol / ISIN master",
    "Index constituents",
    "Benchmark TRI series",
    "FII/DII daily flows",
    "Bulk & block deals",
    "Shareholding pattern",
    "F&O EOD (OI, PCR, basis)",
    "Corporate announcements",
    "News / geopolitical",
    "Fundamentals (restated)",
    "Fundamentals (point-in-time)",
    # Proposed amendment (M11.1, EXECUTION_PLAN §12) — awaiting owner ratification. The daily
    # market-state and economic backdrop the analyst reasons against; §4.1 v1.0 has no such row.
    "Macro / economic backdrop",
    # Proposed amendment (OPS daily snapshotter, EXECUTION_PLAN §12) — awaiting owner
    # ratification. The daily market-structure state of a security: which industry the exchange
    # assigns it to, what price band it trades in, and which surveillance framework it sits under.
    # §4.1 v1.0 has no such row, so none of these could be registered — and every one of them is
    # snapshot-only with no archive anywhere, so an unregistered day is a day gone for good.
    "Market-structure snapshots",
)


class Status(StrEnum):
    """What the sweep actually established about a source, never what we hope is true."""

    VERIFIED = "VERIFIED"
    """A real request returned a usable payload that parsed. Requires full evidence."""

    FAILED = "FAILED"
    """A real request was made and the pattern does not work. Requires a failure note."""

    BLOCKED_CREDENTIAL = "BLOCKED_CREDENTIAL"
    """Reachable only behind an account or key that does not exist (B4 / §3.7)."""

    DECLINED = "DECLINED"
    """We are choosing not to take this source, on policy grounds (HUMAN_DECISIONS D12/D19).

    Not a failure and not a missing credential: nothing broke, and no credential would make the
    source acceptable. Requires a `declined` record naming the reason and the decision. Permanent
    — a re-probe sweep skips it, nothing schedules it and the fetch policy refuses it.
    """


#: The statuses a re-probe sweep re-examines: everything that is neither working nor declined.
#: An explicit set rather than "not VERIFIED", so that a new status has to be placed on one side
#: of the line deliberately — `test_source_register` fails if a status is on neither side.
REPROBE_STATUSES: Final[frozenset[Status]] = frozenset({Status.FAILED, Status.BLOCKED_CREDENTIAL})


#: A decline must cite an owner-visible decision: a HUMAN_DECISIONS entry, by number. A free-text
#: reference would let any row be relabelled DECLINED — and so hidden from the red aggregation —
#: without a decision anyone can read; `test_source_register` checks the cited entry exists.
DECISION_REF: Final[re.Pattern[str]] = re.compile(r"^HUMAN_DECISIONS D(\d+)\b")


class Declined(BaseModel):
    """Why a source is `DECLINED`, and who decided it — the machine-readable half of the decision.

    `robots_rule`, when the decline rests on robots.txt, must be one of the host record's own
    `disallow` lines: the evidence is the register's robots record, not a sentence restating it.
    Enforced when the register is constructed (`SourceRegister`), so `load()` itself refuses it.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: str = Field(min_length=1)
    decision: str = Field(min_length=1, pattern=DECISION_REF.pattern)
    decided_on: date
    declined_url: str | None = None
    robots_rule: str | None = None

    @field_validator("reason", "decision")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must state something, not whitespace")
        return value

    @property
    def decision_number(self) -> int:
        """The cited HUMAN_DECISIONS entry's number (`D12` → 12)."""
        match = DECISION_REF.match(self.decision)
        if match is None:  # pragma: no cover - the field pattern already refused it
            raise ValueError(f"decision {self.decision!r} cites no HUMAN_DECISIONS entry")
        return int(match.group(1))


class Paused(BaseModel):
    """Why a working source is deliberately not fetched for now, since when, and who decided.

    Orthogonal to `status`, which records what the sweep established about the pattern: a paused
    row stays VERIFIED (the evidence is still true) and is simply not requested — every job leg
    skips it before any request, and `policy.resolve_policy` refuses it as a backstop. Lifting a
    pause is the owner's decision (AGENTIC_CONTEXT §8: restart deliberately): delete the record
    and restart the scheduler. `decision` must cite a HUMAN_DECISIONS entry, as a decline does.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    reason: str = Field(min_length=1)
    since: date
    decision: str = Field(min_length=1, pattern=DECISION_REF.pattern)

    @field_validator("reason", "decision")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must state something, not whitespace")
        return value


class Era(BaseModel):
    """Half-open date range a URL pattern is valid for; `None` means unbounded."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    start: date | None = None
    end: date | None = None


class Parser(BaseModel):
    """The module that will read this source, and the task that writes it.

    Both are `None` for an **archive-only** entry: a source captured into L0 for its own sake,
    with no L1 parser yet written. That is a real and deliberate state for the snapshot-only
    market-structure feeds — their history is destroyed at one day per day, so capturing the
    bytes cannot wait for a parser to be designed, and recording "no parser yet" is honest where
    naming a module that does not exist would not be. `archive_only` is the predicate to read;
    the register validator requires the pair to be all-or-nothing so a half-filled row cannot
    pass as either.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str | None = None
    task: str | None = None

    @property
    def archive_only(self) -> bool:
        """True when no parser is named — the payload is captured for L0's sake alone."""
        return self.id is None and self.task is None


class Fixture(BaseModel):
    """Frozen-sample tracking. AGENTIC_CONTEXT §8 wants a fixture per format era (B8); C.1
    verifies reachability, the parser task named here freezes the sample."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    frozen: bool
    task: str | None = None
    path: str | None = None


class HistoricalDepth(BaseModel):
    """How far back a source actually reaches, measured rather than assumed.

    §4.1 and the M3 gate both talk about "10 years where the source permits", and the permitting
    is the part nobody can know from documentation: an endpoint that serves only its latest
    session looks identical to a deep archive until someone asks it for an old date. A parser task
    that measures its source's depth records the result here — including when the answer is "one
    session" — so the gate reads a measurement instead of an aspiration.

    `sessions_available` counts what *one* request yields, which is 1 for a rolling "latest" feed
    and unbounded (`None`) for a dated archive where depth is expressed by the date range instead.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    measured_at: datetime
    measured_by: str
    method: str
    sessions_available: int | None = None
    earliest_available: date | None = None
    latest_available: date | None = None
    accrues_forward: bool = False
    note: str = ""


class TlsExtraChain(BaseModel):
    """Public CA certificates one host's server fails to send, pinned so its chain can be built.

    For a host whose certificate is valid but whose server omits the intermediates (browsers fill
    the gap through AIA; OpenSSL does not). `dataplatform.ingest.tls` reads `pem` — a path under
    `dataplatform/ingest/` — and refuses it unless it holds exactly the certificates `sha256`
    names, in order, none of them self-signed. `anchor` names the root, already in certifi, the
    chain must end at; `review_by` is when the pin is due for removal or re-verification, and a
    fetcher built after it logs a warning. Verification is never relaxed by this record: it only
    adds certificates OpenSSL may use to reach a root it already trusts.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    pem: str = Field(min_length=1)
    sha256: list[str] = Field(min_length=1)
    anchor: str = Field(min_length=1)
    review_by: date
    reason: str = Field(min_length=1)

    @field_validator("sha256")
    @classmethod
    def _hex_fingerprints(cls, value: list[str]) -> list[str]:
        for fingerprint in value:
            if not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
                raise ValueError(f"{fingerprint!r} is not a lower-case hex SHA-256 fingerprint")
        return value


class HostPolicy(BaseModel):
    """What one host's robots.txt says, and how fast we are allowed to talk to it.

    `robots_served=False` covers both "404, no such file" and the nastier "HTTP 200 carrying a
    web page" — a soft 404 is not a policy document and must never be parsed as one.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    host: str
    robots_url: str
    checked_at: datetime
    robots_http_status: int
    robots_served: bool
    permits: str
    disallow: list[str] = Field(default_factory=list)
    min_spacing_seconds: float
    #: Extra chain certificates for this host alone (see `TlsExtraChain`); absent for every host
    #: that serves its own chain, which is all but one.
    tls_extra_chain: TlsExtraChain | None = None


class Source(BaseModel):
    """One fetchable surface of one §4.1 dataset, with the evidence for its status."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    plan_row: str
    description: str
    host: str
    #: Further hosts this one source may fetch from, beyond `host` — for an exchange that moves a
    #: feed's documents to a new domain while its index still links some of the old ones
    #: (`nse_xbrl_filing`: NSE's `nsearchives.nseindia.in` since 2026-11-14, owner go 2026-12-12).
    #: Each one needs its own `hosts:` record (refused at load otherwise), and each is a separate
    #: host to the fetcher: its own robots record, spacing, 403 watch and lease. Empty for every
    #: other source, so `HostMismatchError` still refuses any URL off the listed hosts.
    extra_hosts: list[str] = Field(default_factory=list)
    method: str
    url_template: str
    verified_url: str
    cadence: str
    era: Era
    fallback: list[str] = Field(default_factory=list)
    required_headers: dict[str, str] = Field(default_factory=dict)
    needs_session_cookie: bool
    parser: Parser
    robots_notes: str
    pit_notes: str

    status: Status
    verified_at: datetime
    #: The HTTP status the pattern last answered with. `0` is meaningful and distinct from
    #: `None`: it means the request *was* made and no HTTP response arrived at all (TLS
    #: established, then a timeout or a stream reset), which is a transport failure rather than
    #: an application one. `None` means the pattern was never requested, which no entry may be.
    last_http_status: int | None = None
    sample_bytes: int | None = None
    content_type: str | None = None
    sample_sha256: str | None = None
    parse_check: str | None = None
    fixture: Fixture
    history: HistoricalDepth | None = None
    failure_note: str | None = None
    candidate_alternatives: list[str] = Field(default_factory=list)
    owner_task: str | None = None
    declined: Declined | None = None
    #: The `sync_state` state a successful attempt ends in. PUBLISHED for every source that lands
    #: an L1 dataset; FETCHED for a capture-only source, whose payload is kept in L0 and parsed on
    #: demand (`nifty_index_press_releases`: `index_history_backfill` marks FETCHED and nothing on
    #: that path ever publishes). Read by `/status/sources` to tell "landed" from "stuck"; the
    #: trading interlock (`is_green`) ignores it and still requires PUBLISHED.
    final_state: Literal["PUBLISHED", "FETCHED"] = "PUBLISHED"
    #: Set while the owner has paused this source (HUMAN_DECISIONS D29): never requested, shown as
    #: PAUSED rather than red, and never counted as fresh or published by any gate.
    paused: Paused | None = None

    @model_validator(mode="after")
    def _declined_pairs_with_its_record(self) -> Self:
        """DECLINED if and only if a `declined` record is present — checked at load, both ways.

        A DECLINED row with no record would be a decision nobody can read; a record on a live row
        would be a decline the fetcher, scheduler and status API all ignore.
        """
        if self.status is Status.DECLINED and self.declined is None:
            raise ValueError(f"{self.id}: status DECLINED without a `declined` record")
        if self.status is not Status.DECLINED and self.declined is not None:
            raise ValueError(
                f"{self.id}: carries a `declined` record but its status is {self.status}"
            )
        if self.paused is not None and self.status is Status.DECLINED:
            raise ValueError(f"{self.id}: DECLINED is permanent; it cannot also be paused")
        return self

    @model_validator(mode="after")
    def _extra_hosts_are_distinct(self) -> Self:
        """An extra host is a second host, named once — never the primary again, never twice."""
        if self.host in self.extra_hosts:
            raise ValueError(f"{self.id}: extra_hosts repeats its primary host {self.host}")
        if len(set(self.extra_hosts)) != len(self.extra_hosts):
            raise ValueError(f"{self.id}: extra_hosts names a host twice: {self.extra_hosts}")
        return self

    @property
    def hosts(self) -> tuple[str, ...]:
        """Every host this source may fetch from: the primary `host` first, then `extra_hosts`."""
        return (self.host, *self.extra_hosts)

    @property
    def is_paused(self) -> bool:
        """True while the owner has paused this source — no job leg requests it."""
        return self.paused is not None

    @property
    def is_declined(self) -> bool:
        """True for a source declined on policy grounds — never scheduled, fetched or re-probed."""
        return self.status is Status.DECLINED

    def decline(self) -> Declined:
        """The decline record of a DECLINED row. Raises for any other row — never a fallback."""
        if self.declined is None:
            raise ValueError(f"{self.id} is {self.status}, not DECLINED; it has no decline record")
        return self.declined

    @property
    def fetch_succeeded(self) -> bool:
        """True only for a 2xx that carried a body we could structurally parse."""
        return (
            self.last_http_status is not None
            and 200 <= self.last_http_status < 300
            and bool(self.sample_bytes)
            and bool(self.parse_check)
        )


class Sweep(BaseModel):
    """Provenance of the evidence in this file: when, how much, and under what rules."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    task: str
    swept_at: datetime
    host_timezone: str
    reference_trading_date: date
    total_requests: int
    requests_per_host: dict[str, int]
    bulk_threshold_note: str
    user_agent: str
    method_note: str
    evidence_log: str


class SourceRegister(BaseModel):
    """The whole file."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    version: int
    sweep: Sweep
    hosts: list[HostPolicy]
    sources: list[Source]

    @model_validator(mode="after")
    def _declined_robots_rule_is_in_the_robots_record(self) -> Self:
        """A decline that rests on robots.txt must cite a rule the host's record actually holds."""
        for source in self.sources:
            rule = None if source.declined is None else source.declined.robots_rule
            if rule is None:
                continue
            policy = self.host_policy(source.host)
            if policy is None or rule not in policy.disallow:
                raise ValueError(
                    f"{source.id}: declined on robots rule {rule!r}, which is not in the robots "
                    f"record for {source.host}"
                )
        return self

    @model_validator(mode="after")
    def _extra_hosts_have_robots_records(self) -> Self:
        """An extra host with no `hosts:` record is refused at load, not only by `problems`.

        Criterion 3 below reports a primary host with no record; an extra host is checked here as
        well, at construction, because it exists only to widen what one source may fetch, and a
        widening nobody has read the robots.txt for must not even load.
        """
        known = {record.host for record in self.hosts}
        for source in self.sources:
            missing = [host for host in source.extra_hosts if host not in known]
            if missing:
                raise ValueError(
                    f"{source.id}: extra host(s) {missing} have no robots record in `hosts:`; "
                    "add one with the robots.txt evidence first (AGENTIC_CONTEXT §8)"
                )
        return self

    def host_policy(self, host: str) -> HostPolicy | None:
        """The robots/rate policy for a host, or None if the host was never checked."""
        return next((h for h in self.hosts if h.host == host), None)

    def by_plan_row(self, plan_row: str) -> list[Source]:
        """Every entry covering one §4.1 row (a row can have several: NSE and BSE, or two eras)."""
        return [s for s in self.sources if s.plan_row == plan_row]

    def declined(self) -> dict[str, Declined]:
        """Source id → its decline record, for every source declined on policy grounds."""
        return {s.id: s.decline() for s in self.sources if s.is_declined}

    def paused(self) -> dict[str, Paused]:
        """Source id → its pause record, for every source the owner has paused."""
        return {s.id: s.paused for s in self.sources if s.paused is not None}

    def capture_only(self) -> frozenset[str]:
        """Ids of the sources whose successful attempt ends at FETCHED (`Source.final_state`)."""
        return frozenset(s.id for s in self.sources if s.final_state == "FETCHED")


def reprobe_candidates(reg: SourceRegister) -> list[Source]:
    """The rows a re-probe sweep should re-examine: FAILED and BLOCKED_CREDENTIAL, never DECLINED.

    What it assumes: the register passed `problems`. What it never does: select a declined row —
    D12's whole point is that a policy decision must survive re-probe sweeps untouched.
    """
    return [s for s in reg.sources if s.status in REPROBE_STATUSES]


def declined_sources(path: Path = REGISTER_PATH) -> dict[str, Declined]:
    """The checked-in register's declined sources (id → record). Loads the file each call."""
    return load(path).declined()


def paused_sources(path: Path = REGISTER_PATH) -> dict[str, Paused]:
    """The checked-in register's paused sources (id → record). Loads the file each call."""
    return load(path).paused()


def capture_only_sources(path: Path = REGISTER_PATH) -> frozenset[str]:
    """The checked-in register's capture-only sources (final state FETCHED). Loads each call."""
    return load(path).capture_only()


def load(path: Path = REGISTER_PATH) -> SourceRegister:
    """Parse and type-check the register.

    Assumes the file is checked in and trusted. Raises `ValidationError` on a schema break —
    including every DECLINED rule (record paired with status, a non-blank reason, a
    `HUMAN_DECISIONS D<n>` decision, a robots rule the host record holds) — and
    `FileNotFoundError` if the register is missing; both loud, neither recoverable here.
    """
    with path.open(encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return SourceRegister.model_validate(raw)


def _acceptance_problems(reg: SourceRegister) -> Iterator[str]:
    """Yield one line per violated C.1 acceptance criterion. Empty means the register holds."""
    # Criterion 1 — every §4.1 row has an entry, and every entry carries evidence.
    for row in PLAN_ROWS:
        if not reg.by_plan_row(row):
            yield f"§4.1 row not covered by any entry: {row!r}"
    for source in reg.sources:
        if source.plan_row not in PLAN_ROWS:
            yield f"{source.id}: plan_row {source.plan_row!r} is not a §4.1 row"
        if source.last_http_status is None:
            yield (
                f"{source.id}: no last_http_status — the pattern was never actually "
                "requested (use 0 for a request that got no HTTP response at all)"
            )
        if not source.fetch_succeeded and not source.failure_note:
            yield f"{source.id}: unsuccessful fetch with no explicit failure note"
        if source.status is not Status.VERIFIED and not source.candidate_alternatives:
            yield f"{source.id}: status {source.status} with no candidate alternative recorded"
        if (source.parser.id is None) != (source.parser.task is None):
            yield (
                f"{source.id}: parser is half-filled (id={source.parser.id!r}, "
                f"task={source.parser.task!r}) — name both, or neither for an archive-only entry"
            )

    # Criterion 2 — VERIFIED is a claim about a real successful fetch, and nothing else.
    for source in reg.sources:
        if source.status is not Status.VERIFIED:
            continue
        if not source.fetch_succeeded:
            yield (
                f"{source.id}: marked VERIFIED without a recorded successful fetch "
                f"(http={source.last_http_status}, bytes={source.sample_bytes}, "
                f"parsed={bool(source.parse_check)})"
            )
        if not source.content_type:
            yield f"{source.id}: marked VERIFIED without a content_type"
        if not source.sample_sha256:
            yield f"{source.id}: marked VERIFIED without a payload checksum"
        if source.failure_note:
            yield f"{source.id}: marked VERIFIED but carries a failure_note"

    # Criterion 3 — robots was checked per host, and the register says what it permits.
    for host in {host for s in reg.sources for host in s.hosts}:
        policy = reg.host_policy(host)
        if policy is None:
            yield f"host {host} is used by a source but has no robots record"
        elif not policy.permits.strip():
            yield f"host {host}: robots record does not say what it permits"

    # Integrity of the file itself.
    seen: set[str] = set()
    for source in reg.sources:
        if source.id in seen:
            yield f"duplicate source id: {source.id}"
        seen.add(source.id)


def problems(reg: SourceRegister) -> list[str]:
    """All acceptance violations in the register. An empty list is the pass condition."""
    return list(_acceptance_problems(reg))


def _summarise(reg: SourceRegister) -> str:
    counts = {status: sum(s.status is status for s in reg.sources) for status in Status}
    parts = ", ".join(f"{n} {status.value}" for status, n in counts.items() if n)
    return (
        f"{len(reg.sources)} entries over {len(PLAN_ROWS)} §4.1 rows ({parts}); "
        f"{len(reg.hosts)} hosts with a robots record; "
        f"swept {reg.sweep.swept_at.date()} in {reg.sweep.total_requests} requests"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point. `validate` is C.1's verification command."""
    parser = argparse.ArgumentParser(prog="source_register", description=__doc__)
    parser.add_argument("command", choices=["validate"])
    parser.add_argument("--path", type=Path, default=REGISTER_PATH)
    args = parser.parse_args(argv)

    try:
        register = load(args.path)
    except (OSError, ValidationError) as exc:
        print(f"source register does not load: {exc}", file=sys.stderr)
        return 2

    found = problems(register)
    if found:
        print(f"source register INVALID — {len(found)} problem(s):", file=sys.stderr)
        for problem in found:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    print(f"source register OK — {_summarise(register)}")
    for source in reprobe_candidates(register):
        print(f"  open: {source.id} [{source.status.value}] -> {source.owner_task}")
    for source_id, record in register.declined().items():
        print(f"  declined: {source_id} ({record.decision}) — not scheduled, fetched or re-probed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
