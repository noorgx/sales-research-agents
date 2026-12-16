from pathlib import Path

import pytest

from sales_research_agents.tools import CorpusWeb

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def web() -> CorpusWeb:
    return CorpusWeb(ROOT / "corpus")
