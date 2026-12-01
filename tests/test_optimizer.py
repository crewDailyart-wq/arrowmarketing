import random

from arrow.optimizer import ArmState, Guardrails, optimize


def arm(i, **kw):
    base = dict(angle_id=f"a{i}", name=f"A{i}", prior_cvr=0.02, daily_budget=10.0)
    base.update(kw)
    return ArmState(**base)


def test_budget_never_exceeds_cap_and_respects_steps():
    arms = [arm(0, spend=200, clicks=300, conversions=15),
            arm(1, spend=200, clicks=300, conversions=2),
            arm(2, spend=50, clicks=60, conversions=1),
            arm(3)]
    g = Guardrails(total_daily_budget=40)
    res = optimize(arms, unit_profit=30, g=g, rng=random.Random(1))
    new = {c.angle_id: c.new for c in res.changes}
    assert sum(new.values()) <= 40 + 0.05
    for c in res.changes:
        if c.action != "pause":
            assert 5.0 - 0.01 <= c.new <= 15.0 + 0.01  # +/-50% of 10
    assert new["a0"] >= new["a1"]


def test_kill_rule_pauses_money_pit():
    arms = [arm(0, spend=100, clicks=120, conversions=0), arm(1, spend=20, clicks=25, conversions=1)]
    res = optimize(arms, unit_profit=25, g=Guardrails(total_daily_budget=20), rng=random.Random(2))
    paused = [c.angle_id for c in res.changes if c.action == "pause"]
    assert paused == ["a0"]


def test_large_increase_needs_approval():
    arms = [arm(0, daily_budget=100, spend=3000, clicks=4000, conversions=300),
            arm(1, daily_budget=100, spend=3000, clicks=4000, conversions=10)]
    res = optimize(arms, unit_profit=40, g=Guardrails(total_daily_budget=400), rng=random.Random(3))
    inc = next(c for c in res.changes if c.angle_id == "a0")
    assert inc.action == "increase" and inc.needs_approval
    assert inc in res.pending and inc not in res.auto


def test_never_pauses_everything():
    arms = [arm(0, spend=500, clicks=600, conversions=0), arm(1, spend=500, clicks=600, conversions=0)]
    res = optimize(arms, unit_profit=20, g=Guardrails(total_daily_budget=20), rng=random.Random(4))
    assert sum(c.action == "pause" for c in res.changes) == 1


def test_small_rebalance_is_automatic():
    arms = [arm(0, spend=300, clicks=400, conversions=30), arm(1, spend=300, clicks=400, conversions=1)]
    res = optimize(arms, unit_profit=40, g=Guardrails(total_daily_budget=40), rng=random.Random(5))
    inc = next(c for c in res.changes if c.angle_id == "a0")
    assert inc.action == "increase" and not inc.needs_approval
