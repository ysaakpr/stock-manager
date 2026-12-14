"""D1 (M10.4): the resumable, checkpointed fundamentals backfill runner (XBRL → PIT store).

M7.3 built the two halves of the true point-in-time fundamentals path — `discovery` (the
`corporates-financial-results` index → `FilingIndexEntry`s, each carrying the first-knowable
`filing_date` and the absolute URL of one filing's XBRL document) and `parser` (one XBRL document →
a `Filing` of `FundamentalFact`s) — and `store.pit_fundamentals` (partitioned by `filing_date`,
restatements are new records, quarantined from backtests per invariant #8). What none of them owns
is the *runner* that goes and gets the filings: the PIT store holds no data until something fetches
the results index across the price window, then fetches each filing's XBRL, resolves it to a real
ISIN through the D2 master, and writes it into the store tagged with the date it first became
knowable. This module is that runner.

It is a **two-phase** campaign, because the two sources are shaped differently (Source Register
§4.1, the "Fundamentals (point-in-time)" rows):

* **Discovery is per-date-range.** `corporates-financial-results?period=&from_date=&to_date=`
  returns every company's results filings in a window, so one index fetch per quarter (and per
  annual period) yields the whole universe's filing coordinates. The discovery plan is therefore a
  few dozen fetches across the ~10-year price window — cheap.
* **Ingest is per-filing.** Each discovered `FilingIndexEntry` names one XBRL document, fetched
  individually. This is the bulk half: thousands of per-filing fetches over the window, which is
  exactly why the whole campaign is `NEEDS_GO` (B1) like the M1.13 price backfill.

Four properties, each mapped to an acceptance criterion, mirror `backfill.py` and
`corp_actions_backfill.py` deliberately so the platform has one resume/checkpoint/park shape:

* **Resume is read from `sync_state`, never a sidecar.** An index chunk is checkpointed under
  `nse_financial_results_index` keyed on its `(period, chunk-start)`; a filing under its own state
  source `nse_xbrl_filing/<filing_id>` keyed on the filing date. A `PUBLISHED` unit is never
  re-fetched; the runner commits after every unit, so the committed row *is* the checkpoint.
* **The store keys every fact by ISIN + filing_date.** `write_pit` lands a filing in its
  `filing_date` partition; a restatement is a later filing with a later date (or a distinct
  `filing_id`), so it is a new record and never an overwrite (invariant #8). The runner adds no
  overwrite path — it only ever calls the PIT store's own writers.

`--rebuild-from-l0` moves the second bullet's writes into a buffer, and the first bullet's
checkpoint with them. Writing one filing at a time means rewriting its whole `filing_date`
partition per filing, and a results-season partition holds up to 762 of them (measured), so the
re-derivation pays O(n²) row-writes per partition — about ninety minutes over the 68,839-filing
corpus, essentially all of it in the write path. A batched run buffers each partition's facts and
writes it once per index chunk. The checkpoint moves with the facts, not ahead of them: nothing
touches `sync_state` while a filing is buffered, and the transitions for a whole batch are written
and committed only after `PitFundamentalsBatch.flush` has every partition on disk. So a kill still
never leaves a `PUBLISHED` row for a filing whose facts are in memory — it loses at most one
chunk's worth of *re-derivation*, which under `--rebuild-from-l0` is local reads and parses and no
network at all. That trade is refused on a fetching run: the constructor will not batch without
`rebuild_from_l0`.
* **Identity resolves through the D2 master (invariant #2).** The universe of names to backfill is
  the ISINs actually present in `prices_raw` over the window, intersected with the master's known
  securities; a filing whose ISIN is not in that universe is skipped and surfaced on the coverage
  report, never joined on a raw symbol and never silently dropped.
* **A 403 spike is a hard stop that *parks*.** The fetcher (M1.2) counts refusals and raises
  `ForbiddenSpikeError`; the runner catches it, records the tripping unit `FAILED` (non-retryable),
  and ends the whole run with an enumerated `ParkReason` — it never lowers the rate, rotates the
  agent, or routes around the block (AGENTIC_CONTEXT §8).

Offline by construction (B8): the runner takes its `Fetcher`, `L0Store` and `SyncStateStore` by
injection, so a test wires a `RecordedTransport` and a scratch lake and never opens a socket. `main`
is the only place that builds the real, networked wiring, and the full campaign over the whole
window is the bulk-fetch execution reserved to the owner by B1 — this module builds and
unit-verifies it; a human gives the go.

Money is `Decimal` (inherited from the XBRL models). Time is injected (B10). The operator runbook is
`ops/runbooks/fundamentals_backfill.md`.
"""

from __future__ import annotations

import argparse
import re
import signal
import sys
from collections.abc import Callable, Iterable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from functools import partial
from pathlib import Path
from types import FrameType
from typing import Final

from dataplatform.clock import IST, Clock, SystemClock
from dataplatform.config import Settings, get_settings
from dataplatform.identity.master import (
    AmbiguousSymbolError,
    Exchange,
    IdentityMaster,
    IdentityStore,
    SymbolWindow,
)
from dataplatform.identity.session import SessionIdentity
from dataplatform.ingest.calendar import (
    CalendarCoverageError,
    TradingCalendar,
    trading_calendar,
)
from dataplatform.ingest.fetcher import (
    Fetcher,
    FetchHTTPError,
    ForbiddenSpikeError,
    build_fetcher,
    leased_fetcher,
)
from dataplatform.ingest.fundamentals_relabel import recorder as relabel_recorder
from dataplatform.ingest.fundamentals_requeue import (
    Journal,
    RequeueAction,
    RequeueItem,
    RequeueOutcome,
)
from dataplatform.ingest.lease import HostBusyError
from dataplatform.ingest.models import ParseError
from dataplatform.ingest.pr_bundle_l1 import load_session_identity
from dataplatform.ingest.source_register import SourceRegister
from dataplatform.ingest.source_register import load as load_register
from dataplatform.ingest.xbrl import discovery, half_year, integrated, parser, q4_relabel
from dataplatform.ingest.xbrl.discovery import FilingIndexEntry
from dataplatform.ingest.xbrl.models import SHARES_OUTSTANDING, Filing, FundamentalFact
from dataplatform.logging import get_logger
from dataplatform.status.sync_state import SyncRecord, SyncState, SyncStateStore
from dataplatform.store.db import connection
from dataplatform.store.l0 import L0Error, L0Ref, L0Store
from dataplatform.store.l1 import read_prices_raw
from dataplatform.store.paths import l0_path
from dataplatform.store.pit_fundamentals import (
    PitFundamentalsBatch,
    read_filed_between,
    write_pit,
)

__all__ = [
    "DEFAULT_CHUNK_MONTHS",
    "FILING_STATE_PREFIX",
    "INDEX_STATE_SOURCE",
    "MAX_BUFFERED_FILINGS",
    "FilingUnit",
    "FundamentalsBackfillReport",
    "FundamentalsBackfillRunner",
    "IndexFeed",
    "IndexUnit",
    "MissingPayloadError",
    "ParkReason",
    "Period",
    "bse_codes_of",
    "build_index_units",
    "build_integrated_units",
    "capture_filename",
    "isins_in_price_window",
    "isins_near_of",
    "main",
    "rename_evidence_of",
    "render_report",
    "resolve_universe",
    "session_loader",
    "symbols_accepted_on",
    "try_resolve_unambiguous",
    "zero_byte_evidence",
]

_LOG = get_logger(__name__)

#: The `sync_state` source *prefix* the discovery index chunks are checkpointed under — the
#: register id, so a chunk's checkpoint reads the same way the daily-forward filings ingest's
#: would. A chunk's full key appends its period and range end (`IndexUnit.state_source`), because
#: the prefix alone does not identify one payload: two periods share every chunk start date.
#: L0 payloads are still written under the bare register id — this prefixes only the state key.
INDEX_STATE_SOURCE: Final = discovery.SOURCE_ID

#: Per-filing ingest units are keyed on the filing date, but many filings share one date, so each
#: filing is tracked under its own state source `nse_xbrl_filing/<filing_id>` (exactly as the BSE
#: per-scrip CA units are `bse_corp_actions/<scrip>`). This keeps one uniform resume mechanism —
#: "is this unit's `sync_state` row PUBLISHED?" — across the per-range and per-filing feeds.
FILING_STATE_PREFIX: Final = f"{parser.SOURCE_ID}/"

#: How many months of the window one discovery fetch covers. Three months = one quarter, which
#: matches the filing cadence and keeps a single index response well inside a sane size; the feed
#: has no documented page size, so a quarter at a time is the conservative bound.
DEFAULT_CHUNK_MONTHS: Final = 3

#: How many filings a batched run buffers before it flushes and checkpoints, regardless of where
#: the chunk boundary falls. A safety valve on memory, not the normal flush trigger: measured over
#: the L0 index payloads, the busiest three-month chunk carries 3,865 actionable entries, so on the
#: default plan the chunk boundary always comes first and this never fires. It exists because
#: `--chunk-months` is an operator's choice — a twelve-month chunk in the lake already carries
#: 9,287 — and an unbounded buffer would make that choice a memory failure rather than a slow run.
MAX_BUFFERED_FILINGS: Final = 5_000

#: The hosts a fetching run talks to: index feeds on the site, XBRL documents on the archive —
#: which since 2026-11-14 links new documents on NSE's `.in` archive domain and older ones on the
#: `.com` one (`nse_xbrl_filing` `extra_hosts`). Each is leased on its own, like every NSE host.
LEASED_HOSTS: Final = ("www.nseindia.com", "nsearchives.nseindia.com", "nsearchives.nseindia.in")

#: A re-fetch of a document L0 already holds is stored beside the old capture under this suffix,
#: `<stem>_at<YYYYMMDD>T<HHMMSS><ext>` in IST — the shape `indices.l0_tri_filename` and the VIX
#: evening capture use for a source asked twice. Matched exactly, so no other file is a capture.
_CAPTURE_STAMP: Final = "_at"
_CAPTURE_STAMP_FORMAT: Final = "%Y%m%dT%H%M%S"
#: Any payload name carrying such a stamp (sidecars excluded), for listing a month directory once.
_STAMPED: Final = re.compile(r".+_at\d{8}T\d{6}(?:\.[^.]+)?(?<!\.meta\.json)")


def capture_filename(filename: str, at: datetime) -> str:
    """The L0 name of a re-fetch of `filename` made at `at`: `<stem>_at<YYYYMMDD>T<HHMMSS><ext>`.

    L0 is write-once (`L0Store.put`), so a second download of a document whose first one came back
    empty or truncated cannot go under the first one's name — different bytes there would raise
    `L0ImmutabilityError`, and the first capture is evidence of what the archive served then. The
    instant is IST, like every other attempt-stamped L0 name. `at` must be tz-aware.
    """
    if at.tzinfo is None:
        raise ValueError(f"a capture instant must be tz-aware, got {at.isoformat()!r}")
    stem, suffix = _split_name(filename)
    return f"{stem}{_CAPTURE_STAMP}{at.astimezone(IST).strftime(_CAPTURE_STAMP_FORMAT)}{suffix}"


def _split_name(filename: str) -> tuple[str, str]:
    """`name.xml` → (`name`, `.xml`); a name with no extension → (`name`, ``)."""
    stem, dot, ext = filename.rpartition(".")
    return (stem, f".{ext}") if dot else (filename, "")


def zero_byte_evidence(entry: FilingIndexEntry) -> str:
    """The clause a failure record carries when NSE's index lists the XBRL file as zero bytes.

    Appended to a 404's message (`_process_filing`), it is the recorded evidence the D31 accepted
    deviation matches: the stated size is quoted verbatim from the index record.
    """
    return f"; NSE's index lists this XBRL file as {entry.xbrl_file_size!r}"


class Period(StrEnum):
    """The `period` selector the results-index endpoint takes.

    Quarterly and Annual are separate query values that return different filing sets (a company
    files quarterly results and, separately, its audited annual results), so the discovery plan
    fetches both across the window — omitting one would silently lose half the fundamentals.
    """

    QUARTERLY = "Quarterly"
    ANNUAL = "Annual"


class ParkReason(StrEnum):
    """Why a run stopped short of its plan and handed control back to a human.

    One member today — the 403 spike — but an enum rather than a bare bool so the park cause is
    *enumerated* (the acceptance criterion) and a second reserved-decision stop later reads the same
    way. A parked run is never a silent skip: the reason and the unit it stopped on are on the
    report, so `main` can print an actionable cause and exit non-zero.
    """

    FORBIDDEN_SPIKE = "FORBIDDEN_SPIKE"
    """The fetcher counted enough consecutive 403s on one host to trip its spike hard stop. The
    process will not talk to that host again; resuming needs a human to clear the block first
    (AGENTIC_CONTEXT §8), not a lower rate or a rotated agent."""


class IndexFeed(StrEnum):
    """Which NSE index a discovery unit reads.

    `RESULTS` is `corporates-financial-results`, the feed the ten-year campaign was built on, which
    stopped receiving new periods after the quarter ended December 2024. `INTEGRATED` is SEBI's
    Integrated Filing (Financials) feed that carries every quarter from March 2025 on
    (`dataplatform.ingest.xbrl.integrated`). Both yield `FilingIndexEntry`s; the documents they
    point at land in the same L0 source and the same PIT store.
    """

    RESULTS = "results"
    INTEGRATED = "integrated"


@dataclass(frozen=True, slots=True)
class IndexUnit:
    """One discovery fetch: a `(period, date-range)` slice of the results index, or one page of
    the integrated feed.

    `state_source`/`logical_date` is its `sync_state` key (a `PUBLISHED` chunk is skipped on the
    next run). Fetching it and parsing the payload yields the `FilingIndexEntry`s whose XBRL the
    ingest phase then fetches.
    """

    period: Period
    from_date: date
    to_date: date
    url: str
    filename: str
    feed: IndexFeed = IndexFeed.RESULTS
    page: int | None = None

    @property
    def source_id(self) -> str:
        """The Source Register id whose crawl policy fetches this unit."""
        return integrated.SOURCE_ID if self.feed is IndexFeed.INTEGRATED else discovery.SOURCE_ID

    @property
    def state_source(self) -> str:
        """`nse_financial_results_index/<period>/<chunk end>` — 1:1 with the L0 payload.

        The period and the chunk end are both in the key because both are in the *filename*, and
        the filename is what the resume path reads the payload back by. Keyed on the chunk start
        alone (which is `logical_date`), a chunk's checkpoint would claim payloads it never
        fetched: the Quarterly and Annual chunks of one date range would share a row, so
        publishing one would make the other resume-skip and then fail to find its own payload —
        silently losing every Annual filing of a backfill. Likewise a re-run with a different
        `--chunk-months` or `--to` covers different ranges, and a range that changed is a chunk
        that has *not* been fetched, however much its start date overlaps.
        """
        if self.feed is IndexFeed.INTEGRATED:
            return f"{integrated.SOURCE_ID}/{self.to_date.isoformat()}/p{self.page or 1:02d}"
        return f"{INDEX_STATE_SOURCE}/{self.period.value}/{self.to_date.isoformat()}"

    @property
    def logical_date(self) -> date:
        return self.from_date

    @property
    def label(self) -> str:
        if self.feed is IndexFeed.INTEGRATED:
            return (
                f"integrated index {self.from_date.isoformat()}..{self.to_date.isoformat()} "
                f"page {self.page or 1}"
            )
        return f"index {self.period.value} {self.from_date.isoformat()}..{self.to_date.isoformat()}"


@dataclass(frozen=True, slots=True)
class FilingUnit:
    """One per-filing ingest fetch: the coordinates to fetch, parse and write one XBRL document.

    Built from a discovered `FilingIndexEntry` — carries the `filing_date` (first-knowable, from the
    index, never the document) and the `filing_id` that keys a restatement apart, so the parse and
    the `write_pit` land the fact tagged exactly as invariant #7/#8 require. Its `sync_state` key is
    `nse_xbrl_filing/<filing_id>` on the filing date.
    """

    entry: FilingIndexEntry
    url: str
    filename: str

    @property
    def state_source(self) -> str:
        return f"{FILING_STATE_PREFIX}{self.entry.filing_id}"

    @property
    def logical_date(self) -> date:
        return self.entry.filing_date

    @property
    def label(self) -> str:
        return (
            f"filing {self.entry.isin} {self.entry.period_end.isoformat()} "
            f"{self.entry.nature.value} ({self.entry.filing_id})"
        )


@dataclass(frozen=True, slots=True)
class _BufferedFiling:
    """One parsed filing waiting in the write buffer, with what its checkpoint will need.

    Held only between `_buffer_filing` and the flush that writes its partition. The `ref` is
    carried because `mark_fetched` records the payload's checksum and L0 key, and that transition
    is deferred with the rest: a `sync_state` row must not describe a fetch whose facts are still
    only in memory.
    """

    unit: FilingUnit
    ref: L0Ref
    filing: Filing
    relabel: q4_relabel.RelabelRecord | None = None


@dataclass(slots=True)
class FundamentalsBackfillReport:
    """What one `run` did — the counts an operator and the acceptance test both assert against.

    `index_requested` is the discovery plan size; the ingest counts partition the per-filing
    outcome. `filings_discovered` is every entry the index returned; `filings_in_universe` the
    subset whose ISIN is a price-window name resolved through the master (the ones actually
    fetched). `skipped_out_of_universe`, `unresolved_isins` and `skipped_no_document` are the
    three ways an entry is *not* ingested — surfaced on the report, never silently dropped. A
    `park_reason` set means the run stopped on a reserved-decision block (`park_detail` enumerates
    it).

    `derivations_refused` counts filings that stated the capital elements but whose share count the
    parser withheld because the filing's own EPS contradicted it (roughly 5% — filers who state a
    paid-up capital out by a clean power of ten). It is a data-quality signal, not an error: the
    filing is published, only the derivation is withheld. It belongs on the report because a *rise*
    in the rate is how a change at the source would first show itself, and a rate nobody reports is
    a rate nobody notices.
    """

    index_requested: int
    index_published: int = 0
    index_skipped_published: int = 0
    index_failed: int = 0
    filings_discovered: int = 0
    filings_in_universe: int = 0
    filings_published: int = 0
    filings_skipped_published: int = 0
    filings_l0_reused: int = 0
    #: Filings whose stored document was empty or truncated and was downloaded again, beside it.
    filings_refetched: int = 0
    filings_failed: int = 0
    facts_written: int = 0
    derivations_refused: int = 0
    skipped_out_of_universe: int = 0
    skipped_no_document: int = 0
    covered_isins: set[str] = field(default_factory=set)
    unresolved_isins: set[str] = field(default_factory=set)
    #: Integrated-feed records whose symbol D2 could not resolve on the dissemination date —
    #: counted per record, and the distinct symbols named, so a rename D2 has not seen shows up.
    index_unresolved_symbols: int = 0
    unresolved_symbols: set[str] = field(default_factory=set)
    park_reason: ParkReason | None = None
    park_detail: str | None = None
    failures: list[tuple[str, str]] = field(default_factory=list)

    @property
    def parked(self) -> bool:
        """True when the run handed a reserved decision back to a human rather than finishing."""
        return self.park_reason is not None

    @property
    def processed(self) -> int:
        """Units this run actually drove down a pipeline (excludes resume-skips)."""
        return (
            self.index_published + self.index_failed + self.filings_published + self.filings_failed
        )


# ── planning (pure and offline) ──────────────────────────────────────────────────────────────


def _index_template(register: SourceRegister) -> str:
    """The verified discovery URL template, read from the register (never hard-coded)."""
    source = next((s for s in register.sources if s.id == discovery.SOURCE_ID), None)
    if source is None:
        raise KeyError(f"source {discovery.SOURCE_ID!r} is not in the source register")
    return source.url_template


def _ddmmyyyy(value: date) -> str:
    """`DD-MM-YYYY`, the format the results-index endpoint's `from_date`/`to_date` take."""
    return f"{value:%d-%m-%Y}"


def _chunk_bounds(from_date: date, to_date: date, *, months: int) -> list[tuple[date, date]]:
    """Split `[from_date, to_date]` into inclusive windows of at most `months` months.

    Boundaries are computed in whole months from `from_date` so the same range always yields the
    same chunks (a stable plan is a resumable plan). The last chunk is clamped to `to_date`.
    """
    if from_date > to_date:
        raise ValueError(f"from_date {from_date} is after to_date {to_date}")
    if months < 1:
        raise ValueError(f"chunk months must be >= 1, got {months}")
    bounds: list[tuple[date, date]] = []
    start = from_date
    while start <= to_date:
        total = (start.year * 12 + (start.month - 1)) + months
        year, month = divmod(total, 12)
        boundary = date(year, month + 1, 1)
        end = min(boundary - timedelta(days=1), to_date)
        bounds.append((start, end))
        start = boundary
    return bounds


def build_index_units(
    from_date: date,
    to_date: date,
    *,
    register: SourceRegister,
    chunk_months: int = DEFAULT_CHUNK_MONTHS,
    periods: Sequence[Period] = (Period.QUARTERLY, Period.ANNUAL),
    limit: int | None = None,
) -> list[IndexUnit]:
    """The discovery plan for a window: one index fetch per `(period, chunk)`.

    Pure and offline — this is what `--dry-run` prints and counts. Both periods are planned across
    the same date chunks (Quarterly and Annual return different filing sets). `limit` truncates the
    plan for a bounded sample run under B1's verify-then-go discipline.
    """
    template = _index_template(register)
    units: list[IndexUnit] = []
    for period in periods:
        for start, end in _chunk_bounds(from_date, to_date, months=chunk_months):
            url = (
                template.replace("period={Quarterly|Annual}", f"period={period.value}")
                .replace("from_date={DD-MM-YYYY}", f"from_date={_ddmmyyyy(start)}")
                .replace("to_date={DD-MM-YYYY}", f"to_date={_ddmmyyyy(end)}")
            )
            if "{" in url:  # every placeholder must have been filled
                raise ValueError(f"index template left a placeholder unfilled: {url!r}")
            units.append(
                IndexUnit(
                    period=period,
                    from_date=start,
                    to_date=end,
                    url=url,
                    filename=(
                        f"corporates-financial-results_{period.value}_"
                        f"{start:%Y%m%d}_{end:%Y%m%d}.json"
                    ),
                )
            )
    if limit is not None:
        if limit <= 0:
            raise ValueError(f"--limit must be positive, got {limit}")
        units = units[:limit]
    return units


def isins_in_price_window(
    calendar: TradingCalendar,
    from_date: date,
    to_date: date,
    *,
    data_root: Path | None = None,
) -> set[str]:
    """Every ISIN with a `prices_raw` row somewhere in the window — the names to backfill.

    Reads the L1 partitions the calendar says traded; a partition that was never written is a gap
    for D7 to explain, not an error here, so it is skipped. The result is the universe the ingest
    phase's filings are filtered against (invariant #2 — a name we have prices for).
    """
    isins: set[str] = set()
    for day in calendar.expected_data_dates(from_date, to_date):
        try:
            rows = read_prices_raw(day, data_root=data_root)
        except FileNotFoundError:
            continue
        for row in rows:
            isin = row.get("isin")
            if isinstance(isin, str) and isin:
                isins.add(isin)
    return isins


#: A filing made shortly after a rename may still carry the retired symbol (Pitti Engineering filed
#: as PITTILAM 27 days after the change; Bajaj Consumer as BAJAJCORP 17 days after). Four months
#: covers every such lag observed in the corpus and is still an order of magnitude shorter than the
#: shortest genuine reuse of a symbol by another company seen there (DTIL: 2,862 days).
RENAME_GRACE_DAYS: Final = 120


def symbols_accepted_on(
    windows: Iterable[SymbolWindow],
    on_date: date,
    *,
    isin: str,
    owner_on: Callable[[str], str | None],
) -> frozenset[str]:
    """The symbols an ISIN may legitimately state in a filing disseminated on `on_date`.

    What it does: from the ISIN's D2 symbol windows, accept a symbol that was in force on the
    date, one retired within `RENAME_GRACE_DAYS` before it (a filing prepared under the old name),
    or one whose window opens *after* it (the results index carries filings from before a company's
    NSE window opened — Arihant Foundations and Sicagen file for years before their listing dates).
    Then drop any symbol that `owner_on` says belonged to a *different* ISIN on that date: a symbol
    another company owns that day is that company's, whatever this ISIN's history says.

    What it never does: accept a symbol this ISIN retired long ago. That is the DTIL case — the
    document was another company's, and "ever traded under" let it through.
    """
    accepted: set[str] = set()
    for window in windows:
        if (
            window.covers(on_date)
            or window.valid_from > on_date
            or (
                window.valid_to is not None
                and (on_date - window.valid_to).days <= RENAME_GRACE_DAYS
            )
        ):
            accepted.add(window.symbol)
    for symbol in sorted(accepted):
        try:
            owner = owner_on(symbol)
        except Exception:
            owner = None
            ambiguous = True
        else:
            ambiguous = False
        if ambiguous or (owner is not None and owner != isin):
            accepted.discard(symbol)
    return frozenset(accepted)


def build_integrated_units(
    from_date: date,
    to_date: date,
    *,
    register: SourceRegister,
    page_size: int = integrated.DEFAULT_PAGE_SIZE,
    pages_per_month: int = integrated.DEFAULT_PAGES_PER_MONTH,
    limit: int | None = None,
) -> list[IndexUnit]:
    """The discovery plan over the integrated feed: every calendar month, `pages_per_month` pages.

    Pure and offline (`--dry-run` prints it). `limit` truncates the plan for a bounded sample run
    under B1's verify-then-go discipline. Each page is its own resumable unit.
    """
    pages = integrated.build_integrated_pages(
        from_date, to_date, register=register, page_size=page_size, pages_per_month=pages_per_month
    )
    units = [
        IndexUnit(
            period=Period.QUARTERLY,
            from_date=page.from_date,
            to_date=page.to_date,
            url=page.url,
            filename=page.filename,
            feed=IndexFeed.INTEGRATED,
            page=page.page,
        )
        for page in pages
    ]
    if limit is not None:
        if limit <= 0:
            raise ValueError(f"--limit must be positive, got {limit}")
        units = units[:limit]
    return units


def resolve_universe(master: IdentityMaster, price_isins: Iterable[str]) -> set[str]:
    """The price-window ISINs that are known securities in the D2 master (invariant #2).

    Intersecting with the master is the identity resolution the spec asks for: the target universe
    is names we both have prices for *and* can name a security_master row for, so a filing is only
    ever joined on a resolved ISIN, never a raw symbol. An ISIN in `prices_raw` but absent from the
    master is a D2 gap, not a backfill target, and is simply not in the universe.
    """
    known = master.securities
    return {isin for isin in price_isins if isin in known}


# ── the runner ───────────────────────────────────────────────────────────────────────────────


class FundamentalsBackfillRunner:
    """Drives discovery then per-filing ingest through `fetch → L0 → parse → write_pit`, resumably.

    What it does: for each index chunk, skips it if `sync_state` has it `PUBLISHED` (resume),
    otherwise fetches and parses it into `FilingIndexEntry`s; each entry whose ISIN is in the
    resolved universe becomes a filing unit driven the same way — skip-if-published, else fetch the
    XBRL, parse it into a `Filing`, `write_pit`, checkpoint. Commits after every unit so a kill
    loses at most the unit in flight. Entries out of universe or unresolved are counted and carried
    onto the report, never dropped. A 403 spike stops the whole run and parks it.
    What it assumes: its `Fetcher`, `L0Store` and `SyncStateStore` share one clock (B10), and
    `commit` durably persists the transaction — that commit is the checkpoint.
    What it never does: re-fetch a `PUBLISHED` unit, open a socket of its own, overwrite a stored
    fact (only `write_pit`, which is restatement-safe), or weaken the rate limit or the 403 hard
    stop to make progress.
    """

    def __init__(
        self,
        *,
        fetcher: Fetcher,
        l0: L0Store,
        sync: SyncStateStore,
        universe: set[str],
        commit: Callable[[], None],
        should_stop: Callable[[], bool] = lambda: False,
        data_root: Path | None = None,
        max_filings: int | None = None,
        symbol_history: Callable[[str, date], frozenset[str]] | None = None,
        rebuild_from_l0: bool = False,
        batched_writes: bool = False,
        resolve_isin: integrated.ResolveIsin | None = None,
        clock: Clock | None = None,
        bse_codes: Callable[[str], frozenset[str]] | None = None,
        isins_near: Callable[[str], frozenset[str]] | None = None,
        record_relabel: Callable[[q4_relabel.RelabelRecord], None] | None = None,
        rename_evidence: Callable[[str, date, str], parser.RenameProof | None] | None = None,
    ) -> None:
        if batched_writes and not rebuild_from_l0:
            raise ValueError(
                "batched_writes requires rebuild_from_l0: buffering trades per-filing checkpoint "
                "granularity for speed, and that trade is only sound when re-deriving a killed "
                "run's filings costs a local read and a parse. On a fetching run it would cost "
                "another chunk of NSE requests, which is the campaign's binding constraint"
            )
        self._fetcher = fetcher
        self._l0 = l0
        self._sync = sync
        self._universe = universe
        self._commit = commit
        #: Derive everything from payloads already in L0 and never open a socket. This is what
        #: makes a campaign portable: run the fetching wherever it is convenient, bring the L0 tree
        #: home, and rebuild L1 and the checkpoints locally with no network at all. It is opt-in
        #: rather than automatic because the announcements index is a *live* feed — silently reusing
        #: a stored index chunk would make a forward sync unable to see filings broadcast since it
        #: was fetched, which is precisely the trap the runbook warns about. Asking for it by name
        #: keeps "rebuild what I already have" and "go and look for more" distinguishable.
        self._rebuild_from_l0 = rebuild_from_l0
        #: (ISIN, filing date) → the symbols that ISIN may file under *on that date*, for the
        #: parser's identity cross-check. Injected rather than reached for, so a test needs no
        #: master and `main` supplies the real D2 one through `symbols_accepted_on`. Companies get
        #: renamed, and a filing states the symbol it had when filed: without the history every
        #: filing by a since-renamed company fails its cross-check. But the history must be read
        #: *as of the filing date*: Dhunseri Ventures traded as DTIL until 2010, and a 2024 filing
        #: that says DTIL is Dhunseri Tea & Industries — a different company — misattributed by
        #: the index. Accepting "any symbol ever" stored 65 of that company's filings under
        #: Dhunseri Ventures.
        self._symbol_history = symbol_history
        #: `(symbol, dissemination date) -> ISIN` for the integrated feed, whose records carry no
        #: ISIN. Injected like `symbol_history`; a plan that contains an integrated page without it
        #: cannot run, and says so rather than guessing an identity (invariant #2).
        self._resolve_isin = resolve_isin
        #: ISIN → the BSE scrip code(s) D2 holds for it (`exchange_listing`), for the parser's
        #: identity check: a document stamping the company's own BSE code beside its symbol, or
        #: stating it with a mistyped symbol, is recognised only against this. Injected like
        #: `symbol_history`; without it no BSE code vouches for anything and both stay refused.
        self._bse_codes = bse_codes
        #: A stated ISIN → every D2 ISIN within one character of it, for the owner's one-character
        #: ISIN typo rule (INDBANK, 2026-11-02). Without it no such typo is accepted.
        self._isins_near = isins_near
        #: Where a class-A filing's relabel is recorded (`fundamentals_relabel.recorder`), on the
        #: connection `commit` commits. Without it a relabel the check allows is still refused:
        #: a filing stored under a period its document did not state must carry its provenance.
        self._record_relabel = record_relabel
        #: `(ISIN, filing date, document symbol) -> RenameProof`, for a document symbol D2 holds
        #: no window of for the ISIN (`rename_evidence_of`): NSE's own bhavcopy of the filing's
        #: session must list it under exactly that ISIN (owner ruling D44, class F2). Every runner
        #: gets it, not just a re-queue — a rebuild from L0 must re-derive what a re-queue
        #: published (invariant #1). Without it no unrecorded rename is accepted.
        self._rename_evidence = rename_evidence
        #: Names a re-fetch (`capture_filename`). Only a run that may re-download needs one; a
        #: runner built without it fails the one unit that would have, loudly, rather than reuse.
        self._clock = clock
        #: `(filing date, filename)` of every document this run downloaded, so a second entry over
        #: the same document — or a re-fetch that came back broken again — never costs a second
        #: request in one run. One download per document per run is the retry cadence (D28).
        self._downloaded: set[tuple[date, str]] = set()
        #: `sync_state` keys this run drove down the pipeline (not resume-skipped) — so a one-time
        #: re-queue item a window re-read already retried tonight is not retried twice.
        self._attempted: set[tuple[str, date]] = set()
        #: Month directory → the stamped re-fetch names in it, listed once per run (`_captures`).
        self._stamped: dict[Path, set[str]] = {}
        self._should_stop = should_stop
        self._data_root = data_root
        #: A bounded-sample cap on how many in-universe filings the ingest phase *attempts* (B1's
        #: "verify + sample, then full go"): `None` runs the whole discovered set. It caps attempts,
        #: not the discovery phase, so the coverage report still reflects the true universe size.
        self._max_filings = max_filings
        self._filings_attempted = 0
        #: The write buffer, or `None` for the one-filing-at-a-time path. When it is set, a
        #: filing's facts and its whole `sync_state` transition are both deferred to `_flush`, so
        #: the checkpoint and the parquet file move together (see `_flush`).
        self._batch = PitFundamentalsBatch(data_root=data_root) if batched_writes else None
        self._buffered: list[_BufferedFiling] = []
        #: The `sync_state` keys currently in `_buffered`: the buffer's own answer to the
        #: resume question, which `sync_state` cannot give for an unflushed filing. See
        #: `_already_done`.
        self._buffered_keys: set[tuple[str, date]] = set()

    def run(self, index_units: Sequence[IndexUnit]) -> FundamentalsBackfillReport:
        """Process the discovery plan, then ingest each chunk's in-universe filings, resumably.

        Returns a `FundamentalsBackfillReport` whichever way the run ends. An individual unit's data
        failure is recorded in `sync_state` and counted so a long run survives one bad payload; only
        a 403 spike (a reserved-decision block) ends the whole run — it parks, and does not raise.
        """
        report = FundamentalsBackfillReport(index_requested=len(index_units))
        try:
            for index, unit in enumerate(index_units, start=1):
                if self._should_stop():
                    _LOG.warning(
                        "fundamentals_backfill.stopping",
                        processed=report.processed,
                        reason="stop requested (SIGINT)",
                    )
                    break
                entries = self._process_index(
                    unit, index=index, total=len(index_units), report=report
                )
                self._ingest_entries(entries, report=report)
                self._flush(report=report)
        except _ParkedError as parked:
            report.park_reason = parked.reason
            report.park_detail = parked.detail
        # Whatever is still buffered when the loop ends early — a SIGINT mid-chunk, or a park — is
        # work already fetched and parsed. Publish it rather than make the next run redo it. A
        # no-op unless this run is batching and has something pending.
        self._flush(report=report)
        _LOG.info(
            "fundamentals_backfill.done",
            index_requested=report.index_requested,
            index_published=report.index_published,
            filings_discovered=report.filings_discovered,
            filings_in_universe=report.filings_in_universe,
            filings_published=report.filings_published,
            filings_failed=report.filings_failed,
            facts_written=report.facts_written,
            covered_isins=len(report.covered_isins),
            parked=report.parked,
        )
        return report

    def ingest(self, entries: Sequence[FilingIndexEntry]) -> FundamentalsBackfillReport:
        """Ingest ``entries`` a caller already holds, with no index phase and so no index request.

        What it does: drives each in-universe entry exactly as `run` drives a chunk's entries —
        skip-if-published, else fetch the XBRL, parse, write, checkpoint — and flushes. A 403 spike
        parks the run, as in `run`.
        What it assumes: the caller read ``entries`` from stored index pages (L0) and set the
        universe to the ISINs it means to fetch.
        What it never does: fetch or checkpoint an index page.
        """
        report = FundamentalsBackfillReport(index_requested=0)
        report.filings_discovered = len(entries)
        try:
            self._ingest_entries(entries, report=report)
        except _ParkedError as parked:
            report.park_reason = parked.reason
            report.park_detail = parked.detail
        self._flush(report=report)
        return report

    def requeue(
        self,
        items: Sequence[RequeueItem],
        *,
        journal: Journal,
        report: FundamentalsBackfillReport,
    ) -> None:
        """Drive each one-time re-queue item once and journal what it ended as.

        What it does: per item, in order — a `PUBLISHED` filing is journaled and left alone; one
        this run already drove (a window re-read reached it tonight) is journaled with the state
        that left, not driven twice; otherwise its entry is re-read from the stored index page it
        names (no request) and, for `refetch`, driven through `_process_filing` exactly as a nightly
        retry would be — so an empty or truncated stored document is downloaded again beside the
        old one — or, for `record_evidence`, its 404 is re-recorded with the index's zero-byte
        statement and nothing is fetched.
        What it assumes: `run` has finished (or was not needed), on the same fetcher and leases;
        `journal` commits its row.
        A `reuse_only` item is driven only when its newest stored capture is a complete document —
        the case `_ref_for` reuses without a request; otherwise it is journaled `FAILED` with why,
        and nothing is fetched.
        What it never does: drive an item twice in one run, fetch an index page, fetch for a
        `reuse_only` item, ignore the deadline (`should_stop` is checked per item, and an
        unreached item has no row, so the next run owes it), or carry on past a 403 spike: the
        tripping item is journaled FAILED and the run parks.
        """
        pages: dict[str, tuple[FilingIndexEntry, ...]] = {}
        for item in items:
            if self._should_stop():
                _LOG.warning(
                    "fundamentals_backfill.requeue_stopping",
                    requeue_id=item.requeue_id,
                    remaining=len(items) - items.index(item),
                )
                return
            key = (item.state_source, item.filing_date)
            existing = self._sync.get(*key)
            if existing is not None and existing.state is SyncState.PUBLISHED:
                journal(item, RequeueOutcome.ALREADY_PUBLISHED, None)
                continue
            if key in self._attempted:
                journal(item, RequeueOutcome.ATTEMPTED_THIS_RUN, _row_detail(existing))
                continue
            entry, missing = self._requeue_entry(item, pages, report=report)
            if entry is None:
                journal(item, RequeueOutcome.NOT_IN_INDEX, missing)
                continue
            if item.action is RequeueAction.RECORD_EVIDENCE:
                outcome, detail = self._record_zero_byte_evidence(item, entry)
                journal(item, outcome, detail)
                continue
            url = entry.xbrl_url
            if url is None:
                journal(item, RequeueOutcome.NOT_IN_INDEX, "the index entry names no XBRL document")
                continue
            unit = FilingUnit(entry=entry, url=url, filename=url.rsplit("/", 1)[-1])
            if item.legacy and not item.reuse_only:  # the register refuses it; never fetch one
                journal(
                    item,
                    RequeueOutcome.FAILED,
                    "a legacy results-index item is re-parsed from L0 only (reuse_only); "
                    "nothing was fetched",
                )
                continue
            if item.reuse_only:
                unstored = self._not_reusable(unit)
                if unstored is not None:
                    journal(item, RequeueOutcome.FAILED, unstored)
                    continue
            try:
                self._process_filing(unit, report=report)
            except _ParkedError as parked:
                journal(item, RequeueOutcome.FAILED, parked.detail)
                report.park_reason = parked.reason
                report.park_detail = parked.detail
                return
            after = self._sync.get(*key)
            published = after is not None and after.state is SyncState.PUBLISHED
            journal(
                item,
                RequeueOutcome.PUBLISHED if published else RequeueOutcome.FAILED,
                None if published else _row_detail(after),
            )

    def _not_reusable(self, unit: FilingUnit) -> str | None:
        """Why `_ref_for` would have to request this filing's document, or None if it would not.

        None exactly when L0 holds a capture of the document and the newest one is complete — the
        branch of `_ref_for` that reuses it — so a `reuse_only` item that passes makes no request.
        """
        captures = self._captures(unit)
        if not captures:
            return (
                f"no stored capture of {unit.filename}; this re-queue is reuse_only and fetches "
                "nothing"
            )
        defect = parser.payload_defect(self._l0.get(captures[-1]))
        if defect is not None:
            return (
                f"the stored capture {captures[-1].key} is {defect}; this re-queue is reuse_only "
                "and fetches nothing"
            )
        return None

    def _requeue_entry(
        self,
        item: RequeueItem,
        pages: dict[str, tuple[FilingIndexEntry, ...]],
        *,
        report: FundamentalsBackfillReport,
    ) -> tuple[FilingIndexEntry | None, str | None]:
        """The item's entry, re-read from its stored index page; or None and why not.

        The page is an integrated-feed page, or — for a `reuse_only` item, which the register
        enforces — a legacy results-index chunk, read with that feed's own parser. No request
        either way: the page is read from L0 or the item is journaled `NOT_IN_INDEX`.
        """
        if item.index_key not in pages:
            source, day, filename = item.index_ref
            legacy = item.legacy_period
            unit = IndexUnit(
                period=Period.QUARTERLY if legacy is None else Period(legacy),
                from_date=day,
                to_date=day,
                url="",
                filename=filename,
                feed=IndexFeed.INTEGRATED if legacy is None else IndexFeed.RESULTS,
            )
            try:
                ref = self._l0.ref_for(source, day, filename)
                pages[item.index_key] = self._parse_index_payload(unit, ref, report=report)
            except (L0Error, FileNotFoundError, ParseError) as exc:
                pages[item.index_key] = ()
                _LOG.warning(
                    "fundamentals_backfill.requeue_index_unreadable",
                    index=item.index_key,
                    error=f"{type(exc).__name__}: {exc}",
                )
        found = [
            entry
            for entry in pages[item.index_key]
            if entry.filing_id == item.unit and entry.filing_date == item.filing_date
        ]
        if len(found) != 1:
            return None, (
                f"{len(found)} entries for {item.unit} on {item.filing_date} in {item.index_key}"
            )
        return found[0], None

    def _record_zero_byte_evidence(
        self, item: RequeueItem, entry: FilingIndexEntry
    ) -> tuple[RequeueOutcome, str]:
        """Re-record a 404 with the index's zero-byte statement — no request, no other change.

        Only when the index lists the XBRL file as zero bytes and the row is that very document's
        404, retryable, not already carrying the statement. The row goes `FAILED → PENDING →
        FAILED` (the runner's own `_fail` sequence, so `first_attempt_at` is kept and `attempts`
        counts the re-evaluation, as a re-read from L0 is counted) with the same message plus the
        statement. Anything else is left exactly as it is and journaled `NO_EVIDENCE`.
        """
        row = self._sync.get(item.state_source, item.filing_date)
        if not entry.xbrl_stated_empty:
            return RequeueOutcome.NO_EVIDENCE, (
                f"the index states the XBRL file as {entry.xbrl_file_size!r}, not zero bytes"
            )
        error = row.last_error if row is not None else None
        prefix = f"{FetchHTTPError.__name__}: {parser.SOURCE_ID}: {entry.xbrl_url} returned 404,"
        if row is None or row.state is not SyncState.FAILED or not row.retryable:
            return RequeueOutcome.NO_EVIDENCE, f"the row is not a retryable failure: {row!r:.200}"
        if error is None or not error.startswith(prefix):
            return RequeueOutcome.NO_EVIDENCE, f"the row's failure is not this 404: {error!r:.200}"
        evidence = zero_byte_evidence(entry)
        if error.endswith(evidence):
            return RequeueOutcome.NO_EVIDENCE, "the failure already carries the statement"
        self._rollback()
        self._sync.begin(item.state_source, item.filing_date)
        self._sync.mark_failed(item.state_source, item.filing_date, error + evidence)
        self._commit()
        _LOG.info(
            "fundamentals_backfill.zero_byte_evidence_recorded",
            unit=item.unit,
            date=item.filing_date.isoformat(),
            xbrl_file_size=entry.xbrl_file_size,
            state="FAILED",
        )
        return RequeueOutcome.EVIDENCE_RECORDED, error + evidence

    def _process_index(
        self,
        unit: IndexUnit,
        *,
        index: int,
        total: int,
        report: FundamentalsBackfillReport,
    ) -> tuple[FilingIndexEntry, ...]:
        """Fetch and parse one index chunk into its entries; resume-skip if already published.

        A published chunk is re-parsed from its L0 payload (no socket) so the ingest phase still has
        its entries to work through — resume must re-discover what a prior run discovered, not lose
        the filings a checkpointed chunk pointed at. Raises `_ParkedError` on a 403 spike.
        """
        existing = self._sync.get(unit.state_source, unit.logical_date)
        if existing is not None and existing.state is SyncState.PUBLISHED:
            report.index_skipped_published += 1
            _LOG.info(
                "fundamentals_backfill.index_skip_published",
                unit=unit.label,
                progress=f"{index}/{total}",
                state="PUBLISHED",
            )
            try:
                ref = self._l0.ref_for(unit.source_id, unit.logical_date, unit.filename)
                return self._parse_index_payload(unit, ref, report=report)
            except (L0Error, FileNotFoundError, ParseError) as exc:
                # The checkpoint says published but the payload is gone, unreadable, or fails its
                # checksum; surface it and move on rather than crash a resume of a decade-long run.
                # `L0Error` is listed because that is what the store actually raises — a missing
                # payload is `L0NotFoundError`, which is *not* a `FileNotFoundError`, so catching
                # only the builtin let a resume die on the one case this handler exists for.
                report.index_failed += 1
                report.failures.append((unit.label, f"index reparse failed: {exc}"))
                _LOG.warning(
                    "fundamentals_backfill.index_reparse_failed",
                    unit=unit.label,
                    error=f"{type(exc).__name__}: {exc}",
                )
                return ()

        _LOG.info(
            "fundamentals_backfill.index_start",
            unit=unit.label,
            progress=f"{index}/{total}",
            url=unit.url,
        )
        try:
            self._sync.begin(unit.state_source, unit.logical_date)
            ref = self._index_ref(unit)
            self._sync.mark_fetched(
                unit.state_source, unit.logical_date, checksum=ref.sha256, l0_path=ref.key
            )
            entries = self._parse_index_payload(unit, ref, report=report)
            self._sync.mark_validated(unit.state_source, unit.logical_date)
            self._sync.mark_normalized(unit.state_source, unit.logical_date)
            self._sync.mark_published(unit.state_source, unit.logical_date)
            self._commit()
            report.index_published += 1
            report.filings_discovered += len(entries)
            _LOG.info(
                "fundamentals_backfill.index_published",
                unit=unit.label,
                progress=f"{index}/{total}",
                entries=len(entries),
                state="PUBLISHED",
            )
            return entries
        except ForbiddenSpikeError as spike:
            self._park_on_spike(unit.label, unit.state_source, unit.logical_date, spike)
        except ParseError as exc:
            self._fail(
                unit.state_source,
                unit.logical_date,
                unit.label,
                f"index parse failed: {exc}",
                retryable=True,
                report=report,
                index=True,
            )
        except Exception as exc:  # fetch/DB — recorded, not swallowed; the run continues
            self._fail(
                unit.state_source,
                unit.logical_date,
                unit.label,
                f"{type(exc).__name__}: {exc}",
                retryable=True,
                report=report,
                index=True,
            )
        return ()

    def _parse_index_payload(
        self, unit: IndexUnit, ref: L0Ref, *, report: FundamentalsBackfillReport
    ) -> tuple[FilingIndexEntry, ...]:
        """One index payload → entries, by feed. Integrated pages resolve symbols through D2."""
        if unit.feed is IndexFeed.RESULTS:
            return discovery.parse_index_l0(self._l0, ref)
        if self._resolve_isin is None:
            raise ParseError(
                "an integrated-feed page needs a symbol resolver (the D2 master) and none was "
                "injected; a record's ISIN is never guessed (invariant #2)",
                filename=unit.filename,
            )
        parsed = integrated.parse_integrated_index(
            self._l0.get(ref), filename=ref.filename, resolve_isin=self._resolve_isin
        )
        report.index_unresolved_symbols += len(parsed.unresolved)
        report.unresolved_symbols.update(symbol for symbol, _ in parsed.unresolved)
        return parsed.entries

    def _ingest_entries(
        self, entries: Sequence[FilingIndexEntry], *, report: FundamentalsBackfillReport
    ) -> None:
        """Ingest every in-universe entry discovery found; a spike raises `_ParkedError`."""
        for entry in entries:
            if self._should_stop():
                break
            if entry.isin not in self._universe:
                report.skipped_out_of_universe += 1
                report.unresolved_isins.add(entry.isin)
                continue
            if not entry.is_actionable:
                # The feed lists the announcement but attaches no XBRL document; the register
                # forbids constructing the URL, so there is nothing to fetch. Counted, not dropped.
                report.skipped_no_document += 1
                _LOG.info(
                    "fundamentals_backfill.filing_no_document",
                    isin=entry.isin,
                    filing_id=entry.filing_id,
                    period_end=entry.period_end.isoformat(),
                    state="SKIPPED",
                )
                continue
            report.filings_in_universe += 1
            if self._max_filings is not None and self._filings_attempted >= self._max_filings:
                # Bounded sample reached: stop *attempting* fetches, but keep counting the universe
                # so the coverage report still names how much the full run has left to do.
                continue
            url = entry.xbrl_url
            if url is None:  # pragma: no cover - `entry.is_actionable` already guaranteed this
                continue
            unit = FilingUnit(entry=entry, url=url, filename=url.rsplit("/", 1)[-1])
            # Counted only if the unit got past its resume check and really went to the network. A
            # resume-skip opens no socket and is not a sample, and charging it to the cap makes a
            # bounded *re*-run useless: `--max-filings 25` over a window with 22 already published
            # would spend its whole budget re-confirming those and never reach the work left.
            if self._process_filing(unit, report=report):
                self._filings_attempted += 1

    def _symbols_for(self, isin: str, index_symbol: str, filing_date: date) -> frozenset[str]:
        """The symbols this ISIN may file under on `filing_date`, plus the one the index reports.

        The index symbol is always included: it is what the entry asserts, and a security the
        master has no window for (a very recent listing) must still be checkable against it. An
        `AmbiguousSymbolError`-style problem in the master is not this runner's to resolve — the
        fallback is the index symbol, and the parser then fails loudly if the document disagrees.
        """
        known = {index_symbol}
        if self._symbol_history is not None:
            known |= self._symbol_history(isin, filing_date)
        return frozenset(known)

    def _process_filing(self, unit: FilingUnit, *, report: FundamentalsBackfillReport) -> bool:
        """Drive one filing `fetch → L0 → parse → write`, or record why it could not be driven.

        Returns whether the unit was *attempted* — False when it resume-skipped, which is what lets
        the caller charge only real work to `--max-filings`. The filing lands in its `filing_date`
        partition (restatement-safe — a new record, never an overwrite), either published outright
        or buffered for the batch flush; `_publish_filing` and `_buffer_filing` are the two shapes,
        and they differ only in when the write and the checkpoint happen, never in what is written.
        A 403 spike raises `_ParkedError`; every other failure is caught, filed `FAILED`, committed
        and counted, and the *next* run retries it: only `PUBLISHED` is skipped, so a unit that
        failed, or one interrupted mid-flight, is picked up again without anyone editing
        `sync_state`.
        """
        done = self._already_done(unit)
        if done is not None:
            report.filings_skipped_published += 1
            report.covered_isins.add(unit.entry.isin)
            _LOG.info(
                "fundamentals_backfill.filing_skip_published",
                unit=unit.label,
                state=done,
            )
            return False

        _LOG.info("fundamentals_backfill.filing_start", unit=unit.label, url=unit.url)
        self._attempted.add((unit.state_source, unit.logical_date))
        try:
            batch = self._batch
            if batch is None:
                self._publish_filing(unit, report=report)
            else:
                self._buffer_filing(unit, batch=batch, report=report)
        except ForbiddenSpikeError as spike:
            self._park_on_spike(unit.label, unit.state_source, unit.logical_date, spike)
        except ParseError as exc:
            self._fail(
                unit.state_source,
                unit.logical_date,
                unit.label,
                f"parse failed: {exc}",
                retryable=True,
                report=report,
                index=False,
            )
        except Exception as exc:  # fetch/write/DB — recorded, not swallowed; the run continues
            message = f"{type(exc).__name__}: {exc}"
            if (
                isinstance(exc, FetchHTTPError)
                and exc.status_code == 404
                and unit.entry.xbrl_stated_empty
            ):
                message += zero_byte_evidence(unit.entry)
            self._fail(
                unit.state_source,
                unit.logical_date,
                unit.label,
                message,
                retryable=True,
                report=report,
                index=False,
            )
        return True

    def _already_done(self, unit: FilingUnit) -> str | None:
        """Why this filing needs no work — `"PUBLISHED"`, `"BUFFERED"`, or `None` to go and do it.

        The `sync_state` half is the resume check: a committed `PUBLISHED` row is never re-fetched.
        The buffer half exists because one index chunk really can name the same filing twice — the
        feed repeats an announcement verbatim, and measured over the L0 index payloads 15
        `(filing_id, filing_date)` keys repeat inside a single chunk. Unbatched, the second copy
        resume-skips because the first already committed `PUBLISHED`. Buffered, the first has no
        row yet, so the buffer itself has to answer; otherwise both copies reach the flush and the
        second `begin` lands on the row the first has just published — an illegal transition, not
        a no-op. Counted as a resume-skip either way, because that is what it is.
        """
        existing = self._sync.get(unit.state_source, unit.logical_date)
        if existing is not None and existing.state is SyncState.PUBLISHED:
            return "PUBLISHED"
        if (unit.state_source, unit.logical_date) in self._buffered_keys:
            return "BUFFERED"
        return None

    def _publish_filing(self, unit: FilingUnit, *, report: FundamentalsBackfillReport) -> None:
        """Fetch, parse, write and checkpoint one filing — the one-at-a-time path.

        Every `sync_state` transition is written as it happens and the commit after
        `mark_published` is the checkpoint, so a kill loses at most this filing. That granularity
        is what the daily-forward path is for and it is not traded away here.
        """
        self._sync.begin(unit.state_source, unit.logical_date)
        ref = self._ref_for(unit, report=report)
        self._sync.mark_fetched(
            unit.state_source, unit.logical_date, checksum=ref.sha256, l0_path=ref.key
        )
        filing, relabel = self._parse(unit, ref)
        self._sync.mark_validated(unit.state_source, unit.logical_date)
        write_pit(filing, data_root=self._data_root)
        self._sync.mark_normalized(unit.state_source, unit.logical_date)
        self._sync.mark_published(unit.state_source, unit.logical_date)
        if relabel is not None:
            assert self._record_relabel is not None  # `_relabelled` refuses without one
            self._record_relabel(relabel)
        self._commit()
        self._count_published(unit, filing, report=report)

    def _buffer_filing(
        self,
        unit: FilingUnit,
        *,
        batch: PitFundamentalsBatch,
        report: FundamentalsBackfillReport,
    ) -> None:
        """Fetch and parse one filing into the write buffer, touching `sync_state` not at all.

        Nothing is checkpointed here, deliberately. Any row written now would be committed by the
        *next* unit that commits — a failure two filings later runs `_fail`, which commits — and
        would then describe work no flush had done. Leaving the row absent until the flush keeps
        the rule the buffer has to keep: a row exists only once its facts are on disk, and a killed
        run simply re-derives this filing, which under `--rebuild-from-l0` costs a local read and a
        parse and no network at all.

        The conflict checks still run per filing, inside `batch.add` — a filing whose re-derivation
        contradicts a stored or already-buffered fact raises here and fails alone, exactly as it
        would have against `write_pit`.
        """
        # Whether this row will accept the sequence the flush is going to drive, asked here, where
        # a refusal fails one filing. Asked at the flush it would abort a whole batch instead. The
        # case that reaches this is a row an earlier park left non-retryable `FAILED`, and the
        # unbatched path meets it at its own `begin`, one filing wide, which is what this matches.
        existing = self._sync.get(unit.state_source, unit.logical_date)
        if existing is not None:
            existing.check_transition(SyncState.PENDING)
        ref = self._ref_for(unit, report=report)
        filing, relabel = self._parse(unit, ref)
        batch.add(filing)
        self._buffered.append(_BufferedFiling(unit=unit, ref=ref, filing=filing, relabel=relabel))
        self._buffered_keys.add((unit.state_source, unit.logical_date))
        _LOG.info(
            "fundamentals_backfill.filing_buffered",
            unit=unit.label,
            facts=len(filing.facts),
            pending=len(self._buffered),
            state="VALIDATED",
        )
        if len(self._buffered) >= MAX_BUFFERED_FILINGS:
            self._flush(report=report)

    def _flush(self, *, report: FundamentalsBackfillReport) -> None:
        """Write every buffered partition, then checkpoint the filings that went into them.

        The order is the whole point, and it is what makes buffering safe to trade against the
        per-unit checkpoint. `batch.flush()` returns only once every touched partition is on disk;
        only then does any row reach `PUBLISHED`, and the single commit that follows is this
        batch's checkpoint. So there is no moment at which a committed row claims `PUBLISHED` for a
        filing whose facts are still in memory — the failure this replaces the per-filing commit
        with is the one `write_pit`-then-commit has always had, only wider: a kill between the
        parquet write and the commit leaves L1 ahead of the checkpoint, and the next run re-derives
        those filings into a merge that is idempotent because L0 is immutable.

        A flush that raises is not caught. Its only remaining causes are I/O — the values were
        already checked filing by filing on the way into the buffer — and an L1 store that cannot
        be written is not a condition to carry on through.
        """
        batch = self._batch
        if batch is None or not self._buffered:
            return
        partitions = batch.flush()
        for pending in self._buffered:
            state_source, logical_date = pending.unit.state_source, pending.unit.logical_date
            self._sync.begin(state_source, logical_date)
            self._sync.mark_fetched(
                state_source, logical_date, checksum=pending.ref.sha256, l0_path=pending.ref.key
            )
            self._sync.mark_validated(state_source, logical_date)
            self._sync.mark_normalized(state_source, logical_date)
            self._sync.mark_published(state_source, logical_date)
            if pending.relabel is not None:
                assert self._record_relabel is not None  # `_relabelled` refuses without one
                self._record_relabel(pending.relabel)
        self._commit()
        for pending in self._buffered:
            self._count_published(pending.unit, pending.filing, report=report)
        _LOG.info(
            "fundamentals_backfill.batch_flushed",
            partitions=len(partitions),
            filings=len(self._buffered),
            state="PUBLISHED",
        )
        self._buffered.clear()
        self._buffered_keys.clear()

    def _parse(
        self, unit: FilingUnit, ref: L0Ref
    ) -> tuple[Filing, q4_relabel.RelabelRecord | None]:
        """One L0 payload into a `Filing`, cross-checked against the ISIN's identity in D2.

        A six-month filing is then held against the quarters the same company had already
        published inside it (`half_year.single_quarter_reason`), and refused — a `ParseError`, so
        filed `FAILED` like any other refusal — when it is one quarter's figures under a half-year
        label. A class-A document (`q4_relabel`) is stored as the asked quarter only when the
        owner's check passes, and comes back with the provenance record it must be stored with.
        """
        isin = unit.entry.isin
        try:
            filing = parser.parse(
                self._l0.get(ref),
                entry=unit.entry,
                known_symbols=self._symbols_for(isin, unit.entry.symbol, unit.entry.filing_date),
                bse_codes=None if self._bse_codes is None else self._bse_codes(isin),
                isins_near=self._isins_near,
                rename_evidence=(
                    None
                    if self._rename_evidence is None
                    else partial(self._rename_evidence, isin, unit.entry.filing_date)
                ),
                l0_key=ref.key,
                filename=unit.filename,
            )
        except q4_relabel.LabelledHalfYearError as labelled:
            return self._relabelled(unit, labelled)
        if half_year.is_half_year(filing):
            reason = half_year.single_quarter_reason(
                filing, self._published_facts(filing, first=filing.period_start)
            )
            if reason is not None:
                raise ParseError(reason, filename=unit.filename)
        return filing, None

    def _relabelled(
        self, unit: FilingUnit, labelled: q4_relabel.LabelledHalfYearError
    ) -> tuple[Filing, q4_relabel.RelabelRecord]:
        """The class-A candidate as the asked quarter, if the owner's check allows it; else refused.

        The check reads the ISIN's quarters filed from the cumulative column's start up to this
        filing's own date — L1 plus this run's unflushed buffer — and nothing later (invariant #7).
        A refusal is a `ParseError` naming the original refusal and the check that failed.
        """
        candidate = labelled.candidate
        verdict = q4_relabel.check(
            candidate,
            self._published_facts(candidate.filing, first=candidate.cumulative_start),
        )
        if not verdict.passed:
            raise ParseError(f"{labelled.reason}; {verdict.reason}", filename=unit.filename)
        if self._record_relabel is None:
            raise ParseError(
                f"{labelled.reason}; {verdict.reason}, but this run has no provenance record to "
                "store the relabel with, so it is refused",
                filename=unit.filename,
            )
        filing = candidate.filing
        _LOG.info(
            "fundamentals_backfill.filing_relabelled",
            source=filing.source,
            unit=unit.label,
            isin=filing.isin,
            nature=filing.nature.value,
            stated=f"{candidate.stated_start.isoformat()}..{candidate.stated_end.isoformat()}",
            stored=f"{filing.period_start}..{filing.period_end.isoformat()}",
            rule=q4_relabel.RULE,
            reason=verdict.reason,
            state="VALIDATED",
        )
        assert filing.period_start is not None
        return filing, q4_relabel.RelabelRecord(
            source=filing.source,
            unit=unit.entry.filing_id,
            logical_date=unit.logical_date,
            filing_id=filing.filing_id,
            isin=filing.isin,
            nature=filing.nature.value,
            stated_start=candidate.stated_start,
            stated_end=candidate.stated_end,
            stored_start=filing.period_start,
            stored_end=filing.period_end,
            rule=q4_relabel.RULE,
            check_result=verdict.result,
            l0_key=filing.l0_key,
        )

    def _published_facts(self, filing: Filing, *, first: date | None) -> list[FundamentalFact]:
        """The ISIN's facts filed between `first` (or the period end) and the filing's own date.

        Read from L1 — only those partitions, only that ISIN — plus whatever this run has parsed
        into its write buffer and not yet flushed, so a batched rebuild sees the quarters it has
        just re-derived. Nothing filed after this filing is read (invariant #7).
        """
        first = first or filing.period_end
        facts = list(
            read_filed_between(
                first, filing.filing_date, isin=filing.isin, data_root=self._data_root
            )
        )
        facts.extend(
            fact
            for pending in self._buffered
            if pending.filing.isin == filing.isin
            and pending.filing.filing_date <= filing.filing_date
            for fact in pending.filing.facts
        )
        return facts

    def _count_published(
        self, unit: FilingUnit, filing: Filing, *, report: FundamentalsBackfillReport
    ) -> None:
        """Charge one filing to the report — only ever once its facts are durably on disk.

        Called from the commit side of both paths rather than from the parse, so
        `filings_published` counts filings that really are published. A buffered filing is not one.
        """
        report.filings_published += 1
        report.facts_written += len(filing.facts)
        report.covered_isins.add(filing.isin)
        concepts = {fact.concept for fact in filing.company_facts()}
        if "paid_up_equity_capital" in concepts and SHARES_OUTSTANDING not in concepts:
            report.derivations_refused += 1
        _LOG.info(
            "fundamentals_backfill.filing_published",
            unit=unit.label,
            facts=len(filing.facts),
            state="PUBLISHED",
        )

    def _index_ref(self, unit: IndexUnit) -> L0Ref:
        """This index chunk's L0 payload — fetched normally, or read back in rebuild mode.

        Unlike a filing, an index chunk is *not* reused opportunistically. The feed is live, and a
        chunk's stored payload is a snapshot of what had been broadcast when it was fetched; reusing
        it by default would make a forward sync structurally blind to anything filed since. So the
        reuse happens only when the caller asked for a rebuild, where "do not go to the network" is
        the whole point.
        """
        if not self._rebuild_from_l0:
            return self._fetcher.fetch(
                unit.source_id, unit.url, unit.logical_date, filename=unit.filename
            )
        try:
            return self._l0.ref_for(unit.source_id, unit.logical_date, unit.filename)
        except (L0Error, FileNotFoundError):
            raise MissingPayloadError(
                f"{unit.label}: no L0 payload for {unit.filename} and --rebuild-from-l0 forbids "
                "fetching; the lake this was rebuilt from is incomplete"
            ) from None

    def _ref_for(self, unit: FilingUnit, *, report: FundamentalsBackfillReport) -> L0Ref:
        """This filing's L0 payload — reused if it is already in the lake, fetched if not.

        One document is named by more than one index entry: a December-year-end company's is linked
        by both its Quarterly and its Annual record, and refilings share a URL. Over the whole
        ten-year index, 101,446 actionable entries resolve to 80,597 distinct
        `(filing_date, filename)` payloads — so fetching per entry re-requests bytes L0 already
        holds 20,849 times, a fifth of the campaign and about seventeen hours of its wall-clock.
        `L0Store.put` did notice (it logs `state=DUPLICATE`), but only after the request had been
        made.

        The parse still runs per entry — the entry is what selects the results column, so two
        entries over one document legitimately yield two different filings. This skips the
        *download*, not the work. L0 is immutable and checksummed, and `L0Store.get` re-verifies
        the digest on the way out, so a reused payload is the same bytes a fetch would have
        returned; anything unreadable raises and the unit fails loudly rather than parsing stale
        data.

        **Except a payload the archive did not finish sending.** NSE sometimes answers 200 with an
        empty body or one cut off mid-document. Reusing that would retry the parse of the same
        broken bytes every night and never heal, so a stored capture that is empty or truncated
        (`parser.payload_defect`) is downloaded again — once per run — and the new bytes are
        stored *beside* the old ones under `capture_filename`, never over them (invariant #1). The
        newest capture is the one used, by the retry and by a later rebuild alike. A complete
        document is never re-fetched, whatever the parser later thinks of it, and a rebuild never
        fetches at all.
        """
        captures = self._captures(unit)
        if not captures:
            if self._rebuild_from_l0:
                raise MissingPayloadError(
                    f"{unit.label}: no L0 payload for {unit.filename} and --rebuild-from-l0 "
                    "forbids fetching; the lake this was rebuilt from is incomplete"
                )
            return self._download(unit, unit.filename)
        ref = captures[-1]
        document = (unit.logical_date, unit.filename)
        if not self._rebuild_from_l0 and document not in self._downloaded:
            defect = parser.payload_defect(self._l0.get(ref))
            if defect is not None:
                if self._clock is None:
                    raise MissingPayloadError(
                        f"{unit.label}: the stored payload {ref.key} is {defect} and this runner "
                        "has no clock to name a re-fetch by; build it with one"
                    )
                fresh = self._download(unit, capture_filename(unit.filename, self._clock.now()))
                report.filings_refetched += 1
                _LOG.info(
                    "fundamentals_backfill.filing_refetched",
                    unit=unit.label,
                    defect=defect,
                    previous_l0_key=ref.key,
                    previous_size_bytes=ref.size_bytes,
                    l0_key=fresh.key,
                    size_bytes=fresh.size_bytes,
                    state="FETCHED",
                )
                return fresh
        report.filings_l0_reused += 1
        _LOG.info(
            "fundamentals_backfill.filing_l0_reused",
            unit=unit.label,
            l0_key=ref.key,
            sha256=ref.sha256,
            state="FETCHED",
        )
        return ref

    def _download(self, unit: FilingUnit, filename: str) -> L0Ref:
        """Fetch the unit's document into L0 under `filename`; remembered for the run."""
        self._downloaded.add((unit.logical_date, unit.filename))
        ref = self._fetcher.fetch(parser.SOURCE_ID, unit.url, unit.logical_date, filename=filename)
        listed = self._stamped.get(self._l0.path_of(ref).parent)
        if listed is not None and filename != unit.filename:
            listed.add(filename)
        return ref

    def _captures(self, unit: FilingUnit) -> list[L0Ref]:
        """Every stored capture of the unit's document, oldest first: the original, then re-fetches.

        A re-fetch is `capture_filename(filename, at)`; its stamp sorts in time order and the
        original (no stamp) is the oldest. Only exact `<stem>_at<YYYYMMDD>T<HHMMSS><ext>` siblings
        count, so no unrelated file in the month directory is mistaken for one. The directory's
        stamped names are listed once per run and kept current by `_download`: a rebuild touches
        tens of thousands of filings, and a listing per filing would make it quadratic.
        """
        source, day, filename = parser.SOURCE_ID, unit.logical_date, unit.filename
        payload = l0_path(source, day, filename, data_root=self._l0.data_root)
        found: list[tuple[str, L0Ref]] = []
        if payload.is_file():
            found.append(("", self._l0.ref_for(source, day, filename)))
        else:
            return []  # a re-fetch is only ever made beside an original
        directory = payload.parent
        if directory not in self._stamped:
            self._stamped[directory] = {
                entry.name for entry in directory.iterdir() if _STAMPED.fullmatch(entry.name)
            }
        stem, suffix = _split_name(filename)
        for name in self._stamped[directory]:
            if name.startswith(stem + _CAPTURE_STAMP) and name.endswith(suffix):
                stamp = name[len(stem) + len(_CAPTURE_STAMP) : len(name) - len(suffix)]
                if len(stamp) == 15 and stamp[8] == "T" and (stamp[:8] + stamp[9:]).isdigit():
                    ref = self._l0.ref_for(source, day, name)
                    if ref.logical_date == day:
                        found.append((stamp, ref))
        return [ref for _, ref in sorted(found, key=lambda pair: pair[0])]

    def _park_on_spike(
        self, label: str, state_source: str, logical_date: date, spike: ForbiddenSpikeError
    ) -> None:
        """Record the tripping unit `FAILED` (non-retryable), then raise `_ParkedError` for `run`.

        The fetcher has already alerted and will refuse this host for the life of the process; the
        run ends. Never lower the rate or rotate the agent (AGENTIC_CONTEXT §8).
        """
        self._rollback()
        try:
            self._sync.begin(state_source, logical_date)
            self._sync.mark_failed(state_source, logical_date, str(spike), retryable=False)
            self._commit()
        except Exception:  # the DB itself is unwell; the park still takes priority
            self._rollback()
        detail = (
            f"{ParkReason.FORBIDDEN_SPIKE.value}: a 403 spike hard-stopped the fetch at {label!r}. "
            f"The fetcher has refused this host for the life of the process; resuming requires a "
            f"human to clear the block, not a lower rate or a rotated agent (AGENTIC_CONTEXT §8). "
            f"Detail: {spike}"
        )
        _LOG.critical(
            "fundamentals_backfill.hard_stop",
            unit=label,
            park_reason=ParkReason.FORBIDDEN_SPIKE.value,
            error=str(spike),
            state="PARKED",
        )
        raise _ParkedError(ParkReason.FORBIDDEN_SPIKE, detail)

    def _fail(
        self,
        state_source: str,
        logical_date: date,
        label: str,
        message: str,
        *,
        retryable: bool,
        report: FundamentalsBackfillReport,
        index: bool,
    ) -> None:
        """Record one unit's failure in `sync_state`, commit it, and count it."""
        self._rollback()
        try:
            self._sync.begin(state_source, logical_date)
            self._sync.mark_failed(state_source, logical_date, message, retryable=retryable)
            self._commit()
        except Exception as exc:  # the DB itself is unwell; surface it rather than hide the run
            self._rollback()
            _LOG.error(
                "fundamentals_backfill.fail_record_failed",
                unit=label,
                error=f"{type(exc).__name__}: {exc}",
            )
        if index:
            report.index_failed += 1
        else:
            report.filings_failed += 1
        report.failures.append((label, message))
        _LOG.warning(
            "fundamentals_backfill.unit_failed",
            unit=label,
            retryable=retryable,
            error=message,
            state="FAILED",
        )

    def _rollback(self) -> None:
        """Best-effort rollback of the sync store's connection between units."""
        conn = getattr(self._sync, "_conn", None)
        rollback = getattr(conn, "rollback", None)
        if callable(rollback):
            rollback()


def _row_detail(row: SyncRecord | None) -> str | None:
    """A sync_state row as one journal line: its state, and its error when it failed."""
    if row is None:
        return "no sync_state row"
    if row.last_error is None:
        return str(row.state)
    return f"{row.state}: {row.last_error}"


class MissingPayloadError(Exception):
    """A rebuild-from-L0 run needed a payload the lake does not hold.

    Raised rather than fetched, because a rebuild that quietly reached for the network would
    produce a store nobody could reproduce from the archive they were handed.
    """


class _ParkedError(Exception):
    """Internal signal that a reserved-decision block ended the run; `run` catches it."""

    def __init__(self, reason: ParkReason, detail: str) -> None:
        super().__init__(detail)
        self.reason = reason
        self.detail = detail


# ── coverage report ────────────────────────────────────────────────────────────────────────────


def render_report(
    *,
    from_date: date,
    to_date: date,
    universe_size: int,
    report: FundamentalsBackfillReport,
) -> str:
    """The Markdown coverage report an operator reads after a run (`ops/gates/…`).

    States what the run covered and — the point of a coverage report — what it did *not*: the units
    that failed, the entries skipped as out of the price-window universe, the announcements that
    carried no XBRL document to fetch, the ISINs that did not resolve, and whether the run parked on
    a reserved-decision block.
    """
    lines = [
        "# M10.4 — Fundamentals backfill coverage",
        "",
        f"- Window: {from_date.isoformat()} .. {to_date.isoformat()}",
        f"- Universe (price-window ISINs resolved through D2): {universe_size}",
        f"- Index chunks planned: {report.index_requested}",
        f"- Index chunks published: {report.index_published}",
        f"- Index chunks resumed (already published): {report.index_skipped_published}",
        f"- Index chunks failed: {report.index_failed}",
        f"- Filings discovered (all entries): {report.filings_discovered}",
        f"- Filings in universe (fetched): {report.filings_in_universe}",
        f"- Filings published: {report.filings_published}",
        f"- Filings resumed (already published): {report.filings_skipped_published}",
        f"- Filings whose L0 payload was reused (no re-fetch): {report.filings_l0_reused}",
        f"- Filings whose stored document was empty or truncated and re-fetched beside it: "
        f"{report.filings_refetched}",
        f"- Filings failed: {report.filings_failed}",
        f"- Facts written: {report.facts_written}",
        f"- Share counts refused (filing's own EPS contradicts its paid-up capital): "
        f"{report.derivations_refused}",
        f"- ISINs covered: {len(report.covered_isins)}",
        f"- Entries skipped (ISIN not in universe): {report.skipped_out_of_universe}",
        f"- Entries skipped (no XBRL document in the feed): {report.skipped_no_document}",
        f"- Distinct unresolved/out-of-universe ISINs: {len(report.unresolved_isins)}",
        f"- Integrated-feed records whose symbol D2 could not resolve: "
        f"{report.index_unresolved_symbols} ({len(report.unresolved_symbols)} distinct symbols"
        f"{_named(report.unresolved_symbols)})",
    ]
    if report.parked:
        lines += [
            "",
            "## PARKED — reserved decision, run stopped",
            "",
            f"- Reason: `{report.park_reason.value if report.park_reason else 'UNKNOWN'}`",
            f"- Detail: {report.park_detail or '(none recorded)'}",
        ]
    if report.failures:
        lines += ["", "## Failures (recorded, non-fatal)", ""]
        lines += [f"- {label}: {message}" for label, message in report.failures[:50]]
    lines.append("")
    return "\n".join(lines)


# ── CLI ──────────────────────────────────────────────────────────────────────────────────────


def _install_sigint(state: dict[str, bool]) -> None:
    """Flip `state['stop']` on the first SIGINT so the runner stops after the current unit."""

    def handle(_signum: int, _frame: FrameType | None) -> None:
        if state["stop"]:
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            return
        state["stop"] = True
        print(
            "\nSIGINT received — finishing the current unit and stopping; "
            "press Ctrl-C again to force-quit.",
            file=sys.stderr,
        )

    signal.signal(signal.SIGINT, handle)


def _named(symbols: set[str], limit: int = 40) -> str:
    """`: A, B, C` for a report line, or nothing when there is nothing to name."""
    return f": {', '.join(sorted(symbols)[:limit])}" if symbols else ""


def try_resolve_unambiguous(master: IdentityMaster, symbol: str, on: date) -> str | None:
    """`master.try_resolve`, with an ambiguous symbol read as unresolved rather than an identity.

    What it does: the integrated feed's `resolve_isin` — a record whose symbol maps to two ISINs on
    its dissemination date is counted and named as unresolved by the runner (invariant #2).
    What it never does: swallow anything but `AmbiguousSymbolError`; a broken master raises.
    """
    try:
        return master.try_resolve(symbol, on)
    except AmbiguousSymbolError:
        return None


def bse_codes_of(master: IdentityMaster, isin: str) -> frozenset[str]:
    """The BSE scrip code D2 holds for `isin` (`exchange_listing`), as the parser's `bse_codes`.

    What it does: the runner's `bse_codes` — empty when the ISIN has no BSE listing or no code.
    What it never does: guess a code from a symbol, or reach the network.
    """
    listing = master.listing(isin, Exchange.BSE)
    code = None if listing is None else listing.security_code
    return frozenset() if code is None or not code.strip() else frozenset({code.strip()})


def isins_near_of(master: IdentityMaster) -> Callable[[str], frozenset[str]]:
    """The runner's `isins_near`: D2's ISINs within one character of a stated ISIN (itself too).

    What it does: indexes the master's ISINs once, then answers each question by trying every
    one-character variant of the stated ISIN against that set.
    What it never does: reach the network, or answer for an ISIN of another length.
    """
    known = frozenset(master.securities)
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

    def near(stated: str) -> frozenset[str]:
        stated = stated.strip().upper()
        found = {stated} & known
        for index, current in enumerate(stated):
            for character in alphabet:
                if character != current:
                    variant = f"{stated[:index]}{character}{stated[index + 1 :]}"
                    if variant in known:
                        found.add(variant)
        return frozenset(found)

    return near


#: How far back from a filing date the session that vouches for a rename is looked for. NSE's
#: longest closure in the calendar is a long weekend plus a holiday or two; ten days is ample, and
#: a filing date with no session inside it has no statement to offer (refused, not widened).
SESSION_LOOKBACK_DAYS: Final = 10


def session_loader(
    l0: L0Store, *, data_root: Path | None = None
) -> Callable[[date], SessionIdentity | None]:
    """The NSE session statement for a date, from L1 `prices_raw` or the L0 legacy bhavcopy.

    `pr_bundle_l1.load_session_identity` — the D2 session-statement reader the price-band and CA
    builds already use — bound to this lake. `None` when the lake holds no bhavcopy of the date.
    """
    return lambda session: load_session_identity(session, l0=l0, data_root=data_root)


def rename_evidence_of(
    master: IdentityMaster,
    calendar: TradingCalendar,
    load_session: Callable[[date], SessionIdentity | None],
) -> Callable[[str, date, str], parser.RenameProof | None]:
    """The runner's `rename_evidence`: is a document symbol D2 does not place this ISIN's that day?

    What it does (owner ruling D44, 2026-11-16, class F2): for `(isin, filing_date, symbol)`,
    returns `None` when D2 holds any window of `symbol` for `isin` — D2's history then decides on
    its own (`symbols_accepted_on`), which is what keeps DTIL under Dhunseri Ventures refused
    (D37). Otherwise it reads NSE's own bhavcopy of the last session on or before the filing date
    (`SessionIdentity`; both bhavcopy eras print the ISIN on every row) and proves the rename only
    when every NSE row of `symbol` that session, in any series, names `isin` and nothing else, and
    D2 does not place `symbol` under another ISIN that day.
    What it assumes: `load_session` returns the session's NSE statement or `None`. Each session is
    read once (cached); a read that raises is cached as unreadable.
    What it never does: accept on error, on a missing session, on an ambiguous one, or on any other
    session's file; join on the symbol (the ISIN still comes from the index entry, invariant #2);
    or reach the network.
    """
    sessions: dict[date, SessionIdentity | str | None] = {}

    def statement(day: date) -> SessionIdentity | str | None:
        if day not in sessions:
            try:
                sessions[day] = load_session(day)
            except Exception as exc:  # fail closed: an unreadable session vouches for nothing
                sessions[day] = f"{type(exc).__name__}: {exc}"
                _LOG.warning(
                    "fundamentals_backfill.session_statement_unreadable",
                    source="nse_bhavcopy",
                    date=day.isoformat(),
                    error=sessions[day],
                    state="FAILED",
                )
        return sessions[day]

    def evidence(isin: str, filing_date: date, symbol: str) -> parser.RenameProof | None:
        clean = symbol.strip().upper()
        if any(window.symbol.strip().upper() == clean for window in master.windows_for(isin)):
            return None
        no_window = f"D2 holds no window of {clean} for {isin}"
        try:
            days = calendar.expected_data_dates(
                filing_date - timedelta(days=SESSION_LOOKBACK_DAYS), filing_date
            )
        except CalendarCoverageError as exc:
            return parser.RenameProof(
                False,
                f"{no_window} and the trading calendar cannot say which session to read ({exc})",
            )
        if not days:
            return parser.RenameProof(
                False,
                f"{no_window} and NSE held no session in the {SESSION_LOOKBACK_DAYS} days to "
                f"{filing_date.isoformat()}",
            )
        session = days[-1]
        stated = statement(session)
        if stated is None or isinstance(stated, str):
            why = "is not stored" if stated is None else f"could not be read ({stated})"
            return parser.RenameProof(
                False, f"{no_window} and NSE's bhavcopy of {session.isoformat()} {why}", session
            )
        isins = stated.stated_for_symbol(clean, session, exchange=Exchange.NSE)
        if isins != frozenset({isin}):
            if not isins:
                found = f"does not list {clean}"
            elif isin in isins:
                found = f"lists {clean} under more than one ISIN ({', '.join(sorted(isins))})"
            else:
                found = f"lists {clean} under {', '.join(sorted(isins))}, not {isin}"
            return parser.RenameProof(
                False, f"{no_window} and NSE's bhavcopy of {session.isoformat()} {found}", session
            )
        try:
            owner = master.try_resolve(clean, session)
        except AmbiguousSymbolError:
            owner = "an ambiguous ISIN"
        if owner is not None and owner != isin:
            return parser.RenameProof(
                False,
                f"NSE's bhavcopy of {session.isoformat()} lists {clean} under {isin}, but D2 "
                f"places {clean} under {owner} that day",
                session,
            )
        return parser.RenameProof(
            True,
            f"{no_window}; NSE's bhavcopy of {session.isoformat()} lists {clean} under {isin} "
            "and no other ISIN",
            session,
        )

    return evidence


def _print_plan(plan: Sequence[IndexUnit]) -> None:
    """Print the dry-run discovery plan: one line per index chunk, then the count. No socket."""
    for unit in plan:
        print(f"{unit.label}\t{unit.source_id}\t{unit.url}")
    print(
        f"\n{len(plan)} index chunks planned (no fetch performed); "
        "the per-filing ingest count is only known once the index is fetched"
    )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for the fundamentals backfill runner.

    `--dry-run` prints and counts the discovery plan without a socket or a database. Without it, the
    runner fetches: it reads the price-window ISINs from L1, resolves them through the D2 master,
    drives the discovery plan, and ingests each chunk's in-universe filings. Exit code is 0 on a
    clean or gracefully stopped run, 3 when the run parked on a 403 spike, and 4 when another
    driver holds one of the hosts' leases, so an orchestrator
    can tell "done" from "needs a human".
    """
    ap = argparse.ArgumentParser(prog="fundamentals-backfill", description=__doc__)
    ap.add_argument("--from", dest="from_date", required=True, type=date.fromisoformat)
    ap.add_argument("--to", dest="to_date", required=True, type=date.fromisoformat)
    ap.add_argument("--dry-run", action="store_true", help="print the plan and count, no fetch")
    ap.add_argument("--limit", type=int, default=None, help="bounded sample of the index plan")
    ap.add_argument(
        "--max-filings",
        type=int,
        default=None,
        help="cap the per-filing ingest at this many attempts (B1 verify+sample of the bulk half)",
    )
    ap.add_argument(
        "--rebuild-from-l0",
        action="store_true",
        help=(
            "derive L1 and the checkpoints from payloads already in L0 and never fetch, "
            "buffering the L1 writes per partition rather than rewriting one per filing; "
            "use after moving an L0 tree between machines"
        ),
    )
    ap.add_argument("--chunk-months", type=int, default=DEFAULT_CHUNK_MONTHS)
    ap.add_argument(
        "--feed",
        choices=[feed.value for feed in IndexFeed],
        default=IndexFeed.RESULTS.value,
        help=(
            "which NSE index to discover filings from: `results` (corporates-financial-results, "
            "periods up to Dec-2024) or `integrated` (Integrated Filing (Financials), periods from "
            "Mar-2025 on; paged by calendar month)"
        ),
    )
    ap.add_argument(
        "--report",
        type=Path,
        # Deliberately *not* a path under `ops/gates/`. This used to default to the M10.4 gate
        # document, which is hand-written and committed — so any run that did not pass `--report`
        # silently replaced a build record with a coverage dump, and the campaign only escaped it
        # because its driver always passed the flag. A generated file defaults somewhere generated
        # files live; `ops/reports/` is gitignored for exactly this reason.
        default=Path("ops/reports/fundamentals-backfill-latest.md"),
        help="where to write the coverage report (overwritten on every run)",
    )
    args = ap.parse_args(argv)

    settings = get_settings()
    clock: Clock = SystemClock()
    calendar = trading_calendar()
    register = load_register()

    try:
        return _run_live(
            from_date=args.from_date,
            to_date=args.to_date,
            limit=args.limit,
            max_filings=args.max_filings,
            chunk_months=args.chunk_months,
            dry_run=args.dry_run,
            report_path=args.report,
            rebuild_from_l0=args.rebuild_from_l0,
            feed=IndexFeed(args.feed),
            settings=settings,
            clock=clock,
            calendar=calendar,
            register=register,
        )
    except HostBusyError as busy:
        print(f"fundamentals backfill refused to start: {busy}", file=sys.stderr)
        return 4


def _run_live(
    *,
    from_date: date,
    to_date: date,
    limit: int | None,
    max_filings: int | None,
    chunk_months: int,
    dry_run: bool,
    report_path: Path,
    rebuild_from_l0: bool,
    feed: IndexFeed = IndexFeed.RESULTS,
    settings: Settings,
    clock: Clock,
    calendar: TradingCalendar,
    register: SourceRegister,
) -> int:
    """Build the real wiring and run the plan; split from `main` so `main` is only arg parsing."""
    try:
        if feed is IndexFeed.INTEGRATED:
            plan = build_integrated_units(from_date, to_date, register=register, limit=limit)
        else:
            plan = build_index_units(
                from_date, to_date, register=register, chunk_months=chunk_months, limit=limit
            )
    except ValueError as exc:
        print(f"cannot plan fundamentals backfill: {exc}", file=sys.stderr)
        return 2

    if dry_run:
        _print_plan(plan)
        return 0

    with connection(settings) as conn, ExitStack() as stack:
        master = IdentityStore(conn, clock=clock).load_master()
        try:
            price_isins = isins_in_price_window(
                calendar, from_date, to_date, data_root=settings.data_root
            )
        except CalendarCoverageError as exc:
            print(f"cannot plan fundamentals backfill: {exc}", file=sys.stderr)
            return 2
        universe = resolve_universe(master, price_isins)

        stop_state = {"stop": False}
        _install_sigint(stop_state)
        # A fetching run holds both hosts' request budgets for its lifetime, so it cannot run
        # beside another driver on either (lease.py, audit finding N7). A rebuild makes no request
        # and takes no lease — it must be runnable while a campaign holds the hosts.
        fetcher = (
            build_fetcher(clock=clock, settings=settings, register=register)
            if rebuild_from_l0
            else stack.enter_context(
                leased_fetcher(
                    LEASED_HOSTS,
                    clock=clock,
                    command="dataplatform.ingest.fundamentals_backfill",
                    settings=settings,
                    register=register,
                )
            )
        )
        l0 = L0Store(clock=clock, data_root=settings.data_root)
        sync = SyncStateStore(conn, clock=clock, calendar=calendar)
        runner = FundamentalsBackfillRunner(
            fetcher=fetcher,
            l0=l0,
            sync=sync,
            universe=universe,
            commit=conn.commit,
            should_stop=lambda: stop_state["stop"],
            data_root=settings.data_root,
            max_filings=max_filings,
            symbol_history=lambda isin, on: symbols_accepted_on(
                master.windows_for(isin),
                on,
                isin=isin,
                owner_on=lambda symbol: master.try_resolve(symbol, on),
            ),
            resolve_isin=lambda symbol, on: try_resolve_unambiguous(master, symbol, on),
            bse_codes=lambda isin: bse_codes_of(master, isin),
            isins_near=isins_near_of(master),
            record_relabel=relabel_recorder(conn, clock),
            rename_evidence=rename_evidence_of(
                master, calendar, session_loader(l0, data_root=settings.data_root)
            ),
            rebuild_from_l0=rebuild_from_l0,
            # A rebuild is the only run that batches its writes. It is the run whose whole shape is
            # "throw the store away and redo it from L0", so the coarser checkpoint costs a local
            # re-parse and nothing else; the daily-forward path keeps its per-filing commit.
            batched_writes=rebuild_from_l0,
            clock=clock,
        )
        report = runner.run(plan)

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        render_report(
            from_date=from_date, to_date=to_date, universe_size=len(universe), report=report
        ),
        encoding="utf-8",
    )

    summary = (
        f"fundamentals backfill: {report.index_published} index chunks, "
        f"{report.filings_published} filings published "
        f"({report.filings_skipped_published} resumed, {report.filings_failed} failed), "
        f"{report.facts_written} facts over {len(report.covered_isins)} ISINs"
    )
    if report.parked:
        summary += f" — PARKED ({report.park_reason.value if report.park_reason else 'UNKNOWN'})"
    print(summary)
    if report.park_detail:
        print(report.park_detail, file=sys.stderr)
    return 3 if report.parked else 0


if __name__ == "__main__":
    sys.exit(main())
