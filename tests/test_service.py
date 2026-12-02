import json

import httpx
from fastapi.testclient import TestClient

from fsa.agent.live import LiveReader
from fsa.api.app import app
from fsa.api.worker import work_once
from fsa.azure.openai import AzureOpenAI
from fsa.azure.servicebus import Message

api = TestClient(app)
CASE = {
    "id": "t1",
    "model": "VP-200",
    "serial": "VP-1",
    "revision": "B",
    "ticket": "Our pump stopped with E301. It was running hot before it stopped.",
    "codes": ["E301"],
    "photo_findings": ["oil_leak"],
}


def test_case_to_work_order_and_metrics() -> None:
    r = api.post("/cases", json=CASE)
    assert r.status_code == 200
    wo = r.json()
    assert wo["fault"] == "oil_seal_leak" and wo["part"] == "VP-3305-03" and wo["status"] == "ready"
    assert api.get("/work-orders/t1").json()["part"] == "VP-3305-03"
    m = api.get("/metrics").text
    assert "fsa_cases_total" in m and "fsa_tool_calls_total" in m
    assert api.get("/healthz").json() == {"status": "ok"}


def test_api_rejects_bad_input() -> None:
    assert api.post("/cases", json={**CASE, "model": "XX-1"}).status_code == 422
    assert api.post("/cases", json={**CASE, "codes": []}).status_code == 422
    assert api.get("/work-orders/none").status_code == 404


def test_uncertain_case_waits_for_expert() -> None:
    r = api.post("/cases", json={**CASE, "id": "t2", "codes": ["E214"], "ticket": "Stopped with E214.", "photo_findings": None})
    assert r.json()["status"] == "awaiting_expert"


def test_live_reader_keeps_only_known_labels() -> None:
    answers = iter([{"symptom": "temp_rise"}, {"findings": ["oil_leak", "a dragon"]}, {"symptom": "melting"}])

    def h(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["response_format"] == {"type": "json_object"}
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(next(answers))}}], "usage": {"prompt_tokens": 9, "completion_tokens": 3}},
        )

    c = AzureOpenAI("https://r", "d", api_key="k", transport=httpx.MockTransport(h))
    r = LiveReader(c, c)
    assert r.symptom("Hij werd warm voordat hij stopte.") == "temp_rise"
    assert r.photo(b"\xff\xd8") == ["oil_leak"]
    assert r.symptom("x") == "none"
    assert len(r.tokens) == 3


class FakeQueue:
    def __init__(self, msg: Message | None) -> None:
        self.msg, self.done = msg, []

    def receive(self) -> Message | None:
        return self.msg

    def complete(self, m: Message) -> None:
        self.done.append("complete")

    def abandon(self, m: Message) -> None:
        self.done.append("abandon")


def test_worker_completes_retries_and_gives_up() -> None:
    out: list[dict] = []
    q = FakeQueue(Message("m", "L", CASE, 1))
    assert work_once(q, lambda b: {"ok": b["id"]}, out.append) == "done" and q.done == ["complete"] and out == [{"ok": "t1"}]

    def boom(b: dict) -> dict:
        raise RuntimeError("model down")

    q2 = FakeQueue(Message("m", "L", CASE, 1))
    assert work_once(q2, boom, out.append) == "retry" and q2.done == ["abandon"]
    q3 = FakeQueue(Message("m", "L", CASE, 5))
    assert work_once(q3, boom, out.append) == "dead-letter" and q3.done == ["complete"]
    assert work_once(FakeQueue(None), boom, out.append) == "empty"
