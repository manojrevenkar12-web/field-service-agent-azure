"""Azure AI Search client for the service-manual index: hybrid (keyword + vector) queries with semantic
ranking and OData filters, and document upload.

REST: POST {endpoint}/indexes/{index}/docs/search?api-version=...  and  .../docs/index?api-version=..."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import httpx

API_VERSION = "2024-07-01"


def odata_filter(model: str | None = None, current_only: bool = True, kind: str | None = None) -> str | None:
    parts = []
    if model:
        parts.append(f"model eq '{model.replace(chr(39), chr(39) * 2)}'")
    if current_only:
        parts.append("status eq 'current'")
    if kind:
        parts.append(f"kind eq '{kind}'")
    return " and ".join(parts) or None


class AzureSearch:
    def __init__(
        self,
        endpoint: str,
        index: str,
        api_key: str | None = None,
        *,
        token: Callable[[], str] | None = None,
        api_version: str = API_VERSION,
        transport: httpx.BaseTransport | None = None,
        semantic_config: str | None = "manuals-semantic",
    ) -> None:
        if not api_key and not token:
            raise ValueError("give an api_key or an Entra token provider")
        self.base = f"{endpoint.rstrip('/')}/indexes/{index}/docs"
        self.api_version = api_version
        self.semantic_config = semantic_config
        self.api_key, self.token = api_key, token
        self.http = httpx.Client(transport=transport, timeout=30.0, event_hooks={"request": [self._auth]})

    def _auth(self, req: httpx.Request) -> None:
        if self.api_key:
            req.headers["api-key"] = self.api_key
        else:
            assert self.token is not None
            req.headers["Authorization"] = f"Bearer {self.token()}"

    def search(
        self,
        text: str,
        vector: list[float] | None = None,
        *,
        top: int = 5,
        filter: str | None = None,
        select: str = "id,model,kind,text,fault,causes,parts,safety,status",
    ) -> list[dict[str, Any]]:
        body: dict[str, Any] = {"search": text, "top": top, "select": select, "count": False}
        if filter:
            body["filter"] = filter
        if vector is not None:
            body["vectorQueries"] = [{"kind": "vector", "vector": vector, "fields": "embedding", "k": max(top, 50)}]
        if self.semantic_config:
            body["queryType"] = "semantic"
            body["semanticConfiguration"] = self.semantic_config
        r = self.http.post(f"{self.base}/search", params={"api-version": self.api_version}, json=body)
        r.raise_for_status()
        docs: list[dict[str, Any]] = r.json().get("value", [])
        return docs

    def upload(self, docs: list[dict[str, Any]]) -> int:
        body = {"value": [{"@search.action": "mergeOrUpload", **d} for d in docs]}
        r = self.http.post(f"{self.base}/index", params={"api-version": self.api_version}, json=body)
        r.raise_for_status()
        return sum(1 for x in r.json().get("value", []) if x.get("status"))
