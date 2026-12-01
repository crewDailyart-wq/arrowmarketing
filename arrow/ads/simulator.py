"""A realistic stand-in for an ad platform, used until a real account is linked.

Each ad set has a hidden "true" click cost and conversion rate, derived
deterministically from its id and Claude's prior (the prior is right on
average but noisy, as in real life). Results per day are random but
reproducible, so tests and demos are stable.
"""

from __future__ import annotations

import hashlib
import random

from .base import AdSetPlan, Insights


def _rng(*parts: object) -> random.Random:
    seed = int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:12], 16)
    return random.Random(seed)


class SimulatedAdPlatform:
    name = "simulator"

    def __init__(self, price: float):
        self.price = price
        self.budgets: dict[str, float] = {}
        self.paused: set[str] = set()
        self.truth: dict[str, tuple[float, float]] = {}

    def register(self, external_id: str, prior_cvr: float, budget: float, paused: bool) -> None:
        rng = _rng("truth", external_id)
        true_cvr = max(0.001, prior_cvr * rng.lognormvariate(0, 0.6))
        true_cpc = round(rng.uniform(0.35, 1.4), 3)
        self.truth[external_id] = (true_cvr, true_cpc)
        self.budgets[external_id] = budget
        if paused:
            self.paused.add(external_id)

    def launch(self, campaign_name: str, adsets: list[AdSetPlan]) -> dict[str, str]:
        ids = {}
        for plan in adsets:
            ext = f"sim_{plan.angle_id}"
            self.register(ext, plan.prior_cvr, plan.daily_budget, paused=False)
            ids[plan.angle_id] = ext
        return ids

    def set_daily_budget(self, external_id: str, eur: float) -> None:
        self.budgets[external_id] = eur

    def pause(self, external_id: str) -> None:
        self.paused.add(external_id)

    def fetch_insights(self, external_id: str, day: int) -> Insights:
        if external_id in self.paused or external_id not in self.truth:
            return Insights()
        true_cvr, true_cpc = self.truth[external_id]
        rng = _rng("day", external_id, day)
        spend = round(self.budgets.get(external_id, 0.0) * rng.uniform(0.85, 1.0), 2)
        cpc = true_cpc * rng.uniform(0.85, 1.15)
        clicks = int(spend / cpc) if cpc else 0
        conversions = sum(1 for _ in range(clicks) if rng.random() < true_cvr)
        return Insights(
            spend=spend,
            impressions=clicks * rng.randint(60, 120),
            clicks=clicks,
            conversions=conversions,
            revenue=round(conversions * self.price, 2),
        )
