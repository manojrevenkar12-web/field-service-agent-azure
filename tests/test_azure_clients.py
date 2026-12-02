import base64
import hashlib
import hmac
import json
import urllib.parse

import httpx
import pytest

from fsa.azure.openai import AzureOpenAI, AzureOpenAIError, image_part, tool_calls, usage
from fsa.azure.search import AzureSearch, odata_filter
from fsa.azure.servicebus import CaseQueue, sas_token

OK = {
    "choices": [
        {
            "message": {
                "role": "assistant",
                "content": "{}",
                "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "lookup_part", "arguments": '{"fault": "bearing_wear"}'}}
                ],
            }
        }
    ],
    "usage": {"prompt_tokens": 120, "completion_tokens": 30},
}


def test_chat_request_shape() -> None:
    seen = {}

    def h(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["headers"], seen["body"] = str(req.url), req.headers, json.loads(req.content)
        return httpx.Response(200, json=OK)

    c = AzureOpenAI("https://res.openai.azure.com/", "main-deployment", api_key="k", transport=httpx.MockTransport(h))
    tools = [{"type": "function", "function": {"name": "lookup_part", "parameters": {"type": "object"}}}]
    resp = c.chat([{"role": "user", "content": [{"type": "text", "text": "x"}, image_part(b"\xff\xd8", "image/jpeg")]}], tools=tools)
    assert seen["url"].startswith("https://res.openai.azure.com/openai/deployments/main-deployment/chat/completions?api-version=")
    assert seen["headers"]["api-key"] == "k"
    assert seen["body"]["tools"] == tools and seen["body"]["tool_choice"] == "auto"
    assert seen["body"]["messages"][0]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    assert tool_calls(resp) == [{"id": "c1", "name": "lookup_part", "arguments": {"fault": "bearing_wear"}}]
    assert usage(resp) == (120, 30)


def test_chat_retries_429_with_retry_after_and_uses_entra_token() -> None:
    calls, waits = [], []

    def h(req: httpx.Request) -> httpx.Response:
        calls.append(req.headers["authorization"])
        return httpx.Response(429, headers={"retry-after": "2"}) if len(calls) < 3 else httpx.Response(200, json=OK)

    c = AzureOpenAI("https://r", "d", token=lambda: "tok", transport=httpx.MockTransport(h), sleep=waits.append)
    c.chat([{"role": "user", "content": "hi"}])
    assert calls == ["Bearer tok"] * 3 and waits == [2.0, 2.0]


def test_chat_raises_on_400_and_needs_credentials() -> None:
    c = AzureOpenAI("https://r", "d", api_key="k", transport=httpx.MockTransport(lambda r: httpx.Response(400, text="bad")))
    with pytest.raises(AzureOpenAIError) as e:
        c.chat([])
    assert e.value.status == 400
    with pytest.raises(ValueError):
        AzureOpenAI("https://r", "d")


def test_search_sends_hybrid_semantic_query() -> None:
    seen = {}

    def h(req: httpx.Request) -> httpx.Response:
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        if req.url.path.endswith("/docs/index"):
            return httpx.Response(200, json={"value": [{"key": "a", "status": True}]})
        return httpx.Response(200, json={"value": [{"id": "VP-200-TS-E214"}]})

    s = AzureSearch("https://svc.search.windows.net", "manuals", "k", transport=httpx.MockTransport(h))
    docs = s.search("VP-200 error E214", [0.1, 0.2], filter=odata_filter("VP-200", True, "troubleshooting"))
    assert "/indexes/manuals/docs/search?api-version=" in seen["url"]
    b = seen["body"]
    assert b["vectorQueries"][0]["fields"] == "embedding" and b["queryType"] == "semantic"
    assert b["filter"] == "model eq 'VP-200' and status eq 'current' and kind eq 'troubleshooting'"
    assert docs[0]["id"] == "VP-200-TS-E214"
    assert s.upload([{"id": "a"}]) == 1 and seen["body"]["value"][0]["@search.action"] == "mergeOrUpload"


def test_odata_filter_escapes_quotes() -> None:
    assert odata_filter("O'Neil", False) == "model eq 'O''Neil'"
    assert odata_filter(None, False) is None


def test_sas_token_signature() -> None:
    uri = "https://ns.servicebus.windows.net/cases"
    t = sas_token(uri, "listen", "secret", ttl_s=60, now=1000)
    parts = dict(p.split("=", 1) for p in t.removeprefix("SharedAccessSignature ").split("&"))
    assert parts["se"] == "1060" and parts["skn"] == "listen"
    want = base64.b64encode(hmac.new(b"secret", f"{urllib.parse.quote_plus(uri)}\n1060".encode(), hashlib.sha256).digest()).decode()
    assert urllib.parse.unquote_plus(parts["sig"]) == want


def test_queue_receive_complete_and_empty() -> None:
    log = []

    def h(req: httpx.Request) -> httpx.Response:
        log.append((req.method, req.url.path))
        if req.method == "POST" and req.url.path.endswith("/messages/head"):
            if len([x for x in log if x[0] == "POST"]) > 1:
                return httpx.Response(204)
            return httpx.Response(
                201,
                headers={"BrokerProperties": json.dumps({"MessageId": "m1", "LockToken": "L", "DeliveryCount": 1})},
                json={"id": "case-1"},
            )
        return httpx.Response(200)

    q = CaseQueue("ns", "cases", "listen", "secret", transport=httpx.MockTransport(h))
    m = q.receive()
    assert m is not None and m.body == {"id": "case-1"}
    q.complete(m)
    assert ("DELETE", "/cases/messages/m1/L") in log
    assert q.receive() is None


def test_workload_identity_exchanges_and_caches(tmp_path) -> None:  # type: ignore[no-untyped-def]
    from fsa.azure.identity import WorkloadIdentity

    tok = tmp_path / "token"
    tok.write_text("projected-sa-jwt\n")
    posts = []

    def h(req: httpx.Request) -> httpx.Response:
        posts.append((str(req.url), urllib.parse.parse_qs(req.content.decode())))
        return httpx.Response(200, json={"access_token": f"at{len(posts)}", "expires_in": 3600})

    now = [0.0]
    env = {"AZURE_CLIENT_ID": "cid", "AZURE_TENANT_ID": "tid", "AZURE_FEDERATED_TOKEN_FILE": str(tok)}
    wi = WorkloadIdentity(env, transport=httpx.MockTransport(h), clock=lambda: now[0])
    get = wi.provider("openai")
    assert get() == "at1" and get() == "at1"
    url, form = posts[0]
    assert url == "https://login.microsoftonline.com/tid/oauth2/v2.0/token"
    assert form["client_assertion"] == ["projected-sa-jwt"] and form["scope"] == ["https://cognitiveservices.azure.com/.default"]
    now[0] = 3400  # inside the refresh window
    assert get() == "at2"


def test_queue_and_search_use_entra_tokens() -> None:
    seen = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req.headers.get("authorization"))
        if "servicebus" in req.url.host:
            return httpx.Response(204)
        return httpx.Response(200, json={"value": []})

    q = CaseQueue("ns", "cases", token=lambda: "sb", transport=httpx.MockTransport(h))
    assert q.receive() is None
    s = AzureSearch("https://svc.search.windows.net", "manuals", token=lambda: "srch", transport=httpx.MockTransport(h))
    s.search("x")
    assert seen == ["Bearer sb", "Bearer srch"]
    with pytest.raises(ValueError):
        CaseQueue("ns", "cases")
