"""DQ-XBRL: the one-shot re-fetch of the results filings refused on NSE's `.in` host since 14 Nov.

Offline: the row reader, the plan runner and the "already ran" check are injected, and the
transport is scripted. What is proved: the plan re-reads only done windows from 2026-11-14 and never
plans a new one (so no index request); the transport refuses `www.nseindia.com` and anything past
the 600-request cap; the runner is told to stop while the cap still covers a filing's retries; the
job runs only on its day, never twice, and fails loud on a 403 park.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date, datetime, time, timedelta
from typing import Any, Final

import pytest

from dataplatform.clock import IST, FrozenClock
from dataplatform.config import Settings
from dataplatform.ingest.fetcher import FetchResponse
from dataplatform.ingest.fundamentals_backfill import FundamentalsBackfillReport, ParkReason
from dataplatform.ingest.fundamentals_forward import ForwardPlan, IndexPageRow, Window, reread_plan
from dataplatform.ingest.fundamentals_host_refetch import (
    COMMAND,
    DEADLINE,
    DOCUMENT_HOSTS,
    MAX_DOCUMENT_REQUESTS,
    RUN_DAYS,
    SINCE,
    BudgetedTransport,
    HostRefetchError,
    RequestBudgetError,
    run_fundamentals_host_refetch,
)
from dataplatform.scheduler.registry import FUNDAMENTALS_HOST_REFETCH, ONE_SHOT_JOBS
from dataplatform.status.sync_state import SyncState
from tests.conftest import SettingsLoader

RUN_DAY: Final = date(2026, 12, 14)
START: Final = datetime(2026, 12, 14, 13, 0, tzinfo=IST)
PAGES: Final = 6
IN_URL: Final = "https://nsearchives.nseindia.in/corporate/xbrl/X_WEB.xml"
COM_URL: Final = "https://nsearchives.nseindia.com/corporate/xbrl/Y_WEB.xml"
INDEX_URL: Final = "https://www.nseindia.com/api/integrated-filing-results?type=Integrated"


@pytest.fixture
def settings(load_settings: SettingsLoader) -> Settings:
    return load_settings(None)


def _window(start: date, end: date, *, failed: Sequence[int] = ()) -> list[IndexPageRow]:
    return [
        IndexPageRow(
            from_date=start,
            to_date=end,
            page=page,
            state=SyncState.FAILED if page in failed else SyncState.PUBLISHED,
            fetched_on=end + timedelta(days=1),
        )
        for page in range(1, PAGES + 1)
    ]


def _rows() -> list[IndexPageRow]:
    """October monthly, then the forward job's nightly windows through 13 Dec."""
    rows = _window(date(2025, 3, 1), date(2026, 10, 31))
    day = date(2026, 11, 1)
    while day <= date(2026, 12, 13):
        rows += _window(day, day)
        day += timedelta(days=1)
    return rows


class _Inner:
    """A transport that answers 200 to anything and records what it was asked."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def request(
        self, method: str, url: str, *, headers: Any, timeout: float, payload: bytes | None = None
    ) -> FetchResponse:
        self.urls.append(url)
        return FetchResponse(status_code=200, body=b"<x/>", headers={}, url=url)


class _Runner:
    """Stands in for `run_forward_plan`: records its arguments, spends requests, returns."""

    def __init__(
        self,
        report: FundamentalsBackfillReport,
        *,
        requests: int = 0,
        during: Callable[[FrozenClock], None] | None = None,
    ) -> None:
        self.report = report
        self.requests = requests
        self.during = during
        self.calls: list[dict[str, Any]] = []
        self.stops: list[bool] = []

    def __call__(
        self, settings: Settings, clock: FrozenClock, plan: ForwardPlan, **kwargs: Any
    ) -> FundamentalsBackfillReport:
        self.calls.append({"plan": plan, **kwargs})
        transport = kwargs["transport"]
        self.stops.append(kwargs["should_stop"]())
        for _ in range(self.requests):
            if kwargs["should_stop"]():
                break
            transport.request("GET", IN_URL, headers={}, timeout=1.0)
        if self.during is not None:
            self.during(clock)
        self.stops.append(kwargs["should_stop"]())
        return self.report


def _run(
    settings: Settings,
    runner: _Runner,
    *,
    clock: FrozenClock | None = None,
    already: bool = False,
    inner: _Inner | None = None,
) -> FundamentalsBackfillReport | None:
    return run_fundamentals_host_refetch(
        settings,
        FrozenClock(START) if clock is None else clock,
        read_rows=lambda _: _rows(),
        run_plan=runner,
        already_ran=lambda _: already,
        transport=_Inner() if inner is None else inner,
    )


def _clean(published: int = 528) -> FundamentalsBackfillReport:
    return FundamentalsBackfillReport(index_requested=0, filings_published=published)


# ── the plan ──────────────────────────────────────────────────────────────────────────────────


def test_the_plan_rereads_only_done_windows_since_the_cutover_and_plans_no_new_day() -> None:
    plan = reread_plan(_rows(), since=SINCE, through=date(2026, 12, 13))
    assert plan is not None
    assert plan.new is None  # no new window: no index page is requested
    assert plan.reread[0] == Window(date(2026, 11, 14), date(2026, 11, 14))
    assert plan.reread[-1] == Window(date(2026, 12, 13), date(2026, 12, 13))
    assert len(plan.reread) == 30
    assert all(window.to_date >= SINCE for window in plan.reread)


def test_a_window_that_is_not_done_is_not_reread() -> None:
    rows = [r for r in _rows() if r.from_date != date(2026, 11, 20)]
    rows += _window(date(2026, 11, 20), date(2026, 11, 20), failed=(3,))
    plan = reread_plan(rows, since=SINCE, through=date(2026, 12, 13))
    assert plan is not None
    assert Window(date(2026, 11, 20), date(2026, 11, 20)) not in plan.reread


def test_a_window_ending_before_the_cutover_is_not_reread() -> None:
    plan = reread_plan(_rows(), since=SINCE, through=date(2026, 12, 13))
    assert plan is not None
    assert Window(date(2026, 11, 13), date(2026, 11, 13)) not in plan.reread


# ── the budgeted transport ────────────────────────────────────────────────────────────────────


def test_the_transport_refuses_an_index_request() -> None:
    inner = _Inner()
    budget = BudgetedTransport(inner, allowed=DOCUMENT_HOSTS, limit=10)
    with pytest.raises(RequestBudgetError, match="may not request"):
        budget.request("GET", INDEX_URL, headers={}, timeout=1.0)
    assert inner.urls == [] and budget.used == 0


def test_the_transport_counts_both_archive_hosts_and_refuses_past_the_cap() -> None:
    inner = _Inner()
    budget = BudgetedTransport(inner, allowed=DOCUMENT_HOSTS, limit=3)
    for url in (IN_URL, COM_URL, IN_URL):
        budget.request("GET", url, headers={}, timeout=1.0)
    assert budget.used == 3 and budget.remaining == 0
    with pytest.raises(RequestBudgetError, match="budget of 3"):
        budget.request("GET", IN_URL, headers={}, timeout=1.0)
    assert len(inner.urls) == 3


def test_the_cap_is_the_owners_and_the_index_host_is_not_allowed() -> None:
    assert MAX_DOCUMENT_REQUESTS == 600
    assert {"nsearchives.nseindia.com", "nsearchives.nseindia.in"} == DOCUMENT_HOSTS


# ── the job ───────────────────────────────────────────────────────────────────────────────────


def test_a_clean_run_drives_the_reread_plan_with_the_budget_and_no_requeues(
    settings: Settings,
) -> None:
    runner = _Runner(_clean(), requests=5)
    inner = _Inner()
    report = _run(settings, runner, inner=inner)
    assert report is runner.report
    (call,) = runner.calls
    assert call["plan"].new is None
    assert call["command"] == COMMAND
    assert call["requeues"] is False
    assert call["max_filings"] == MAX_DOCUMENT_REQUESTS
    assert isinstance(call["transport"], BudgetedTransport)
    assert len(inner.urls) == 5


def test_the_runner_is_stopped_while_the_cap_still_covers_a_filings_retries(
    settings: Settings,
) -> None:
    runner = _Runner(_clean(), requests=MAX_DOCUMENT_REQUESTS + 50)
    inner = _Inner()
    with pytest.raises(HostRefetchError, match="600-request cap"):
        _run(settings, runner, inner=inner)
    assert len(inner.urls) == MAX_DOCUMENT_REQUESTS - settings.http_max_attempts + 1
    assert len(inner.urls) <= MAX_DOCUMENT_REQUESTS


def test_the_deadline_stops_the_run_and_fails_it(settings: Settings) -> None:
    runner = _Runner(
        _clean(), during=lambda c: c.freeze_at(datetime.combine(RUN_DAY, DEADLINE, IST))
    )
    with pytest.raises(HostRefetchError, match="17:45 deadline"):
        _run(settings, runner)
    assert runner.stops == [False, True]


def test_a_403_park_fails_the_job(settings: Settings) -> None:
    report = FundamentalsBackfillReport(
        index_requested=0,
        park_reason=ParkReason.FORBIDDEN_SPIKE,
        park_detail="FORBIDDEN_SPIKE: a 403 spike hard-stopped the fetch",
    )
    with pytest.raises(HostRefetchError, match="parked"):
        _run(settings, _Runner(report))


def test_it_runs_only_on_its_day(settings: Settings) -> None:
    runner = _Runner(_clean())
    clock = FrozenClock(START + timedelta(days=1))
    assert _run(settings, runner, clock=clock) is None
    assert runner.calls == []


def test_it_never_runs_twice(settings: Settings) -> None:
    runner = _Runner(_clean())
    assert _run(settings, runner, already=True) is None
    assert runner.calls == []


# ── its schedule ──────────────────────────────────────────────────────────────────────────────


def _fires(year: int) -> list[datetime]:
    trigger = FUNDAMENTALS_HOST_REFETCH.trigger(IST)
    fires: list[datetime] = []
    previous: datetime | None = None
    cursor = datetime(year, 1, 1, tzinfo=IST)
    while (fire := trigger.get_next_fire_time(previous, cursor)) is not None and fire.year == year:
        fires.append(fire)
        previous, cursor = fire, fire + timedelta(seconds=1)
    return fires


def test_it_fires_once_on_its_day_and_is_off_the_nse_hosts_by_18_00() -> None:
    (fire,) = _fires(2026)
    assert fire.date() in RUN_DAYS
    latest_end = fire + FUNDAMENTALS_HOST_REFETCH.latest_start + FUNDAMENTALS_HOST_REFETCH.timeout
    assert latest_end.time() <= time(18, 0)
    assert FUNDAMENTALS_HOST_REFETCH.name in ONE_SHOT_JOBS


def test_next_years_fire_is_refused_by_the_job() -> None:
    (fire,) = _fires(2027)
    assert fire.date() not in RUN_DAYS
