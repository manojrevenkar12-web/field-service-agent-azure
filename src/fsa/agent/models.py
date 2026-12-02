"""Simulated Azure OpenAI calls, so the experiments run offline and the same case gets the same luck in every
design. Each call records tokens, cost and latency from config/models.yaml. In production these calls go
through `fsa.azure.openai.AzureOpenAI` (chat completions with tools and image input)."""

from __future__ import annotations

from dataclasses import dataclass

from fsa.core.rng import rng
from fsa.core.settings import settings
from fsa.world.fleet import PHOTO_SIGNS, SIGNATURES, SYMPTOM, Case


@dataclass
class Call:
    purpose: str
    deployment: str
    tokens_in: int
    tokens_out: int

    @property
    def eur(self) -> float:
        d = settings().models["deployments"][self.deployment]
        return self.tokens_in / 1000 * d["eur_per_1k_in"] + self.tokens_out / 1000 * d["eur_per_1k_out"]

    @property
    def ms(self) -> float:
        d = settings().models["deployments"][self.deployment]
        return 250 + self.tokens_out / 1000 * d["ms_per_1k_out"]


def extract_symptom(case: Case, calls: list[Call]) -> str:
    """Read the customer's words (English, Dutch or German) into a symptom signature."""
    calls.append(Call("extract_symptom", "fast", 900, 60))
    said = next((sig for sig, by_lang in SYMPTOM.items() if by_lang[case.lang] in case.ticket), "none")
    g = rng("symptom", case.id)
    if g.random() < settings().models["symptom_extraction_error"]:
        return str(g.choice(SIGNATURES))
    return said


def read_photo(case: Case, calls: list[Call]) -> list[str] | None:
    """What the vision model sees on the technician's photo. It sometimes misses or invents a finding."""
    if case.photo is None:
        return None
    calls.append(Call("read_photo", "main", 1400, 80))
    seen = list(case.photo)
    g = rng("vision", case.id)
    if g.random() < settings().models["vision_finding_error"]:
        if seen and g.random() < 0.5:
            seen.pop(int(g.integers(len(seen))))
        else:
            seen.append(str(g.choice([p for p in PHOTO_SIGNS if p not in seen])))
    return seen
