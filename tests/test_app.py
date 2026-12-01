from fastapi.testclient import TestClient

from arrow.service import ArrowService, Store
from arrow.strategy import Brief, OfflineStrategist
from arrow.web import create_app

BRIEF = Brief(name="SheetSnap", url="https://example.com", description="Facturen naar Excel.",
              audience="zzp'ers", price=49, margin=0.8, daily_budget=80,
              forbidden_claims=["gegarandeerd"])


def service():
    return ArrowService(store=Store(), strategist=OfflineStrategist(), meta=None, seed=1)


def test_learning_moves_budget_to_most_profitable_angle():
    svc = service()
    c = svc.launch(svc.create(BRIEF).id)
    for _ in range(21):
        c = svc.run_day(c.id)
        for p in list(c.pending):
            c = svc.approve(c.id, p.angle_id)
    sim = svc._sims[c.id]
    true_profit = {a.angle_id: sim.truth[a.external_id][0] / sim.truth[a.external_id][1]
                   for a in c.arms}
    top_budget = max((a for a in c.arms if a.status == "active"), key=lambda a: a.daily_budget)
    ranked = sorted(true_profit, key=true_profit.get, reverse=True)
    assert top_budget.angle_id in ranked[:2]
    assert sum(a.daily_budget for a in c.arms if a.status == "active") <= BRIEF.daily_budget + 0.1


def test_forbidden_claim_blocks_angle():
    brief = BRIEF.model_copy(update={"forbidden_claims": ["facturen"]})
    svc = service()
    c = svc.create(brief)
    assert len(c.issues) == len(c.strategy.angles)
    try:
        svc.launch(c.id)
        assert False, "launch should fail when every angle is blocked"
    except ValueError:
        pass


def test_web_flow():
    client = TestClient(create_app(service()))
    assert client.get("/").status_code == 200
    r = client.post("/campaigns", data={
        "name": "SheetSnap", "url": "https://example.com", "description": "d",
        "audience": "zzp'ers", "price": "49", "margin": "60", "daily_budget": "50", "n_angles": "6",
    }, follow_redirects=False)
    assert r.status_code == 303
    cid = r.headers["location"].rsplit("/", 1)[1]
    import time
    for _ in range(50):  # strategy is generated in the background
        if client.app.state.svc.store.get(cid).status == "review":
            break
        time.sleep(0.1)
    assert "Persona" in client.get(f"/campaigns/{cid}").text
    assert client.post(f"/campaigns/{cid}/launch").status_code == 200
    assert client.post(f"/campaigns/{cid}/run", data={"days": "7"}).status_code == 200
    data = client.get(f"/api/campaigns/{cid}").json()
    assert data["day"] == 7 and data["totals"]["spend"] > 0
    assert client.get("/campaigns/nope").status_code == 404


def test_claude_strategist_uses_structured_output():
    from types import SimpleNamespace

    from arrow.strategy import ClaudeStrategist

    fake_strategy = OfflineStrategist().generate(BRIEF, n_angles=3)
    calls = {}

    class FakeMessages:
        def parse(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="end_turn", parsed_output=fake_strategy)

    client = SimpleNamespace(beta=SimpleNamespace(messages=FakeMessages()))
    s = ClaudeStrategist(client=client).generate(BRIEF, n_angles=3)
    assert calls["model"] == "claude-opus-5-5"
    assert calls["output_format"].__name__ == "Strategy"
    assert calls["fallbacks"] == "default"
    assert all(a.id.startswith("ang_") for a in s.angles)


def test_password_protects_everything_but_health():
    client = TestClient(create_app(service(), password="geheim"))
    assert client.get("/health").status_code == 200
    assert client.get("/").status_code == 401
    assert client.get("/", auth=("arrow", "fout")).status_code == 401
    assert client.get("/", auth=("arrow", "geheim")).status_code == 200


def test_scheduler_runs_live_non_simulator_campaigns_once_per_day():
    from datetime import datetime

    from arrow.scheduler import TZ, DailyScheduler

    svc = service()
    sim = svc.launch(svc.create(BRIEF).id)
    real = svc.launch(svc.create(BRIEF).id)
    c = svc.store.get(real.id)
    c.platform = "meta-test"  # treated as a real platform by the scheduler
    svc.store.save(c)
    sched = DailyScheduler(svc, hour=7)
    assert sched.tick(datetime(2026, 12, 2, 6, 0, tzinfo=TZ)) == []
    assert sched.tick(datetime(2026, 12, 2, 8, 0, tzinfo=TZ)) == [real.id]
    assert sched.tick(datetime(2026, 12, 2, 9, 0, tzinfo=TZ)) == []
    assert svc.store.get(sim.id).day == 0


def test_app_starts_with_scheduler():
    with TestClient(create_app(service(), scheduler=True)) as client:
        assert client.get("/health").json() == {"ok": True}


def test_opportunity_finder_flow():
    from arrow.opportunities import OfflineOpportunityFinder

    svc = ArrowService(store=Store(), strategist=OfflineStrategist(), meta=None, seed=1,
                       finder=OfflineOpportunityFinder())
    client = TestClient(create_app(svc))
    cid = svc.create(BRIEF).id
    c = svc.find_opportunities(cid, background=False)
    assert c.opp_status == "done" and c.opportunities.opportunities
    page = client.get(f"/campaigns/{cid}").text
    assert "Beste bereikmogelijkheden" in page and "Google Search" in page


def test_opportunity_failure_is_shown():
    class Broken:
        def find(self, brief, n=12):
            raise RuntimeError("geen netwerk")

    svc = ArrowService(store=Store(), strategist=OfflineStrategist(), meta=None, seed=1,
                       finder=Broken())
    cid = svc.create(BRIEF).id
    c = svc.find_opportunities(cid, background=False)
    assert c.opp_status == "failed" and "geen netwerk" in c.opp_error


def test_claude_finder_handles_pause_turn_and_collects_sources():
    from types import SimpleNamespace as NS

    from arrow.opportunities import ClaudeOpportunityFinder, OfflineOpportunityFinder

    report = OfflineOpportunityFinder().find(BRIEF)
    calls = []
    results = [
        NS(stop_reason="pause_turn", content=[NS(type="text", text="deel 1")]),
        NS(stop_reason="end_turn", content=[
            NS(type="text", text="vondsten"),
            NS(type="web_search_tool_result",
               content=[NS(title="r/zzp", url="https://reddit.com/r/zzp")]),
        ]),
    ]

    class Stream:
        def __init__(self, r): self.r = r
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return self.r

    class Messages:
        def stream(self, **kw):
            calls.append(kw)
            return Stream(results[len(calls) - 1])

        def parse(self, **kw):
            assert "https://reddit.com/r/zzp" in kw["messages"][0]["content"]
            return NS(stop_reason="end_turn", parsed_output=report)

    finder = ClaudeOpportunityFinder(client=NS(messages=Messages()))
    out = finder.find(BRIEF)
    assert len(calls) == 2 and calls[1]["messages"][1]["role"] == "assistant"
    assert calls[0]["tools"][0]["type"] == "web_search_20260209"
    assert out.opportunities


def test_create_in_background_returns_immediately_and_page_shows_progress():
    import threading

    gate = threading.Event()

    class Slow(OfflineStrategist):
        def generate(self, brief, n_angles=8):
            gate.wait(5)
            return super().generate(brief, n_angles)

    svc = ArrowService(store=Store(), strategist=Slow(), meta=None, seed=1)
    client = TestClient(create_app(svc))
    r = client.post("/campaigns", data={
        "name": "X", "url": "https://example.com", "description": "d", "audience": "a",
        "price": "10"}, follow_redirects=False)
    cid = r.headers["location"].rsplit("/", 1)[1]
    page = client.get(f"/campaigns/{cid}").text
    assert "maakt je strategie" in page and 'http-equiv="refresh"' in page
    gate.set()
    for _ in range(50):
        if svc.store.get(cid).status == "review":
            break
        threading.Event().wait(0.1)
    assert svc.store.get(cid).status == "review"
    assert "Persona" in client.get(f"/campaigns/{cid}").text


def test_strategy_failure_is_shown():
    class Broken:
        def generate(self, brief, n_angles=8):
            raise RuntimeError("API onbereikbaar")

    svc = ArrowService(store=Store(), strategist=Broken(), meta=None, seed=1)
    c = svc.create(BRIEF)
    assert c.status == "failed" and "onbereikbaar" in c.error
    page = TestClient(create_app(svc)).get(f"/campaigns/{c.id}").text
    assert "mislukt" in page
