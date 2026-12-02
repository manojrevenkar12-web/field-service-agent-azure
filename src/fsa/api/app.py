"""HTTP service: submit a case, get a work order with its trace; health and metrics for AKS."""

from __future__ import annotations

from functools import cache
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from prometheus_client import generate_latest
from pydantic import BaseModel, Field

from fsa.agent.case import Options, WorkOrder, run_agent
from fsa.obs.telemetry import CASES, CONFIDENCE, EXPERT, LATENCY, MODEL_EUR, REGISTRY, TOOL_CALLS, tracer
from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import Case, Machine, faults
from fsa.world.manuals import passages

app = FastAPI(title="Field-service agent", version="0.1.0")
ORDERS: dict[str, dict[str, Any]] = {}


@cache
def index() -> HybridIndex:
    return HybridIndex(passages())


class CaseIn(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    model: str
    serial: str
    revision: str
    lang: str = "en"
    ticket: str = Field(max_length=4000)
    codes: list[str] = Field(min_length=1, max_length=8)
    log: dict[str, list[float]] | None = None
    photo_findings: list[str] | None = None
    age_years: float = 5.0


def to_dict(wo: WorkOrder) -> dict[str, Any]:
    return {
        "case_id": wo.case_id,
        "status": wo.status,
        "fault": wo.fault,
        "part": wo.part,
        "safety": list(wo.safety),
        "certifications": sorted(wo.certs),
        "confidence": round(wo.confidence, 3),
        "expert_minutes": wo.expert_minutes,
        "model_eur": round(wo.model_eur, 5),
        "trace": wo.trace,
    }


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz")
def readyz() -> dict[str, Any]:
    return {"status": "ok", "passages": len(index().docs)}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    return generate_latest(REGISTRY).decode()


@app.post("/cases")
def submit(c: CaseIn) -> dict[str, Any]:
    return process(c)


def process(c: CaseIn) -> dict[str, Any]:
    """One case to one work order; used by the HTTP endpoint and the queue worker."""
    if c.model not in faults():
        raise HTTPException(422, f"unknown machine model {c.model}; known: {sorted(faults())}")
    case = Case(c.id, Machine(c.serial, c.model, c.revision, "api", c.age_years), c.lang, c.ticket, c.codes, c.log, c.photo_findings)
    with tracer.start_as_current_span("case") as span, LATENCY.time():
        span.set_attribute("fsa.model", c.model)
        wo = run_agent(case, index(), Options(simulated_expert=False))
        span.set_attribute("fsa.status", wo.status)
    for step in wo.trace:
        TOOL_CALLS.labels(step["tool"]).inc()
    CASES.labels(wo.status).inc()
    CONFIDENCE.observe(wo.confidence)
    MODEL_EUR.inc(wo.model_eur)
    if wo.status == "awaiting_expert":
        EXPERT.inc()
    out = to_dict(wo)
    ORDERS[c.id] = out
    return out


@app.get("/work-orders/{case_id}")
def work_order(case_id: str) -> dict[str, Any]:
    if case_id not in ORDERS:
        raise HTTPException(404, f"no work order for case {case_id}")
    return ORDERS[case_id]
