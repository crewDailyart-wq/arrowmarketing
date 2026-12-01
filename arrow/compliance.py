"""Compliance gate: every draft passes here before anything is published.

The gate is intentionally separate from the agents so no agent can skip it.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from .models import Channel, ChannelKind, Draft, DraftStatus, Product

# Phrases that pretend the author is an unaffiliated user. Never allowed.
ASTROTURF_PHRASES = (
    "i'm just a happy customer",
    "i am just a happy customer",
    "not affiliated",
    "no affiliation",
    "random user here",
    "geen banden met",
)


@dataclass
class CompliancePolicy:
    channels: dict[str, Channel]
    product: Product
    _published: dict[tuple[str, date], int] = field(default_factory=lambda: defaultdict(int))

    def check(self, draft: Draft, today: date | None = None) -> Draft:
        today = today or date.today()
        issues: list[str] = []
        channel = self.channels.get(draft.channel)

        if channel is None:
            issues.append(f"channel '{draft.channel}' is not on the allowlist")
        else:
            if len(draft.body) > channel.max_chars:
                issues.append("body exceeds channel max length")
            if channel.kind is ChannelKind.COMMUNITY:
                if not draft.disclosure:
                    issues.append("community content requires a disclosure")
                if not draft.target_url:
                    issues.append("community reply has no target thread")
            if self._published[(channel.name, today)] >= channel.daily_limit:
                issues.append("daily limit reached for channel")

        text = draft.full_text().lower()
        for phrase in ASTROTURF_PHRASES:
            if phrase in text:
                issues.append(f"astroturfing phrase not allowed: '{phrase}'")
        for claim in self.product.forbidden_claims:
            if claim.lower() in text:
                issues.append(f"forbidden claim: '{claim}'")
        if "utm_content=" not in draft.link:
            issues.append("link is missing attribution tags")

        draft.issues = issues
        if issues:
            draft.status = DraftStatus.BLOCKED
        elif channel.kind is ChannelKind.COMMUNITY:
            draft.status = DraftStatus.PENDING_APPROVAL
        else:
            draft.status = DraftStatus.READY
        return draft

    def record_publish(self, draft: Draft, today: date | None = None) -> None:
        self._published[(draft.channel, today or date.today())] += 1
