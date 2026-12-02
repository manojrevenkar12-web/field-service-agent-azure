"""The field-service agent: from a ticket, an error log and a photo to a work order an engineer can act on.

The model reads (ticket, photo); tools decide (log signature, candidate causes from the manuals, diagnosis,
part for the hardware revision, safety steps, certification). Below a confidence threshold a remote expert
reviews the case before anyone drives out. Every step is written to the trace."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fsa.agent import tools
from fsa.agent.models import Call, extract_symptom, read_photo
from fsa.core.rng import rng
from fsa.core.settings import settings
from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import Case, faults


@dataclass
class Options:
    log_analysis: bool = True
    photo: bool = True
    revision_check: bool = True
    safety_rules: bool = True
    expert_handoff: bool = True
    retrieval: str = "hybrid"  # hybrid | vector
    filters: bool = True
    simulated_expert: bool = True  # in the lab the expert is simulated; in the service the case waits for one


@dataclass
class WorkOrder:
    case_id: str
    fault: str
    part: str
    safety: tuple[str, ...]
    certs: set[str]
    confidence: float
    pre_dispatch: bool = True
    expert_minutes: float = 0.0
    calls: list[Call] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    onsite_hours: float = 0.0
    status: str = "ready"  # ready | awaiting_expert

    @property
    def model_eur(self) -> float:
        return sum(c.eur for c in self.calls)

    @property
    def latency_s(self) -> float:
        return sum(c.ms for c in self.calls) / 1000


def run_agent(case: Case, index: HybridIndex, opt: Options | None = None) -> WorkOrder:
    opt = opt or Options()
    calls: list[Call] = []
    trace: list[dict[str, Any]] = []
    m = case.machine
    symptom = extract_symptom(case, calls)
    trace.append({"tool": "extract_symptom", "out": symptom, "lang": case.lang})
    sig = tools.parse_log(case.log) if opt.log_analysis else None
    trace.append({"tool": "parse_log", "out": sig})
    photo = read_photo(case, calls) if opt.photo else None
    trace.append({"tool": "read_photo", "out": photo})
    cands, found = tools.candidates(index, m.model, case.codes, mode=opt.retrieval, filtered=opt.filters)
    trace.append({"tool": "search_manuals", "passages": [p.id for p in found], "candidates": cands})
    dx = tools.diagnose(m.model, cands, case.codes, sig, symptom, photo, m.age_years)
    trace.append({"tool": "diagnose", "fault": dx.fault, "confidence": round(dx.confidence, 3)})
    calls.append(Call("plan", "main", 2600, 420))
    expert = 0.0
    status = "ready"
    fault_name, conf = dx.fault, dx.confidence
    if opt.expert_handoff and conf < settings().engine["diagnosis"]["min_confidence"]:
        expert = float(settings().service["expert_minutes"])
        if opt.simulated_expert:
            g = rng("expert", case.id)
            if g.random() < settings().service["expert_accuracy"]:
                fault_name = case.fault  # the expert finds the cause (simulated with their measured accuracy)
        else:
            status = "awaiting_expert"
        trace.append({"tool": "expert_handoff", "reason": f"confidence {conf:.2f} below threshold", "fault": fault_name})
    if not fault_name:
        fault_name = max(faults()[m.model], key=lambda f: f.freq).name
    part, proc = tools.lookup_part(
        index, m.model, fault_name, m.recorded_revision, check_revision=opt.revision_check, mode=opt.retrieval, filtered=opt.filters
    )
    trace.append({"tool": "lookup_part", "part": part, "revision": m.recorded_revision, "passage": proc.id if proc else None})
    if opt.safety_rules:
        steps = tools.safety_plan(proc)
        certs = tools.required_certs(steps)
    else:  # safety steps taken from the generated answer
        steps = tools.safety_plan(proc)
        g = rng("omit", case.id)
        if g.random() < settings().models["rag_chatbot"]["omits_safety_step"] and steps:
            steps = steps[1:]
        certs = set()
    trace.append({"tool": "safety_plan", "steps": list(steps), "certs": sorted(certs)})
    calls.append(Call("work_order", "fast", 1000, 140))
    trace.append({"tool": "create_work_order"})
    return WorkOrder(
        case.id,
        fault_name,
        part,
        tuple(steps),
        certs,
        conf,
        True,
        expert,
        calls,
        trace,
        float(settings().service["onsite_confirm_hours"]),
        status,
    )
