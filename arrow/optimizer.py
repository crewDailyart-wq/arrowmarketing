"""Bayesian profit bandit with hard guardrails.

For each ad set (one angle) we model the conversion rate per click with a
Beta posterior (Claude's prior as a weak starting point) and the cost per
click from observed data. From posterior samples we compute, per ad set:

- profit per euro = conversions/click / cost/click * unit profit - 1
- the probability that this ad set is the most profitable one

Budget is split by that probability (Thompson sampling), then clipped by
guardrails the AI cannot override.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from pydantic import BaseModel


class ArmState(BaseModel):
    angle_id: str
    name: str
    prior_cvr: float
    external_id: str = ""
    status: str = "active"  # active | paused
    daily_budget: float = 0.0
    spend: float = 0.0
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    revenue: float = 0.0
    # Filled by the optimizer for display:
    p_best: float = 0.0
    profit_per_eur: float = 0.0
    p_profitable: float = 0.0

    @property
    def cpa(self) -> float | None:
        return self.spend / self.conversions if self.conversions else None

    @property
    def roas(self) -> float | None:
        return self.revenue / self.spend if self.spend else None


@dataclass
class Guardrails:
    total_daily_budget: float
    min_budget_eur: float = 2.0
    min_share: float = 0.05
    max_step_up: float = 0.5        # +50% per day
    max_step_down: float = 0.5      # -50% per day
    kill_multiple: float = 3.0      # spend > 3x break-even CPA with 0 conversions -> pause
    approval_eur: float = 20.0      # a single increase > EUR 20/day needs a human
    prior_strength: float = 20.0    # pseudo-clicks behind Claude's prior
    default_cpc: float = 0.8        # assumed CPC before data


class BudgetChange(BaseModel):
    angle_id: str
    name: str
    old: float
    new: float
    action: str  # increase | decrease | keep | pause
    needs_approval: bool
    reason: str


@dataclass
class OptimizationResult:
    changes: list[BudgetChange] = field(default_factory=list)

    @property
    def auto(self) -> list[BudgetChange]:
        # Tiny upward tweaks are skipped to avoid needless API calls; tiny
        # downward ones are applied so the daily cap always holds.
        return [c for c in self.changes
                if not c.needs_approval and (c.action != "keep" or c.new < c.old)]

    @property
    def pending(self) -> list[BudgetChange]:
        return [c for c in self.changes if c.needs_approval]


def _sample_profit(arm: ArmState, unit_profit: float, g: Guardrails,
                   rng: random.Random, n: int) -> list[float]:
    a = 1 + arm.prior_cvr * g.prior_strength + arm.conversions
    b = 1 + (1 - arm.prior_cvr) * g.prior_strength + max(arm.clicks - arm.conversions, 0)
    if arm.clicks >= 5:
        cpc = arm.spend / arm.clicks
        # Uncertainty in CPC shrinks with clicks.
        cpc_sd = cpc / (arm.clicks ** 0.5)
    else:
        cpc, cpc_sd = g.default_cpc, g.default_cpc * 0.5
    out = []
    for _ in range(n):
        cvr = rng.betavariate(a, b)
        c = max(0.05, rng.gauss(cpc, cpc_sd))
        out.append(cvr / c * unit_profit - 1)
    return out


def score_arms(arms: list[ArmState], unit_profit: float, g: Guardrails,
               rng: random.Random, n: int = 3000) -> None:
    active = [a for a in arms if a.status == "active"]
    if not active:
        return
    samples = {a.angle_id: _sample_profit(a, unit_profit, g, rng, n) for a in active}
    wins = {a.angle_id: 0 for a in active}
    for i in range(n):
        best = max(active, key=lambda a: samples[a.angle_id][i])
        wins[best.angle_id] += 1
    for a in active:
        s = samples[a.angle_id]
        a.p_best = wins[a.angle_id] / n
        a.profit_per_eur = sum(s) / n
        a.p_profitable = sum(1 for x in s if x > 0) / n


def optimize(arms: list[ArmState], unit_profit: float, g: Guardrails,
             rng: random.Random | None = None) -> OptimizationResult:
    rng = rng or random.Random()
    score_arms(arms, unit_profit, g, rng)
    result = OptimizationResult()

    # 1. Stop rules.
    to_pause: dict[str, str] = {}
    for a in arms:
        if a.status != "active":
            continue
        if a.conversions == 0 and a.spend > g.kill_multiple * unit_profit:
            to_pause[a.angle_id] = (
                f"€{a.spend:.0f} uitgegeven zonder conversie (> {g.kill_multiple:.0f}× break-even CPA)"
            )
        elif a.spend > 2 * g.kill_multiple * unit_profit and a.p_profitable < 0.05:
            to_pause[a.angle_id] = f"kans op winst slechts {a.p_profitable:.0%}"
    active = [a for a in arms if a.status == "active" and a.angle_id not in to_pause]
    if not active and to_pause:  # always keep the best one running
        best = max((a for a in arms if a.angle_id in to_pause), key=lambda a: a.p_best)
        to_pause.pop(best.angle_id)
        active = [best]

    # 2. Target allocation: floor + share by probability of being best.
    total = g.total_daily_budget
    n = len(active)
    floor = min(max(g.min_budget_eur, g.min_share * total), total / max(n, 1))
    remaining = total - floor * n
    p_sum = sum(a.p_best for a in active) or 1.0
    target = {a.angle_id: floor + remaining * a.p_best / p_sum for a in active}

    # 3. Step limits (new ad sets with no budget start at the target).
    for a in active:
        if a.daily_budget > 0:
            lo = a.daily_budget * (1 - g.max_step_down)
            hi = a.daily_budget * (1 + g.max_step_up)
            target[a.angle_id] = min(max(target[a.angle_id], lo), hi)

    # 4. Never exceed the total cap (scale down only).
    s = sum(target.values())
    if s > total:
        target = {k: v * total / s for k, v in target.items()}

    for a in arms:
        if a.angle_id in to_pause:
            result.changes.append(BudgetChange(
                angle_id=a.angle_id, name=a.name, old=a.daily_budget, new=0.0,
                action="pause", needs_approval=False, reason=to_pause[a.angle_id]))
            continue
        if a.angle_id not in target:
            continue
        new = round(target[a.angle_id], 2)
        old = a.daily_budget
        delta = new - old
        if abs(delta) < 0.5:
            action = "keep"
        elif delta > 0:
            action = "increase"
        else:
            action = "decrease"
        # Shifting money between ad sets inside the fixed daily cap is automatic;
        # a big jump for one ad set waits for a human.
        needs_approval = action == "increase" and delta > g.approval_eur
        reason = (f"kans beste {a.p_best:.0%}, verwachte winst per euro "
                  f"{a.profit_per_eur:+.2f}")
        result.changes.append(BudgetChange(
            angle_id=a.angle_id, name=a.name, old=old, new=new, action=action,
            needs_approval=needs_approval, reason=reason))
    return result
