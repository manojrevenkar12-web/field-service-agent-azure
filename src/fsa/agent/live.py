"""Reading with a real Azure OpenAI deployment instead of the simulation: the ticket into a symptom, the
photo into findings. The model may only answer from a fixed vocabulary; anything else is dropped, so a
made-up finding never reaches the diagnosis."""

from __future__ import annotations

import json
from typing import Any

from fsa.azure.openai import AzureOpenAI, image_part, usage
from fsa.world.fleet import PHOTO_SIGNS, SIGNATURES

SYMPTOM_PROMPT = (
    "You read service tickets for industrial machines in English, Dutch or German. Return JSON "
    '{"symptom": one of ' + json.dumps(SIGNATURES) + '}. Use "none" when the ticket describes no trend.'
)
PHOTO_PROMPT = (
    "You look at a technician's photo of an industrial machine. Return JSON "
    '{"findings": [...]} using only these labels: ' + json.dumps(PHOTO_SIGNS) + ". Return an empty list when none is clearly visible."
)


class LiveReader:
    def __init__(self, fast: AzureOpenAI, main: AzureOpenAI) -> None:
        self.fast, self.main = fast, main
        self.tokens: list[tuple[str, int, int]] = []

    def _json(self, client: AzureOpenAI, messages: list[dict[str, Any]], purpose: str) -> dict[str, Any]:
        resp = client.chat(messages, response_format={"type": "json_object"}, max_tokens=200)
        self.tokens.append((purpose, *usage(resp)))
        try:
            out: dict[str, Any] = json.loads(resp["choices"][0]["message"]["content"] or "{}")
        except json.JSONDecodeError:
            return {}
        return out

    def symptom(self, ticket: str) -> str:
        out = self._json(self.fast, [{"role": "system", "content": SYMPTOM_PROMPT}, {"role": "user", "content": ticket}], "symptom")
        s = out.get("symptom")
        return s if s in SIGNATURES else "none"

    def photo(self, image: bytes, mime: str = "image/jpeg") -> list[str]:
        msgs: list[dict[str, Any]] = [
            {"role": "system", "content": PHOTO_PROMPT},
            {"role": "user", "content": [{"type": "text", "text": "Findings?"}, image_part(image, mime)]},
        ]
        out = self._json(self.main, msgs, "photo")
        found = out.get("findings")
        return [f for f in found if f in PHOTO_SIGNS] if isinstance(found, list) else []
