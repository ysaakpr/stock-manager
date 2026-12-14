"""Every live source is scheduled or explicitly not — and a stop surfaces on the status surface.

The 2026-10-05 audit's root cause, as tests. The register said `cadence: daily` for the whole
bhavcopy family; `eod_pipeline` was registered but no process ever fired it, its source tuple held
one of the four, the TRI resume check never looked at the series' end, and `/status/sources` called
a source 21 sessions stale `healthy`. Each test below fails if one of those comes back:

* a live register row that no registered job `covers` and `UNSCHEDULED` does not explain;
* a job's declared coverage drifting from what its body actually fetches;
* a job with no `job_run` row reported as anything but NEVER_RAN, or a job whose newest success
  predates its newest due fire reported as anything but OVERDUE;
* a scheduled source behind its lag budget reported `healthy`;
* a source the register DECLINED on policy grounds (D12/D19) scheduled by any job.

Offline: no database, no network, no scheduler started.
"""

from __future__ import annotations

import os
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Final

import pytest

from dataplatform.clock import IST
from dataplatform.ingest import daily_capture
from dataplatform.ingest.backfill import SOURCE_SETS
from dataplatform.ingest.daily_snapshot import DEFAULT_SNAPSHOT_SET
from dataplatform.ingest.eod import DAILY_NSE_SOURCES
from dataplatform.ingest.fundamentals_backfill import LEASED_HOSTS as FUNDAMENTALS_HOSTS
from dataplatform.ingest.source_register import load as load_register
from dataplatform.scheduler import SchedulerRunner, build_scheduler
from dataplatform.scheduler.health import (
    LOOKBACK,
    JobHealthState,
    LastRuns,
    assess,
    last_due_fire,
)
from dataplatform.scheduler.registry import (
    ANNOUNCEMENTS_CAPTURE,
    BSE_CA_SWEEP,
    DAILY_SNAPSHOT,
    EOD_PIPELINE,
    FUNDAMENTALS_FORWARD,
    FUNDAMENTALS_LINEAGE_BACKFILL,
    INDEX_CLOSE_EVENING,
    NEWS_CAPTURE,
    NSE_DAILY_CAPTURE,
    ONE_SHOT_JOBS,
    SHAREHOLDING_POLL,
    TRI_EVENING,
    TRI_REFRESH,
    UNSCHEDULED,
    Job,
    JobRegistry,
    default_registry,
    lag_budgets,
)
from dataplatform.status.sync_state import SourceStatus, SyncState
from tests.conftest import SettingsLoader

#: Monday 2026-10-05, 20:00 IST — after the 18:30 EOD fire's 45-minute budget has elapsed.
MONDAY_EVENING: Final = datetime(2026, 10, 5, 20, 0, tzinfo=IST)


def _live_register_ids() -> set[str]:
    return {
        source.id
        for source in load_register().sources
        if source.era.end is None and source.cadence != "backfill_only" and not source.is_declined
    }


def _declined_ids() -> set[str]:
    return set(load_register().declined())


def _covered() -> set[str]:
    return {source for job in default_registry() for source in job.covers}


# ── unscheduled ─────────────────────────────────────────────────────────────────────────────


def test_every_live_source_is_scheduled_or_explained() -> None:
    """The guard the audit needed: `cadence: daily` with no job behind it fails the gate."""
    orphans = _live_register_ids() - _covered() - set(UNSCHEDULED)
    assert not orphans, (
        f"live register sources no job covers and UNSCHEDULED does not explain: {sorted(orphans)}"
    )


def test_coverage_and_the_ledger_name_real_sources_and_do_not_overlap() -> None:
    known = {source.id for source in load_register().sources}
    assert _covered() <= known, sorted(_covered() - known)
    assert set(UNSCHEDULED) <= known, sorted(set(UNSCHEDULED) - known)
    both = _covered() & set(UNSCHEDULED)
    assert not both, f"scheduled *and* listed unscheduled: {sorted(both)}"
    for source, reason in UNSCHEDULED.items():
        assert reason.strip(), f"{source} is unscheduled with no reason recorded"


def test_a_declined_source_is_neither_scheduled_nor_listed_as_a_gap() -> None:
    """D12/D19: declined is a decision, not a job waiting to be written."""
    declined = _declined_ids()
    assert "screener_company_fundamentals" in declined
    registry = default_registry()
    scheduled = {s for job in registry for s in (*job.covers, *job.sync_sources)}
    assert not declined & scheduled, sorted(declined & scheduled)
    assert not declined & set(UNSCHEDULED), sorted(declined & set(UNSCHEDULED))
    assert not declined & set(lag_budgets(registry))


def _job_for(source: str) -> Job:
    return Job(
        name="probe_job",
        cron="0 19 * * mon-fri",
        fn=lambda ctx: None,
        timeout=timedelta(minutes=1),
        covers=(source,),
        sync_sources=(source,),
    )


def test_the_registry_refuses_a_job_that_would_fetch_a_declined_source() -> None:
    with pytest.raises(ValueError, match="DECLINED"):
        JobRegistry([_job_for("screener_company_fundamentals")], declined=_declined_ids())


def test_the_decline_refusal_is_not_inverted() -> None:
    """A non-declined source is scheduled normally under the same declined set."""
    registry = JobRegistry([_job_for("nse_bhavcopy_udiff")], declined=_declined_ids())
    assert "probe_job" in registry


@pytest.mark.parametrize(
    "source", ["nse_bhavcopy_udiff", "nse_sec_bhavdata_full", "bse_bhavcopy_udiff", "nse_pr_bundle"]
)
def test_the_bhavcopy_family_is_scheduled_daily(source: str) -> None:
    """Named outright: the four sources the audit found stopped. A weekly job does not count."""
    daily = [
        job for job in default_registry() if source in job.covers and job.cron.endswith("mon-fri")
    ]
    assert daily, f"{source} has no weekday job"


@pytest.mark.parametrize(
    ("source", "job_name"),
    [("nse_corp_actions", "ca_refresh"), ("bse_corp_actions", "bse_ca_sweep")],
)
def test_the_corporate_action_feeds_are_scheduled_with_a_lag_budget(
    source: str, job_name: str
) -> None:
    """Held back from PR #35 until the lake rebuild; the store stopped at 2026-09-01 meanwhile."""
    registry = default_registry()
    assert source not in UNSCHEDULED
    assert source in registry.get(job_name).covers
    assert source in lag_budgets(registry)


def test_the_eod_jobs_coverage_is_what_its_body_fetches() -> None:
    """`covers` is a claim; this holds it to the source sets the pipeline actually drives."""
    register = load_register()
    session = date(2026, 10, 1)
    fetched = {
        SOURCE_SETS[name].build_request(session, register).fetch_source
        for name in DAILY_NSE_SOURCES
    }
    assert set(EOD_PIPELINE.covers) == fetched | {"nse_pr_bundle"}
    assert EOD_PIPELINE.sync_sources == DAILY_NSE_SOURCES


def test_the_snapshot_jobs_coverage_is_its_snapshot_set() -> None:
    assert set(DAILY_SNAPSHOT.covers) == {spec.source_id for spec in DEFAULT_SNAPSHOT_SET}


# ── the capture jobs (ops-daily-capture, 2026-10-06) ─────────────────────────────────────────

#: Register rows that serve only the latest session: a weekday without a capture is a day of
#: history nothing can recover (their `pit_notes`). Named outright, like the bhavcopy family.
PERISHABLE: Final = ("nse_fii_dii_flows", "nse_bulk_deals", "nse_block_deals")

#: The nine VERIFIED rows that had a parser and had never landed a byte, as of 2026-10-06.
NEVER_FETCHED: Final = (
    "nse_fii_dii_flows",
    "nse_bulk_deals",
    "nse_block_deals",
    "nse_shareholding_pattern",
    "nse_fo_bhavcopy",
    "nse_announcements",
    "bse_announcements",
    "curated_rss",
    "gdelt_v2_event_files",
)


@pytest.mark.parametrize(
    ("job", "sources"),
    [
        (NSE_DAILY_CAPTURE, daily_capture.NSE_DAILY_SOURCES),
        (SHAREHOLDING_POLL, daily_capture.SHAREHOLDING_SOURCES),
        (ANNOUNCEMENTS_CAPTURE, daily_capture.ANNOUNCEMENT_SOURCES),
        (NEWS_CAPTURE, daily_capture.NEWS_SOURCES),
    ],
    ids=lambda value: value.name if isinstance(value, Job) else "",
)
def test_each_capture_jobs_coverage_is_what_its_body_drives(
    job: Job, sources: tuple[str, ...]
) -> None:
    """`covers` is a claim; the body's own source tuple is what it actually fetches."""
    assert job.covers == sources
    assert job.sync_sources == sources


@pytest.mark.parametrize("source", NEVER_FETCHED)
def test_the_never_fetched_sources_are_scheduled_with_a_lag_budget(source: str) -> None:
    budgets = lag_budgets(default_registry())
    assert source not in UNSCHEDULED
    assert source in _covered()
    assert source in budgets


@pytest.mark.parametrize("source", PERISHABLE)
def test_a_perishable_source_is_captured_every_weekday_on_a_one_session_budget(
    source: str,
) -> None:
    jobs = [job for job in default_registry() if source in job.covers]
    assert any(job.cron.endswith("mon-fri") for job in jobs), f"{source} has no weekday job"
    assert lag_budgets(default_registry())[source] == 1


def _hosts_of(job: Job) -> set[str]:
    register = {row.id: row for row in load_register().sources}
    return {host for source in job.covers if source in register for host in register[source].hosts}


def _windows(job: Job, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    trigger = job.trigger(IST)
    windows: list[tuple[datetime, datetime]] = []
    previous: datetime | None = None
    cursor = start
    while True:
        fire = trigger.get_next_fire_time(previous, cursor)
        if fire is None or fire > end:
            return windows
        windows.append((fire, fire + job.timeout))
        previous, cursor = fire, fire + timedelta(seconds=1)


@pytest.mark.parametrize(
    "job",
    [
        NSE_DAILY_CAPTURE,
        SHAREHOLDING_POLL,
        ANNOUNCEMENTS_CAPTURE,
        NEWS_CAPTURE,
        TRI_EVENING,
        INDEX_CLOSE_EVENING,
        FUNDAMENTALS_FORWARD,
    ],
    ids=lambda job: job.name,
)
def test_a_capture_job_never_runs_while_another_job_holds_one_of_its_hosts(job: Job) -> None:
    """A host lease is refused, not queued: an overlap is a capture that silently does not happen.

    Checked over five weeks from a Monday, so the monthly first-Sunday BSE sweep is in the span.
    Hosts come from the register rows each job `covers`.
    """
    start = datetime(2026, 10, 5, 0, 0, tzinfo=IST)
    end = start + timedelta(weeks=5)
    mine = _windows(job, start, end)
    for other in default_registry():
        if other.name == job.name or not (_hosts_of(job) & _hosts_of(other)):
            continue
        for theirs_start, theirs_end in _windows(other, start - timedelta(days=1), end):
            for my_start, my_end in mine:
                assert my_end <= theirs_start or theirs_end <= my_start, (
                    f"{job.name} {my_start:%a %H:%M} overlaps {other.name} "
                    f"{theirs_start:%a %H:%M}-{theirs_end:%H:%M} on "
                    f"{sorted(_hosts_of(job) & _hosts_of(other))}"
                )


# ── the fundamentals forward job (M14.3) ────────────────────────────────────────────────────

NSE_HOSTS: Final = frozenset(
    {"www.nseindia.com", "nsearchives.nseindia.com", "nsearchives.nseindia.in"}
)

#: Jobs that lease an NSE host without every such host showing in their `covers` — `bse_ca_sweep`
#: runs `ca_refresh`'s NSE request under a lease on `www.nseindia.com` but covers only the BSE
#: feed, and `daily_snapshot` leases hosts its covered rows do not all name. Named so the generic
#: `covers`-derived check cannot miss them; every other NSE job is found from its register rows.
NSE_LEASE_HOLDERS_BY_BODY: Final = frozenset(
    {
        "bse_ca_sweep",
        "ca_refresh",
        "daily_snapshot",
        "eod_pipeline",
        "identity_refresh",
        "fundamentals_lineage_backfill",
        "fundamentals_host_refetch",
    }
)

#: 18:00-20:30 IST: the evening window in which the scheduler's NSE jobs run back to back and no
#: campaign may hold an NSE host (ops/gates/M11-index-valuation-backfill.md §5).
QUIET_WINDOW: Final = (time(18, 0), time(20, 30))


def _nse_lease_holders(registry: JobRegistry) -> list[Job]:
    return [
        job
        for job in registry
        if job.name in NSE_LEASE_HOLDERS_BY_BODY or _hosts_of(job) & NSE_HOSTS
    ]


def _worst_case(job: Job, start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    """Each fire to the latest the run can still hold its hosts: the latest start the scheduler
    allows (`Job.latest_start`, its misfire grace) plus the whole budget."""
    return [(fire, fire + job.latest_start + job.timeout) for fire, _ in _windows(job, start, end)]


def _clashes(job: Job, others: list[Job]) -> list[str]:
    """Every overlap of `job`'s worst case with another NSE job's fire + budget, over five weeks.

    Five weeks from a Monday so the first-Sunday `bse_ca_sweep` (06:00, ten-hour budget) is in the
    span. Both NSE hosts are treated as one: the forward job leases both for its whole run.
    """
    start = datetime(2026, 10, 5, 0, 0, tzinfo=IST)
    end = start + timedelta(weeks=5)
    mine = _worst_case(job, start, end)
    found: list[str] = []
    for other in others:
        if other.name == job.name:
            continue
        for theirs_start, theirs_end in _windows(other, start - timedelta(days=1), end):
            for my_start, my_end in mine:
                if my_start < theirs_end and theirs_start < my_end:
                    found.append(
                        f"{job.name} {my_start:%a %d %H:%M}-{my_end:%H:%M} overlaps {other.name} "
                        f"{theirs_start:%a %d %H:%M}-{theirs_end:%H:%M}"
                    )
    return found


def test_the_fundamentals_forward_job_is_registered_and_covers_the_integrated_feed() -> None:
    """Fails if the job is unregistered, or the feed it keeps current drops back into the ledger."""
    registry = default_registry()
    assert "fundamentals_forward" in registry
    job = registry.get("fundamentals_forward")
    assert job is FUNDAMENTALS_FORWARD
    assert set(job.covers) == {"nse_integrated_filing_index", "nse_xbrl_filing"}
    for source in job.covers:
        assert source not in UNSCHEDULED, source
    # The index is dated one row a night by window start, so it can carry a session budget; a
    # filing's row is dated by its filing date, and a week with no filings is not a lag.
    budgets = lag_budgets(registry)
    assert budgets["nse_integrated_filing_index"] == 2
    assert "nse_xbrl_filing" not in budgets
    # The superseded feed stays explained, not silently dropped.
    assert "nse_financial_results_index" in UNSCHEDULED


def test_the_fundamentals_forward_job_leases_exactly_the_nse_hosts_its_sources_live_on() -> None:
    assert set(FUNDAMENTALS_HOSTS) == NSE_HOSTS == _hosts_of(FUNDAMENTALS_FORWARD)


def test_the_fundamentals_forward_job_never_overlaps_an_nse_lease() -> None:
    """A host lease is refused, not queued: an overlap is a night's fundamentals that never land."""
    holders = _nse_lease_holders(default_registry())
    assert {
        "eod_pipeline",
        "daily_snapshot",
        "nse_daily_capture",
        "shareholding_poll",
        "announcements_capture",
        "identity_refresh",
        "ca_refresh",
        "bse_ca_sweep",
    } <= {job.name for job in holders}
    assert _clashes(FUNDAMENTALS_FORWARD, holders) == []


def test_a_late_fire_cannot_start_after_three_or_run_past_the_first_sunday_sweep(
    load_settings: SettingsLoader,
) -> None:
    """The misfire grace is what bounds a late start; the scheduler must actually be handed it."""
    assert FUNDAMENTALS_FORWARD.latest_start == timedelta(hours=1)
    fire = datetime(2026, 10, 4, 2, 0, tzinfo=IST)  # a first Sunday: bse_ca_sweep at 06:00
    latest_end = fire + FUNDAMENTALS_FORWARD.latest_start + FUNDAMENTALS_FORWARD.timeout
    assert (fire + FUNDAMENTALS_FORWARD.latest_start).time() == time(3, 0)
    assert latest_end.time() <= time(6, 0)
    scheduler = build_scheduler(SchedulerRunner(settings=load_settings(None)))
    scheduled = scheduler.get_job("fundamentals_forward")
    assert scheduled.misfire_grace_time == 3600
    # Every other job keeps its budget as its grace, as before.
    assert scheduler.get_job("eod_pipeline").misfire_grace_time == 45 * 60


def test_the_overlap_check_is_not_inverted() -> None:
    """The same check finds a clash for a job put in the evening, so a pass above means one.

    The 02:00 probe is the real slot *without* its one-hour misfire grace: its latest start is then
    its whole budget, and that worst case reaches the first-Sunday sweep and Saturday 07:00.
    """
    holders = _nse_lease_holders(default_registry())
    for cron in ("30 18 * * *", "0 20 * * mon-fri", "45 0 * * *", "0 6 * * sun", "0 2 * * *"):
        probe = Job(
            name="probe_forward",
            cron=cron,
            fn=lambda ctx: None,
            timeout=FUNDAMENTALS_FORWARD.timeout,
            covers=FUNDAMENTALS_FORWARD.covers,
        )
        assert _clashes(probe, holders), cron


def test_the_fundamentals_forward_job_stays_out_of_the_evening_quiet_window() -> None:
    start = datetime(2026, 10, 5, 0, 0, tzinfo=IST)
    windows = _worst_case(FUNDAMENTALS_FORWARD, start, start + timedelta(weeks=1))
    assert len(windows) == 7, "daily: results are disseminated on weekends too"
    for fire, end in windows:
        quiet_start = fire.replace(hour=QUIET_WINDOW[0].hour, minute=QUIET_WINDOW[0].minute)
        quiet_end = fire.replace(hour=QUIET_WINDOW[1].hour, minute=QUIET_WINDOW[1].minute)
        assert end <= quiet_start or quiet_end <= fire, f"{fire:%a %H:%M}-{end:%H:%M}"
        # Same calendar day as it fired: yesterday is complete when the run plans its window.
        assert end.date() == fire.date()


def test_the_nse_capture_fires_after_the_evening_publication_and_retries_the_same_night() -> None:
    """20:00 owes tonight's session; 23:00 is the last same-night chance before the files roll."""
    fires = [
        fire
        for fire, _ in _windows(
            NSE_DAILY_CAPTURE,
            MONDAY_EVENING.replace(hour=0),
            MONDAY_EVENING.replace(hour=23, minute=59),
        )
    ]
    assert [fire.hour for fire in fires] == [20, 23]
    assert all(fire.time() >= daily_capture.CAPTURE_CUTOFF for fire in fires)


def test_the_evening_tri_fires_each_weekday_clear_of_the_snapshots_niftyindices_lease() -> None:
    """M13.7: D's TRI the evening of D, never while `daily_snapshot` holds niftyindices.com.

    `daily_snapshot` leases niftyindices.com for the constituent files without listing that source
    in `covers`, so the generic overlap check above cannot see the clash; this one names it. A
    weekend fire would owe nothing new (the Saturday `tri_refresh` is the backstop, unchanged).
    """
    week = MONDAY_EVENING.replace(hour=0)
    fires = [fire for fire, _ in _windows(TRI_EVENING, week, week + timedelta(days=7))]
    assert [f"{fire:%a %H:%M}" for fire in fires] == [
        f"{day} {time}"
        for day in ("Mon", "Tue", "Wed", "Thu", "Fri")
        for time in ("19:50", "20:50", "21:30")
    ]
    # Every attempt, budget included, is over before the paper session decides D at 21:45.
    assert all(
        end.time() <= time(21, 45)
        for _, end in _windows(TRI_EVENING, week, week + timedelta(days=7))
    )
    snapshot = _windows(DAILY_SNAPSHOT, week, week + timedelta(days=7))
    for fire, end in _windows(TRI_EVENING, week, week + timedelta(days=7)):
        for theirs_start, theirs_end in snapshot:
            assert end <= theirs_start or theirs_end <= fire, f"{fire:%a %H:%M} overlaps"
    assert TRI_REFRESH.cron == "0 8 * * sat"
    # The weekday job owes the source daily, so its one-session budget is the one that binds.
    assert lag_budgets(default_registry())["nifty_tri_history"] == 1


def test_the_scheduler_fires_every_registered_job(load_settings: SettingsLoader) -> None:
    """A job in the registry that `build_scheduler` drops would be scheduled only on paper."""
    runner = SchedulerRunner(settings=load_settings(None))
    scheduler = build_scheduler(runner)
    ids = {job.id for job in scheduler.get_jobs()}
    assert set(default_registry().names()) <= ids


# ── silently skipped: job health ─────────────────────────────────────────────────────────────


def test_a_job_that_never_ran_is_never_ran() -> None:
    """`eod_pipeline` on this deployment until the audit: registered, never fired, invisible."""
    health = assess(EOD_PIPELINE, LastRuns(), now=MONDAY_EVENING, timezone=IST)
    assert health.state is JobHealthState.NEVER_RAN
    assert not health.healthy


def test_a_job_registered_after_its_last_fire_is_not_yet_due_until_its_next() -> None:
    """`bse_ca_sweep` merged 2026-10-05 23:56 IST, the evening after its first-Sunday fire.

    With no run it was NEVER_RAN for a month though nothing was ever owed; it is NOT_YET_DUE until
    Sunday 2026-11-01 06:00 IST plus its budget, and NEVER_RAN the moment that fire is due and
    unrun — the state a missed fire must still reach.
    """
    october = datetime(2026, 10, 24, 9, 0, tzinfo=IST)
    pending = assess(BSE_CA_SWEEP, LastRuns(), now=october, timezone=IST)
    assert pending.state is JobHealthState.NOT_YET_DUE and pending.healthy
    assert pending.due_since is None

    after_first_fire = datetime(2026, 11, 1, 16, 1, tzinfo=IST)  # 06:00 + 10 h budget, passed
    missed = assess(BSE_CA_SWEEP, LastRuns(), now=after_first_fire, timezone=IST)
    assert missed.state is JobHealthState.NEVER_RAN and not missed.healthy

    # Without the registration instant the 2026-10-04 fire counts, as it always did.
    unregistered = Job(
        name="bse_ca_sweep_copy", cron=BSE_CA_SWEEP.cron, fn=BSE_CA_SWEEP.fn,
        timeout=BSE_CA_SWEEP.timeout,
    )  # fmt: skip
    assert assess(unregistered, LastRuns(), now=october, timezone=IST).state is (
        JobHealthState.NEVER_RAN
    )


def test_the_lookback_reaches_past_every_registered_crons_longest_gap() -> None:
    """Two first Sundays can be 35 days apart; a 31-day lookback lost `bse_ca_sweep`'s due fire."""
    start = datetime(2026, 1, 1, tzinfo=IST)
    end = start + timedelta(days=2 * 366)
    for job in default_registry():
        if job.name in ONE_SHOT_JOBS:
            continue  # named dates, a year apart by construction (see the one-shot test below)
        trigger = job.trigger(IST)
        fires: list[datetime] = []
        previous: datetime | None = None
        cursor = start
        while True:
            fire = trigger.get_next_fire_time(previous, cursor)
            if fire is None or fire > end:
                break
            fires.append(fire)
            previous, cursor = fire, fire + timedelta(seconds=1)
        gaps = [later - earlier for earlier, later in pairwise(fires)]
        assert max(gaps) + job.timeout < LOOKBACK, job.name


def test_a_sunday_sweep_between_distant_fires_still_has_a_due_fire() -> None:
    """2026-12-05 is 34 days after the 2026-11-01 fire: still due, so a failure can be OVERDUE."""
    ran = datetime(2026, 11, 1, 6, 0, 2, tzinfo=IST)
    runs = LastRuns(last_state="SUCCEEDED", last_started_at=ran, last_success_at=ran)
    late = datetime(2026, 12, 5, 12, 0, tzinfo=IST)
    assert last_due_fire(BSE_CA_SWEEP, late, IST) == datetime(2026, 11, 1, 6, 0, tzinfo=IST)
    assert assess(BSE_CA_SWEEP, runs, now=late, timezone=IST).state is JobHealthState.OK


def test_a_job_whose_last_success_predates_its_due_fire_is_overdue() -> None:
    three_weeks_ago = datetime(2026, 9, 14, 19, 15, tzinfo=IST)
    runs = LastRuns(
        last_state="SUCCEEDED", last_started_at=three_weeks_ago, last_success_at=three_weeks_ago
    )
    health = assess(EOD_PIPELINE, runs, now=MONDAY_EVENING, timezone=IST)
    assert health.state is JobHealthState.OVERDUE
    assert health.due_since == datetime(2026, 10, 5, 18, 30, tzinfo=IST)


def test_a_job_that_ran_at_its_fire_is_ok_and_one_inside_its_budget_is_not_late() -> None:
    fired = datetime(2026, 10, 5, 18, 30, 0, 50_000, tzinfo=IST)
    runs = LastRuns(last_state="SUCCEEDED", last_started_at=fired, last_success_at=fired)
    assert assess(EOD_PIPELINE, runs, now=MONDAY_EVENING, timezone=IST).state is JobHealthState.OK

    # At 18:40 today's fire is still inside its 45-minute budget, so Friday's run is what is owed.
    friday = datetime(2026, 10, 2, 18, 30, 1, tzinfo=IST)
    earlier = LastRuns(last_state="SUCCEEDED", last_started_at=friday, last_success_at=friday)
    at_1840 = datetime(2026, 10, 5, 18, 40, tzinfo=IST)
    assert last_due_fire(EOD_PIPELINE, at_1840, IST) == datetime(2026, 10, 2, 18, 30, tzinfo=IST)
    assert assess(EOD_PIPELINE, earlier, now=at_1840, timezone=IST).state is JobHealthState.OK


def test_a_failed_newest_attempt_is_failing_even_with_an_older_success() -> None:
    runs = LastRuns(
        last_state="FAILED",
        last_started_at=datetime(2026, 10, 5, 18, 30, tzinfo=IST),
        last_error="EodPipelineError: ...",
        last_success_at=datetime(2026, 10, 1, 18, 30, tzinfo=IST),
    )
    health = assess(EOD_PIPELINE, runs, now=MONDAY_EVENING, timezone=IST)
    assert health.state is JobHealthState.FAILING


def test_a_lock_skip_is_judged_by_the_success_behind_it() -> None:
    """SKIPPED_LOCKED means another process ran it; with no success since the fire, still late."""
    skipped = datetime(2026, 10, 5, 18, 30, tzinfo=IST)
    stale = LastRuns(
        last_state="SKIPPED_LOCKED",
        last_started_at=skipped,
        last_success_at=datetime(2026, 9, 1, 18, 30, tzinfo=IST),
    )
    assert assess(EOD_PIPELINE, stale, now=MONDAY_EVENING, timezone=IST).state is (
        JobHealthState.OVERDUE
    )


# ── silently skipped: source lag ─────────────────────────────────────────────────────────────


def _status(*, lag: int | None, budget: int | None) -> SourceStatus:
    return SourceStatus(
        source="nse_bhavcopy",
        last_success_date=date(2026, 9, 1),
        last_success_at=None,
        latest_date=date(2026, 9, 1),
        lag_days=None,
        lag_sessions=lag,
        failure_streak=0,
        last_failure_date=None,
        last_error=None,
        last_failure_retryable=None,
        counts={SyncState.PUBLISHED: 3760},
        max_lag_sessions=budget,
    )


def test_a_scheduled_source_three_weeks_behind_is_not_healthy() -> None:
    """The audit's exact reading: 21 sessions behind, no failures — and it said healthy."""
    stale = _status(lag=21, budget=lag_budgets(default_registry())["nse_bhavcopy"])
    assert stale.overdue
    assert not stale.healthy


def test_a_scheduled_source_one_session_behind_is_healthy() -> None:
    """Before tonight's run, yesterday's success is one session behind — and on time."""
    assert _status(lag=1, budget=1).healthy
    assert not _status(lag=2, budget=1).healthy


def test_an_unmeasurable_lag_on_a_scheduled_source_is_overdue() -> None:
    assert _status(lag=None, budget=1).overdue


def test_an_unscheduled_source_is_not_overdue_by_lag() -> None:
    """No job owes it, so lag alone cannot make it late; its failures still can."""
    assert _status(lag=21, budget=None).healthy


def test_every_daily_price_source_has_a_one_session_budget() -> None:
    budgets = lag_budgets(default_registry())
    for source in ("nse_bhavcopy", "nse_delivery", "bse_bhavcopy"):
        assert budgets[source] == 1, source
    assert timedelta(minutes=45) == EOD_PIPELINE.timeout


# ── the process that fires them ──────────────────────────────────────────────────────────────

REPO: Final = Path(__file__).resolve().parents[2]


def test_a_unit_runs_the_whole_scheduler_and_restarts_it() -> None:
    """The audit's ops root cause: the only unit installed ran `run-once daily_snapshot`.

    A registry is a schedule only if a process fires it. This holds the checked-in unit to running
    `scheduler run` — every registered job — and to coming back when it dies.
    """
    unit = (REPO / "ops/systemd/scheduler.service").read_text()
    lines = {
        line.split("=", 1)[0]: line.split("=", 1)[1] for line in unit.splitlines() if "=" in line
    }
    assert lines["Restart"] == "always"
    assert "Environment=DATA_ROOT=/" in unit and "Environment=SNAPSHOT_EXPECT_LAKE_ROOT=/" in unit
    wrapper = REPO / "ops" / Path(lines["ExecStart"]).name
    assert wrapper.is_file() and os.access(wrapper, os.X_OK)
    assert "-m dataplatform.scheduler run\n" in wrapper.read_text()
    assert "run-once" not in wrapper.read_text()


def test_installing_the_scheduler_retires_the_single_job_timer() -> None:
    script = (REPO / "ops/systemd/install-scheduler.sh").read_text()
    assert "disable --now daily-snapshot.timer" in script
    assert "enable --now scheduler.service" in script


def test_the_lineage_backfill_fires_only_on_its_run_days_and_clears_the_nse_leases() -> None:
    """DQ-ISIN Phase 2: Mon 9 Nov 2026 at 11:00 and Wed 11 Nov at 10:00 (never the Tuesday
    holiday), then the M18.1 batch on Mon 30 Nov and Tue 1 Dec at 10:00; each off both NSE hosts
    before `shareholding_poll` takes one at 18:05, and clear of every other NSE lease holder."""
    from dataplatform.ingest.fundamentals_lineage_backfill import RUN_DAYS

    trigger = FUNDAMENTALS_LINEAGE_BACKFILL.trigger(IST)
    fires: list[datetime] = []
    previous: datetime | None = None
    cursor = datetime(2026, 11, 1, tzinfo=IST)
    while (fire := trigger.get_next_fire_time(previous, cursor)) is not None and fire.year == 2026:
        fires.append(fire)
        previous, cursor = fire, fire + timedelta(seconds=1)
    assert [f.date() for f in fires] == sorted(RUN_DAYS)
    assert [f.time() for f in fires] == [time(11, 0), time(10, 0), time(10, 0), time(10, 0)]
    assert date(2026, 11, 10) not in RUN_DAYS
    for fire in fires:
        latest_end = fire + FUNDAMENTALS_LINEAGE_BACKFILL.latest_start
        latest_end += FUNDAMENTALS_LINEAGE_BACKFILL.timeout
        assert latest_end.time() <= time(18, 0)
    # Its fires against every other NSE lease holder's fire + budget over each batch's week.
    holders = _nse_lease_holders(default_registry())
    assert FUNDAMENTALS_LINEAGE_BACKFILL in holders
    weeks = (
        (datetime(2026, 11, 8, tzinfo=IST), datetime(2026, 11, 12, tzinfo=IST)),
        (datetime(2026, 11, 29, tzinfo=IST), datetime(2026, 12, 2, tzinfo=IST)),
    )
    for week in weeks:
        mine = _worst_case(FUNDAMENTALS_LINEAGE_BACKFILL, *week)
        assert len(mine) == 2
        for other in holders:
            if other is FUNDAMENTALS_LINEAGE_BACKFILL:
                continue
            for theirs_start, theirs_end in _windows(other, week[0] - timedelta(days=1), week[1]):
                for my_start, my_end in mine:
                    assert my_end <= theirs_start or theirs_end <= my_start, (
                        f"{my_start:%a %H:%M} overlaps {other.name} {theirs_start:%a %H:%M}"
                    )


def test_the_lineage_backfill_fires_next_year_are_refused_by_the_job() -> None:
    """A crontab has no year: every 2027 fire is on a date outside `RUN_DAYS`, so it is a no-op."""
    from dataplatform.ingest.fundamentals_lineage_backfill import RUN_DAYS

    trigger = FUNDAMENTALS_LINEAGE_BACKFILL.trigger(IST)
    fires: list[datetime] = []
    previous: datetime | None = None
    cursor = datetime(2027, 1, 1, tzinfo=IST)
    while (fire := trigger.get_next_fire_time(previous, cursor)) is not None and fire.year == 2027:
        fires.append(fire)
        previous, cursor = fire, fire + timedelta(seconds=1)
    assert len(fires) == 4
    assert not {f.date() for f in fires} & RUN_DAYS
