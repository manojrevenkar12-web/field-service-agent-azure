"""Microsoft Entra tokens for pods on AKS with workload identity: the pod's projected service-account token is
exchanged for an access token (client-credentials with a federated assertion). No secrets in the pod.

AKS injects AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_FEDERATED_TOKEN_FILE and AZURE_AUTHORITY_HOST."""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping
from pathlib import Path

import httpx

SCOPES = {
    "openai": "https://cognitiveservices.azure.com/.default",
    "search": "https://search.azure.com/.default",
    "servicebus": "https://servicebus.azure.net/.default",
}


class WorkloadIdentity:
    def __init__(
        self, env: Mapping[str, str] | None = None, *, transport: httpx.BaseTransport | None = None, clock: Callable[[], float] = time.time
    ) -> None:
        e = env if env is not None else os.environ
        self.client_id = e["AZURE_CLIENT_ID"]
        self.tenant = e["AZURE_TENANT_ID"]
        self.token_file = Path(e["AZURE_FEDERATED_TOKEN_FILE"])
        self.authority = e.get("AZURE_AUTHORITY_HOST", "https://login.microsoftonline.com/").rstrip("/")
        self.http = httpx.Client(transport=transport, timeout=15.0)
        self.clock = clock
        self.cache: dict[str, tuple[str, float]] = {}

    def token(self, scope: str) -> str:
        hit = self.cache.get(scope)
        if hit and hit[1] - 300 > self.clock():  # refresh five minutes early
            return hit[0]
        r = self.http.post(
            f"{self.authority}/{self.tenant}/oauth2/v2.0/token",
            data={
                "client_id": self.client_id,
                "scope": scope,
                "grant_type": "client_credentials",
                "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                "client_assertion": self.token_file.read_text().strip(),  # re-read: the kubelet rotates it
            },
        )
        r.raise_for_status()
        body = r.json()
        self.cache[scope] = (body["access_token"], self.clock() + float(body.get("expires_in", 3600)))
        return str(body["access_token"])

    def provider(self, service: str) -> Callable[[], str]:
        scope = SCOPES[service]
        return lambda: self.token(scope)
