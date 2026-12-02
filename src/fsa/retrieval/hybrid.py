"""Hybrid retrieval over the manuals, as Azure AI Search does it: keyword (BM25) and vector results merged by
reciprocal rank fusion, with filters on model and document status. Here the vector side is a hashed
character n-gram embedding so the experiments run offline; `fsa.azure.search` sends the same query to a real
Azure AI Search index."""

from __future__ import annotations

import math
import re
import zlib
from collections import Counter
from collections.abc import Sequence

import numpy as np

from fsa.world.manuals import Passage

DIM = 512


def tokens(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower())


def embed(text: str) -> np.ndarray:
    v = np.zeros(DIM)
    t = " " + text.lower() + " "
    for i in range(len(t) - 2):
        v[zlib.crc32(t[i : i + 3].encode()) % DIM] += 1.0
    n = np.linalg.norm(v)
    return v / n if n else v


class HybridIndex:
    def __init__(self, docs: Sequence[Passage], k1: float = 1.4, b: float = 0.75) -> None:
        self.docs = list(docs)
        self.toks = [tokens(d.text) for d in self.docs]
        self.avg = sum(len(t) for t in self.toks) / max(len(self.toks), 1)
        self.df = Counter(w for t in self.toks for w in set(t))
        self.vecs = np.array([embed(d.text) for d in self.docs])
        self.k1, self.b = k1, b

    def _bm25(self, q: str, idx: list[int]) -> list[int]:
        qt = tokens(q)
        n = len(self.docs)
        scores = []
        for i in idx:
            tf = Counter(self.toks[i])
            s = 0.0
            for w in qt:
                if w in tf:
                    idf = math.log(1 + (n - self.df[w] + 0.5) / (self.df[w] + 0.5))
                    s += idf * tf[w] * (self.k1 + 1) / (tf[w] + self.k1 * (1 - self.b + self.b * len(self.toks[i]) / self.avg))
            scores.append((s, i))
        return [i for s, i in sorted(scores, reverse=True) if s > 0]

    def _vector(self, q: str, idx: list[int]) -> list[int]:
        qv = embed(q)
        sims = self.vecs[idx] @ qv
        return [idx[j] for j in np.argsort(-sims)]

    def search(
        self,
        q: str,
        k: int = 5,
        model: str | None = None,
        current_only: bool = True,
        mode: str = "hybrid",
        kind: str | None = None,
        rrf_k: int = 60,
    ) -> list[Passage]:
        idx = [
            i
            for i, d in enumerate(self.docs)
            if (model is None or d.model == model) and (not current_only or d.status == "current") and (kind is None or d.kind == kind)
        ]
        if not idx:
            return []
        if mode == "vector":
            return [self.docs[i] for i in self._vector(q, idx)[:k]]
        if mode == "keyword":
            return [self.docs[i] for i in self._bm25(q, idx)[:k]]
        fused: dict[int, float] = {}
        for ranking in (self._bm25(q, idx), self._vector(q, idx)):
            for r, i in enumerate(ranking[:50]):
                fused[i] = fused.get(i, 0.0) + 1.0 / (rrf_k + r + 1)
        return [self.docs[i] for i, _ in sorted(fused.items(), key=lambda x: -x[1])[:k]]
