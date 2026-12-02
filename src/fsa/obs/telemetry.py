"""Metrics (Prometheus, scraped by Azure Monitor managed Prometheus) and traces (OpenTelemetry; exported to
Application Insights when the Azure Monitor exporter is configured, a no-op otherwise)."""

from __future__ import annotations

from opentelemetry import trace
from prometheus_client import CollectorRegistry, Counter, Histogram

tracer = trace.get_tracer("field-service-agent")
REGISTRY = CollectorRegistry()
CASES = Counter("fsa_cases_total", "Cases handled by the agent", ["status"], registry=REGISTRY)
TOOL_CALLS = Counter("fsa_tool_calls_total", "Agent tool calls", ["tool"], registry=REGISTRY)
EXPERT = Counter("fsa_expert_handoffs_total", "Cases sent to a remote expert", registry=REGISTRY)
MODEL_EUR = Counter("fsa_model_eur_total", "Model cost in euros", registry=REGISTRY)
LATENCY = Histogram("fsa_case_seconds", "Time from case to work order", buckets=(0.5, 1, 2, 3, 5, 8, 13, 30), registry=REGISTRY)
CONFIDENCE = Histogram(
    "fsa_diagnosis_confidence", "Confidence of the top cause", buckets=(0.2, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0), registry=REGISTRY
)
