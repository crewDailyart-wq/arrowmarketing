"""Factory: turn angles into concrete, tagged content variants."""

from __future__ import annotations

from urllib.parse import urlencode, urlparse, urlunparse, parse_qsl

from .llm import LLM
from .models import Angle, Channel, ChannelKind, Draft, Product

HOOK_STYLES = ("question", "story", "data point", "contrarian take")


def tag_link(url: str, *, channel: str, angle_id: str, variant_id: str) -> str:
    """Add UTM tags so every visit can be attributed to one bandit arm."""
    parts = urlparse(url)
    query = dict(parse_qsl(parts.query))
    query.update(
        utm_source=channel,
        utm_medium="arrow",
        utm_campaign=angle_id,
        utm_content=variant_id,
    )
    return urlunparse(parts._replace(query=urlencode(query)))


def disclosure_for(product: Product, channel: Channel) -> str | None:
    if channel.kind is ChannelKind.COMMUNITY:
        return f"(Disclosure: I work on {product.name}.)"
    if channel.kind is ChannelKind.PAID:
        return "Sponsored"
    return None


class Factory:
    def __init__(self, llm: LLM, channels: dict[str, Channel]):
        self.llm = llm
        self.channels = channels

    def make_variants(
        self, product: Product, angle: Angle, n: int = 2, target_url: str | None = None
    ) -> list[Draft]:
        channel = self.channels[angle.channel]
        drafts = []
        for i in range(n):
            style = HOOK_STYLES[i % len(HOOK_STYLES)]
            variant_id = f"{angle.id}_v{i + 1}"
            body = self.llm.complete(
                f"Write a {channel.name} post with a {style} hook.\n"
                f"Core message: {angle.message}\n"
                f"Max {channel.max_chars} characters. Be helpful first; be honest.",
                system="Never pretend to be an independent customer.",
            )[: channel.max_chars]
            drafts.append(
                Draft(
                    angle_id=angle.id,
                    variant_id=variant_id,
                    channel=channel.name,
                    body=body,
                    link=tag_link(
                        product.url, channel=channel.name, angle_id=angle.id, variant_id=variant_id
                    ),
                    disclosure=disclosure_for(product, channel),
                    target_url=target_url,
                )
            )
        return drafts
