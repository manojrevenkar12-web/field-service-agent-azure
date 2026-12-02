"""The ways a service team can handle the same case, compared on the same luck."""

from __future__ import annotations

from collections.abc import Callable

from fsa.agent.case import Options, WorkOrder, run_agent
from fsa.agent.models import Call
from fsa.agent.tools import required_certs
from fsa.core.rng import rng
from fsa.core.settings import settings
from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import Case, fault, faults


def status_quo(case: Case, index: HybridIndex) -> WorkOrder:
    """An engineer drives out, searches the manuals on site and orders the part from there."""
    sq = settings().service["status_quo"]
    g = rng("status_quo", case.id)
    m = case.machine
    cands = [f for f in faults()[m.model] if case.codes[0] in f.codes]
    if g.random() < sq["uses_most_common_cause"]:
        pick = max(cands, key=lambda f: f.freq)
    else:
        truth_log = case.extra["log"]
        seen = truth_log if g.random() < sq["log_reading_accuracy"] else None
        match = [f for f in cands if f.log == seen]
        pick = match[0] if match else cands[int(g.integers(len(cands)))]
    part = (
        next(iter(pick.parts.values())) if g.random() < sq["ignores_revision"] else pick.parts[m.revision]
    )  # on site the engineer reads the nameplate
    steps = pick.safety if g.random() >= sq["skips_safety_step"] else pick.safety[1:]
    return WorkOrder(case.id, pick.name, part, steps, required_certs(pick.safety), 0.0, False, 0.0, [], [], float(sq["diagnose_hours"]))


def rag_chatbot(case: Case, index: HybridIndex) -> WorkOrder:
    """A chat assistant over the manuals: the dispatcher pastes the ticket, the answer goes on the work order."""
    rc = settings().models["rag_chatbot"]
    g = rng("chatbot", case.id)
    m = case.machine
    hits = index.search(case.ticket, k=settings().engine["retrieval"]["top_k"], current_only=False)
    named = [c for h in hits for c in (h.causes or ((h.fault,) if h.fault else ())) if h.model == m.model]
    if case.fault in named and g.random() < rc["picks_right_cause_if_retrieved"]:
        pick = case.fault
    elif named:
        pick = named[int(g.integers(len(named)))]
    else:
        fs = faults()[m.model]
        pick = fs[int(g.integers(len(fs)))].name
    f = fault(m.model, pick)
    proc = next((h for h in hits if h.fault == pick), None)
    if proc is not None:
        part = next(iter(proc.parts.values()))  # the ticket names a serial, not the hardware revision
    elif g.random() < rc["invents_part_number"]:
        part = f"{m.model[:2]}-{int(g.integers(1000, 9999))}-0{int(g.integers(1, 5))}"
    else:
        part = "unknown"
    steps = f.safety[1:] if f.safety and g.random() < rc["omits_safety_step"] else f.safety
    call = Call("chat", "main", settings().models["chatbot_tokens"]["in"], settings().models["chatbot_tokens"]["out"])
    return WorkOrder(
        case.id,
        pick,
        part,
        steps,
        required_certs(steps),
        0.0,
        True,
        0.0,
        [call],
        [],
        float(settings().service["onsite_confirm_hours"]) + 0.6,
    )


def agent(**opt: object) -> Callable[[Case, HybridIndex], WorkOrder]:
    o = Options(**opt)  # type: ignore[arg-type]
    return lambda case, index: run_agent(case, index, o)


DESIGNS: dict[str, Callable[[Case, HybridIndex], WorkOrder]] = {
    "status_quo": status_quo,
    "rag_chatbot": rag_chatbot,
    "agent": agent(),
    "no_log_analysis": agent(log_analysis=False),
    "no_photo": agent(photo=False),
    "no_revision_check": agent(revision_check=False),
    "no_safety_rules": agent(safety_rules=False),
    "no_expert_handoff": agent(expert_handoff=False),
    "plain_vector_search": agent(retrieval="vector", filters=False),
}
