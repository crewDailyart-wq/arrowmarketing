"""Orchestrates Brain -> Factory -> Compliance -> (Hands | Approval) -> Bandit.

Phase 1 replaces this plain orchestrator with a LangGraph state graph; the
node boundaries below map 1:1 onto graph nodes.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .approval import ApprovalQueue
from .bandit import ThompsonBandit
from .brain import Brain
from .compliance import CompliancePolicy
from .factory import Factory
from .llm import LLM
from .models import Angle, Channel, Draft, DraftStatus, PainPoint, Product, Signal


@dataclass
class RunResult:
    pain_points: list[PainPoint] = field(default_factory=list)
    angles: list[Angle] = field(default_factory=list)
    drafts: list[Draft] = field(default_factory=list)

    def by_status(self, status: DraftStatus) -> list[Draft]:
        return [d for d in self.drafts if d.status is status]


class Pipeline:
    def __init__(self, product: Product, channels: list[Channel], llm: LLM,
                 queue: ApprovalQueue | None = None, bandit: ThompsonBandit | None = None):
        self.product = product
        self.channels = {c.name: c for c in channels}
        self.brain = Brain(llm, list(self.channels))
        self.factory = Factory(llm, self.channels)
        self.policy = CompliancePolicy(self.channels, product)
        self.queue = queue or ApprovalQueue()
        self.bandit = bandit or ThompsonBandit()

    def run(self, signals: list[Signal], variants_per_angle: int = 2,
            community_threads: dict[str, str] | None = None) -> RunResult:
        """``community_threads`` maps a community channel name to the URL of a
        relevant public discussion that a human may choose to reply to."""
        community_threads = community_threads or {}
        result = RunResult()
        result.pain_points = self.brain.find_pain_points(signals)
        result.angles = self.brain.generate_angles(
            self.product, result.pain_points, per_pain=len(self.channels)
        )
        for angle in result.angles:
            drafts = self.factory.make_variants(
                self.product, angle, n=variants_per_angle,
                target_url=community_threads.get(angle.channel),
            )
            for draft in drafts:
                self.policy.check(draft)
                if draft.status is DraftStatus.PENDING_APPROVAL:
                    self.queue.submit(draft)
                if draft.status in (DraftStatus.READY, DraftStatus.PENDING_APPROVAL):
                    self.bandit.add_arm(draft.variant_id, prior=angle.prior * 0.1)
                result.drafts.append(draft)
        return result
