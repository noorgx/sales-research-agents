"""Versioned prompt sets. A version id is the set name plus a hash of its content,
so eval results always point at the exact text that produced them."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

HERE = Path(__file__).parent
STEPS = ("research", "enrich", "score", "write")


@dataclass(frozen=True)
class PromptSet:
    name: str
    version_id: str
    steps: dict[str, dict[str, str]]

    def render(self, step: str, **fields: str) -> tuple[str, str]:
        s = self.steps[step]
        return s["system"].strip(), s["user"].format(**fields).strip()


def available() -> list[str]:
    return sorted(p.stem for p in HERE.glob("*.yaml"))


@lru_cache(maxsize=16)
def load(name: str) -> PromptSet:
    path = HERE / f"{name}.yaml"
    raw = path.read_text(encoding="utf-8")
    data = yaml.safe_load(raw)
    missing = [s for s in STEPS if s not in data]
    if missing:
        raise ValueError(f"prompt set {name} misses steps {missing}")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:8]
    return PromptSet(name=data["name"], version_id=f"{data['name']}-{digest}", steps={s: data[s] for s in STEPS})
