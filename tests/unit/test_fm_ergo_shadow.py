"""The Amazon Ergo-1.0 decision shadow evaluation (2026-12-02): routed, priced, rehearsal-only.

Ergo is capability, never configuration, as Sol and Terra are (`test_fm_sol_shadow` pins the 21 S0
hashes, `test_fm_terra_shadow` the same for Terra): no roster role names it, it is priced on the
dated card before any call, it decides at Opus 5.5's live effort (`high`), and the decision-model
override that runs it stays refused outside a ``--dry-run --memory`` rehearsal.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import httpx
import pytest

from accounting import TokenPricer, load_price_card
from analyst.fundmanager import load_roster
from analyst.fundmanager.job import mandate_fingerprints
from analyst.fundmanager.mandate import ManagerMandate
from analyst.llm.bedrock import load_bedrock_models
from analyst.llm.effort import load_effort_policy
from analyst.llm.openai_chat import ChatEndpoint
from backtest.fm_job import M17JobError, main
from backtest.fm_world import rehearsal_roster
from dataplatform.config import LlmEffort
from tests.unit.test_fm_sol_shadow import RUNTIME, S0_HASHES
from tests.unit.test_llm_bedrock import ASK
from tests.unit.test_llm_openai_chat import Endpoint, bedrock

ERGO = "amazon-ergo-1-0"


def test_no_roster_role_names_ergo_and_the_hashes_hold() -> None:
    roster = load_roster()
    for book in roster.books:
        if isinstance(book, ManagerMandate):
            assert ERGO not in (book.models.decision, book.models.digest, book.models.research)
    hashes = {k: v.mandate_hash[:16] for k, v in mandate_fingerprints(roster).items()}
    assert hashes == S0_HASHES


def test_ergo_is_routed_on_the_global_profile_with_opus_behind_it() -> None:
    models = load_bedrock_models()
    route = models.route(ERGO)
    assert route.bedrock_id == "global.amazon.ergo-1.0"
    assert route.chat_endpoint is ChatEndpoint.RUNTIME_OPENAI
    assert route.effort
    assert route.bedrock_fallback_model == "claude-opus-5-5"
    assert models.backup_model(ERGO) == "claude-opus-5-5"


def test_ergo_decides_at_opus_live_effort() -> None:
    policy = load_effort_policy()
    assert policy.effort_for(ERGO) is LlmEffort.HIGH
    assert policy.effort_for("claude-opus-5-5") is LlmEffort.HIGH


def test_an_ergo_call_sends_high_and_is_priced_at_the_global_rate() -> None:
    endpoint = Endpoint(
        httpx.Response(
            200,
            json={
                "model": "global.amazon.ergo-1.0",
                "choices": [{"index": 0, "message": {"content": "ok"}, "finish_reason": "stop"}],
                "usage": {
                    "prompt_tokens": 1_000_000,
                    "completion_tokens": 100_000,
                    "prompt_tokens_details": {
                        "cached_tokens": 600_000,
                        "cache_write_tokens": 300_000,
                    },
                    "completion_tokens_details": {"reasoning_tokens": 60_000},
                },
            },
        )
    )
    response = bedrock(endpoint).complete(ASK, model=ERGO)
    sent = json.loads(endpoint.requests[-1].content)
    assert str(endpoint.requests[-1].url) == f"{RUNTIME}/chat/completions"
    assert sent["model"] == "global.amazon.ergo-1.0"
    assert sent["reasoning_effort"] == "high"
    priced = TokenPricer(load_price_card()).price(
        response, on=date(2026, 12, 2), purpose="m17_manager"
    )
    # 0.1 M x $1.00 + 0.6 M x $0.03 + 0.3 M x $1.25 + 0.1 M x $3.00
    assert priced.cost_usd == Decimal("0.793")


@pytest.mark.parametrize(
    ("memory", "dry_run", "start"),
    [(False, True, None), (True, False, None), (True, True, date(2026, 12, 2))],
)
def test_the_ergo_override_is_refused_outside_a_dry_memory_rehearsal(
    memory: bool, dry_run: bool, start: date | None
) -> None:
    with pytest.raises(M17JobError, match="shadow-rehearsal override"):
        rehearsal_roster(
            load_roster(), decision_model=ERGO, memory=memory, dry_run=dry_run, start=start
        )


def test_the_cli_refuses_ergo_on_a_persisted_run() -> None:
    with pytest.raises(M17JobError, match="shadow-rehearsal override"):
        main(["--dry-run", "--session", "2026-12-01", "--decision-model", ERGO])
