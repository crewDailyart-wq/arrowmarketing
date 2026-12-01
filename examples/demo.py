"""End-to-end demo with a fictional product. Run: python examples/demo.py"""

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from arrow.llm import OfflineLLM
from arrow.models import Channel, ChannelKind, Product, Signal
from arrow.pipeline import Pipeline

product = Product(
    name="SheetSnap",
    description="Turns messy invoices into clean spreadsheets in seconds.",
    audience="freelancers doing their own bookkeeping",
    url="https://example.com/sheetsnap",
    forbidden_claims=["guaranteed", "100% accurate"],
)

channels = [
    Channel("blog", ChannelKind.OWNED, max_chars=4000),
    Channel("newsletter", ChannelKind.OWNED, max_chars=3000),
    Channel("forum_reply", ChannelKind.COMMUNITY, max_chars=1200, daily_limit=3),
]

signals = [
    Signal("review", "Copying invoice totals into Excel takes hours every month, so annoying"),
    Signal("forum", "I hate typing invoice numbers manually into my spreadsheet"),
    Signal("forum", "Is there a tool that reads invoice PDFs? Doing it manually is slow"),
    Signal("support", "Your competitor is too expensive for a one-person business"),
    Signal("review", "Pricing is expensive for freelancers, I wish there was a cheaper plan"),
    Signal("forum", "Great weather today"),  # no friction: ignored
]

pipe = Pipeline(product, channels, OfflineLLM())
result = pipe.run(signals, community_threads={"forum_reply": "https://forum.example/t/123"})

print("Pain points:")
for p in result.pain_points:
    print(f"  - {p.summary} (evidence: {p.volume})")
print(f"\nAngles: {len(result.angles)}   Drafts: {len(result.drafts)}")
for status in ("ready", "pending_approval", "blocked"):
    print(f"  {status:17s} {sum(d.status.value == status for d in result.drafts)}")

print(f"\nApproval queue: {len(pipe.queue.pending())} items waiting for a human")

# Simulate two weeks of results: each variant has a hidden true conversion rate.
rng = random.Random(7)
true_rate = {arm: rng.uniform(0.01, 0.08) for arm in pipe.bandit.arms}
for _ in range(3000):
    arm = pipe.bandit.choose()
    converted = rng.random() < true_rate[arm]
    pipe.bandit.update(arm, successes=int(converted), failures=int(not converted))

paused = pipe.bandit.prune(min_trials=50)
best = max(true_rate, key=true_rate.get)
budget = pipe.bandit.allocate_budget(100.0)
top = sorted(budget.items(), key=lambda kv: kv[1], reverse=True)[:3]
print(f"\nAfter simulation: paused {len(paused)} weak variants")
print(f"Truly best variant: {best} ({true_rate[best]:.1%})")
print("Top budget allocation for EUR 100/day:")
for arm, eur in top:
    print(f"  {arm}: EUR {eur:.2f}  (true rate {true_rate[arm]:.1%})")
