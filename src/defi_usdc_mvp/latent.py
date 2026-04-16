"""Latent belief data model."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


def latent_key(name: str, *args: str) -> str:
    encoded_args = ",".join([str(item) for item in args])
    return f"{name}({encoded_args})"


@dataclass(frozen=True)
class LatentBelief:
    name: str
    args: Tuple[str, ...]
    score: float
    support_fact_ids: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def key(self) -> str:
        return latent_key(self.name, *self.args)


BeliefMap = Dict[str, LatentBelief]


def make_belief(name: str, args: List[str], score: float, support_fact_ids: List[str]) -> LatentBelief:
    clipped = max(0.0, min(1.0, float(score)))
    return LatentBelief(
        name=str(name),
        args=tuple([str(item) for item in args]),
        score=clipped,
        support_fact_ids=tuple(sorted(set([str(fid) for fid in support_fact_ids]))),
    )
