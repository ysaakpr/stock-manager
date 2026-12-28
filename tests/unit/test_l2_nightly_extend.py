"""OPS-L2 — every evening, L2 `prices_adjusted` is brought up to the newest L1 session.

Nothing extended L2 forwards: the drain rebuilds what a corporate action flagged, the fill what is
absent. On 2026-12-23, 1,787 of 3,551 partitions ended 2026-10-30, and M17's outcome scoring, which
reads the L2 close itself, deferred its decisions. `rebuild_stale_tails` and the `l2_extend` job are
the nightly half.

Each guard here fails if it is inverted: a stale partition reaches L1's newest session, its first
date never moves (the fixture puts an uncurated 10x step before it), a split inside the gap adjusts
the older bars, an up-to-date partition's file is not touched, one bad ISIN does not stop the rest,
the time limit stops the pass, and a failed run neither passes for a success nor reaches the paper
session or the M17 desk.

Offline: synthetic rows under `tmp_path`, a fake store, no network.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import uuid4

import pytest

from dataplatform.clock import IST, FrozenClock
from dataplatform.config import Settings
from dataplatform.corpactions.factors import FactorError
from dataplatform.identity.master import Exchange
from dataplatform.ingest.models import PriceRow
from dataplatform.scheduler import registry as jobs
from dataplatform.scheduler import runner as runner_module
from dataplatform.scheduler.registry import JobContext, JobRegistry, default_registry
from dataplatform.scheduler.runner import JobState, SchedulerRunner
from dataplatform.store import l2, l2_fill
from dataplatform.store.db import Connection
from dataplatform.store.l1 import write_prices_raw
from dataplatform.store.l2 import (
    PRICES_ADJUSTED_DATASET,
    L2TailReport,
    materialize_missing,
    materialized_isins,
    read_adjusted,
    rebuild_stale_tails,
)
from dataplatform.store.paths import l2_isin_partition_path

STALE = "INE002A01018"  # trades on, its partition does not
CURRENT = "INE009A01021"  # stopped trading at the partition's last bar: nothing newer in L1
RETIRED = "INE040A01034"  # STALE's pre-reissue ISIN in the lineage case
NEW = "INE467B01029"  # in L1 with no partition: the fill's to build, never this pass's

BEFORE = (date(2006, 3, 1), date(2011, 6, 21))
HELD = (date(2026, 10, 28), date(2026, 10, 29), date(2026, 10, 30))
GAP = (date(2026, 11, 2), date(2026, 11, 3))


class _Store:
    """Stands in for Postgres: `adjustment_factors` per ISIN, no reconciled action to load."""

    def __init__(self, factors: dict[str, list[tuple[object, ...]]] | None = None) -> None:
        self.factors = factors or {}
        self._rows: list[tuple[object, ...]] = []

    def execute(self, sql: str, params: tuple[object, ...] | None = None) -> _Store:
        assert sql.lstrip().upper().startswith("SELECT"), f"the pass wrote to Postgres: {sql}"
        in_factors = "FROM adjustment_factors" in sql and params is not None
        self._rows = self.factors.get(str(params[0]), []) if in_factors and params else []
        return self

    def fetchall(self) -> list[tuple[object, ...]]:
        return self._rows


def _conn(factors: dict[str, list[tuple[object, ...]]] | None = None) -> Connection:
    return cast(Connection, _Store(factors))


def _row(isin: str, day: date, close: str) -> PriceRow:
    price = Decimal(close)
    return PriceRow(
        isin=isin,
        symbol=isin[:6],
        series="EQ",
        trade_date=day,
        open=price,
        high=price,
        low=price,
        close=price,
        last=price,
        prev_close=price,
        total_traded_qty=1_000,
        total_traded_value=price * 1_000,
        total_trades=10,
    )


def _write(root: Path, days: tuple[date, ...], closes: dict[str, str]) -> None:
    for day in days:
        rows = [_row(isin, day, close) for isin, close in closes.items()]
        write_prices_raw(rows, exchange=Exchange.NSE, data_root=root)


def _part(root: Path, isin: str) -> Path:
    return l2_isin_partition_path(PRICES_ADJUSTED_DATASET, isin, data_root=root)


def _days(root: Path, isin: str) -> list[date]:
    return [b.trade_date for b in read_adjusted(isin, data_root=root)]


@pytest.fixture
def lake(tmp_path: Path) -> Path:
    """Two partitions built through 30 Oct; then L1 gained two sessions and an older history."""
    _write(tmp_path, HELD, {STALE: "100.00", CURRENT: "50.00"})
    materialize_missing(_conn(), data_root=tmp_path)
    _write(tmp_path, BEFORE, {STALE: "1000.00", CURRENT: "500.00"})
    _write(tmp_path, GAP, {STALE: "110.00", NEW: "10.00"})
    return tmp_path


def test_a_stale_partition_reaches_the_newest_l1_session(lake: Path) -> None:
    report = rebuild_stale_tails(_conn(), data_root=lake)
    assert _days(lake, STALE) == [*HELD, *GAP]
    assert dict(report.stale) == {STALE: (HELD[-1], GAP[-1])}
    assert [w.isin for w in report.written] == [STALE]
    assert report.l1_last == GAP[-1]
    assert report.complete


def test_the_first_date_never_moves(lake: Path) -> None:
    rebuild_stale_tails(_conn(), data_root=lake)
    bars = read_adjusted(STALE, data_root=lake)
    assert min(b.trade_date for b in bars) == HELD[0]
    # A dropped floor surfaces the uncurated 10x bars of 2006 and 2011.
    assert {b.adj_close for b in bars} == {Decimal("100.0000"), Decimal("110.0000")}


def test_bars_the_partition_already_held_are_unchanged(lake: Path) -> None:
    before = read_adjusted(STALE, data_root=lake)
    rebuild_stale_tails(_conn(), data_root=lake)
    assert read_adjusted(STALE, data_root=lake)[: len(before)] == before


def test_a_split_inside_the_gap_adjusts_the_older_bars(lake: Path) -> None:
    _write(lake, GAP, {STALE: "50.00"})
    half, two = Decimal("0.5"), Decimal(2)
    split: dict[str, list[tuple[object, ...]]] = {STALE: [(GAP[0], half, two, half, two, False)]}
    rebuild_stale_tails(_conn(split), data_root=lake)
    bars = {b.trade_date: b for b in read_adjusted(STALE, data_root=lake)}
    # Appending the new bars alone would leave the held ones at 100 and a -50% day at the split.
    assert {bars[d].adj_close for d in HELD} == {Decimal("50.0000")}
    assert {bars[d].cum_price_factor for d in HELD} == {half}
    assert {bars[d].adj_close for d in GAP} == {Decimal("50.0000")}
    assert {bars[d].cum_price_factor for d in GAP} == {Decimal(1)}


def test_an_up_to_date_partition_is_not_rewritten(lake: Path) -> None:
    untouched = _part(lake, CURRENT).stat()
    report = rebuild_stale_tails(_conn(), data_root=lake)
    after = _part(lake, CURRENT).stat()
    # A rewrite replaces the file (a staging rename), so the inode moves even for equal bytes.
    assert (after.st_ino, after.st_mtime_ns) == (untouched.st_ino, untouched.st_mtime_ns)
    assert CURRENT not in report.stale


def test_a_second_pass_writes_nothing(lake: Path) -> None:
    rebuild_stale_tails(_conn(), data_root=lake)
    built = _part(lake, STALE).stat()
    second = rebuild_stale_tails(_conn(), data_root=lake)
    assert (second.stale, second.written) == ({}, ())
    assert _part(lake, STALE).stat().st_ino == built.st_ino


def test_a_name_without_a_partition_is_counted_and_not_built(lake: Path) -> None:
    report = rebuild_stale_tails(_conn(), data_root=lake)
    assert report.without_partition == 1
    assert NEW not in materialized_isins(data_root=lake)


def test_a_retired_isin_is_skipped_and_its_newer_bars_reach_the_survivor(tmp_path: Path) -> None:
    _write(tmp_path, HELD, {RETIRED: "100.00", STALE: "100.00"})
    materialize_missing(_conn(), data_root=tmp_path)
    _write(tmp_path, GAP[:1], {RETIRED: "110.00"})
    retired = _part(tmp_path, RETIRED).stat()
    # Only the survivor's own bars can be written for HELD, so RETIRED feeds the gap session alone.
    for day in HELD:
        write_prices_raw([_row(STALE, day, "100.00")], exchange=Exchange.NSE, data_root=tmp_path)
    report = rebuild_stale_tails(
        _conn(),
        data_root=tmp_path,
        history_for={STALE: (RETIRED, STALE)},
        survivor_of=lambda i: STALE if i == RETIRED else i,
    )
    assert report.skipped_retired == 1
    assert _part(tmp_path, RETIRED).stat().st_ino == retired.st_ino
    assert _days(tmp_path, STALE) == [*HELD, GAP[0]]


def test_one_bad_name_does_not_stop_the_rest(lake: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _write(lake, GAP, {STALE: "110.00", CURRENT: "55.00"})
    before = _part(lake, STALE).read_bytes()
    real = l2.load_factor_chain

    def broken(conn: Connection, isin: str) -> Any:
        if isin == STALE:
            raise FactorError("a split with no terms")
        return real(conn, isin)

    monkeypatch.setattr(l2, "load_factor_chain", broken)
    report = rebuild_stale_tails(_conn(), data_root=lake)
    assert _days(lake, CURRENT) == [*HELD, *GAP]
    assert dict(report.failed) == {STALE: "FactorError: a split with no terms"}
    assert not report.complete
    assert _part(lake, STALE).read_bytes() == before


def test_a_partition_whose_first_session_left_l1_is_refused(lake: Path) -> None:
    _write(lake, HELD[:1], {CURRENT: "50.00"})  # an L1 write replaces its date: STALE is gone
    before = _part(lake, STALE).read_bytes()
    report = rebuild_stale_tails(_conn(), data_root=lake)
    assert "would move its first date" in report.failed[STALE]
    assert _part(lake, STALE).read_bytes() == before


def test_out_of_time_stops_before_the_next_partition(lake: Path) -> None:
    _write(lake, GAP, {STALE: "110.00", CURRENT: "55.00"})
    asked: list[bool] = []

    def after_the_first() -> bool:
        asked.append(True)
        return len(asked) > 2  # once for the batch, once for the first ISIN

    report = rebuild_stale_tails(_conn(), data_root=lake, out_of_time=after_the_first)
    assert len(report.written) == 1
    assert report.not_reached == (CURRENT,)
    assert not report.complete


# ── the job ──────────────────────────────────────────────────────────────────────────────────────


def _report(**changes: Any) -> L2TailReport:
    base: dict[str, Any] = {
        "partitions": 2,
        "skipped_retired": 0,
        "without_partition": 0,
        "l1_last": GAP[-1],
        "stale": {STALE: (HELD[-1], GAP[-1])},
        "written": (),
        "failed": {},
        "not_reached": (),
    }
    return L2TailReport(**{**base, **changes})


@contextmanager
def _no_database(*_: object, **__: object) -> Iterator[Connection]:
    yield _conn()


def _context(tmp_path: Path) -> JobContext:
    settings = cast(Settings, SimpleNamespace(data_root=tmp_path))
    clock = FrozenClock(datetime(2026, 11, 3, 18, 50, tzinfo=IST))
    return JobContext(job_name="l2_extend", run_id=uuid4(), clock=clock, settings=settings)


@pytest.mark.parametrize(
    ("changes", "says"),
    [
        ({"failed": {STALE: "FactorError: no terms"}}, "1 failed (INE002A01018: FactorError"),
        ({"not_reached": (STALE,)}, "1 not reached"),
    ],
)
def test_the_job_fails_when_a_partition_was_left_behind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changes: dict[str, Any], says: str
) -> None:
    monkeypatch.setattr(l2_fill, "connect", _no_database)
    monkeypatch.setattr(l2_fill, "extend_tails_with", lambda *_, **__: _report(**changes))
    with pytest.raises(l2_fill.L2ExtendError) as raised:
        jobs.l2_extend(_context(tmp_path))
    assert says in str(raised.value)


def test_the_job_succeeds_when_every_partition_is_current(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(l2_fill, "connect", _no_database)
    monkeypatch.setattr(l2_fill, "extend_tails_with", lambda *_, **__: _report())
    jobs.l2_extend(_context(tmp_path))


def test_a_failed_extension_does_not_stop_the_paper_or_m17_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The three run as the scheduler runs them, through `run_once`, the extension failing first."""
    monkeypatch.setattr(runner_module, "connection", _no_database)
    monkeypatch.setattr(runner_module, "_try_lock", lambda *_: True)
    monkeypatch.setattr(runner_module, "_unlock", lambda *_: None)
    for method in ("_insert_run", "_finish_run", "_write_beat"):
        monkeypatch.setattr(SchedulerRunner, method, lambda *_, **__: None)
    monkeypatch.setattr(l2_fill, "connect", _no_database)
    monkeypatch.setattr(
        l2_fill, "extend_tails_with", lambda *_, **__: _report(not_reached=(STALE,))
    )
    ran: list[str] = []
    for module, name in (("paper_session", "run_paper_session_job"), ("fm_job", "run_m17_job")):
        monkeypatch.setattr(f"backtest.{module}.{name}", lambda *_, _n=name, **__: ran.append(_n))
    context = _context(tmp_path)
    runner = SchedulerRunner(
        JobRegistry([jobs.L2_EXTEND, jobs.PAPER_SESSION, jobs.M17_FUND_MANAGERS]),
        settings=context.settings,
        clock=context.clock,
        instance="test",
    )
    states = [runner.run_once(job.name).state for job in runner.registry]
    assert states == [JobState.FAILED, JobState.SUCCEEDED, JobState.SUCCEEDED]
    assert ran == ["run_paper_session_job", "run_m17_job"]


def test_the_job_is_clear_of_every_other_evening_job_that_uses_l2() -> None:
    """Each fire's latest end (grace, the job's own limit) against the neighbours' fixed times."""
    registry = default_registry()
    job = registry.get("l2_extend")
    assert job.cron == "50 18 * * mon-fri; 25 20 * * mon-fri"
    assert job.misfire_grace is not None
    assert job.timeout > l2_fill.EXTEND_TIME_LIMIT
    monday = datetime(2026, 12, 28, tzinfo=IST)
    first = monday + timedelta(hours=18, minutes=50)
    second = monday + timedelta(hours=20, minutes=25)
    longest = job.misfire_grace + l2_fill.EXTEND_TIME_LIMIT
    guard = registry.get("share_basis_guard")
    assert guard.cron.startswith("40 19 ")
    guard_at = monday + timedelta(hours=19, minutes=40)
    assert first + longest < guard_at
    assert guard_at + guard.timeout <= second
    assert registry.get("paper_session").cron == "45 21 * * mon-fri"
    assert second + longest < monday + timedelta(hours=21, minutes=45)
