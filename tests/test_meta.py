from arrow.ads.base import AdSetPlan
from arrow.ads.meta import MetaAdsClient, MetaConfig, parse_insights_row
from arrow.strategy import Creative

CFG = MetaConfig(access_token="t", ad_account_id="123", page_id="p1", pixel_id="px1")


def test_launch_creates_everything_paused_with_minor_units():
    client = MetaAdsClient(CFG, dry_run=True)
    cr = Creative(hook="h", primary_text="t", headline="k", cta="SHOP_NOW", image_brief="b")
    ids = client.launch("Arrow | X", [AdSetPlan("ang1", "X | A", 12.5, "https://x.nl", [cr, cr])])
    paths = [r["path"] for r in client.requests]
    assert paths == ["act_123/campaigns", "act_123/adsets", "act_123/adcreatives", "act_123/ads",
                     "act_123/adcreatives", "act_123/ads"]
    adset = client.requests[1]["params"]
    assert adset["daily_budget"] == 1250
    assert adset["promoted_object"] == {"pixel_id": "px1", "custom_event_type": "PURCHASE"}
    assert all(r["params"].get("status", "PAUSED") == "PAUSED" for r in client.requests)
    assert ids == {"ang1": "dry_2"}


def test_capi_hashes_email():
    client = MetaAdsClient(CFG, dry_run=True)
    client.send_purchase_event(event_id="o1", email=" Jan@Example.com ", value=49.0,
                               currency="EUR", event_time=1, source_url="https://x.nl")
    em = client.requests[0]["params"]["data"][0]["user_data"]["em"][0]
    assert len(em) == 64 and "@" not in em


def test_parse_insights_row():
    ins = parse_insights_row({
        "spend": "10.5", "impressions": "1000", "clicks": "20",
        "actions": [{"action_type": "link_click", "value": "20"},
                    {"action_type": "offsite_conversion.fb_pixel_purchase", "value": "2"}],
        "action_values": [{"action_type": "offsite_conversion.fb_pixel_purchase", "value": "98"}],
    })
    assert (ins.spend, ins.clicks, ins.conversions, ins.revenue) == (10.5, 20, 2, 98.0)
