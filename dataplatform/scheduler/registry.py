"""The job registry — the complete list of what the scheduler is allowed to run.

A `Job` is a name, a cron expression, a function, and a time budget. Nothing else: the runner owns
locking, logging and recording, so a job body is only the work itself and can be tested without a
scheduler anywhere near it.

Two properties are deliberate. First, **the registry is explicit** — a job exists because it is
constructed here and handed to a `JobRegistry`, never because a decorator ran on an import that
happened to be reached. A scheduler whose contents depend on import order is a scheduler nobody can
audit. Second, **a job is validated at construction**: the name shape and the cron expression are
checked the moment the object exists, so a typo in a schedule fails at import — in `make check` —
rather than at 18:30 on a trading day when the job silently never fires.

Jobs take a `JobContext` rather than no arguments, because a job needs the clock and the settings
and must not go and get them itself (B10, invariant #11).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from apscheduler.triggers.combining import OrTrigger
from apscheduler.triggers.cron import CronTrigger

from dataplatform.clock import IST, Clock
from dataplatform.config import Settings
from dataplatform.ingest.source_register import declined_sources
from dataplatform.logging import get_logger

__all__ = [
    "ANNOUNCEMENTS_CAPTURE",
    "BSE_CA_SWEEP",
    "CA_REFRESH",
    "CONSTITUENTS_SNAPSHOT",
    "DAILY_SNAPSHOT",
    "EOD_PIPELINE",
    "FAILURE_ALERTS",
    "FBIL_REFERENCE_RATES",
    "FUNDAMENTALS_FORWARD",
    "FUNDAMENTALS_HOST_REFETCH",
    "FUNDAMENTALS_LINEAGE_BACKFILL",
    "INDEX_CLOSE_EVENING",
    "INDEX_PRESS_REFRESH",
    "JOB_NAME",
    "L0_BACKUP",
    "L0_S3_SYNC",
    "L2_EXTEND",
    "M17_DRY_RUN",
    "M17_FUND_MANAGERS",
    "MACRO_RELEASE_CAPTURE",
    "NEWS_CAPTURE",
    "NSE_DAILY_CAPTURE",
    "ONE_SHOT_JOBS",
    "PAPER_SESSION",
    "POSTGRES_BACKUP",
    "SHAREHOLDING_POLL",
    "THIN_TRADING_LABEL",
    "TRI_EVENING",
    "TRI_REFRESH",
    "UNSCHEDULED",
    "Job",
    "JobContext",
    "JobFn",
    "JobNotRegisteredError",
    "JobRegistry",
    "announcements_capture",
    "bse_ca_sweep",
    "ca_refresh",
    "constituents_snapshot",
    "daily_snapshot",
    "default_registry",
    "eod_pipeline",
    "failure_alerts",
    "fbil_reference_rates",
    "fundamentals_forward",
    "fundamentals_host_refetch",
    "index_close_evening",
    "l0_backup",
    "l0_s3_sync",
    "l2_extend",
    "lag_budgets",
    "m17_fund_managers",
    "macro_release_capture",
    "news_capture",
    "nse_daily_capture",
    "ops_guardian",
    "paper_session",
    "postgres_backup",
    "shareholding_poll",
    "thin_trading_label",
    "tri_evening",
    "tri_refresh",
]

#: Job names are lower snake_case and never start with an underscore, which is what keeps them
#: disjoint from the scheduler's own internal ids (`runner.TICK_JOB_ID`).
JOB_NAME = re.compile(r"^[a-z][a-z0-9_]{2,63}$")

log = get_logger(__name__)


class JobNotRegisteredError(LookupError):
    """A job was asked for by a name the registry does not know."""


@dataclass(frozen=True, slots=True)
class JobContext:
    """Everything a job function is handed, and the only way it learns any of it.

    A job that wants the current date reads `context.clock`, and a job that wants the database
    reads `context.settings` — neither is fetched from module state, so a replay or a test can run
    the same function against a frozen clock and a scratch database without patching anything.
    """

    job_name: str
    run_id: UUID
    clock: Clock
    settings: Settings


#: What the scheduler calls. A job reports failure by raising; the runner catches it, records the
#: run FAILED and keeps the scheduler alive, so no job needs its own try/except to be safe.
JobFn = Callable[[JobContext], None]


@dataclass(frozen=True, slots=True)
class Job:
    """One scheduled unit of work, validated at construction.

    What it does: binds a callable to a cron schedule under a stable name, with a duration budget
    the runner reports against.
    What it assumes: `fn` is safe to run concurrently with *other* jobs — the runner's advisory
    lock only serialises a job against itself.
    What it never does: run anything. Constructing a `Job` has no side effect beyond validation.

    `covers` names the Source Register rows this job keeps current, and is what
    `test_scheduler_registry` holds against the register: a live source that no job covers and
    `UNSCHEDULED` does not explain fails the gate. `sync_sources` names the `sync_state` sources
    whose lag this job answers for, and `max_lag_sessions` how many sessions behind one may fall
    before `/status/sources` stops calling it healthy — the 2026-10-05 audit found the bhavcopy
    family 21 sessions behind and reported `healthy: true`, because health looked at failures and
    never at lag.
    """

    name: str
    cron: str
    fn: JobFn
    timeout: timedelta
    description: str = ""
    covers: tuple[str, ...] = ()
    sync_sources: tuple[str, ...] = ()
    max_lag_sessions: int = 1
    #: How late a missed fire may still start. `None` is the job's own budget (the default the
    #: runner has always used); a job that must be off its hosts by a fixed hour sets it shorter.
    misfire_grace: timedelta | None = None
    #: When this job was first deployed (the merge that registered it), tz-aware. A fire before
    #: this instant is one no scheduler could have run, so `scheduler.health` does not count it as
    #: due: a job merged after its last fire is NOT_YET_DUE until its first eligible fire, not
    #: NEVER_RAN. `None` (every job registered before this field) changes nothing.
    registered_at: datetime | None = None
    #: How many days before its fire's date the logical date a fire captures is: 0 for a job that
    #: lands its own day (the 18:30 EOD run lands D), 1 for one that lands the previous calendar
    #: day (`announcements_capture` at 00:30 lands D-1). The gap report's NOT_YET_DUE uses it to
    #: find the fire that covers a given date (`quality.gap_schedule`).
    logical_date_lag_days: int = 0
    #: The oldest a newest success may be before `scheduler.health` calls the job OVERDUE, however
    #: its fires went. `None` (the default) leaves health to the cron alone. Set for a job whose
    #: last success is itself the fact operators need, such as the weekly S3 mirror: "the mirror is
    #: more than eight days behind" stays true through a skipped fire, a lock collision or a
    #: scheduler that was down, all of which the per-fire check judges more leniently.
    max_success_age: timedelta | None = None

    def __post_init__(self) -> None:
        if not JOB_NAME.match(self.name):
            raise ValueError(
                f"job name {self.name!r} must be lower snake_case, 3-64 chars, and must not "
                "start with an underscore (that prefix is reserved for the scheduler's own "
                "internal jobs, such as the heartbeat tick)"
            )
        if self.timeout <= timedelta(0):
            raise ValueError(f"job {self.name!r} needs a positive timeout, got {self.timeout!r}")
        if self.max_lag_sessions < 0:
            raise ValueError(f"job {self.name!r} needs a non-negative max_lag_sessions")
        if self.misfire_grace is not None and self.misfire_grace <= timedelta(0):
            raise ValueError(f"job {self.name!r} needs a positive misfire_grace")
        if self.registered_at is not None and self.registered_at.tzinfo is None:
            raise ValueError(f"job {self.name!r} needs a tz-aware registered_at")
        if self.logical_date_lag_days < 0:
            raise ValueError(f"job {self.name!r} needs a non-negative logical_date_lag_days")
        if self.max_success_age is not None and self.max_success_age <= timedelta(0):
            raise ValueError(f"job {self.name!r} needs a positive max_success_age")
        self.trigger()  # validate the cron now, not on the morning it was supposed to fire

    @property
    def latest_start(self) -> timedelta:
        """How long after a fire the scheduler may still start it (APScheduler's misfire grace)."""
        return self.timeout if self.misfire_grace is None else self.misfire_grace

    def trigger(self, timezone: ZoneInfo | None = None) -> Any:
        """This job's cron expression as an APScheduler trigger, in `timezone`.

        `cron` is one 5-field crontab, or several joined by `;` when one expression cannot say the
        schedule (19:50, 20:50 and 21:30 share no minute), which fire as their union through
        `OrTrigger`. One job either way, so one lock, one health line and one run history.

        Raises `ValueError` naming the job when any expression is not a valid 5-field crontab —
        the whole reason this is called from `__post_init__`.
        """
        expressions = [part.strip() for part in self.cron.split(";")]
        try:
            triggers = [CronTrigger.from_crontab(part, timezone=timezone) for part in expressions]
        except ValueError as error:
            raise ValueError(
                f"job {self.name!r} has an invalid cron expression {self.cron!r}: {error}"
            ) from error
        return triggers[0] if len(triggers) == 1 else OrTrigger(triggers)


class JobRegistry:
    """The set of jobs one scheduler process may run, keyed by name.

    What it does: holds jobs, rejects a duplicate name, and fails loud on an unknown one.
    What it assumes: it is built once at startup and not mutated afterwards.
    What it never does: create a job implicitly. A name that is not in here cannot be run, which
    is the property that makes `run-once` safe to expose to an agent. Nor does it accept a job that
    covers or answers for a source in `declined` — a source the register DECLINED on policy grounds
    (HUMAN_DECISIONS D12/D19) is never scheduled.
    """

    __slots__ = ("_declined", "_jobs")

    def __init__(self, jobs: Iterable[Job] = (), *, declined: Collection[str] = ()) -> None:
        self._jobs: dict[str, Job] = {}
        self._declined = frozenset(declined)
        for job in jobs:
            self.register(job)

    def __repr__(self) -> str:
        return f"{type(self).__name__}({list(self.names())!r})"

    def __iter__(self) -> Iterator[Job]:
        """Jobs in registration order — the order the scheduler adds them in."""
        return iter(self._jobs.values())

    def __len__(self) -> int:
        return len(self._jobs)

    def __contains__(self, name: object) -> bool:
        return name in self._jobs

    def register(self, job: Job) -> Job:
        """Add `job`; raise if a job of that name is already registered.

        Silently replacing would mean two schedules for one name and no way to tell which one is
        live, so a collision is an error rather than a last-writer-wins.
        """
        if job.name in self._jobs:
            raise ValueError(f"job {job.name!r} is already registered")
        refused = sorted(self._declined & {*job.covers, *job.sync_sources})
        if refused:
            raise ValueError(
                f"job {job.name!r} would schedule {', '.join(refused)}, DECLINED on policy grounds "
                "in the Source Register; a declined source is never scheduled"
            )
        self._jobs[job.name] = job
        return job

    def get(self, name: str) -> Job:
        """The job called `name`, or `JobNotRegisteredError` listing what is registered."""
        try:
            return self._jobs[name]
        except KeyError:
            known = ", ".join(self.names()) or "none"
            raise JobNotRegisteredError(
                f"no job named {name!r}; registered jobs: {known}"
            ) from None

    def names(self) -> tuple[str, ...]:
        """Registered job names, in registration order."""
        return tuple(self._jobs)


# ── the registered jobs ─────────────────────────────────────────────────────────────────────


def eod_pipeline(context: JobContext) -> None:
    """The daily end-of-day pipeline (M1.10): the latest session, fetched to PUBLISHED, archived.

    What it does: drives every daily NSE source for the latest trading session down
    `fetch → L0 → parse → L1 → sync_state`, self-heals any FAILED(retryable) date in the lookback
    window first, runs the D7 gap check, publishes the day's archive bundle, and alerts on any
    source left FAILED. It raises `EodPipelineError` when the target session did not publish, so the
    run is recorded FAILED and the next run self-heals it.
    What it assumes: the injected clock and settings are the run's (B10), the database is migrated,
    and the network is reachable — the real wiring is built inside `run_eod_pipeline`.
    What it never does: decide the time for itself, or report a green run on a day its session never
    landed. The import is deferred so this module (loaded by the scheduler) does not pull in the
    whole ingest stack at import time, and so `dataplatform.ingest.eod` can name `JobContext`
    without an import cycle.
    """
    from dataplatform.ingest.eod import run_eod_pipeline

    run_eod_pipeline(context)


#: The one job M0.6 registers (§8.1: one daily EOD pipeline). 18:30 IST on weekdays — after the
#: 15:30 close and after NSE publishes the day's bhavcopy, with the timezone supplied by the
#: scheduler from `Settings`, never assumed to be the host's.
EOD_PIPELINE = Job(
    name="eod_pipeline",
    cron="30 18 * * mon-fri",
    fn=eod_pipeline,
    timeout=timedelta(minutes=45),
    description="Daily EOD ingest → validate → normalize → publish → archive (M1.10)",
    # `eod.DAILY_NSE_SOURCES`' current-era register ids, plus the PR bundle it captures to L0.
    covers=("nse_bhavcopy_udiff", "nse_sec_bhavdata_full", "bse_bhavcopy_udiff", "nse_pr_bundle"),
    sync_sources=("nse_bhavcopy", "nse_delivery", "bse_bhavcopy"),
)


def constituents_snapshot(context: JobContext) -> None:
    """The weekly index-constituents snapshot (M10.2): the survivorship-bias killer.

    What it does: snapshots the broad and sectoral niftyindices constituent lists with this week's
    capture date, appending a dated membership record per slug so real point-in-time sector history
    accumulates going forward — niftyindices publishes "as of today" only, so a static-today map
    applied backward is survivorship-biased, and this is the mechanism that builds true history
    over time. Idempotent per (slug, week): a re-run of the same week is a no-op. One slug's fetch
    failure is journaled, alerted and skipped; it never aborts the others.
    What it assumes: the injected clock and settings are the run's (B10), the database is migrated,
    and the network is reachable — the real wiring is built inside `run_constituents_snapshot`.
    What it never does: manufacture past history, or silently fill a missed week (a gap stays a
    gap). The import is deferred so this module (loaded by the scheduler) does not pull in the
    ingest stack at import time, and so `constituents_ingest` can name `JobContext` without a cycle.
    """
    from dataplatform.ingest.constituents_snapshot_job import run_constituents_snapshot

    run_constituents_snapshot(context)


#: The weekly constituents snapshot (M10.2). 20:00 IST every Saturday — the market is closed and the
#: published lists are stable for the week, and the Saturday capture is stamped `as_of` that ISO
#: week's Sunday (`week_anchor`) so a second run of the same week is a true no-op. The timezone is
#: supplied by the scheduler from `Settings`, never the host's.
CONSTITUENTS_SNAPSHOT = Job(
    name="constituents_snapshot",
    cron="0 20 * * sat",
    fn=constituents_snapshot,
    timeout=timedelta(minutes=30),
    description="Weekly dated snapshot of index constituents — forward sector history (M10.2)",
    covers=("nifty_index_constituents",),
    sync_sources=("nifty_index_constituents",),
    max_lag_sessions=6,
)


def daily_snapshot(context: JobContext) -> None:
    """The daily market-structure snapshot (OPS): the only job here with a real deadline.

    What it does: captures every snapshot-only source into L0 under today's date — the NSE and BSE
    industry classifications, the price bands, the ASM/GSM/ESM surveillance lists, `EQUITY_L.csv`,
    `symbolchange.csv` and the index constituent lists. None of these has a past: each endpoint
    serves only its current snapshot, so every day this does not run is a day of history destroyed
    that no later effort can recover. Idempotent per (source, date) — a second run the same day
    makes zero requests. A source that fails, returns a malformed body, or answers 200 with another
    session's file is journaled to `sync_state`, alerted, and left behind while the sweep goes on.
    What it assumes: the injected clock and settings are the run's (B10), the database is migrated,
    and the network is reachable — the real wiring is built inside `run_daily_snapshot_job`.
    What it never does: fetch into a lake the operator did not declare
    (`snapshot_expect_lake_root`, asserted before the first request), capture on a day the exchange
    was shut (those are filed `GAP`), or file a payload whose own date is not today's as today's
    data. The import is deferred for the same reason the others are.
    """
    from dataplatform.ingest.daily_snapshot import run_daily_snapshot_job

    run_daily_snapshot_job(context)


_SNAPSHOT_SOURCES: tuple[str, ...] = (
    "nse_industry_classification",
    "bse_scrip_master",
    "nse_price_bands",
    "nse_asm_list",
    "nse_gsm_list",
    "nse_esm_list",
    "nse_equity_list",
    "nse_symbol_changes",
)

#: The daily snapshot (OPS). 19:15 IST Monday to Friday — after the 15:30 close and after the
#: surveillance lists and price bands for the next session are published, and comfortably clear of
#: the 18:30 EOD pipeline so the two are not competing for the same host budget. Trading days only:
#: the sweep files `GAP` for a closed day, so a *missed* day stays distinguishable from a day
#: nothing was owed on. The timezone comes from `Settings`, never the host's.
DAILY_SNAPSHOT = Job(
    name="daily_snapshot",
    cron="15 19 * * mon-fri",
    fn=daily_snapshot,
    timeout=timedelta(minutes=30),
    description="Daily capture of every snapshot-only source — the deadline job (OPS)",
    # `daily_snapshot.DEFAULT_SNAPSHOT_SET`, whose sync_state source is the register id itself.
    covers=_SNAPSHOT_SOURCES,
    sync_sources=_SNAPSHOT_SOURCES,
)


#: What the four capture jobs keep current — kept in step with `daily_capture`'s own tuples by
#: `tests/unit/test_scheduler_coverage.py`, and spelled out here so this module does not import the
#: ingest stack at load time.
_NSE_DAILY_CAPTURE_SOURCES: tuple[str, ...] = (
    "nse_fii_dii_flows",
    "nse_bulk_deals",
    "nse_block_deals",
    "nse_fo_bhavcopy",
    "nse_board_meetings",
)
_SHAREHOLDING_SOURCES: tuple[str, ...] = ("nse_shareholding_pattern",)
_ANNOUNCEMENT_SOURCES: tuple[str, ...] = ("nse_announcements", "bse_announcements")
_NEWS_SOURCES: tuple[str, ...] = ("curated_rss", "gdelt_v2_event_files")


def nse_daily_capture(context: JobContext) -> None:
    """The nightly capture of the perishable NSE end-of-day sources (ops-daily-capture).

    What it does: lands tonight's FII/DII flows, bulk deals and block deals — endpoints that serve
    the latest session only, so a night this does not run is history destroyed — and the current
    session's F&O bhavcopy, each into L0 and L1 with a `sync_state` row per (source, session).
    Each host is leased on its own, so a campaign holding the archive host costs the deals and F&O
    for the night and never the flows. Since M17.16 it also lands the NSE board-meeting
    intimations (results dates for the M17 dossier) on the flows' host, before the 22:00 M17
    session reads them. See `daily_capture.run_nse_daily_capture`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: backfill F&O (the historical campaign owns every earlier session), publish
    an intraday copy, or file one session's payload under another session's date. The import is
    deferred for the same reason the others are.
    """
    from dataplatform.ingest.daily_capture import run_nse_daily_capture_job

    run_nse_daily_capture_job(context)


#: The nightly NSE capture. 20:00 and 23:00 IST Monday to Friday — after `daily_snapshot` (19:15,
#: 30-minute budget) has released `www.nseindia.com` and the archive host, and after the evening
#: publication of flows and deals (`daily_capture.CAPTURE_CUTOFF`, 19:30). The 23:00 fire is the
#: same-night retry for an endpoint that published late: it makes no request for a source already
#: PUBLISHED, and it is the last chance, because by the next evening the latest-only endpoints
#: have rolled. The timezone comes from `Settings`, never the host's.
NSE_DAILY_CAPTURE = Job(
    name="nse_daily_capture",
    cron="0 20,23 * * mon-fri",
    fn=nse_daily_capture,
    timeout=timedelta(minutes=30),
    description=(
        "Nightly FII/DII flows, bulk/block deals, current-session F&O, board meetings → L0 + L1"
    ),
    covers=_NSE_DAILY_CAPTURE_SOURCES,
    sync_sources=_NSE_DAILY_CAPTURE_SOURCES,
)


def shareholding_poll(context: JobContext) -> None:
    """The daily poll of NSE's shareholding master (ops-daily-capture).

    What it does: one request for the master into L0, then the filing-date L1 partitions merged
    with what it carries. The endpoint has no date parameter and lists the filings of the *current*
    quarter-end only — measured 2026-10-06: 32 records, every one for 30-Sep-2026, broadcast
    01..06-Oct; the register's 2026-08-08 sample held 2,284 for the June quarter — so the previous
    quarter's list is gone the day the next quarter's first filing lands. See
    `daily_capture.run_shareholding_poll`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: re-date a filing or drop one an earlier poll landed.
    """
    from dataplatform.ingest.daily_capture import run_shareholding_poll_job

    run_shareholding_poll_job(context)


#: The daily shareholding poll. 18:05 IST every day — the half hour before `eod_pipeline` (18:30)
#: when nothing else holds `www.nseindia.com`, inside the campaign quiet window so no campaign can
#: hold it either. Daily because the quarter rolls over without notice: a weekly poll could miss
#: the late filings and revisions of a quarter's last week, which no later poll can recover. The
#: payload peaks near 2.4 MB at the end of a filing season. Two sessions of lag budget: a missed day
#: is recovered by the next one while the quarter lasts, so one miss is late, not lost.
SHAREHOLDING_POLL = Job(
    name="shareholding_poll",
    cron="5 18 * * *",
    fn=shareholding_poll,
    timeout=timedelta(minutes=15),
    description="Daily NSE shareholding-master poll → L0, merged into filing-date L1 partitions",
    covers=_SHAREHOLDING_SOURCES,
    sync_sources=_SHAREHOLDING_SOURCES,
    max_lag_sessions=2,
)


def announcements_capture(context: JobContext) -> None:
    """The nightly NSE + BSE corporate-announcement capture (ops-daily-capture).

    What it does: lands the previous calendar day — complete, since it runs after midnight — from
    both exchanges into one L1 partition, BSE paged by its own row count and resolved scrip→ISIN
    through the D2 master; and re-drives any day of the last week not yet PUBLISHED. See
    `daily_capture.run_announcements_capture`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: backfill past its seven-day window (the merger-terms campaign fetches
    per-symbol history on demand), or let one exchange's write erase the other's rows.
    """
    from dataplatform.ingest.daily_capture import run_announcements_capture_job

    run_announcements_capture_job(context)


#: The nightly announcement capture. 00:30 IST every day — announcements are filed on weekends
#: too, the day before is complete, and no other job holds `www.nseindia.com` or `api.bseindia.com`
#: then (the monthly BSE sweep starts at 06:00 on its Sunday). Two sessions of lag budget: the
#: logical date is a calendar day, so between midnight and this fire yesterday is owed but not due.
ANNOUNCEMENTS_CAPTURE = Job(
    name="announcements_capture",
    cron="30 0 * * *",
    fn=announcements_capture,
    timeout=timedelta(minutes=45),
    description="Nightly NSE + BSE announcements for the previous day → L0 + L1 (7-day self-heal)",
    covers=_ANNOUNCEMENT_SOURCES,
    sync_sources=_ANNOUNCEMENT_SOURCES,
    max_lag_sessions=2,
    logical_date_lag_days=1,  # the 00:30 fire on D+1 lands day D
)


def news_capture(context: JobContext) -> None:
    """The six-hourly news poll: the ratified curated RSS feeds and one GDELT export slot.

    What it does: each active feed whose register row is VERIFIED, once, and the GDELT slot the
    manifest names, into L0; then today's L1 `news` partition re-derived from every news payload of
    the day. See `daily_capture.run_news_capture`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: backfill GDELT, add a feed the register has not verified, or fetch the
    mentions/GKG files.
    """
    from dataplatform.ingest.daily_capture import run_news_capture_job

    run_news_capture_job(context)


#: The news poll. 00:15, 06:15, 12:15 and 18:15 IST — no NSE or BSE host is touched, so it does
#: not compete with any exchange job. Four GDELT slots a day, export files only (~75-100 kB each):
#: GDELT is evidence-only and measured near-empty of India-finance content, so a six-hourly sample
#: of global attention is what it is worth, at about 1/24 of the 96-slot firehose. Four RBI polls
#: cover its ten-item feed with room to spare.
NEWS_CAPTURE = Job(
    name="news_capture",
    cron="15 0,6,12,18 * * *",
    fn=news_capture,
    timeout=timedelta(minutes=15),
    description="Six-hourly curated RSS + one GDELT export slot → L0 + L1 news",
    covers=_NEWS_SOURCES,
    sync_sources=_NEWS_SOURCES,
)


def l0_verify(context: JobContext) -> None:
    """The weekly L0 integrity sweep (2026-09-06 audit, finding N6).

    What it does: re-hashes stored payloads against their sidecars and raises an ERROR
    `quality_flag` plus a CRITICAL alert for every one that does not match. Rolling over a trailing
    window most weeks, and over the whole lake in the first week of each month — L0 is write-once,
    so what changes is what was written since, but bit-rot in the old tail is exactly what nothing
    else would ever read.
    What it assumes: the injected clock and settings are the run's (B10) and the database is
    migrated.
    What it never does: repair. `L0Store` refuses to modify a stored payload for any reason,
    including corruption (AGENTIC_CONTEXT §3.10); a defect is a human's call, and re-fetching over
    it would destroy the evidence. The import is deferred for the same reason the others are.
    """
    from dataplatform.store.db import connection
    from dataplatform.store.l0_verify import run_l0_verify

    with connection(context.settings) as conn:
        result = run_l0_verify(conn=conn, settings=context.settings, clock=context.clock)
        conn.commit()
    if not result.ok:
        raise RuntimeError(result.summary())


#: The weekly L0 sweep. 03:00 IST on Sunday — no market, no campaign window, and the quietest hour
#: for a pass that reads gigabytes off disk. The timezone comes from `Settings`, never the host's.
L0_VERIFY = Job(
    name="l0_verify",
    cron="0 3 * * sun",
    fn=l0_verify,
    timeout=timedelta(hours=2),
    description="Weekly L0 checksum sweep; full pass in the first week of each month",
)


def identity_refresh(context: JobContext) -> None:
    """The weekly identity-master refresh (2026-09-06 audit, finding N4).

    What it does: fetches `EQUITY_L.csv` and `symbolchange.csv` into L0 under the host lease, then
    re-derives `security_master`, `symbol_history` and `exchange_listing` by reading both payloads
    back out of the lake. `ops/runbooks/identity-master.md` has said "weekly" since M1.7; nothing
    did it weekly, and until this job the two files had never been fetched at all — the production
    master was built from `tests/fixtures/`, outside L0's checksums and outside the backup.
    What it assumes: the injected clock and settings are the run's (B10). A re-run on the same day
    re-fetches nothing, because L0 already holds that date's payloads.
    What it never does: overwrite a snapshot. Every week's copy is kept, which is the only way the
    accumulated series can ever reconstruct the symbol history one snapshot cannot show
    (`pit_notes` on both register rows).
    """
    from dataplatform.ingest.identity_refresh import refresh_failure, refresh_identity
    from dataplatform.ingest.source_register import paused_sources
    from dataplatform.store.db import connection

    with connection(context.settings) as conn:
        report = refresh_identity(conn=conn, clock=context.clock, settings=context.settings)
        conn.commit()
    # A conflict on a paused exchange (D29: BSE) is held, not failed on — see refresh_failure.
    failure = refresh_failure(report, paused_sources())
    if failure is not None:
        raise RuntimeError(failure)


#: The weekly identity refresh. 07:00 IST on Saturday — after the week's last session, before the
#: constituents snapshot at 20:00, and well clear of any weekday campaign window. The timezone
#: comes from `Settings`, never the host's.
IDENTITY_REFRESH = Job(
    name="identity_refresh",
    cron="0 7 * * sat",
    fn=identity_refresh,
    timeout=timedelta(minutes=15),
    description="Weekly NSE identity-master refresh: fetch to L0, re-derive from L0 (M1.7)",
    covers=("nse_equity_list", "nse_symbol_changes"),
)


def tri_refresh(context: JobContext) -> None:
    """The weekly benchmark-TRI refresh (2026-10-05 audit): every default index brought current.

    What it does: one whole-history POST per index whose published L1 series no longer reaches the
    last session before today, and nothing for an index already current — see
    `tri_backfill.run_tri_refresh`. Until this job the TRI was a one-shot campaign whose resume
    check looked only at the series' *start*, so NIFTY 50, IT and CPSE froze at the day they were
    first fetched.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: touch a host other than niftyindices.com. The import is deferred for the
    same reason the others are.
    """
    from dataplatform.ingest.tri_backfill import run_tri_refresh

    run_tri_refresh(context)


#: The weekly TRI refresh. 08:00 IST on Saturday — the week's last level has been disseminated,
#: and one ~1 MB payload per index per week keeps L0 growth honest for a series a backtest reads at
#: weekly-or-coarser resolution. Weekly rather than daily is why its lag budget is six sessions.
TRI_REFRESH = Job(
    name="tri_refresh",
    cron="0 8 * * sat",
    fn=tri_refresh,
    timeout=timedelta(minutes=15),
    description="Weekly benchmark TRI refresh for the default index set (M3.9.b)",
    covers=("nifty_tri_history",),
    sync_sources=("nifty_tri_history",),
    max_lag_sessions=6,
)


def tri_evening(context: JobContext) -> None:
    """The same-evening benchmark-TRI refresh (M13.7): session D's published level on D's evening.

    What it does: one short-window POST per default index whose L1 series does not yet reach the
    latest session on or before today, and nothing for an index already there — see
    `tri_backfill.run_tri_evening`. The paper session's regime filter reads NIFTY 50 TRI for the
    session it decides; with only the Saturday `tri_refresh` it had last week's.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: mark a session `PUBLISHED` before the endpoint carries it (the row parks
    retryable and the run fails), or touch a host other than niftyindices.com. The import is
    deferred for the same reason the others are.
    """
    from dataplatform.ingest.tri_backfill import run_tri_evening_job

    run_tri_evening_job(context)


#: The same-evening TRI refresh. 19:50, 20:50 and 21:30 IST Monday to Friday. NSE Indices
#: disseminates session D's TRI on D's evening — measured: D absent at 16:08 IST (2026-10-05), D
#: present at 20:47 IST (2026-10-06) — but the earliest time inside that bracket is unmeasured, so
#: 19:50 is the first attempt, 20:50 (after the measured point) the retry and 21:30 the last
#: chance before the paper session decides D at 21:45; a fire after a landed session is a no-op
#: that makes no request. `tri_evening.first_landed` records which fire landed each session.
#: 19:50 also clears `daily_snapshot` (19:15, 30-minute budget), which leases niftyindices.com
#: too. The Saturday `tri_refresh` is unchanged and still the backstop; this job's one-session
#: budget is the tighter one `lag_budgets` keeps.
TRI_EVENING = Job(
    name="tri_evening",
    cron="50 19,20 * * mon-fri; 30 21 * * mon-fri",
    fn=tri_evening,
    timeout=timedelta(minutes=10),
    description="Weekday same-evening benchmark TRI for the latest session (M13.7)",
    covers=("nifty_tri_history",),
    sync_sources=("nifty_tri_history",),
)


def index_close_evening(context: JobContext) -> None:
    """Same-evening index levels and India VIX (M17.10): session D's market state on D's evening.

    What it does: lands the NSE close-all snapshot (closing level, P/E, P/B and dividend yield of
    every NIFTY index) for each expected data date of the last two weeks `sync_state` has not
    closed — through the M11.2 runner, so a session already published costs no request — and India
    VIX spot OHLC in one ranged POST from the first session that source lacks, all into
    `macro_series` dated to the session. See `macro.index_evening.run_index_close_evening`.
    The M17 Commons (market sheet, regime, screens, sector returns) read these for the session they
    decide; before this job they stopped at whatever a campaign last fetched.
    What it assumes: the injected clock and settings are the run's (B10), migrated and networked.
    What it never does: date a level by the fetch, close tonight's session to retries on a 404
    (the archive may simply not have it yet), or touch a host other than the NSE archive and
    niftyindices.com, each under its own lease. The import is deferred like the others'.
    """
    from dataplatform.ingest.macro.index_evening import run_index_close_evening_job

    run_index_close_evening_job(context)


#: The same-evening index levels. 20:35, 21:10 and 21:45 IST Monday to Friday, each fire with a
#: 10-minute budget and a 5-minute misfire grace, so even a late start is off both hosts before the
#: next holder: 20:35 follows `nse_daily_capture` (20:00, 30-minute budget on the NSE archive host)
#: and `tri_evening`'s 19:50 fire on niftyindices.com, and ends by its 20:50 fire; 21:10 sits
#: between that fire's budget and the 21:30 one; 21:45 follows the 21:30 one and is over by the
#: 22:00 M17 desk, which reads what it landed (`fm_world.M17LakeWorld.readiness`). The close-all
#: file's same-evening publication time is not in the register ("published the evening of the
#: session"). NSE Indices' TRI for D, from the same end-of-day run, landed on `tri_evening`'s 19:50
#: fire on 2026-10-07, -08 and -09 (`tri_evening.first_landed`), so 20:35 is the first attempt and
#: the two later fires are retries. A fire after D landed makes no request. The 22:00 desk then
#: waits for nothing here, and a late night costs at most the desk's bounded wait.
INDEX_CLOSE_EVENING = Job(
    name="index_close_evening",
    cron="35 20 * * mon-fri; 10 21 * * mon-fri; 45 21 * * mon-fri",
    fn=index_close_evening,
    timeout=timedelta(minutes=10),
    description=(
        "Weekday same-evening NIFTY index close/PE/PB/yield (close-all) and India VIX spot "
        "→ macro_series, catching up missed sessions (M17.10)"
    ),
    covers=("nse_index_close_snapshot", "nifty_india_vix_history"),
    # India VIX writes no `sync_state` rows (macro captures never have); the close-all runner does.
    sync_sources=("nse_index_close_snapshot",),
    misfire_grace=timedelta(minutes=5),
)


def index_press_refresh(context: JobContext) -> None:
    """The weekly index-change announcement capture (DQ-5): new releases into L0, nothing else.

    What it does: fetches the niftyindices.com press-release listing, the seven tracked indices'
    anchor CSVs and every candidate change release of the last 120 days not yet in L0 — see
    `index_history_backfill.run_press_release_refresh`. NSE Indices publishes its semi-annual
    reviews and ad-hoc replacements there days to weeks before they take effect, so a weekly pass
    misses nothing and leaves every release in L0 before its change is effective.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: rebuild the membership history in L1, or backfill pre-window releases (the
    owner-gated campaign). The import is deferred for the same reason the others are.
    """
    from dataplatform.ingest.index_history_backfill import run_press_release_refresh

    run_press_release_refresh(context)


#: The weekly announcement capture. 09:00 IST on Saturday — after `tri_refresh` (08:00, 15-minute
#: budget) on the same host, because a host lease is refused rather than queued, and well before the
#: 20:00 constituents snapshot there. No `sync_sources`: each release is its own sync row dated by
#: its announcement, so a session-lag budget would measure nothing.
INDEX_PRESS_REFRESH = Job(
    name="index_press_refresh",
    cron="0 9 * * sat",
    fn=index_press_refresh,
    timeout=timedelta(minutes=20),
    description="Weekly capture of NSE Indices change announcements into L0 (DQ-5)",
    covers=("nifty_index_press_releases",),
)


def ca_refresh(context: JobContext) -> None:
    """The weekly corporate-action refresh (DQ): new actions in, changed chains and L2 rebuilt.

    What it does: one NSE request over the last five weeks of ex-dates, one BSE request per scrip
    whose NSE action has no BSE twin yet, then the backfill's reconcile under the lake's own ACCEPT
    policy, a recompute of only the ISINs whose reconciled actions moved, and a drain of the
    `l2_invalidation` queue that recompute raised — see `ca_refresh.refresh_corporate_actions`.
    Until this job the CA store was a one-shot campaign that stopped at 2026-09-01, and two
    September 2:1 splits reached L2 only through the price-implied detector.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: recompute an ISIN whose chain did not change, or re-run a refresh already
    PUBLISHED for today. The import is deferred for the same reason the others are.
    """
    from dataplatform.ingest.ca_refresh import run_ca_refresh

    run_ca_refresh(context)


#: The weekly CA refresh. 10:00 IST on Saturday — the week's ex-dates are all in, and it follows
#: `identity_refresh` (07:00) so a name listed this week resolves. Weekly is enough for a factor
#: chain: the implied-split detector already keeps an unrecorded split out of L2 in the meantime,
#: and this job replaces that inference with the published record. Six sessions of lag budget.
CA_REFRESH = Job(
    name="ca_refresh",
    cron="0 10 * * sat",
    fn=ca_refresh,
    timeout=timedelta(hours=1),
    description="Weekly NSE CA refresh + BSE counterparts → recompute changed chains → rebuild L2",
    covers=("nse_corp_actions",),
    sync_sources=("nse_corp_actions",),
    max_lag_sessions=6,
)


def bse_ca_sweep(context: JobContext) -> None:
    """The monthly BSE corporate-action sweep: every BSE scrip that traded in the last year.

    What it does: `ca_refresh`'s run, plus one request per BSE scrip with a price in the trailing
    year — which is what reaches a BSE-only listing, whose actions the NSE feed never carries. The
    finalize, the changed-only recompute and the L2 drain are the weekly job's.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: re-fetch a scrip already PUBLISHED for today. The import is deferred for the
    same reason the others are.
    """
    from dataplatform.ingest.ca_refresh import run_bse_ca_sweep

    run_bse_ca_sweep(context)


#: The monthly BSE sweep. 06:00 IST on the first Sunday of the month (APScheduler ANDs the day and
#: weekday fields): ~6,700 per-scrip requests at the host's spacing is most of a day's budget, so it
#: runs where no session, no EOD pipeline and no snapshot competes for the BSE host, after the
#: 03:00 L0 sweep. The lag budget spans the longest gap between first Sundays (35 days).
BSE_CA_SWEEP = Job(
    name="bse_ca_sweep",
    cron="0 6 1-7 * sun",
    fn=bse_ca_sweep,
    timeout=timedelta(hours=10),
    description="Monthly per-scrip BSE CA sweep of every traded scrip → recompute → rebuild L2",
    covers=("bse_corp_actions",),
    sync_sources=("bse_corp_actions",),
    max_lag_sessions=27,
    # PR #52 (faf72b3) merged 2026-10-05 23:56 IST, after the Sunday 2026-10-04 06:00 fire: its
    # first eligible fire is Sunday 2026-11-01, and until then it is not yet due, not NEVER_RAN.
    registered_at=datetime(2026, 10, 5, 23, 56, 31, tzinfo=IST),
)


def pr_bundle_l1(context: JobContext) -> None:
    """The PR-bundle L1 build: the four datasets from the bundles L0 holds, kept current.

    What it does: builds every NSE PR bundle in L0 dated after the newest built partition, and
    re-builds the trailing 14 days, into `pr_band_hits`, `pr_security_marks`, `pr_index_eod` and
    `pr_ca_broadcasts` (with `ex_date_derived`) — the last is what the M17 dossier reads as its
    corporate-action notices (`analyst.commons.sources.LakeCommonsSource.corporate_actions`). It
    raises when a bundle could not be dated or a member not parsed, so the run is FAILED on
    `/status/jobs`. See `pr_bundle_l1.catch_up`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: fetch — the EOD pipeline captures the bundle into L0 — or write anything
    but those L1 partitions and the quarantine. The import is deferred for the same reason the
    others are.
    """
    from dataplatform.ingest.pr_bundle_l1 import run_pr_bundle_l1_job

    run_pr_bundle_l1_job(context)


#: 19:20 IST on weekdays — after the EOD pipeline (18:30), which lands the previous session's
#: bundle in L0, has had its whole 45-minute budget, and well before the share-basis guard
#: (19:40), the paper session (21:45) and the M17 run (22:00) that reads `pr_ca_broadcasts`. A
#: build takes seconds; the misfire grace keeps a late start from running into 19:40.
PR_BUNDLE_L1 = Job(
    name="pr_bundle_l1",
    cron="20 19 * * mon-fri",
    fn=pr_bundle_l1,
    timeout=timedelta(minutes=10),
    description="PR-bundle L1: band hits, security marks, index EOD, CA broadcasts from L0",
    misfire_grace=timedelta(minutes=5),
    registered_at=datetime(2026, 11, 2, 6, 0, tzinfo=IST),
)


def l2_extend(context: JobContext) -> None:
    """The nightly L2 catch-up (OPS-L2, owner go 2026-12-28): adjusted prices as current as L1.

    What it does: rebuilds, from its own first date, every L2 `prices_adjusted` partition whose L1
    has newer bars, with the builder the weekly drain uses, and nothing else. Without it only a
    name with a new corporate action was ever extended, and M17's outcome scoring, which reads the
    L2 close itself, deferred its decisions. See `store.l2_fill.run_l2_extend_job`.
    What it assumes: the injected clock and settings are the run's (B10). A session whose EOD run
    was late is simply not in L1 yet: the later fire, or the next evening's, takes it.
    What it never does: fetch, move a partition's first date, or hold up another job: the paper
    session and the M17 desk run on their own fires whether this one succeeded, failed or never
    ran, and read L1 for the sessions L2 lacks. The import is deferred like the others'.
    """
    from dataplatform.store.l2_fill import run_l2_extend_job

    run_l2_extend_job(context)


#: 18:50 and 20:25 IST on weekdays. The first follows the EOD pipeline (18:30, seconds on a normal
#: night) and is over before the share-basis guard (19:40), the other evening job that writes L2,
#: so the guard scans tonight's bars tonight. The second is the retry, for a late EOD run or a
#: failed first fire: a pass over partitions already current writes nothing. It follows the guard's
#: 30-minute budget and is over before the paper session (21:45). The job stops itself at
#: `l2_fill.EXTEND_TIME_LIMIT` (35 minutes); with the five-minute grace that is 19:30 and 21:05.
L2_EXTEND = Job(
    name="l2_extend",
    cron="50 18 * * mon-fri; 25 20 * * mon-fri",
    fn=l2_extend,
    timeout=timedelta(minutes=40),
    description="Nightly L2 catch-up: every adjusted-price partition up to L1's newest session",
    misfire_grace=timedelta(minutes=5),
    registered_at=datetime(2026, 12, 28, 17, 30, tzinfo=IST),
)


def share_basis_guard(context: JobContext) -> None:
    """The share-basis guard (M2.3, owner ruling 2026-11-01): no unadjusted basis step decides.

    What it does: reads NSE's bc face-value lines since T+1 settlement and every D2 reissue with a
    face-value change, admits the stated terms L1's price step agrees with as factors and rebuilds
    exactly those L2 partitions, scans L2 for share-basis steps nothing explains, and quarantines
    each one's earlier bars from every decision-facing reader, with an ERROR on
    `/status/quality` that clears itself once a corporate-action row explains the step — see
    `quality.share_basis`.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: fetch, or derive a factor from a price alone. The import is deferred for
    the same reason the others are.
    """
    from dataplatform.quality.share_basis import run_share_basis_guard_job

    run_share_basis_guard_job(context)


#: 19:40 IST on weekdays — after the EOD pipeline (18:30) and the daily snapshot (19:15) land the
#: session, and well before the paper session (21:45) and the M17 run (22:00), so a quarantine is
#: in force before anything decides on the day. 11:30 IST on Saturday — after `ca_refresh`
#: (10:00) has published the week's corporate actions, so a step they explain is cleared and an
#: admitted factor a feed now carries yields to it. Writes L2 only for a partition whose admitted
#: factors changed.
SHARE_BASIS_GUARD = Job(
    name="share_basis_guard",
    cron="40 19 * * mon-fri; 30 11 * * sat",
    fn=share_basis_guard,
    timeout=timedelta(minutes=30),
    description="Share-basis guard: admit stated splits the price confirms; quarantine the rest",
    registered_at=datetime(2026, 11, 2, 18, 0, tzinfo=IST),
)


def thin_trading_label(context: JobContext) -> None:
    """The thinly-traded label (M13.8, owner ruling 2026-11-01): how often each ISIN trades.

    What it does: for the newest NSE session whose bhavcopy is PUBLISHED, labels every ISIN with
    an equity bar in the trailing 250 sessions — traded share, longest no-trade gap, trade-to-trade
    and listing status — counting a capture hole never as a no-trade session, and replaces that
    session's `thin_trading_label` rows. See `quality.thin_trading.run_thin_trading`.
    What it assumes: the injected clock and settings are the run's (B10), migrated through 0025.
    What it never does: fetch, write L1 or L2, or change a price, factor, quarantine or total
    return; and nothing the M17 managers read includes it. The import is deferred for the same
    reason the others are.
    """
    from dataplatform.quality.thin_trading import run_thin_trading_job

    run_thin_trading_job(context)


#: 20:15 IST on weekdays — after the EOD pipeline (18:30, 45-minute budget) and the daily snapshot
#: land the session, and after the share-basis guard's 19:40 fire and 30-minute budget, so it reads
#: a settled L1. It reads the lake and Postgres only (a few seconds) and holds no host lease. The
#: budget and misfire grace end it by 20:40 at the latest, well before the 21:45 paper session and
#: the 22:00 M17 desk, which do not read it: it can neither delay M17 nor change what M17 sees.
THIN_TRADING_LABEL = Job(
    name="thin_trading_label",
    cron="15 20 * * mon-fri",
    fn=thin_trading_label,
    timeout=timedelta(minutes=15),
    description="Thinly-traded label: traded share, longest no-trade gap, T2T per ISIN (M13.8)",
    misfire_grace=timedelta(minutes=10),
    registered_at=datetime(2026, 11, 4, 17, 30, tzinfo=IST),
)


def fbil_reference_rates(context: JobContext) -> None:
    """The daily FBIL reference-rate capture (macro-probes): USD/INR and the other INR benchmarks.

    What it does: one request for FBIL's archive over the trailing three weeks — wide enough for
    the public site's few-session lag — into L0, then one `macro_series` release per publication
    date (`macro.capture.run_fbil_capture`). A window already in L0 costs no request.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: date a rate by the fetch; the benchmark's own `displayTime` dates it. The
    import is deferred for the same reason the others are.
    """
    from dataplatform.ingest.macro.capture import run_fbil_capture

    run_fbil_capture(context)


#: 16:00 IST on weekdays — after FBIL's 13:00 publication; no NSE host, so clear of every campaign
#: window by construction.
FBIL_REFERENCE_RATES = Job(
    name="fbil_reference_rates",
    cron="0 16 * * mon-fri",
    fn=fbil_reference_rates,
    timeout=timedelta(minutes=10),
    description="Daily FBIL INR reference rates (trailing 3 weeks) → macro_series (macro-probes)",
    covers=("fbil_reference_rates",),
)


def macro_release_capture(context: JobContext) -> None:
    """The weekly macro forward capture (macro-probes, Tier B of the 2026-09-07 macro plan).

    What it does: World Bank indicators (dated by the envelope's `lastupdated`), the RBI's "Current
    Rates" panel, the OEA's WPI file, GSTN's collection workbook and the trailing month of India
    VIX spot, each under its own host lease, each written to `macro_series` — current-vintage
    tables only where a value is new or revised (`macro.capture.run_macro_release_capture`). One
    step failing is logged and the others still run; the job then raises naming every failure.
    What it assumes: the injected clock and settings are the run's (B10).
    What it never does: back-date a current-vintage figure: the Tier B series are knowable from
    the capture on, which is the whole point of starting them now. The import is deferred.
    """
    from dataplatform.ingest.macro.capture import run_macro_release_capture

    run_macro_release_capture(context)


#: 10:00 IST on Sunday — no session, after the 03:00 L0 sweep, and on a day no niftyindices.com job
#: holds that host's lease (the Saturday jobs do). No `sync_sources`: Tier B releases are monthly or
#: irregular, so a session-lag budget would measure nothing.
MACRO_RELEASE_CAPTURE = Job(
    name="macro_release_capture",
    cron="0 10 * * sun",
    fn=macro_release_capture,
    timeout=timedelta(minutes=20),
    description="Weekly macro forward capture: World Bank, RBI rates, WPI, GST, India VIX",
    covers=(
        "worldbank_indicator_api",
        "rbi_current_rates",
        "oea_wpi_monthly_index",
        "gstn_tax_collection",
        "nifty_india_vix_history",
    ),
)


def failure_alerts(context: JobContext) -> None:
    """The failure-alert tick (M13.2): page each condition onset once, and its resolution.

    What it does: evaluates four conditions nobody else turns into an alert — an ingestion source
    FAILED for `alert_failure_streak_threshold` consecutive sessions, a quality check with open
    ERROR flags, the holiday calendar ending within `alert_calendar_lead_days`, and a registered
    job whose newest finished run raised — and diffs them against `alert_condition`, so an onset
    pages once and a repeat pages nothing. See `alert_triggers.run_failure_alerts`.
    What it assumes: the injected clock and settings are the run's (B10), migrated through 0013.
    What it never does: fetch anything, or put a credential in an alert body (`redact`). The
    import is deferred for the same reason the others are.
    """
    from dataplatform.alert_triggers import run_failure_alerts_job

    run_failure_alerts_job(context)


#: Every 15 minutes, every day: a few small reads and no network, so the cadence costs nothing and
#: bounds how long a failure goes unpaged. No `covers` and no `sync_sources` — it keeps no source
#: current; it watches the jobs that do.
FAILURE_ALERTS = Job(
    name="failure_alerts",
    cron="*/15 * * * *",
    fn=failure_alerts,
    timeout=timedelta(minutes=5),
    description="Page FAILED streaks, red quality, failed jobs and calendar expiry once (M13.2)",
)


def ops_guardian(context: JobContext) -> None:
    """The ops guardian's row on the Ops page (OPS-GUARD): is it alive, and what does it hold open.

    What it does: reads the box guardian's heartbeat file (`ops_guardian_state_file`), fails the
    run when the heartbeat is missing or older than `ops_guardian_stale_after_minutes`, and
    otherwise pages the guardian's alert onsets and resolutions through the configured alerter,
    deduplicated in `alert_condition`. See `dataplatform.ops_guardian`.
    What it assumes: the scheduler runs on the host that runs the guardian (it does: both are
    user units on the box), migrated through 0026.
    What it never does: fetch anything, write to the guardian's files, or resolve the guardian's
    alerts on a stale heartbeat. The import is deferred for the same reason the others are.
    """
    from dataplatform.ops_guardian import run_ops_guardian_job

    run_ops_guardian_job(context)


#: Every 5 minutes, the guardian's own cadence: a file read and a few ledger reads. A FAILED run
#: is the guardian gone silent, which `failure_alerts` pages as any failed job.
OPS_GUARDIAN = Job(
    name="ops_guardian",
    cron="*/5 * * * *",
    fn=ops_guardian,
    timeout=timedelta(minutes=2),
    description="Ops guardian heartbeat (stale = ERROR) and its alerts, paged once (OPS-GUARD)",
    registered_at=datetime(2026, 11, 10, 15, 0, tzinfo=IST),
)


#: When the owner-alert jobs were first deployed (OPS-ALERTS): a fire before it is not owed.
OWNER_ALERTS_DEPLOYED = datetime(2026, 11, 19, 15, 0, tzinfo=IST)


def owner_alerts(context: JobContext) -> None:
    """The owner's plain-English alerts (OPS-ALERTS): states reconciled, fresh news sent once.

    What it does: pages a kill switch tripped or reset, a book past its loss limit (drawdown from
    its own peak, in steps) and a key dataset more than N sessions old, onset and clear once each;
    and sends, once per key, a paper book's activity after its session, the M17 nightly summary, a
    degraded night and a one-session drop. See `dataplatform.owner_alerts`.
    What it assumes: the injected clock and settings are the run's (B10), migrated through 0027.
    What it never does: write anything but `alert_condition`, fetch anything, or mention LLM cost.
    """
    from dataplatform.owner_alerts import run_owner_alerts_job

    run_owner_alerts_job(context)


#: Every 15 minutes: Postgres reads, a few lake partitions and the kill-switch files, no network
#: beyond the alert itself. The paper session (21:45) and the M17 desk (22:00) are reported on the
#: first tick after each records its session.
OWNER_ALERTS = Job(
    name="owner_alerts",
    cron="*/15 * * * *",
    fn=owner_alerts,
    timeout=timedelta(minutes=5),
    description="Owner alerts: kill switch, loss limits, stale data, book activity, M17 night",
    registered_at=OWNER_ALERTS_DEPLOYED,
)


def owner_morning_summary(context: JobContext) -> None:
    """The owner's 08:00 summary (OPS-ALERTS); its daily arrival proves the alert path works.

    Sent even when a part could not be read (the message says which); the run then fails so
    `failure_alerts` names what broke. See `dataplatform.owner_alerts.run_morning_summary`.
    """
    from dataplatform.owner_alerts import run_morning_summary_job

    run_morning_summary_job(context)


OWNER_MORNING_SUMMARY = Job(
    name="owner_morning_summary",
    cron="0 8 * * *",
    fn=owner_morning_summary,
    timeout=timedelta(minutes=10),
    description="Owner's 08:00 summary: jobs, M17 night, books, open alerts, disk (OPS-ALERTS)",
    registered_at=OWNER_ALERTS_DEPLOYED,
)


def owner_weekly_decisions(context: JobContext) -> None:
    """Monday 09:00: the decisions waiting on the owner, from the box-local list (OPS-ALERTS)."""
    from dataplatform.owner_alerts import run_weekly_decisions_job

    run_weekly_decisions_job(context)


OWNER_WEEKLY_DECISIONS = Job(
    name="owner_weekly_decisions",
    cron="0 9 * * mon",
    fn=owner_weekly_decisions,
    timeout=timedelta(minutes=5),
    description="Owner's Monday list of decisions waiting (OPS-ALERTS)",
    registered_at=OWNER_ALERTS_DEPLOYED,
)


def paper_session(context: JobContext) -> None:
    """The daily paper-trading session (M13.1): one session of each paper book, D13 first.

    The books are the D13-ratified momentum v2 book and, since D40 (owner, 2026-11-07), the
    V2 + S+refill candidate beside it (M14.11). Each is decided in its own transaction, D13 first
    and committed before the candidate starts, so a candidate failure never touches D13's session.

    What it does: decides today's session of each paper book through the same replay-engine →
    rails → `SimBroker` path its backtests ran on — its orders staged, filled and reconciled
    through the live path's `execution` staging coordinator, reconciler and kill switch (M15.3) —
    journals every decision including the no-ops, and records the session in `paper_session` — or,
    when the data is red or the switch tripped, journals `SKIPPED_DATA_RED` and places nothing.
    Idempotent per trading date; a holiday is a no-op.
    What it assumes: the injected clock and settings are the run's (B10), the database is migrated
    through 0015, and the owed session's EOD pipeline has run — the interlock checks it published.
    Off unless `Settings.paper_session_enabled`: the ratified regime filter has no same-evening
    source for the session's published NIFTY 50 TRI yet (ops/runbooks/daily-eod.md).
    What it never does: touch a real broker — the session builds a `SimBroker` and nothing else,
    and `execution.kite_broker` is not imported on this path. The import is deferred like the
    others', so loading the registry does not pull in the backtest stack.
    """
    from backtest.paper_session import run_paper_session_job

    run_paper_session_job(context)


#: The paper session (M13.1). 21:45 IST Monday to Friday — after the 18:30 EOD pipeline (the
#: session's prices) and after the last `tri_evening` attempt (M13.7, PR #73: 19:50, 20:50 and
#: 21:30; NSE Indices' 20:47 publication time rests on one sample, hence the third fire), so a
#: rebalance reads the session's own published NIFTY 50 TRI level or the journal names it missing.
#: It reads the lake and Postgres only and fetches nothing, so it holds no host lease. Holidays are
#: skipped inside the job against the holiday calendar. Registered but a no-op until
#: PAPER_SESSION_ENABLED is set (see `paper_session`).
PAPER_SESSION = Job(
    name="paper_session",
    cron="45 21 * * mon-fri",
    fn=paper_session,
    timeout=timedelta(minutes=30),
    description=(
        "Daily paper-trading session of the D13-ratified momentum v2 book (M13.1) and the "
        "D40 V2 + S+refill candidate beside it (M14.11); a no-op until PAPER_SESSION_ENABLED=true"
    ),
)


def m17_fund_managers(context: JobContext) -> None:
    """The daily M17 fund-manager desk (M17.7): one session of every manager, control and the bench.

    What it does: for the owed session — after the interlock (data red or the M17 kill switch
    tripped stages nothing) — fills and reconciles last night's orders, marks every book, resolves
    due decisions, stages mechanical stop exits, waits (bounded) for same-evening index, VIX, TRI
    and L2 data, builds the Commons, runs each manager in turn under the 08:30 IST next-session
    deadline, runs the control books, records the desk, and writes the scoreboard and the owner's
    digest. See `backtest.fm_job.run_m17_session`.
    What it assumes: the injected clock and settings are the run's (B10), the EOD pipeline has run
    for the session (the interlock checks it published), and the configured LLM is the Claude CLI
    on the subscription (`LLM_PROVIDER`), or the stub.
    What it never does: touch a real broker (the desk builds `SimBroker` accounts and nothing
    else), or run the live stream before M17.8's go: it is registered with ``dry_run=True``, so
    every entry goes to the ``m17-dry`` stream until the owner's go flips it and `--start S0` opens
    the live one (ops/runbooks/m17-fund-managers.md). The import is deferred like the others'.
    """
    from backtest.fm_job import run_m17_job

    run_m17_job(context, dry_run=M17_DRY_RUN)


#: Until M17.8's go (pre-registration §6, §9: the 5-session dry run passes, then the owner names
#: S0), the registered job ran the ``m17-dry`` stream only. The go flipped this to False in one
#: reviewed commit (owner, "Go for s0", Mon 2026-11-16 22:25 IST; S0 = 2026-11-18, D41 — the
#: 2026-11-17 start aborted before journaling M17_S0); the `--start S0` run opens the live stream
#: and the scheduler restart after it picks this up.
M17_DRY_RUN = False

#: The M17 desk (M17.7). 22:00 IST Monday to Friday — after the 18:30 EOD pipeline, the last
#: `tri_evening` attempt (21:30, which now lands NIFTY 500 for the bench too) and the 21:45 paper
#: session, so the interlock sees the session published and the bench its level. The budget runs
#: to the deadline: a manager unfinished by 08:30 IST on the next session misses it, so ten and a
#: half hours is the most a run can usefully take. A fire the scheduler missed may still start
#: within two hours (the managers' queue then has eight). It fetches nothing from NSE, so it holds
#: no host lease; the Commons fetcher and the model run on the Claude CLI subscription.
M17_FUND_MANAGERS = Job(
    name="m17_fund_managers",
    cron="0 22 * * mon-fri",
    fn=m17_fund_managers,
    timeout=timedelta(hours=10, minutes=30),
    description=(
        "Daily M17 fund-manager desk: interlock, Commons, managers, controls, marks (M17.7); "
        "the m17-dry stream until M17.8's go"
    ),
    misfire_grace=timedelta(hours=2),
)


def fundamentals_forward(context: JobContext) -> None:
    """The nightly fundamentals forward run (M14.3): the integrated results feed, kept current.

    What it does: plans the integrated-feed window from the `sync_state` watermark (the end of the
    contiguous run of fully published index windows, each complete only through the day before it
    was fetched) to yesterday, at most three new days a run, and drives it through the campaign's
    own `FundamentalsBackfillRunner` — index pages, then each in-universe filing's XBRL into L0 and
    the PIT store, a `PUBLISHED` unit never re-fetched. The done windows of the last week are
    re-read from L0 under their own keys, which retries any filing not yet published without a new
    index request. See `fundamentals_forward.run_fundamentals_forward`.
    What it assumes: the injected clock and settings are the run's (B10), and the integrated
    campaign has run at least once (with no watermark it raises rather than start the store).
    What it never does: swallow a refused host lease — `HostBusyError` propagates, so the run is
    FAILED naming the holder and the watermark stays put for the next night — or mark a window done
    whose index pages did not all publish. The import is deferred for the same reason the others
    are.
    """
    from dataplatform.ingest.fundamentals_forward import run_fundamentals_forward_job

    run_fundamentals_forward_job(context)


_FUNDAMENTALS_SOURCES: tuple[str, ...] = ("nse_integrated_filing_index", "nse_xbrl_filing")

#: The fundamentals forward run. 02:00 IST every day — results are disseminated on weekends too, and
#: at 02:00 yesterday is a complete dissemination day. It leases both NSE hosts, and this is the one
#: long gap neither is held in: `announcements_capture` (00:30, 45-minute budget) has released
#: `www.nseindia.com`, and the run is off both hosts by 04:45 — before the first-Sunday
#: `bse_ca_sweep` takes `www.nseindia.com` at 06:00, the Saturday `identity_refresh` takes the
#: archive host at 07:00 and the Saturday `ca_refresh` takes the site at 10:00 — and nowhere near
#: the 18:00-20:30 evening quiet window (`shareholding_poll` 18:05, `eod_pipeline` 18:30,
#: `daily_snapshot` 19:15, `nse_daily_capture` 20:00 and 23:00). Two things hold that end: the
#: job's own deadline (`fundamentals_forward.forward_deadline`, 04:45 for a night start, checked
#: between units) and a one-hour misfire grace, so a fire the scheduler missed never starts after
#: 03:00; the latest start plus the 2h45m budget is 05:45. Three peak days (840 filings on
#: 2026-05-29) at the 2.5 s spacing is under two hours. Lag is budgeted on the index only: its
#: newest row is dated by the new window's start, one a night; a filing's row is dated by its
#: filing date, and a quiet week of no filings is not a lag.
FUNDAMENTALS_FORWARD = Job(
    name="fundamentals_forward",
    cron="0 2 * * *",
    fn=fundamentals_forward,
    timeout=timedelta(hours=2, minutes=45),
    description="Nightly integrated-feed fundamentals: watermark → yesterday → PIT store (M14.3)",
    covers=_FUNDAMENTALS_SOURCES,
    sync_sources=("nse_integrated_filing_index",),
    max_lag_sessions=2,
    misfire_grace=timedelta(hours=1),
)


def fundamentals_lineage_backfill(context: JobContext) -> None:
    """DQ-ISIN Phase 2, one-shot: pre-2025 results filings the backfill skipped on a stale ISIN.

    What it does: reads the old results index's entries from the pages already in L0, keeps those
    whose stated ISIN the lineage walks (explained edges only, or a curated bond-ID filing alias) to
    one of the day's batch of checked-in NIFTY 500 names (91 names on 9/11 Nov, the 26 linked by
    M18.1 on 30 Nov/1 Dec), keys each to the ISIN live on its filing date, and fetches its XBRL
    through the campaign's runner under both NSE leases at the fetcher's polite rate. See
    `fundamentals_lineage_backfill.run_fundamentals_lineage_backfill`.
    What it assumes: the DQ-ISIN lineage resolver is deployed and `isin_lineage` is current.
    What it never does: request an index page, fetch an unlisted name, run on a day outside its
    `RUN_DAYS`, or start a filing after 17:45 IST. A refused lease propagates (FAILED, naming the
    holder). The import is deferred like the others.
    """
    from dataplatform.ingest.fundamentals_lineage_backfill import (
        run_fundamentals_lineage_backfill_job,
    )

    run_fundamentals_lineage_backfill_job(context)


#: One-shot, two batches. First (coordinator, 2026-11-06): 11:00 IST on Mon 2026-11-09 (after the
#: DQ-ISIN deploy) and 10:00 on Wed 2026-11-11 (resume), skipping Tue 2026-11-10, an NSE holiday;
#: 4,270 documents (sized 2026-11-06). Second (owner go 2026-11-27, D46): 10:00 on Mon 2026-11-30,
#: and 10:00 on Tue 2026-12-01 to resume; 1,195 documents (sized 2026-11-27). A crontab has no
#: year field, so the job itself refuses any other date (`RUN_DAYS`): next year's fires are no-ops.
#: Its own deadline stops starting filings at 17:45; the 15-minute misfire grace plus the 6h45m
#: budget end by 18:00, before `shareholding_poll` takes www.nseindia.com at 18:05. No daytime
#: job holds either NSE host. At 2.5 s spacing 1,000 documents is well under an hour.
FUNDAMENTALS_LINEAGE_BACKFILL = Job(
    name="fundamentals_lineage_backfill",
    cron="0 11 9 11 *; 0 10 11 11 *; 0 10 30 11 *; 0 10 1 12 *",
    fn=fundamentals_lineage_backfill,
    timeout=timedelta(hours=6, minutes=45),
    description=(
        "One-shot DQ-ISIN Phase 2: pre-2025 XBRL filings of NIFTY 500 names indexed under a "
        "retired or bond ISIN, keyed through the lineage (91 names Mon 9 / Wed 11 Nov 2026; "
        "26 names Mon 30 Nov / Tue 1 Dec 2026 only)"
    ),
    misfire_grace=timedelta(minutes=15),
    registered_at=datetime(2026, 11, 9, 9, 30, tzinfo=IST),
)


def fundamentals_host_refetch(context: JobContext) -> None:
    """DQ-XBRL, one-shot: the results filings refused on NSE's new archive host since 14 Nov.

    What it does: re-reads every done integrated-index window since 2026-11-14 from L0 and drives
    each filing not yet published — the ones `HostMismatchError` refused while
    `nsearchives.nseindia.in` was unregistered — through the forward job's runner, under the NSE
    leases, at the fetcher's polite rate. See `fundamentals_host_refetch`.
    What it assumes: the register lists the `.in` host for `nse_xbrl_filing` (owner go 2026-12-12).
    What it never does: request an index page, make more than 600 document requests, run on any day
    but Mon 2026-12-14, run twice, or start a filing after 17:45 IST. The import is deferred like
    the others.
    """
    from dataplatform.ingest.fundamentals_host_refetch import run_fundamentals_host_refetch_job

    run_fundamentals_host_refetch_job(context)


#: One-shot (owner go 2026-12-12): 15:00 IST on Mon 2026-12-14, the fallback for an operator's
#: `run-once` right after the deploy — whichever starts first runs, the other finds it in `job_run`
#: and returns. ~530 documents at 2.5 s is ~25 minutes; its own deadline stops starting filings at
#: 17:45, and the 15-minute grace plus the 2h45m budget end by 18:00, before `shareholding_poll`
#: takes www.nseindia.com at 18:05. No daytime job holds an NSE host.
FUNDAMENTALS_HOST_REFETCH = Job(
    name="fundamentals_host_refetch",
    cron="0 15 14 12 *",
    fn=fundamentals_host_refetch,
    timeout=timedelta(hours=2, minutes=45),
    description=(
        "One-shot DQ-XBRL: re-fetch the results XBRL filings refused on nsearchives.nseindia.in "
        "since 2026-11-14 (Mon 14 Dec 2026 only, at most 600 document requests)"
    ),
    misfire_grace=timedelta(minutes=15),
    registered_at=datetime(2026, 12, 14, 12, 0, tzinfo=IST),
)


#: Jobs that fire on named dates only, not on a recurring cadence. Their crons repeat a year apart,
#: past the health `LOOKBACK`, which is right: once their dates are behind them nothing is owed.
#: `test_scheduler_coverage` holds every *other* job to a gap inside the lookback.
ONE_SHOT_JOBS: frozenset[str] = frozenset(
    {FUNDAMENTALS_LINEAGE_BACKFILL.name, FUNDAMENTALS_HOST_REFETCH.name}
)


def postgres_backup(context: JobContext) -> None:
    """The nightly Postgres backup (M15.4): one `pg_dump -Fc`, then retention.

    What it does: dumps the live database to `BACKUP_ROOT/postgres/trading-<IST stamp>.dump` with a
    sidecar of its sha256, the migration ledger and the key tables' counts, then keeps the newest
    of each of the last 14 days and 8 ISO weeks — see `store.backup.run_postgres_backup`.
    What it assumes: the injected settings are the run's (B10), the client image is pulled.
    What it never does: put the DSN in an argv or a log line, or prune a file it did not write. A
    failed dump raises, so the run is FAILED and `failure_alerts` pages it. The import is deferred
    for the same reason the others are.
    """
    from dataplatform.store.backup import run_postgres_backup

    run_postgres_backup(context.settings, clock=context.clock)


#: The nightly dump. 05:30 IST every day — after the day's last writers have finished: the paper
#: session (21:45), `nse_daily_capture` (23:00), `announcements_capture` (00:30) and the
#: `fundamentals_forward` run, whose own deadline is 04:45; the Sunday `l0_verify` (03:00, 2h) is
#: done too. Clear of the 19:15-21:50 evening jobs and of Saturday's 09:00-11:00 refreshes. It
#: fetches nothing and holds no host lease; a dump is an MVCC snapshot, so a late writer still
#: running is consistent, just not included.
POSTGRES_BACKUP = Job(
    name="postgres_backup",
    cron="30 5 * * *",
    fn=postgres_backup,
    timeout=timedelta(minutes=30),
    description="Nightly pg_dump of the live database + 14 daily / 8 weekly retention (M15.4)",
)


def l0_backup(context: JobContext) -> None:
    """The nightly L0 protection step (M15.4): extend the lake's manifest, mirror if configured.

    What it does: appends the sha256 of every L0 file the manifest has not seen (L0 is write-once,
    so this is the day's new payloads), raises if a recorded file is gone, and — only when
    `BACKUP_L0_MIRROR` names a target — rsyncs L0 onto it without deleting anything. See
    `store.backup.run_l0_backup`.
    What it assumes: the injected settings are the run's (B10); `DATA_ROOT` is the real lake.
    What it never does: write into L0, re-hash the whole lake (the weekly `l0_verify` sweep does
    that), or pick a mirror itself. The import is deferred for the same reason the others are.
    """
    from dataplatform.store.backup import run_l0_backup

    run_l0_backup(context.settings, clock=context.clock)


#: 05:45 IST every day, after the dump and before the first-Sunday `bse_ca_sweep` (06:00). A
#: night's new L0 is megabytes; the hour budget is for the very first run, which hashes the
#: whole lake.
L0_BACKUP = Job(
    name="l0_backup",
    cron="45 5 * * *",
    fn=l0_backup,
    timeout=timedelta(hours=1),
    description="Nightly L0 sha256 manifest extension + optional rsync mirror (M15.4)",
)


def l0_s3_sync(context: JobContext) -> None:
    """The weekly L0 → S3 mirror (OPS): `ops/l0-s3-sync.sh sync`, then a sampled `verify`.

    What it does: uploads every settled L0 file whose key the SSE-C mirror lacks, then re-lists the
    mirror against the lake and re-downloads a random sample to compare by sha256; a verify that
    found only keys S3 lacks (files that settled mid-run) gets one more sync and verify. See
    `store.l0_s3_mirror.run_l0_s3_sync`.
    What it assumes: the script's untracked config (bucket env file, SSE-C key and fingerprint) is
    on this host and the host's instance role may write the bucket; `DATA_ROOT` is the real lake.
    What it never does: read the key, put it or the bucket in argv, a log or `job_run.error`,
    delete or overwrite an object, or run in the status app container — the scheduler runs on the
    host, which is where the AWS credentials are. The import is deferred like the others.
    """
    from dataplatform.store.l0_s3_mirror import run_l0_s3_sync

    run_l0_s3_sync(context.settings)


#: Sunday 10:00 IST: after the 03:00 `l0_verify` sweep and the 05:45 `l0_backup`, beside only
#: `macro_release_capture` (no AWS, no shared lock). Unhealthy when the last success is older than
#: eight days — a week plus a day of slack — or the newest run failed (`scheduler.health`).
L0_S3_SYNC = Job(
    name="l0_s3_sync",
    cron="0 10 * * sun",
    fn=l0_s3_sync,
    timeout=timedelta(hours=6),
    description="Weekly L0 → SSE-C S3 mirror: upload what S3 lacks, then a sampled verify (OPS)",
    max_success_age=timedelta(days=8),
    registered_at=datetime(2026, 11, 6, 18, 0, tzinfo=IST),
)


#: Every live Source Register row that no registered job keeps current, and why. The 2026-10-05
#: audit's root cause was not one broken job but sources that were simply never scheduled — the
#: register said `cadence: daily` and nothing ran them. A source belongs here only with a reason a
#: reviewer can check; `test_scheduler_registry` fails for a live row in neither place, and
#: `/status/jobs` serves this ledger so the gap is visible where operators look.
UNSCHEDULED: dict[str, str] = {
    "nse_mto": (
        "Superseded from 2019-09-30 by nse_sec_bhavdata_full; the delivery source set fetches MTO "
        "only for older sessions, so there is nothing new to take daily."
    ),
    "nse_financial_results_index": (
        "Receives no new periods after the quarter ended Dec-2024; every new results filing is on "
        "nse_integrated_filing_index, which fundamentals_forward keeps current. History stays the "
        "fundamentals_backfill campaign's (B1)."
    ),
    "nifty_index_close_snapshot": (
        "The niftyindices.com copy of the close-all file; the byte-identical NSE archive copy "
        "(nse_index_close_snapshot) is landed every weekday evening by index_close_evening, so "
        "this host's copy stays the register's fallback and is not fetched twice."
    ),
    "nse_announcement_attachment": (
        "Per-filing documents fetched on demand by the merger-terms campaign (M3.8); no job yet."
    ),
    "gdelt_doc_api": "Register status FAILED; nothing to schedule until it verifies.",
    "alfred_series_vintage": "Register status FAILED; nothing to schedule until it verifies.",
    "mospi_api": (
        "Register status FAILED (TLS needs unsafe legacy renegotiation); not worked around."
    ),
    "rbi_dbie": "Register status FAILED (certificate hostname mismatch); not worked around.",
}
# A DECLINED register row (screener_company_fundamentals, D12/D19) is not listed here: it is not
# a gap awaiting a job but a decision never to fetch, and `default_registry` refuses to schedule it.


@lru_cache(maxsize=1)
def _declined_source_ids() -> frozenset[str]:
    """The checked-in register's DECLINED source ids, read once per process.

    Cached for the life of the process: a change to `source_register.yaml` (declining or
    un-declining a source) reaches a running scheduler only after it is restarted.
    """
    return frozenset(declined_sources())


def lag_budgets(registry: JobRegistry) -> dict[str, int]:
    """`sync_state` source → the sessions it may fall behind, from every job that answers for it.

    Two jobs answering for one source is legal (a weekly and a daily refresh, say); the tighter
    budget wins, because the source is owed by whichever is due sooner.
    """
    budgets: dict[str, int] = {}
    for job in registry:
        for source in job.sync_sources:
            budgets[source] = min(budgets.get(source, job.max_lag_sessions), job.max_lag_sessions)
    return budgets


def default_registry() -> JobRegistry:
    """The registry a production scheduler process runs.

    A fresh object each call rather than a module-level singleton: two processes in one test, or a
    test that registers an extra job, must not be able to mutate what the next one sees.
    """
    return JobRegistry(
        [
            EOD_PIPELINE,
            DAILY_SNAPSHOT,
            CONSTITUENTS_SNAPSHOT,
            L0_VERIFY,
            IDENTITY_REFRESH,
            TRI_REFRESH,
            TRI_EVENING,
            INDEX_CLOSE_EVENING,
            INDEX_PRESS_REFRESH,
            CA_REFRESH,
            BSE_CA_SWEEP,
            PR_BUNDLE_L1,
            L2_EXTEND,
            SHARE_BASIS_GUARD,
            THIN_TRADING_LABEL,
            FBIL_REFERENCE_RATES,
            MACRO_RELEASE_CAPTURE,
            NSE_DAILY_CAPTURE,
            SHAREHOLDING_POLL,
            ANNOUNCEMENTS_CAPTURE,
            NEWS_CAPTURE,
            FAILURE_ALERTS,
            OPS_GUARDIAN,
            OWNER_ALERTS,
            OWNER_MORNING_SUMMARY,
            OWNER_WEEKLY_DECISIONS,
            PAPER_SESSION,
            M17_FUND_MANAGERS,
            FUNDAMENTALS_FORWARD,
            FUNDAMENTALS_LINEAGE_BACKFILL,
            FUNDAMENTALS_HOST_REFETCH,
            POSTGRES_BACKUP,
            L0_BACKUP,
            L0_S3_SYNC,
        ],
        declined=_declined_source_ids(),
    )
