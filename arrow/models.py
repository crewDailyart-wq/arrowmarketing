"""Core data models shared by all layers."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ChannelKind(str, Enum):
    """Who owns the place where content appears."""

    OWNED = "owned"          # our blog, newsletter, own social account
    PAID = "paid"            # ad platforms via official API
    COMMUNITY = "community"  # someone else's forum/thread: always human-approved


@dataclass(frozen=True)
class Channel:
    name: str
    kind: ChannelKind
    max_chars: int = 2000
    daily_limit: int = 10


@dataclass
class Product:
    name: str
    description: str
    audience: str
    url: str
    forbidden_claims: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: new_id("prod"))


@dataclass
class Signal:
    """A piece of public or first-party evidence about audience pain."""

    source: str
    text: str
    url: str | None = None
    id: str = field(default_factory=lambda: new_id("sig"))


@dataclass
class PainPoint:
    summary: str
    signal_ids: list[str]
    id: str = field(default_factory=lambda: new_id("pain"))

    @property
    def volume(self) -> int:
        return len(self.signal_ids)


@dataclass
class Angle:
    product_id: str
    pain_point_id: str
    hypothesis: str
    message: str
    channel: str
    prior: float = 0.5
    id: str = field(default_factory=lambda: new_id("ang"))


class DraftStatus(str, Enum):
    DRAFT = "draft"
    BLOCKED = "blocked"
    PENDING_APPROVAL = "pending_approval"
    APPROVED = "approved"
    REJECTED = "rejected"
    READY = "ready"          # passed compliance on an owned/paid channel


@dataclass
class Draft:
    angle_id: str
    variant_id: str
    channel: str
    body: str
    link: str
    disclosure: str | None = None
    target_url: str | None = None  # for community replies: the thread we reply to
    status: DraftStatus = DraftStatus.DRAFT
    issues: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: new_id("drf"))
    created_at: datetime = field(default_factory=utcnow)

    def full_text(self) -> str:
        parts = [self.body]
        if self.disclosure:
            parts.append(self.disclosure)
        parts.append(self.link)
        return "\n\n".join(parts)
