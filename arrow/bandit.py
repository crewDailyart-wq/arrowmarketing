"""Nervous system core: Thompson-sampling bandit over content variants.

Each arm is one variant (angle x channel x copy). Reward = conversion,
trial = exposure (e.g. a click or an impression, depending on the channel).
"""

from __future__ import annotations

import random
from dataclasses import dataclass


@dataclass
class Arm:
    id: str
    alpha: float = 1.0   # 1 + successes
    beta: float = 1.0    # 1 + failures
    active: bool = True

    @property
    def trials(self) -> float:
        return self.alpha + self.beta - 2

    @property
    def mean(self) -> float:
        return self.alpha / (self.alpha + self.beta)


class ThompsonBandit:
    def __init__(self, seed: int | None = None):
        self.arms: dict[str, Arm] = {}
        self.rng = random.Random(seed)

    def add_arm(self, arm_id: str, prior: float = 0.5, strength: float = 2.0) -> Arm:
        """Add an arm with an optional prior belief.

        ``prior`` is the expected conversion rate; ``strength`` is how many
        pseudo-observations that belief is worth (kept small so data wins fast).
        """
        prior = min(max(prior, 0.01), 0.99)
        arm = Arm(arm_id, alpha=1 + prior * strength, beta=1 + (1 - prior) * strength)
        self.arms[arm_id] = arm
        return arm

    def update(self, arm_id: str, successes: int = 0, failures: int = 0) -> None:
        arm = self.arms[arm_id]
        arm.alpha += successes
        arm.beta += failures

    def _active(self) -> list[Arm]:
        return [a for a in self.arms.values() if a.active]

    def choose(self) -> str:
        active = self._active()
        if not active:
            raise RuntimeError("no active arms")
        return max(active, key=lambda a: self.rng.betavariate(a.alpha, a.beta)).id

    def win_probabilities(self, samples: int = 2000) -> dict[str, float]:
        active = self._active()
        wins = {a.id: 0 for a in active}
        for _ in range(samples):
            best = max(active, key=lambda a: self.rng.betavariate(a.alpha, a.beta))
            wins[best.id] += 1
        return {k: v / samples for k, v in wins.items()}

    def allocate_budget(self, total: float, min_share: float = 0.05) -> dict[str, float]:
        """Split a budget proportionally to each arm's probability of being best.

        Every active arm keeps at least ``min_share`` of the budget so new
        angles always get some exploration.
        """
        probs = self.win_probabilities()
        n = len(probs)
        if n == 0:
            return {}
        floor = min(min_share, 1 / n)
        remaining = 1 - floor * n
        return {k: round(total * (floor + remaining * p), 2) for k, p in probs.items()}

    def prune(self, min_trials: int = 100, threshold: float = 0.02) -> list[str]:
        """Pause arms that have enough data and almost no chance of being best."""
        probs = self.win_probabilities()
        paused = []
        for arm_id, p in probs.items():
            arm = self.arms[arm_id]
            if arm.trials >= min_trials and p < threshold and len(self._active()) > 1:
                arm.active = False
                paused.append(arm_id)
        return paused
