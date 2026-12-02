"""The Azure OpenAI gateway the agents call: provisioned throughput first, pay-as-you-go when it is full,
a second region when the first does not answer. A circuit breaker per backend stops sending to one that
keeps failing, so callers do not wait for a dead region on every request."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from fsa.azure.openai import AzureOpenAI, AzureOpenAIError


@dataclass
class Breaker:
    threshold: int = 3
    cooldown_s: float = 60.0
    failures: int = 0
    opened_at: float | None = None

    def allow(self, now: float) -> bool:
        if self.opened_at is None:
            return True
        return now - self.opened_at >= self.cooldown_s  # half-open after the cooldown: let one call through

    def ok(self) -> None:
        self.failures, self.opened_at = 0, None

    def fail(self, now: float) -> None:
        self.failures += 1
        if self.failures >= self.threshold:
            self.opened_at = now


@dataclass
class Backend:
    name: str
    client: AzureOpenAI
    breaker: Breaker = field(default_factory=Breaker)
    served: int = 0
    throttled: int = 0
    failed: int = 0


class NoCapacity(RuntimeError):
    pass


class Gateway:
    def __init__(self, backends: list[Backend], clock: Callable[[], float] = time.monotonic) -> None:
        self.backends = backends
        self.clock = clock

    def chat(self, messages: list[dict[str, Any]], **kw: Any) -> tuple[str, dict[str, Any]]:
        """Returns (backend name, response). Tries backends in order; 429 spills over, errors trip the breaker."""
        errors = []
        for b in self.backends:
            now = self.clock()
            if not b.breaker.allow(now):
                errors.append(f"{b.name}: breaker open")
                continue
            try:
                resp = b.client.chat(messages, **kw)
            except AzureOpenAIError as e:
                if e.status == 429:
                    b.throttled += 1  # full, not broken: spill over without tripping the breaker
                else:
                    b.failed += 1
                    b.breaker.fail(now)
                errors.append(f"{b.name}: {e.status}")
                continue
            except httpx.TransportError as e:
                b.failed += 1
                b.breaker.fail(now)
                errors.append(f"{b.name}: {type(e).__name__}")
                continue
            b.breaker.ok()
            b.served += 1
            return b.name, resp
        raise NoCapacity("; ".join(errors))

    def stats(self) -> dict[str, dict[str, int | bool]]:
        now = self.clock()
        return {
            b.name: {"served": b.served, "throttled": b.throttled, "failed": b.failed, "breaker_open": not b.breaker.allow(now)}
            for b in self.backends
        }
