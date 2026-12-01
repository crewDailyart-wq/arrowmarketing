import random

from arrow.bandit import ThompsonBandit


def test_bandit_finds_best_arm():
    rng = random.Random(1)
    b = ThompsonBandit(seed=1)
    rates = {"a": 0.02, "b": 0.05, "c": 0.10}
    for arm in rates:
        b.add_arm(arm)
    pulls = {arm: 0 for arm in rates}
    for _ in range(3000):
        arm = b.choose()
        pulls[arm] += 1
        hit = rng.random() < rates[arm]
        b.update(arm, successes=int(hit), failures=int(not hit))
    assert max(pulls, key=pulls.get) == "c"


def test_budget_sums_and_respects_floor():
    b = ThompsonBandit(seed=2)
    for arm in ("a", "b", "c", "d"):
        b.add_arm(arm)
    b.update("a", successes=50, failures=50)
    b.update("b", successes=1, failures=99)
    alloc = b.allocate_budget(100.0, min_share=0.05)
    assert abs(sum(alloc.values()) - 100.0) < 0.1
    assert all(v >= 5.0 - 0.01 for v in alloc.values())
    assert alloc["a"] > alloc["b"]


def test_prune_keeps_at_least_one_arm():
    b = ThompsonBandit(seed=3)
    b.add_arm("good")
    b.add_arm("bad")
    b.update("good", successes=80, failures=120)
    b.update("bad", successes=1, failures=199)
    paused = b.prune(min_trials=100)
    assert paused == ["bad"]
    assert b.arms["good"].active
