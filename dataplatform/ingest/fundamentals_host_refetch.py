"""DQ-XBRL, one-shot: re-fetch the results filings refused while NSE's new archive host was unknown.

From 2026-11-14 (first: IF214214) every integrated-index capture links its XBRL document on
`nsearchives.nseindia.in`, a host `nse_xbrl_filing` was not registered for, so the fetcher refused
each one with `HostMismatchError` before any request and `sync_state` recorded it `FAILED`. The
register now lists that host for this source (`extra_hosts`, owner go 2026-12-12), and the nightly
`fundamentals_forward` picks up what its seven-day re-read horizon still covers. Everything older
than that would never be asked for again; this job is the owner-approved way back in (a §3.3
campaign, capped at `MAX_DOCUMENT_REQUESTS` document requests).

**What it does.** Re-reads every done integrated-index window that ends on or after `SINCE` from the
pages already in L0 (`fundamentals_forward.reread_plan`: no index request), and drives each entry
not yet `PUBLISHED` through the forward job's own runner and wiring — the fetcher's leases, polite
rate and 403 hard stop; XBRL into L0, parse, the PIT store, `sync_state` per filing. One run, one
rate limiter, one set of leases.

**What bounds it.** Three things, each independent of the others:

* the transport refuses any request to a host outside `DOCUMENT_HOSTS` — so the run cannot request
  an index page even if a stored one were missing — and any document request past the cap;
* the runner stops starting filings once the remaining budget could not cover one filing's full
  retry allowance, and is also given the cap as `max_filings`;
* it runs only on `RUN_DAYS`, never twice (a second fire finds the first in `job_run` and returns),
  and starts no filing after `DEADLINE` (IST), clear of the 18:05 NSE evening jobs.

**What it never does.** Plan a new index window, run the one-time re-queues (the nightly job owns
them), retry a 403 or carry on after a spike (the runner parks and this raises), or fetch from any
host the register does not list for the source.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Final
from urllib.parse import urlsplit

from dataplatform.clock import Clock
from dataplatform.config import Settings
from dataplatform.ingest.fetcher import FetchError, FetchResponse, HttpxTransport, Transport
from dataplatform.ingest.fundamentals_backfill import FundamentalsBackfillReport
from dataplatform.ingest.fundamentals_forward import (
    IndexPageRow,
    read_index_rows,
    reread_plan,
    run_forward_plan,
)
from dataplatform.ingest.source_register import load as load_register
from dataplatform.ingest.tls import load_extra_chains
from dataplatform.logging import get_logger
from dataplatform.store.db import connection

if TYPE_CHECKING:  # a runtime import would cycle through the registry
    from dataplatform.scheduler.registry import JobContext

__all__ = [
    "COMMAND",
    "DEADLINE",
    "DOCUMENT_HOSTS",
    "MAX_DOCUMENT_REQUESTS",
    "RUN_DAYS",
    "SINCE",
    "BudgetedTransport",
    "HostRefetchError",
    "RequestBudgetError",
    "run_fundamentals_host_refetch",
    "run_fundamentals_host_refetch_job",
]

_LOG = get_logger(__name__)

#: The lease holder's command and the job name.
COMMAND: Final = "fundamentals_host_refetch"

#: The first dissemination day whose documents NSE linked on the `.in` archive host.
SINCE: Final = date(2026, 11, 14)

#: The only day the job runs (owner go 2026-12-12, for Mon 14 Dec 2026). A crontab has no year, so
#: next year's fire is refused here.
RUN_DAYS: Final = frozenset({date(2026, 12, 14)})

#: No filing is started at or after this time (IST): the NSE evening jobs begin at 18:05.
DEADLINE: Final = time(17, 45)

#: The owner's cap on document requests for the whole campaign (go 2026-12-12).
MAX_DOCUMENT_REQUESTS: Final = 600

#: The only hosts this run may request: the XBRL archive, on both of NSE's domains. Index pages are
#: re-read from L0, so `www.nseindia.com` is deliberately absent.
DOCUMENT_HOSTS: Final = frozenset({"nsearchives.nseindia.com", "nsearchives.nseindia.in"})

_JOB_RUNS_SQL: Final = (
    "SELECT count(*) FROM job_run "
    "WHERE job_name = %s AND state NOT IN ('RUNNING', 'SKIPPED_LOCKED')"
)


class HostRefetchError(RuntimeError):
    """The run parked on a 403 spike, or stopped with filings still owed; the job is FAILED."""


class RequestBudgetError(FetchError):
    """A request this run may not make: a host outside `DOCUMENT_HOSTS`, or one past the cap.

    A `FetchError` but not a retryable one, so the fetcher gives up at once; raised before the
    request reaches the network.
    """


class BudgetedTransport:
    """A transport that counts every request and refuses those the campaign was not approved for.

    What it does: passes a request to `inner` only when its host is in `allowed` and fewer than
    `limit` requests to those hosts have been made; counts it either way it goes out.
    What it assumes: it is the only transport the run's fetcher uses (one per fetcher).
    What it never does: retry, wait or change a header — the fetcher owns all of that.
    """

    def __init__(self, inner: Transport, *, allowed: frozenset[str], limit: int) -> None:
        if limit < 0:
            raise ValueError(f"limit must be >= 0, got {limit}")
        self._inner = inner
        self._allowed = allowed
        self._limit = limit
        self.requests: Counter[str] = Counter()

    @property
    def used(self) -> int:
        """Requests made so far, over every allowed host."""
        return sum(self.requests.values())

    @property
    def remaining(self) -> int:
        """Requests the cap still allows."""
        return max(self._limit - self.used, 0)

    def request(
        self,
        method: str,
        url: str,
        *,
        headers: Mapping[str, str],
        timeout: float,
        payload: bytes | None = None,
    ) -> FetchResponse:
        """One request, if this campaign may make it; `RequestBudgetError` otherwise."""
        host = urlsplit(url).hostname or ""
        if host not in self._allowed:
            raise RequestBudgetError(
                f"{COMMAND}: {url} is on {host!r}, which this run may not request "
                f"(allowed: {', '.join(sorted(self._allowed))})"
            )
        if self.used >= self._limit:
            raise RequestBudgetError(
                f"{COMMAND}: the approved budget of {self._limit} document requests is spent; "
                f"{url} was not requested"
            )
        self.requests[host] += 1
        return self._inner.request(method, url, headers=headers, timeout=timeout, payload=payload)


def _already_ran(settings: Settings) -> bool:
    """Whether a run of this job has already finished (in any state but a lock skip)."""
    with connection(settings) as conn:
        row = conn.execute(_JOB_RUNS_SQL, (COMMAND,)).fetchone()
    return bool(row and row[0])


def _real_transport() -> Transport:
    return HttpxTransport(extra_chains=load_extra_chains(load_register()))


RunPlan = Callable[..., FundamentalsBackfillReport]


def run_fundamentals_host_refetch(
    settings: Settings,
    clock: Clock,
    *,
    read_rows: Callable[[Settings], Sequence[IndexPageRow]] = read_index_rows,
    run_plan: RunPlan = run_forward_plan,
    already_ran: Callable[[Settings], bool] = _already_ran,
    transport: Transport | None = None,
    max_attempts: int | None = None,
) -> FundamentalsBackfillReport | None:
    """The one-shot re-fetch: re-read windows since `SINCE`, fetch what is owed, under the cap.

    What it does: on a run day, and only if no earlier run finished, plans a re-read of every done
    window from `SINCE` to yesterday and drives it through `run_forward_plan` with a budgeted
    transport; logs what was requested per host, published, failed (with reasons) and skipped.
    Returns the runner's report, or `None` when it did nothing (wrong day, already ran, nothing
    planned).
    What it assumes: the register lists `nsearchives.nseindia.in` for `nse_xbrl_filing`.
    What it never does: request an index page, exceed `MAX_DOCUMENT_REQUESTS`, start a filing at or
    after `DEADLINE`, or run the one-time re-queues. Raises `HostRefetchError` on a 403 park or
    when it stopped with filings owed, so the job is FAILED and pages.
    """
    today = clock.today()
    if today not in RUN_DAYS:
        _LOG.info("host_refetch.not_a_run_day", today=today.isoformat(), state="SKIPPED")
        return None
    if already_ran(settings):
        _LOG.warning("host_refetch.already_ran", today=today.isoformat(), state="SKIPPED")
        return None
    through = today - timedelta(days=1)
    plan = reread_plan(read_rows(settings), since=SINCE, through=through)
    if plan is None:
        _LOG.info("host_refetch.nothing_planned", since=SINCE.isoformat(), state="SKIPPED")
        return None

    attempts = settings.http_max_attempts if max_attempts is None else max_attempts
    inner = _real_transport() if transport is None else transport
    budget = BudgetedTransport(
        inner,
        allowed=DOCUMENT_HOSTS,
        limit=MAX_DOCUMENT_REQUESTS,
    )
    deadline = datetime.combine(today, DEADLINE, clock.now().tzinfo)
    stop_reason: list[str] = []

    def should_stop() -> bool:
        if not stop_reason:
            if clock.now() >= deadline:
                stop_reason.append(f"the {DEADLINE:%H:%M} deadline")
            elif budget.remaining < attempts:
                # One more filing could spend up to `attempts` requests on retries; stop while
                # the cap can still cover it, so the backstop in the transport never fires.
                stop_reason.append(f"the {MAX_DOCUMENT_REQUESTS}-request cap")
            if stop_reason:
                _LOG.warning(
                    "host_refetch.stopping",
                    reason=stop_reason[0],
                    requests=budget.used,
                    state="STOPPING",
                )
        return bool(stop_reason)

    _LOG.info(
        "host_refetch.planned",
        source="nse_xbrl_filing",
        since=SINCE.isoformat(),
        through=through.isoformat(),
        windows=len(plan.reread),
        cap=MAX_DOCUMENT_REQUESTS,
        deadline=deadline.isoformat(),
        state="RUNNING",
    )
    try:
        report = run_plan(
            settings,
            clock,
            plan,
            should_stop=should_stop,
            transport=budget,
            command=COMMAND,
            requeues=False,
            max_filings=MAX_DOCUMENT_REQUESTS,
        )
    finally:
        if transport is None and isinstance(inner, HttpxTransport):
            inner.close()  # ours to close; an injected transport is the caller's

    reasons = Counter(message.split(":", 1)[0] for _, message in report.failures)
    _LOG.info(
        "host_refetch.done",
        source="nse_xbrl_filing",
        requests=dict(budget.requests),
        requests_total=budget.used,
        filings_in_universe=report.filings_in_universe,
        filings_published=report.filings_published,
        filings_failed=report.filings_failed,
        failure_reasons=dict(reasons),
        failures=[f"{label}: {message}" for label, message in report.failures[:50]],
        filings_refetched=report.filings_refetched,
        skipped_published=report.filings_skipped_published,
        skipped_out_of_universe=report.skipped_out_of_universe,
        skipped_no_document=report.skipped_no_document,
        stopped=stop_reason[0] if stop_reason else None,
        parked=report.parked,
        state="PARKED" if report.parked else ("DEGRADED" if stop_reason else "PUBLISHED"),
    )
    if report.parked:
        raise HostRefetchError(f"parked after {budget.used} requests — {report.park_detail}")
    if stop_reason:
        raise HostRefetchError(
            f"stopped at {stop_reason[0]} after {budget.used} requests and "
            f"{report.filings_published} published; the remaining filings are still FAILED"
        )
    return report


def run_fundamentals_host_refetch_job(context: JobContext) -> None:
    """Scheduler body for `fundamentals_host_refetch`."""
    run_fundamentals_host_refetch(context.settings, context.clock)
