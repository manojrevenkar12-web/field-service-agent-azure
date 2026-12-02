"""Writes the held-out results into the README between the results markers. Numbers are never typed by hand."""

from __future__ import annotations

from typing import Any

from fsa.core.settings import ROOT, settings

LABEL = {
    "status_quo": "Engineer drives out, diagnoses on site, orders the part",
    "rag_chatbot": "Chat assistant over the manuals (ticket in, answer on the work order)",
    "agent": "**This agent**",
    "no_log_analysis": "Agent without reading the sensor log",
    "no_photo": "Agent without the technician photo",
    "no_revision_check": "Agent without the hardware-revision check on parts",
    "no_safety_rules": "Agent with safety steps from generated text instead of the procedure",
    "no_expert_handoff": "Agent that never hands an unsure case to an expert",
    "plain_vector_search": "Agent on plain vector search (no keyword side, no filters)",
}
GW = {
    "payg_single": "One pay-as-you-go deployment",
    "ptu_only": "One provisioned-throughput (PTU) deployment",
    "ptu_payg_one_region": "PTU, spill-over to pay-as-you-go, one region",
    "gateway_no_breaker": "Gateway, two regions, no circuit breaker",
    "gateway": "**Gateway: PTU → pay-as-you-go → second region, circuit breaker**",
}
MAIN = ["status_quo", "rag_chatbot", "agent"]
ABL = ["no_log_analysis", "no_photo", "no_revision_check", "no_safety_rules", "no_expert_handoff", "plain_vector_search"]
START, END = "<!-- results:start -->", "<!-- results:end -->"


def pct(x: float) -> str:
    return f"{x * 100:.0f}%"


def eur(x: float, d: int = 0) -> str:
    return f"€{x:,.{d}f}"


def secs(ms: float | None) -> str:
    if ms is None:
        return "–"
    return f"{ms / 1000:.1f} s" if ms < 60_000 else f"{ms / 60_000:.0f} min"


def ci(lo_hi: list[float], scale: float = 1.0, unit: str = "") -> str:
    return f"{lo_hi[0] * scale:+.1f} to {lo_hi[1] * scale:+.1f}{unit}"


def render(r: dict[str, Any]) -> str:
    d = r["designs"]
    a, sq = d["agent"], d["status_quo"]
    n = a["cases"]
    s = settings().service
    out = [
        f"Held-out seeds {', '.join(map(str, r['seeds']))}, run once (config `{r['config_hash']}`): **{n} service cases** on {settings().fleet['fleet_size'] * len(r['seeds'])} simulated "
        "machines (vacuum pumps, process chillers, packaging lines, robotic handlers), tickets in English, Dutch and German. Every design "
        "sees the same tickets, logs, photos and manuals, and gets the same luck on site (travel, waiting, who is on the roster).",
        "",
        "| How the case is handled | First-time fix | Right cause | Wrong parts shipped | Safety steps missing from the work order | Uncertified engineer sent | Visits per case | Machine down (mean) | Engineer cost per case | Expert minutes per case | Model cost per case | p95 time to work order |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for k in MAIN + ABL:
        x = d[k]
        if k == ABL[0]:
            out.append("| *Ablations: the agent without one part* | | | | | | | | | | | |")
        out.append(
            f"| {LABEL[k]} | {pct(x['first_time_fix'])} | {pct(x['right_fault'])} | {x['wrong_parts']} | {x['safety_missing']} | {x['uncertified']} | "
            f"{x['visits']:.2f} | {x['downtime_h']:.0f} h | {eur(x['engineer_eur'])} | {x['expert_minutes']:.1f} | {eur(x['model_eur'], 3)} | "
            f"{x['latency_p95_s']:.1f} s |"
        )
    p_sq, p_rc = r["paired_vs_agent"]["status_quo"], r["paired_vs_agent"]["rag_chatbot"]
    saved = sq["downtime_h"] - a["downtime_h"]
    out += [
        "",
        f"Paired on the same cases (95% bootstrap interval, agent minus the other design): first-time fix "
        f"{ci(p_sq['first_time_fix'], 100, ' points')} against the status quo and {ci(p_rc['first_time_fix'], 100, ' points')} against the "
        f"chat assistant; machine downtime {ci(p_sq['downtime_h'], 1, ' h')} against the status quo. At an assumed "
        f"{eur(s['downtime_eur_hour'])} per hour of a stopped machine, {saved:.0f} fewer hours down is worth about "
        f"{eur(saved * s['downtime_eur_hour'])} per case to the customer, for {eur(a['model_eur'], 3)} of model calls and "
        f"{a['expert_minutes']:.1f} expert minutes.",
        "",
        "**Where the agent still misses** (cases without a first-time fix)",
        "",
        "| Reason | Cases |",
        "|---|--:|",
    ]
    out += [f"| {k} | {v} |" for k, v in r["agent_misses"].items()]
    out += [
        "",
        f"**Retrieval over the service manuals** ({r['passages']} passages, including superseded bulletins with old part numbers)",
        "",
        "| Search | Query | Right cause among the top 5 | Right part found for the revision |",
        "|---|---|--:|--:|",
    ]
    out += [
        f"| {x['search']} | {x['query']} | {pct(x['cause_recall'])} | {pct(x['right_part']) if x['right_part'] is not None else '–'} |"
        for x in r["retrieval"]
    ]
    out += ["", "**By ticket language** (the agent)", "", "| Language | Cases | First-time fix | Right cause |", "|---|--:|--:|--:|"]
    names = {"en": "English", "nl": "Dutch", "de": "German"}
    out += [f"| {names[k]} | {v['cases']} | {pct(v['first_time_fix'])} | {pct(v['right_fault'])} |" for k, v in r["by_lang"].items()]
    g = r["gateway"]
    out += [
        "",
        f"**Azure OpenAI capacity: one month of traffic, minute by minute** (mean of the held-out seeds; peak about "
        f"{g['gateway']['peak_rpm']:.0f} requests a minute, a 3-hour outage of the primary region on a Thursday morning; prices are assumptions)",
        "",
        "| Routing | Requests failed | Served within the 6 s SLO | p95 latency | p95 during the outage | Cost per month | Cost per 1,000 requests |",
        "|---|--:|--:|--:|--:|--:|--:|",
    ]
    for k, lab in GW.items():
        x = g[k]
        out.append(
            f"| {lab} | {x['failed']:,.0f} ({pct(x['failed_share'])}) | {x['within_slo_share'] * 100:.2f}% | {secs(x['p95_ms'])} | "
            f"{secs(x['outage_p95_ms']) if x['outage_failed'] == 0 else 'requests fail'} | {eur(x['eur_month'])} | {eur(x['eur_per_1k_requests'], 2)} |"
        )
    ex = r["example"]
    if ex:
        out += ["", f"**One case, step by step** (held-out case `{ex['case']['id']}`)", "", f"> {ex['case']['ticket']}", ""]
        out += ["| Step | Result |", "|---|---|"]
        for t in ex["trace"]:
            res = ", ".join(f"{k}: {v}" for k, v in t.items() if k != "tool") or "done"
            out.append(f"| `{t['tool']}` | {res} |")
        out.append(f"| truth | {ex['truth']['fault']}, part {ex['truth']['part']} |")
    return "\n".join(out)


def write_readme(r: dict[str, Any]) -> None:
    path = ROOT / "README.md"
    text = path.read_text()
    i, j = text.index(START) + len(START), text.index(END)
    path.write_text(text[:i] + "\n" + render(r) + "\n" + text[j:])
