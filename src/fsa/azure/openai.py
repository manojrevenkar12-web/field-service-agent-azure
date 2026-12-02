"""A small Azure OpenAI client for chat completions with tools and images.

Uses the Azure data-plane REST API: POST {endpoint}/openai/deployments/{deployment}/chat/completions?api-version=...
Authenticates with an API key or a Microsoft Entra token (managed identity / workload identity on AKS).
Retries 429 and 5xx with the Retry-After the service sends."""

from __future__ import annotations

import base64
import time
from collections.abc import Callable
from typing import Any

import httpx

API_VERSION = "2024-10-21"


def image_part(data: bytes, mime: str = "image/jpeg", detail: str = "high") -> dict[str, Any]:
    """A technician photo as a message content part."""
    b64 = base64.b64encode(data).decode()
    return {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}", "detail": detail}}


class AzureOpenAIError(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"Azure OpenAI returned {status}: {body[:300]}")
        self.status = status


class AzureOpenAI:
    def __init__(
        self,
        endpoint: str,
        deployment: str,
        *,
        api_key: str | None = None,
        token: Callable[[], str] | None = None,
        api_version: str = API_VERSION,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 3,
        sleep: Callable[[float], None] = time.sleep,
        timeout_s: float = 60.0,
    ) -> None:
        if not api_key and not token:
            raise ValueError("give an api_key or an Entra token provider")
        self.endpoint = endpoint.rstrip("/")
        self.deployment = deployment
        self.api_version = api_version
        self.api_key = api_key
        self.token = token
        self.max_retries = max_retries
        self.sleep = sleep
        self.http = httpx.Client(transport=transport, timeout=timeout_s)

    def _headers(self) -> dict[str, str]:
        if self.api_key:
            return {"api-key": self.api_key}
        assert self.token is not None
        return {"Authorization": f"Bearer {self.token()}"}

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int = 800,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self.endpoint}/openai/deployments/{self.deployment}/chat/completions"
        body: dict[str, Any] = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        if response_format:
            body["response_format"] = response_format
        for attempt in range(self.max_retries + 1):
            r = self.http.post(url, params={"api-version": self.api_version}, headers=self._headers(), json=body)
            if r.status_code == 200:
                out: dict[str, Any] = r.json()
                return out
            if r.status_code in (429, 500, 502, 503) and attempt < self.max_retries:
                wait = float(r.headers.get("retry-after-ms", 0)) / 1000 or float(r.headers.get("retry-after", 2**attempt))
                self.sleep(min(wait, 30.0))
                continue
            raise AzureOpenAIError(r.status_code, r.text)
        raise AzureOpenAIError(429, "retries exhausted")  # pragma: no cover


def tool_calls(response: dict[str, Any]) -> list[dict[str, Any]]:
    """The tool calls the model asked for, with arguments parsed from JSON."""
    import json

    msg = response["choices"][0]["message"]
    return [
        {"id": c["id"], "name": c["function"]["name"], "arguments": json.loads(c["function"]["arguments"] or "{}")}
        for c in msg.get("tool_calls") or []
    ]


def usage(response: dict[str, Any]) -> tuple[int, int]:
    u = response.get("usage") or {}
    return int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))
