from arrow.approval import ApprovalQueue
from arrow.compliance import CompliancePolicy
from arrow.llm import OfflineLLM
from arrow.models import Channel, ChannelKind, Draft, DraftStatus, Product, Signal
from arrow.pipeline import Pipeline

PRODUCT = Product(
    name="Demo", description="d", audience="freelancers",
    url="https://example.com", forbidden_claims=["guaranteed"],
)
CHANNELS = [
    Channel("blog", ChannelKind.OWNED),
    Channel("forum_reply", ChannelKind.COMMUNITY, daily_limit=3),
]
SIGNALS = [
    Signal("forum", "Entering invoice data manually is so slow and annoying"),
    Signal("review", "I hate how invoice export is broken"),
    Signal("forum", "Nice weather"),
]


def test_pipeline_routes_community_to_approval():
    pipe = Pipeline(PRODUCT, CHANNELS, OfflineLLM())
    result = pipe.run(SIGNALS, community_threads={"forum_reply": "https://f.example/t/1"})
    assert result.pain_points, "expected at least one pain point"
    ready = result.by_status(DraftStatus.READY)
    pending = result.by_status(DraftStatus.PENDING_APPROVAL)
    assert ready and all(d.channel == "blog" for d in ready)
    assert pending and all(d.channel == "forum_reply" for d in pending)
    assert all(d.disclosure for d in pending)
    assert len(pipe.queue.pending()) == len(pending)
    assert set(pipe.bandit.arms) == {d.variant_id for d in ready + pending}


def test_community_without_thread_is_blocked():
    pipe = Pipeline(PRODUCT, CHANNELS, OfflineLLM())
    result = pipe.run(SIGNALS)
    blocked = result.by_status(DraftStatus.BLOCKED)
    assert blocked and all("no target thread" in " ".join(d.issues) for d in blocked)
    assert pipe.queue.pending() == []


def _draft(**kw):
    base = dict(angle_id="a", variant_id="a_v1", channel="blog", body="Helpful text",
                link="https://example.com?utm_content=a_v1")
    base.update(kw)
    return Draft(**base)


def test_compliance_blocks_forbidden_claims_and_astroturfing():
    policy = CompliancePolicy({c.name: c for c in CHANNELS}, PRODUCT)
    d = policy.check(_draft(body="Results guaranteed!"))
    assert d.status is DraftStatus.BLOCKED
    d = policy.check(_draft(body="I'm just a happy customer, try it"))
    assert d.status is DraftStatus.BLOCKED
    d = policy.check(_draft(channel="twitter_botnet"))
    assert d.status is DraftStatus.BLOCKED
    d = policy.check(_draft(link="https://example.com"))
    assert "attribution" in " ".join(d.issues)


def test_compliance_daily_limit():
    policy = CompliancePolicy({c.name: c for c in CHANNELS}, PRODUCT)
    for _ in range(3):
        d = policy.check(_draft(channel="forum_reply", disclosure="(I work on Demo)",
                                target_url="https://f/t/1"))
        assert d.status is DraftStatus.PENDING_APPROVAL
        policy.record_publish(d)
    d = policy.check(_draft(channel="forum_reply", disclosure="(I work on Demo)",
                            target_url="https://f/t/1"))
    assert "daily limit" in " ".join(d.issues)


def test_approval_queue_decisions():
    q = ApprovalQueue()
    d = _draft(channel="forum_reply", disclosure="x", target_url="https://f/t/1",
               status=DraftStatus.PENDING_APPROVAL)
    q.submit(d)
    q.decide(d.id, approve=True, reviewer="sara", edited_text="Edited reply")
    assert q.pending() == []
    assert q.approved()[0].text == "Edited reply"
