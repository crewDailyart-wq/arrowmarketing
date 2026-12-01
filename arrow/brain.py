"""Brain: turn audience signals into pain points and testable angles."""

from __future__ import annotations

import re
from collections import defaultdict

from .llm import LLM
from .models import Angle, PainPoint, Product, Signal

# Words that tend to mark friction in reviews, forums and support tickets.
FRICTION_MARKERS = (
    "hate", "annoying", "frustrat", "slow", "expensive", "confusing", "manual",
    "takes hours", "wish", "can't", "cannot", "doesn't work", "broken", "too hard",
    "irritant", "traag", "duur", "omslachtig", "lukt niet",
)

STOPWORDS = {
    "the", "a", "an", "and", "or", "to", "of", "in", "on", "for", "is", "it", "i",
    "my", "me", "we", "our", "with", "this", "that", "so", "but", "be", "are",
    "was", "just", "too", "very", "every", "takes", "hours", "hate", "wish",
    "can't", "cannot", "doesn't", "work", "really", "always", "de", "het", "een",
    "en", "van", "is", "ik", "niet",
}


def friction_score(text: str) -> int:
    lowered = text.lower()
    return sum(1 for marker in FRICTION_MARKERS if marker in lowered)


def _keywords(text: str) -> set[str]:
    words = re.findall(r"[a-zA-ZÀ-ſ']{4,}", text.lower())
    return {w for w in words if w not in STOPWORDS}


class Brain:
    def __init__(self, llm: LLM, channels: list[str]):
        self.llm = llm
        self.channels = channels

    def find_pain_points(self, signals: list[Signal], min_friction: int = 1) -> list[PainPoint]:
        """Group friction-bearing signals by their most shared keyword.

        This is a deliberately simple stand-in for embedding + clustering
        (pgvector + HDBSCAN in phase 1); the interface stays the same.
        """
        frictional = [s for s in signals if friction_score(s.text) >= min_friction]
        doc_freq: dict[str, int] = defaultdict(int)
        kw_by_signal = {s.id: _keywords(s.text) for s in frictional}
        for kws in kw_by_signal.values():
            for kw in kws:
                doc_freq[kw] += 1

        clusters: dict[str, list[str]] = defaultdict(list)
        for s in frictional:
            kws = kw_by_signal[s.id]
            if not kws:
                continue
            topic = max(sorted(kws), key=lambda k: doc_freq[k])
            clusters[topic].append(s.id)

        pain_points = [
            PainPoint(summary=f"Friction around '{topic}'", signal_ids=ids)
            for topic, ids in clusters.items()
        ]
        pain_points.sort(key=lambda p: p.volume, reverse=True)
        return pain_points

    def generate_angles(
        self, product: Product, pain_points: list[PainPoint], per_pain: int = 2
    ) -> list[Angle]:
        angles: list[Angle] = []
        total = sum(p.volume for p in pain_points) or 1
        for pain in pain_points:
            # Prior: more evidence -> slightly more optimistic starting belief.
            prior = round(0.3 + 0.4 * pain.volume / total, 3)
            for i, channel in enumerate(self.channels[:per_pain] if per_pain else self.channels):
                message = self.llm.complete(
                    f"Write one honest benefit-led message for {product.name} "
                    f"addressing: {pain.summary}. Audience: {product.audience}.",
                    system="You are a careful marketer. No exaggerated or unverifiable claims.",
                )
                angles.append(
                    Angle(
                        product_id=product.id,
                        pain_point_id=pain.id,
                        hypothesis=(
                            f"For {product.audience} experiencing {pain.summary.lower()}, "
                            f"message #{i + 1} on {channel} drives sign-ups."
                        ),
                        message=message,
                        channel=channel,
                        prior=prior,
                    )
                )
        return angles
