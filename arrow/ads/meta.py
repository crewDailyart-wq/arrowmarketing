"""Meta Marketing API + Conversions API client (official Graph API).

Uses only the standard library. With ``dry_run=True`` (the default until
credentials are configured) no request leaves the machine; every call is
recorded in ``self.requests`` so it can be inspected and tested.

Everything is created with status PAUSED. Turning a campaign on is a human
decision in Ads Manager or via an explicit ``activate`` call.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.parse
import urllib.request
from dataclasses import dataclass, field

from .base import AdSetPlan, Insights

PURCHASE_ACTIONS = ("offsite_conversion.fb_pixel_purchase", "purchase", "omni_purchase")


@dataclass
class MetaConfig:
    access_token: str
    ad_account_id: str  # without the "act_" prefix
    page_id: str
    pixel_id: str
    api_version: str = "v24.0"
    country: str = "NL"

    @classmethod
    def from_env(cls) -> "MetaConfig | None":
        keys = ("META_ACCESS_TOKEN", "META_AD_ACCOUNT_ID", "META_PAGE_ID", "META_PIXEL_ID")
        if not all(os.environ.get(k) for k in keys):
            return None
        return cls(
            access_token=os.environ["META_ACCESS_TOKEN"],
            ad_account_id=os.environ["META_AD_ACCOUNT_ID"].removeprefix("act_"),
            page_id=os.environ["META_PAGE_ID"],
            pixel_id=os.environ["META_PIXEL_ID"],
            api_version=os.environ.get("META_API_VERSION", "v24.0"),
        )


@dataclass
class MetaAdsClient:
    config: MetaConfig
    dry_run: bool = True
    requests: list[dict] = field(default_factory=list)
    name: str = "meta"
    _fake_id: int = 0

    # -- transport -----------------------------------------------------------
    @property
    def base(self) -> str:
        return f"https://graph.facebook.com/{self.config.api_version}"

    def _call(self, method: str, path: str, params: dict) -> dict:
        self.requests.append({"method": method, "path": path, "params": params})
        if self.dry_run:
            self._fake_id += 1
            return {"id": f"dry_{self._fake_id}", "data": []}
        payload = {
            k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in params.items()
        }
        payload["access_token"] = self.config.access_token
        url = f"{self.base}/{path}"
        data = None
        if method == "GET":
            url += "?" + urllib.parse.urlencode(payload)
        else:
            data = urllib.parse.urlencode(payload).encode()
        req = urllib.request.Request(url, data=data, method=method)
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read())

    @property
    def act(self) -> str:
        return f"act_{self.config.ad_account_id}"

    # -- campaign structure ----------------------------------------------------
    def launch(self, campaign_name: str, adsets: list[AdSetPlan]) -> dict[str, str]:
        campaign = self._call("POST", f"{self.act}/campaigns", {
            "name": campaign_name,
            "objective": "OUTCOME_SALES",
            "status": "PAUSED",
            "special_ad_categories": [],
            "buying_type": "AUCTION",
        })
        ids: dict[str, str] = {}
        for plan in adsets:
            adset = self._call("POST", f"{self.act}/adsets", {
                "name": plan.name,
                "campaign_id": campaign["id"],
                "daily_budget": int(round(plan.daily_budget * 100)),  # minor units
                "billing_event": "IMPRESSIONS",
                "optimization_goal": "OFFSITE_CONVERSIONS",
                "bid_strategy": "LOWEST_COST_WITHOUT_CAP",
                "promoted_object": {
                    "pixel_id": self.config.pixel_id,
                    "custom_event_type": "PURCHASE",
                },
                "targeting": {"geo_locations": {"countries": [self.config.country]}},
                "status": "PAUSED",
            })
            for i, creative in enumerate(plan.creatives):
                cr = self._call("POST", f"{self.act}/adcreatives", {
                    "name": f"{plan.name} v{i + 1}",
                    "object_story_spec": {
                        "page_id": self.config.page_id,
                        "link_data": {
                            "link": plan.link,
                            "message": f"{creative.hook}\n\n{creative.primary_text}",
                            "name": creative.headline,
                            "call_to_action": {"type": creative.cta, "value": {"link": plan.link}},
                        },
                    },
                })
                self._call("POST", f"{self.act}/ads", {
                    "name": f"{plan.name} v{i + 1}",
                    "adset_id": adset["id"],
                    "creative": {"creative_id": cr["id"]},
                    "status": "PAUSED",
                })
            ids[plan.angle_id] = adset["id"]
        return ids

    def activate(self, object_id: str) -> None:
        self._call("POST", object_id, {"status": "ACTIVE"})

    def set_daily_budget(self, external_id: str, eur: float) -> None:
        self._call("POST", external_id, {"daily_budget": int(round(eur * 100))})

    def pause(self, external_id: str) -> None:
        self._call("POST", external_id, {"status": "PAUSED"})

    # -- measurement -------------------------------------------------------------
    def fetch_insights(self, external_id: str, day: int) -> Insights:
        res = self._call("GET", f"{external_id}/insights", {
            "fields": "spend,impressions,clicks,actions,action_values",
            "date_preset": "yesterday",
        })
        rows = res.get("data") or []
        if not rows:
            return Insights()
        return parse_insights_row(rows[0])

    def send_purchase_event(self, *, event_id: str, email: str, value: float,
                            currency: str, event_time: int, source_url: str) -> dict:
        """Report a server-side purchase via the Conversions API.

        ``event_id`` must match the browser pixel's eventID so Meta deduplicates.
        """
        hashed = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        return self._call("POST", f"{self.config.pixel_id}/events", {
            "data": [{
                "event_name": "Purchase",
                "event_time": event_time,
                "event_id": event_id,
                "action_source": "website",
                "event_source_url": source_url,
                "user_data": {"em": [hashed]},
                "custom_data": {"value": value, "currency": currency},
            }],
        })


def parse_insights_row(row: dict) -> Insights:
    def pick(items: list[dict] | None) -> float:
        for item in items or []:
            if item.get("action_type") in PURCHASE_ACTIONS:
                return float(item.get("value", 0))
        return 0.0

    return Insights(
        spend=float(row.get("spend", 0)),
        impressions=int(row.get("impressions", 0)),
        clicks=int(row.get("clicks", 0)),
        conversions=int(pick(row.get("actions"))),
        revenue=pick(row.get("action_values")),
    )
