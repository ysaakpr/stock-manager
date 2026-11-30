"""The GPT-6.1 Terra decision shadow evaluation (2026-11-30): routed, priced, rehearsal-only.

Terra is capability, never configuration, exactly as Sol is (`test_fm_sol_shadow`, which also pins
the 21 S0 hashes): no roster role names it, it is priced on the dated card before any call, and
the decision-model override that runs it stays refused outside a ``--dry-run --memory`` rehearsal.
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

TERRA = "gpt-6-1-terra"


def test_no_roster_role_names_terra_and_the_hashes_hold() -> None:
    roster = load_roster()
    for book in roster.books:
        if isinstance(book, ManagerMandate):
            assert TERRA not in (book.models.decision, book.models.digest, book.models.research)
    hashes = {k: v.mandate_hash[:16] for k, v in mandate_fingerprints(roster).items()}
    assert hashes == S0_HASHES


def test_terra_is_routed_on_the_global_profile_with_opus_behind_it() -> None:
    models = load_bedrock_models()
    route = models.route(TERRA)
    assert route.bedrock_id == "global.openai.gpt-6.1-terra"
    assert route.chat_endpoint is ChatEndpoint.RUNTIME_OPENAI
    assert route.effort
    assert route.bedrock_fallback_model == "claude-opus-5-5"
    assert models.backup_model(TERRA) == "claude-opus-5-5"


def test_terra_decides_at_max_and_opus_still_at_high() -> None:
    policy = load_effort_policy()
    assert policy.effort_for(TERRA) is LlmEffort.MAX
    # the live decider's effort is untouched by the new call type
    assert policy.effort_for("claude-opus-5-5") is LlmEffort.HIGH
    assert policy.effort_for("gpt-6-1-sol") is LlmEffort.HIGH


def test_a_terra_call_sends_max_and_is_priced_at_the_global_rate() -> None:
    endpoint = Endpoint(
        httpx.Response(
            200,
            json={
                "model": "global.openai.gpt-6.1-terra",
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
    response = bedrock(endpoint).complete(ASK, model=TERRA)
    sent = json.loads(endpoint.requests[-1].content)
    assert str(endpoint.requests[-1].url) == f"{RUNTIME}/chat/completions"
    assert sent["model"] == "global.openai.gpt-6.1-terra"
    assert sent["reasoning_effort"] == "max"
    priced = TokenPricer(load_price_card()).price(
        response, on=date(2026, 11, 30), purpose="m17_manager"
    )
    # 0.1 M x $1.00 + 0.6 M x $0.05 + 0.3 M x $1.25 + 0.1 M x $5.00
    assert priced.cost_usd == Decimal("1.005")


@pytest.mark.parametrize(
    ("memory", "dry_run", "start"),
    [(False, True, None), (True, False, None), (True, True, date(2026, 11, 30))],
)
def test_the_terra_override_is_refused_outside_a_dry_memory_rehearsal(
    memory: bool, dry_run: bool, start: date | None
) -> None:
    with pytest.raises(M17JobError, match="shadow-rehearsal override"):
        rehearsal_roster(
            load_roster(), decision_model=TERRA, memory=memory, dry_run=dry_run, start=start
        )


def test_the_cli_refuses_terra_on_a_persisted_run() -> None:
    with pytest.raises(M17JobError, match="shadow-rehearsal override"):
        main(["--dry-run", "--session", "2026-11-27", "--decision-model", TERRA])
