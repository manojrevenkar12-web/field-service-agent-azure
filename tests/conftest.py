from __future__ import annotations

import pytest

from fsa.retrieval.hybrid import HybridIndex
from fsa.world.fleet import build
from fsa.world.manuals import passages


@pytest.fixture(scope="session")
def index() -> HybridIndex:
    return HybridIndex(passages())


@pytest.fixture(scope="session")
def cases():  # type: ignore[no-untyped-def]
    return build(1)[1]
