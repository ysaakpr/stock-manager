"""DQ-XBRL: `nse_xbrl_filing` fetches from NSE's `.in` archive host, and nothing else gains it.

Since 2026-11-14 the integrated index links new XBRL documents on `nsearchives.nseindia.in`. The
owner's go (2026-12-12) covers the results feed only, so the register lists the host on that one
row (`extra_hosts`) and every guard around it has to keep meaning what it meant:

* the `.in` document is accepted for `nse_xbrl_filing`, under the `.in` host's own robots record,
  spacing and 403 watch;
* the same URL is refused (`HostMismatchError`) for every other source in the register;
* a host listed nowhere is still refused, for `nse_xbrl_filing` too;
* the loader refuses an extra host that has no `hosts:` record, and criterion 3 reports it.

Offline: the real checked-in register, a `RecordedTransport`, a frozen clock. Each test fails if
its guard is inverted — accepting every host, ignoring `extra_hosts`, or dropping the load check.
"""

from __future__ import annotations

import socket
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Final

import pytest
import yaml
from pydantic import ValidationError

from dataplatform.alerts import AlertOutcome, Severity
from dataplatform.clock import IST, FrozenClock
from dataplatform.config import Settings
from dataplatform.ingest.fetcher import (
    Fetcher,
    ForbiddenError,
    ForbiddenSpikeError,
    RecordedResponse,
    RecordedTransport,
)
from dataplatform.ingest.fundamentals_backfill import LEASED_HOSTS
from dataplatform.ingest.policy import (
    HostMismatchError,
    RobotsDisallowedError,
    resolve_policy,
)
from dataplatform.ingest.source_register import (
    REGISTER_PATH,
    SourceRegister,
    problems,
)
from dataplatform.ingest.source_register import load as load_register
from dataplatform.store.l0 import L0Store
from tests.conftest import SettingsLoader
from tests.register_support import undeclined

SOURCE: Final = "nse_xbrl_filing"
OLD_HOST: Final = "nsearchives.nseindia.com"
NEW_HOST: Final = "nsearchives.nseindia.in"
# The document the probe of 2026-12-14 fetched (IF218726); nothing here requests it.
NEW_URL: Final = (
    "https://nsearchives.nseindia.in/corporate/xbrl/"
    "INTEGRATED_FILING_INDAS_1765168_13122026084133_WEB.xml"
)
OLD_URL: Final = (
    "https://nsearchives.nseindia.com/corporate/xbrl/INDAS_121277_1705282_30072026051753.xml"
)
NOW: Final = datetime(2026, 12, 14, 14, 0, tzinfo=IST)
FILING_DATE: Final = date(2026, 12, 13)
XML: Final = b'<?xml version="1.0"?><xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"/>'


class _SpyAlerter:
    def __init__(self) -> None:
        self.sent: list[tuple[Severity, str]] = []

    def send(self, severity: Severity, title: str, body: str, dedup_key: str) -> AlertOutcome:
        self.sent.append((severity, title))
        return AlertOutcome.SENT


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("ingestion tests must never touch the network")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)


@pytest.fixture(scope="module")
def register() -> SourceRegister:
    return load_register()


@pytest.fixture
def settings(load_settings: SettingsLoader) -> Settings:
    return load_settings(None)


def _fetcher(
    register: SourceRegister, settings: Settings, tmp_path: Path, script: dict[str, Any]
) -> tuple[Fetcher, RecordedTransport, list[float], _SpyAlerter]:
    clock = FrozenClock(NOW)
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(round(seconds, 3))
        clock.advance(timedelta(seconds=seconds))

    transport = RecordedTransport(script)
    alerter = _SpyAlerter()
    fetcher = Fetcher(
        transport=transport,
        l0=L0Store(clock=clock, data_root=tmp_path),
        alerter=alerter,
        clock=clock,
        register=register,
        settings=settings,
        sleep=sleep,
    )
    return fetcher, transport, sleeps, alerter


def _ok(body: bytes = XML) -> RecordedResponse:
    return RecordedResponse(status_code=200, body=body, headers={"Content-Type": "application/xml"})


# ── accepted for the results feed ─────────────────────────────────────────────────────────────


def test_the_in_document_is_accepted_for_the_results_feed(
    register: SourceRegister, settings: Settings
) -> None:
    policy = resolve_policy(SOURCE, register, settings)
    policy.check_url(NEW_URL)  # raises if the extra host were ignored
    policy.check_url(OLD_URL)  # the .com documents of before 2026-11-14 still fetch
    assert policy.hosts == (OLD_HOST, NEW_HOST)


def test_the_fetcher_stores_an_in_document_under_the_results_feed(
    register: SourceRegister, settings: Settings, tmp_path: Path
) -> None:
    fetcher, transport, _, _ = _fetcher(register, settings, tmp_path, {NEW_URL: _ok()})
    ref = fetcher.fetch(SOURCE, NEW_URL, FILING_DATE)
    assert ref.size_bytes == len(XML)
    assert [request.url for request in transport.requests] == [NEW_URL]


def test_the_in_host_is_spaced_on_its_own_record(
    register: SourceRegister, settings: Settings, tmp_path: Path
) -> None:
    """Two hosts, two budgets: a .com request does not make the next .in one wait, and two .in
    requests are spaced by the .in record's own minimum."""
    second = NEW_URL.replace("1765168", "1765167")
    fetcher, _, sleeps, _ = _fetcher(
        register, settings, tmp_path, {OLD_URL: _ok(), NEW_URL: _ok(), second: _ok()}
    )
    fetcher.fetch(SOURCE, OLD_URL, FILING_DATE)
    fetcher.fetch(SOURCE, NEW_URL, FILING_DATE)
    assert sleeps == []
    fetcher.fetch(SOURCE, second, FILING_DATE)
    record = register.host_policy(NEW_HOST)
    assert record is not None
    assert sleeps == [max(record.min_spacing_seconds, settings.http_min_interval_seconds, 2.0)]


def test_a_403_spike_on_the_in_host_stops_that_host_and_pages(
    register: SourceRegister, settings: Settings, tmp_path: Path
) -> None:
    forbidden = RecordedResponse(status_code=403, body=b"no", headers={})
    limit = settings.http_forbidden_streak_limit
    urls = [NEW_URL.replace("1765168", str(1765100 + n)) for n in range(limit + 1)]
    fetcher, transport, _, alerter = _fetcher(
        register, settings, tmp_path, dict.fromkeys(urls, forbidden)
    )
    for url in urls[: limit - 1]:
        with pytest.raises(ForbiddenError):
            fetcher.fetch(SOURCE, url, FILING_DATE)
    with pytest.raises(ForbiddenSpikeError):
        fetcher.fetch(SOURCE, urls[limit - 1], FILING_DATE)
    assert fetcher.is_stopped(NEW_HOST)
    assert not fetcher.is_stopped(OLD_HOST)
    sent = len(transport.requests)
    with pytest.raises(ForbiddenSpikeError):
        fetcher.fetch(SOURCE, urls[-1], FILING_DATE)
    assert len(transport.requests) == sent  # refused without a request
    assert any(
        severity is Severity.CRITICAL and NEW_HOST in title for severity, title in alerter.sent
    )


# ── refused everywhere else ───────────────────────────────────────────────────────────────────


def test_the_same_url_is_refused_for_every_other_source(
    register: SourceRegister, settings: Settings
) -> None:
    every = undeclined(register)
    others = [source.id for source in every.sources if source.id != SOURCE]
    assert len(others) > 30
    for source_id in others:
        policy = resolve_policy(source_id, every, settings)
        with pytest.raises(HostMismatchError):
            policy.check_url(NEW_URL)


def test_only_the_results_feed_lists_the_in_host(register: SourceRegister) -> None:
    assert [s.id for s in register.sources if NEW_HOST in s.hosts] == [SOURCE]
    assert [s.id for s in register.sources if s.extra_hosts] == [SOURCE]


def test_the_fetcher_refuses_the_in_url_for_another_source_without_a_request(
    register: SourceRegister, settings: Settings, tmp_path: Path
) -> None:
    fetcher, transport, _, _ = _fetcher(register, settings, tmp_path, {NEW_URL: _ok()})
    with pytest.raises(HostMismatchError):
        fetcher.fetch("nse_bhavcopy_udiff", NEW_URL, FILING_DATE)
    assert transport.requests == []


@pytest.mark.parametrize(
    "url",
    [
        "https://nsearchives.nseindia.net/corporate/xbrl/X_WEB.xml",
        "https://archives.nseindia.in/corporate/xbrl/X_WEB.xml",
        "https://nseindia.in/corporate/xbrl/X_WEB.xml",
        "https://www.nseindia.com/corporate/xbrl/X_WEB.xml",
    ],
)
def test_an_unregistered_host_is_still_refused_for_the_results_feed(
    url: str, register: SourceRegister, settings: Settings
) -> None:
    with pytest.raises(HostMismatchError):
        resolve_policy(SOURCE, register, settings).check_url(url)


def test_the_in_host_answers_to_its_own_robots_record(
    register: SourceRegister, settings: Settings
) -> None:
    """A disallow on the .in record refuses .in URLs only; the .com record does not speak for it."""
    hosts = [
        h.model_copy(update={"disallow": ["/corporate/"]}) if h.host == NEW_HOST else h
        for h in register.hosts
    ]
    edited = SourceRegister.model_validate(
        register.model_copy(update={"hosts": hosts}).model_dump()
    )
    policy = resolve_policy(SOURCE, edited, settings)
    with pytest.raises(RobotsDisallowedError):
        policy.check_url(NEW_URL)
    policy.check_url(OLD_URL)


# ── the loader refuses an extra host nobody checked ───────────────────────────────────────────


def _raw() -> dict[str, Any]:
    with REGISTER_PATH.open(encoding="utf-8") as fh:
        raw: dict[str, Any] = yaml.safe_load(fh)
    return raw


def test_the_loader_rejects_an_extra_host_without_a_hosts_record(tmp_path: Path) -> None:
    raw = _raw()
    raw["hosts"] = [h for h in raw["hosts"] if h["host"] != NEW_HOST]
    path = tmp_path / "register.yaml"
    path.write_text(yaml.safe_dump(raw, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValidationError, match=f"{SOURCE}: extra host.*{NEW_HOST}"):
        load_register(path)


def test_the_checked_in_register_loads_with_the_in_record_and_holds(
    register: SourceRegister,
) -> None:
    record = register.host_policy(NEW_HOST)
    assert record is not None and record.permits.strip()
    assert record.robots_http_status == 404 and record.robots_served is False
    assert record.min_spacing_seconds == 2.5
    assert problems(register) == []


def test_criterion_three_reports_an_extra_host_with_no_record(register: SourceRegister) -> None:
    """`problems` walks every host a source lists, not just its primary — checked on a register
    built without the load validator, as a hand-assembled one would be."""
    hosts = [h for h in register.hosts if h.host != NEW_HOST]
    bare = SourceRegister.model_construct(
        version=register.version, sweep=register.sweep, hosts=hosts, sources=register.sources
    )
    assert f"host {NEW_HOST} is used by a source but has no robots record" in problems(bare)


@pytest.mark.parametrize("extra", [[OLD_HOST], [NEW_HOST, NEW_HOST]])
def test_an_extra_host_is_neither_the_primary_nor_repeated(
    extra: list[str], register: SourceRegister
) -> None:
    row = next(s for s in register.sources if s.id == SOURCE)
    with pytest.raises(ValidationError, match="extra_hosts"):
        type(row).model_validate({**row.model_dump(), "extra_hosts": extra})


# ── its own lease ─────────────────────────────────────────────────────────────────────────────


def test_the_fundamentals_runs_lease_the_in_host_too() -> None:
    assert NEW_HOST in LEASED_HOSTS
    assert len(set(LEASED_HOSTS)) == len(LEASED_HOSTS)


def test_the_web_fetch_tool_refuses_the_in_host(settings: Settings) -> None:
    blocked = {h.strip() for h in settings.websearch_blocked_hosts.split(",")}
    assert NEW_HOST in blocked or "nseindia.in" in blocked
