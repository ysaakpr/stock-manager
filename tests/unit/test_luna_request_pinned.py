"""The live GPT-5.6 Luna requests are byte-pinned (D-entry of 2026-12-01, the shadow-eval tooling).

M17's Commons digests and its web research run on Luna every night through the same
`openai_chat` adapter the Sol and Terra shadow evaluations extended (usage buckets, log fields).
This pins what Luna is *sent* — URL, the explicit headers and the exact body bytes — for:

1. **A filing digest** (`digest_filing` on Chat Completions, a strict ``json_schema`` answer).
2. **A research request** (`BedrockWebFetcher.fetch` of a query: the Responses tool loop, its
   first round and the round carrying a ``web_search`` result back).

The digests below were computed on main at d3c3902, before the shadow-eval tooling landed, and
must not move under any change that is not meant to change a live Luna call. A change that is
meant to (a new prompt, schema, effort or endpoint) updates them in the same commit and says so.
Offline: `httpx.MockTransport` records the requests; nothing reaches Bedrock.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx

from accounting import TokenPricer, load_price_card
from analyst.commons import FetchRequest
from analyst.commons.digests import DIGEST_TOOL, digest_filing
from analyst.llm.bedrock import load_bedrock_models
from analyst.websearch import BedrockWebFetcher
from dataplatform.clock import IST, FrozenClock
from tests.unit.test_llm_bedrock import ASK, FAKE_KEY
from tests.unit.test_llm_openai_chat import (
    DIGEST_ANSWER,
    LUNA,
    Endpoint,
    _filing,
    bedrock,
    completion,
    responses,
)
from tests.unit.test_websearch import BRAVE_URL, QUERY, SESSION, _fixture, _json
from tests.unit.test_websearch import World as Vendors

RUNTIME = "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1"

#: sha256 of each request's pinned form (`_pinned`), computed on main at d3c3902.
DIGEST_REQUEST_SHA256 = "d9b9fdacf360ef58e14629d5e6b831f56075a1c783cfb8b5c952c2736e274e4d"
RESEARCH_REQUEST_SHA256 = (
    "39e4fd998922a644d4c9ec937895afa5d392699b95ccf06410cc02cbfb7affea",
    "5bfe992823640cb988ec983c4d866742f09ada7b9f04a9f004a457792ea8c363",
)


def _pinned(request: httpx.Request) -> str:
    """sha256 over method, URL, the adapter's own headers and the exact body bytes.

    httpx's own headers (user-agent, content-length) are left out: they move with the library,
    not with anything this repo sends. The key is checked separately, as the header it must be.
    """
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    digest = hashlib.sha256()
    for part in (
        request.method.encode(),
        str(request.url).encode(),
        request.headers["content-type"].encode(),
        request.headers["accept"].encode(),
        request.content,
    ):
        digest.update(len(part).to_bytes(8, "big") + part)
    return digest.hexdigest()


def luna_digest_requests() -> Sequence[httpx.Request]:
    """The request a live Luna filing digest sends (one Chat Completions call)."""
    endpoint = Endpoint(completion(json.dumps(DIGEST_ANSWER), model="gpt-5.6-luna"))
    digest_filing(
        _filing(),
        llm=bedrock(endpoint),
        trading_date=date(2026, 10, 29),
        clock=FrozenClock(datetime(2026, 10, 29, 19, 0, tzinfo=IST)),
        model=LUNA,
    )
    return endpoint.requests


def luna_research_requests(tmp_path: Path) -> Sequence[httpx.Request]:
    """The requests a live Luna research query sends: a search round, then the answer round."""
    vendors = Vendors(
        tmp_path / "vendors", {BRAVE_URL: _json(_fixture("brave", "web_search.json"))}
    )
    search: Mapping[str, Any] = {
        "type": "function_call",
        "call_id": "call_1",
        "name": "web_search",
        "arguments": json.dumps({"query": QUERY}),
    }
    final = {
        "type": "message",
        "content": [{"type": "output_text", "text": json.dumps({"pages": []})}],
    }
    endpoint = Endpoint(responses([search]), responses([final]))
    models = load_bedrock_models()
    fetcher = BedrockWebFetcher(
        bedrock(endpoint),
        vendors.research,
        model_id=LUNA,
        bedrock_model_id=lambda name: models.route(name).bedrock_id,
    )
    assert fetcher.fetch(FetchRequest.query(QUERY, SESSION)).pages == ()
    return endpoint.requests


def test_a_luna_digest_request_is_byte_identical_to_mains() -> None:
    (request,) = luna_digest_requests()
    assert str(request.url) == f"{RUNTIME}/chat/completions"
    assert _pinned(request) == DIGEST_REQUEST_SHA256


def test_a_luna_research_request_is_byte_identical_to_mains(tmp_path: Path) -> None:
    requests = luna_research_requests(tmp_path)
    assert [str(r.url) for r in requests] == [f"{RUNTIME}/responses"] * 2
    assert tuple(_pinned(r) for r in requests) == RESEARCH_REQUEST_SHA256


def test_a_luna_digest_costs_the_same_whatever_cache_bucket_its_prompt_lands_in() -> None:
    """The Sol-era usage change books a reported ``cache_write_tokens`` as a cache write.

    Luna has never reported one (Sol study §3), and its Global card carries input, cache write
    and cache read at one rate, so even if it began to, a live Luna call would cost what it did.
    """

    def priced(details: Mapping[str, int] | None) -> Decimal:
        answer = completion(json.dumps(DIGEST_ANSWER), model="gpt-5.6-luna", prompt_tokens=10_000)
        if details is not None:
            body = json.loads(answer.content)
            body["usage"]["prompt_tokens_details"] = dict(details)
            answer = httpx.Response(200, json=body)
        response = bedrock(Endpoint(answer)).complete(ASK, model=LUNA, tools=(DIGEST_TOOL,))
        return (
            TokenPricer(load_price_card())
            .price(response, on=date(2026, 11, 30), purpose="commons_digest")
            .cost_usd
        )

    plain = priced(None)
    assert plain == priced({"cached_tokens": 0})
    assert plain == priced({"cached_tokens": 2_000, "cache_write_tokens": 8_000})
