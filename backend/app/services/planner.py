"""Finds the design that suits a look best without passing a spending limit.

Pure logic: no database, no image, no language model. Every part of the house has a few options, each with an exact
cost from the same calculator as the estimate and a fit between 0 and 100. `search` returns every design worth having,
from the cheapest to the full look, so the best one for any budget can be read off the list.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Option:
    """One way to finish one part of the house. All its sections get the same finish."""

    fit: int  # 0 to 100
    cost: int  # paise, so that adding up stays exact
    material_id: str | None = None  # None = nothing new here
    color: str | None = None
    reason: str = ""
    label: str = ""  # shown instead of the material name when a kept part holds several materials
    kind: str = "look"  # look | wish | kept | none
    grants: int = 0  # one bit for every wish this option fulfils


@dataclass(frozen=True)
class Plan:
    cost: int
    score: int
    picks: tuple[int, ...]  # index of the chosen option for every part


def _best_only(plans: list[Plan]) -> list[Plan]:
    """Drop every plan for which another one costs no more and scores at least as well."""
    kept: list[Plan] = []
    for p in sorted(plans, key=lambda p: (p.cost, -p.score, p.picks)):
        if not kept or p.score > kept[-1].score:
            kept.append(p)
    return kept


def search(parts: list[list[Option]], weights: list[int], wishes: int = 0) -> list[Plan]:
    """All designs worth having, cheapest first; each one costs more than the one before and looks better.

    Works part by part and drops half-finished designs that another one beats on cost and score while granting the
    same wishes. Nothing that could still become the best is ever dropped, so the result is exact.
    """
    states: dict[int, list[Plan]] = {0: [Plan(0, 0, ())]}
    for options, weight in zip(parts, weights, strict=True):
        grown: dict[int, list[Plan]] = {}
        for granted, plans in states.items():
            for i, o in enumerate(options):
                grown.setdefault(granted | o.grants, []).extend(
                    Plan(p.cost + o.cost, p.score + weight * o.fit, (*p.picks, i)) for p in plans
                )
        states = {granted: _best_only(plans) for granted, plans in grown.items()}
    return _best_only([p for granted, plans in states.items() if granted & wishes == wishes for p in plans])


def best_within(plans: list[Plan], budget: int | None) -> Plan | None:
    affordable = [p for p in plans if budget is None or p.cost <= budget]
    return affordable[-1] if affordable else None


def weights_of(sizes: list[float]) -> list[int]:
    """Large surfaces matter more, but not in proportion: a pillar one tenth the size of the walls still counts."""
    total = sum(sizes) or 1
    return [max(round(1000 * (s / total) ** 0.5), 1) for s in sizes]
