import httpx
import pytest

from fsa.azure.openai import AzureOpenAI
from fsa.gateway.router import Backend, Breaker, Gateway, NoCapacity

OK = {"choices": [{"message": {"content": "ok"}}]}


def client(handler) -> AzureOpenAI:  # type: ignore[no-untyped-def]
    return AzureOpenAI("https://r", "d", api_key="k", transport=httpx.MockTransport(handler), max_retries=0, sleep=lambda s: None)


def full(req: httpx.Request) -> httpx.Response:
    return httpx.Response(429, headers={"retry-after": "1"})


def ok(req: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json=OK)


def dead(req: httpx.Request) -> httpx.Response:
    raise httpx.ConnectTimeout("no answer", request=req)


def test_full_ptu_spills_to_payg_without_tripping_breaker() -> None:
    g = Gateway([Backend("ptu", client(full)), Backend("payg", client(ok))])
    for _ in range(5):
        assert g.chat([])[0] == "payg"
    s = g.stats()
    assert s["ptu"]["throttled"] == 5 and not s["ptu"]["breaker_open"]


def test_dead_region_opens_breaker_then_half_opens() -> None:
    now = [0.0]
    g = Gateway([Backend("ptu", client(dead), Breaker(3, 60)), Backend("second_region", client(ok))], clock=lambda: now[0])
    for _ in range(3):
        assert g.chat([])[0] == "second_region"
    assert g.stats()["ptu"]["breaker_open"]
    calls_before = g.backends[0].failed
    g.chat([])
    assert g.backends[0].failed == calls_before  # skipped while open
    now[0] = 61
    g.chat([])
    assert g.backends[0].failed == calls_before + 1  # one probe after cooldown


def test_no_capacity_anywhere() -> None:
    g = Gateway([Backend("ptu", client(full)), Backend("payg", client(full))])
    with pytest.raises(NoCapacity):
        g.chat([])
