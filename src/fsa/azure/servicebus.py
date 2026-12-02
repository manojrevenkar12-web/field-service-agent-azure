"""Azure Service Bus over REST for the case queue: SAS tokens, peek-lock receive, complete, abandon.
KEDA scales the agent workers on the queue length; each worker takes one case at a time."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import httpx


def sas_token(uri: str, key_name: str, key: str, ttl_s: int = 3600, now: float | None = None) -> str:
    expiry = str(int((now if now is not None else time.time()) + ttl_s))
    encoded = urllib.parse.quote_plus(uri.lower())
    sig = base64.b64encode(hmac.new(key.encode(), f"{encoded}\n{expiry}".encode(), hashlib.sha256).digest()).decode()
    return f"SharedAccessSignature sr={encoded}&sig={urllib.parse.quote_plus(sig)}&se={expiry}&skn={key_name}"


@dataclass
class Message:
    id: str
    lock_token: str
    body: dict[str, Any]
    delivery_count: int


class CaseQueue:
    """Authenticates with an Entra token (workload identity; local auth is off in infra/bicep) or, for local
    development against a namespace that allows it, a SAS key."""

    def __init__(
        self,
        namespace: str,
        queue: str,
        key_name: str | None = None,
        key: str | None = None,
        *,
        token: Callable[[], str] | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not token and not (key_name and key):
            raise ValueError("give an Entra token provider or a SAS key name and key")
        self.base = f"https://{namespace}.servicebus.windows.net/{queue}"
        self.key_name, self.key, self.token = key_name, key, token
        self.http = httpx.Client(transport=transport, timeout=70.0)

    def _auth(self) -> dict[str, str]:
        if self.token:
            return {"Authorization": f"Bearer {self.token()}"}
        assert self.key_name and self.key
        return {"Authorization": sas_token(self.base, self.key_name, self.key)}

    def send(self, body: dict[str, Any], message_id: str) -> None:
        props = json.dumps({"MessageId": message_id})
        r = self.http.post(
            f"{self.base}/messages",
            headers={**self._auth(), "BrokerProperties": props, "Content-Type": "application/json"},
            content=json.dumps(body),
        )
        r.raise_for_status()

    def receive(self, timeout_s: int = 30) -> Message | None:
        r = self.http.post(f"{self.base}/messages/head", params={"timeout": timeout_s}, headers=self._auth())
        if r.status_code == 204:
            return None
        r.raise_for_status()
        props = json.loads(r.headers["BrokerProperties"])
        return Message(props["MessageId"], props["LockToken"], r.json(), int(props.get("DeliveryCount", 1)))

    def complete(self, m: Message) -> None:
        self.http.delete(f"{self.base}/messages/{m.id}/{m.lock_token}", headers=self._auth()).raise_for_status()

    def abandon(self, m: Message) -> None:
        self.http.put(f"{self.base}/messages/{m.id}/{m.lock_token}", headers=self._auth()).raise_for_status()
