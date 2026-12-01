from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from ..strategy import Creative


@dataclass
class AdSetPlan:
    angle_id: str
    name: str
    daily_budget: float  # EUR
    link: str
    creatives: list[Creative] = field(default_factory=list)
    prior_cvr: float = 0.02


@dataclass
class Insights:
    spend: float = 0.0
    impressions: int = 0
    clicks: int = 0
    conversions: int = 0
    revenue: float = 0.0


class AdPlatform(Protocol):
    name: str

    def launch(self, campaign_name: str, adsets: list[AdSetPlan]) -> dict[str, str]:
        """Create campaign + ad sets + ads (PAUSED). Returns angle_id -> external ad set id."""

    def set_daily_budget(self, external_id: str, eur: float) -> None: ...

    def pause(self, external_id: str) -> None: ...

    def fetch_insights(self, external_id: str, day: int) -> Insights: ...
