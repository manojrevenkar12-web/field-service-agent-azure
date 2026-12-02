"""Capacity design for Azure OpenAI: what one month of traffic costs and how it behaves under peaks and a
regional outage, for four ways to route it.

- payg_single: one pay-as-you-go deployment.
- ptu_only: one provisioned-throughput (PTU) deployment; when it is full, requests wait or fail.
- ptu_payg_one_region: PTU first, spill-over to pay-as-you-go in the same region.
- gateway: PTU first, spill-over to pay-as-you-go, fail-over to a second region, with a circuit breaker
  that stops sending to a region that does not answer. This is what `fsa.gateway.router` implements.
- gateway_no_breaker: the same, but every call first waits for the dead region before failing over.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from fsa.core.rng import rng
from fsa.core.settings import settings

DESIGNS = ["payg_single", "ptu_only", "ptu_payg_one_region", "gateway_no_breaker", "gateway"]


def demand(seed: int) -> np.ndarray:
    """Requests per minute: a weekday profile with a morning peak, quieter weekends, Poisson noise."""
    c = settings().gateway
    minutes = int(c["hours"]) * 60
    t = np.arange(minutes)
    hour = (t // 60) % 24 + (t % 60) / 60
    day = (t // 1440) % 7
    shape = np.exp(-((hour - 10.0) ** 2) / 8) + 0.6 * np.exp(-((hour - 15.0) ** 2) / 6)
    shape = shape / shape.max()
    weekday = np.where(day < 5, 1.0, 0.25)
    lam = c["base_requests_per_min"] + (c["peak_requests_per_min"] - c["base_requests_per_min"]) * shape * weekday
    return rng(seed, "load").poisson(lam).astype(float)


@dataclass
class Lane:
    name: str
    rpm: float
    latency_ms: float
    primary: bool
    eur_per_request: float


def lanes(design: str) -> list[Lane]:
    c = settings().gateway
    tpr = c["tokens_per_request"]
    payg_eur = tpr / 1000 * c["payg"]["eur_per_1k_tokens"]
    ptu = Lane("ptu", c["ptu"]["tokens_per_min"] / tpr, c["ptu"]["latency_ms"], True, 0.0)
    payg = Lane("payg", c["payg"]["quota_tokens_per_min"] / tpr, c["payg"]["latency_ms"], True, payg_eur)
    second = Lane(
        "second_region",
        c["second_region"]["quota_tokens_per_min"] / tpr,
        c["payg"]["latency_ms"] + c["second_region"]["extra_latency_ms"],
        False,
        payg_eur,
    )
    return {
        "payg_single": [payg],
        "ptu_only": [ptu],
        "ptu_payg_one_region": [ptu, payg],
        "gateway_no_breaker": [ptu, payg, second],
        "gateway": [ptu, payg, second],
    }[design]


def simulate(design: str, seed: int) -> dict[str, Any]:
    c = settings().gateway
    d = demand(seed)
    ls = lanes(design)
    out_start, out_len = c["outage"]["start_hour"] * 60, c["outage"]["hours"] * 60
    max_wait = int(c["max_queue_minutes"])
    waiting = np.zeros(max_wait + 1)  # requests waiting, by minutes already waited
    lat_vals: list[float] = []
    lat_w: list[float] = []
    out_vals: list[float] = []
    out_w: list[float] = []
    failed = failed_outage = 0.0
    payg_eur = 0.0
    breaker_open = False
    breaker = design == "gateway"
    for t, new in enumerate(d):
        down = out_start <= t < out_start + out_len
        queue = [(age, waiting[age]) for age in range(max_wait, 0, -1) if waiting[age] > 0] + [(0, float(new))]
        waiting = np.zeros(max_wait + 1)
        extra_ms = 0.0
        usable = []
        for ln in ls:
            if down and ln.primary:
                if not (breaker and breaker_open):
                    extra_ms = c["dead_region_timeout_s"] * 1000.0  # calls wait for a region that does not answer
                continue
            usable.append(ln)
        if breaker:
            breaker_open = down  # opens after the first minute of failures, closes when the region answers again
        room = {ln.name: ln.rpm for ln in usable}
        for age, n in queue:
            left = n
            for ln in usable:
                take = min(left, room[ln.name])
                if take <= 0:
                    continue
                room[ln.name] -= take
                left -= take
                payg_eur += take * ln.eur_per_request
                ms = age * 60_000 + ln.latency_ms + extra_ms
                lat_vals.append(ms)
                lat_w.append(take)
                if down:
                    out_vals.append(ms)
                    out_w.append(take)
            if left > 0 and age < max_wait:
                waiting[age + 1] += left
            elif left > 0:
                failed += left
                failed_outage += left if out_start <= t < out_start + out_len + max_wait else 0.0
    failed += waiting.sum()
    v, w = _sorted(lat_vals, lat_w)
    ov, ow = _sorted(out_vals, out_w)
    total = float(d.sum())
    fixed = c["ptu"]["eur_per_month"] if any(ln.name == "ptu" for ln in ls) else 0.0
    within = float(w[v <= c["slo_p95_ms"]].sum())
    return {
        "requests": total,
        "failed": failed,
        "failed_share": failed / total,
        "within_slo_share": within / total,
        "p50_ms": _pct(v, w, 0.50),
        "p95_ms": _pct(v, w, 0.95),
        "outage_failed": failed_outage,
        "outage_p95_ms": _pct(ov, ow, 0.95) if len(ov) else None,
        "eur_month": fixed + payg_eur,
        "eur_per_1k_requests": (fixed + payg_eur) / total * 1000,
        "peak_rpm": float(d.max()),
    }


def _sorted(vals: list[float], w: list[float]) -> tuple[np.ndarray, np.ndarray]:
    o = np.argsort(vals)
    return np.array(vals)[o], np.array(w)[o]


def _pct(v: np.ndarray, w: np.ndarray, q: float) -> float:
    cum = np.cumsum(w) / w.sum()
    return float(v[min(int(np.searchsorted(cum, q)), len(v) - 1)])


def run(seed: int) -> dict[str, dict[str, Any]]:
    return {d: simulate(d, seed) for d in DESIGNS}
