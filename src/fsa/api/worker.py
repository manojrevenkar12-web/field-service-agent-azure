"""Queue worker: takes one case at a time from Service Bus, writes the work order, completes the message.
KEDA scales these pods on queue length (deploy/k8s/scaledobject.yaml)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fsa.azure.servicebus import CaseQueue

MAX_DELIVERIES = 5


def work_once(queue: CaseQueue, handle: Callable[[dict[str, Any]], dict[str, Any]], sink: Callable[[dict[str, Any]], None]) -> str:
    """Returns what happened: 'empty', 'done', 'retry' or 'dead-letter'."""
    m = queue.receive()
    if m is None:
        return "empty"
    try:
        sink(handle(m.body))
    except Exception:
        if m.delivery_count >= MAX_DELIVERIES:
            queue.complete(m)  # Service Bus also dead-letters after MaxDeliveryCount; we stop retrying here
            return "dead-letter"
        queue.abandon(m)
        return "retry"
    queue.complete(m)
    return "done"
