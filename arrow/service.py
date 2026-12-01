"""Application service: ties strategy, ad platform, optimizer and storage together."""

from __future__ import annotations

import json
import random
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel

from .ads.base import AdPlatform, AdSetPlan
from .ads.meta import MetaAdsClient, MetaConfig
from .ads.simulator import SimulatedAdPlatform
from .opportunities import OpportunityFinder, OpportunityReport, default_finder
from .optimizer import ArmState, BudgetChange, Guardrails, optimize
from .strategy import Brief, Strategist, Strategy, check_creative, default_strategist


class DayLog(BaseModel):
    day: int
    spend: float
    conversions: int
    revenue: float


class Campaign(BaseModel):
    id: str
    created_at: str
    status: str  # review | live
    platform: str = "simulator"
    brief: Brief
    strategy: Strategy | None = None
    error: str = ""
    issues: dict[str, list[str]] = {}
    arms: list[ArmState] = []
    day: int = 0
    pending: list[BudgetChange] = []
    applied: list[BudgetChange] = []
    history: list[DayLog] = []
    opp_status: str = ""  # "" | running | done | failed
    opp_error: str = ""
    opp_started: str = ""
    opportunities: OpportunityReport | None = None

    @property
    def totals(self) -> dict[str, float]:
        spend = sum(a.spend for a in self.arms)
        revenue = sum(a.revenue for a in self.arms)
        conv = sum(a.conversions for a in self.arms)
        profit = revenue * self.brief.margin - spend
        return {
            "spend": round(spend, 2),
            "revenue": round(revenue, 2),
            "conversions": conv,
            "profit": round(profit, 2),
            "cpa": round(spend / conv, 2) if conv else 0.0,
            "roas": round(revenue / spend, 2) if spend else 0.0,
            "budget": round(sum(a.daily_budget for a in self.arms if a.status == "active"), 2),
        }


def tag_link(url: str, campaign_id: str, angle_id: str) -> str:
    parts = urlparse(url)
    q = dict(parse_qsl(parts.query))
    q.update(utm_source="meta", utm_medium="paid_social", utm_campaign=campaign_id,
             utm_content=angle_id)
    return urlunparse(parts._replace(query=urlencode(q)))


class Store:
    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.RLock()
        self.db.execute("CREATE TABLE IF NOT EXISTS campaigns (id TEXT PRIMARY KEY, doc TEXT NOT NULL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT)")

    def save(self, c: Campaign) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO campaigns VALUES (?, ?)",
                            (c.id, c.model_dump_json()))
            self.db.commit()

    def get_meta(self, key: str) -> str | None:
        with self.lock:
            row = self.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_meta(self, key: str, value: str) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, value))
            self.db.commit()

    def get(self, cid: str) -> Campaign:
        with self.lock:
            row = self.db.execute("SELECT doc FROM campaigns WHERE id=?", (cid,)).fetchone()
        if not row:
            raise KeyError(cid)
        return Campaign.model_validate_json(row[0])

    def all(self) -> list[Campaign]:
        with self.lock:
            rows = self.db.execute("SELECT doc FROM campaigns").fetchall()
        cs = [Campaign.model_validate_json(r[0]) for r in rows]
        return sorted(cs, key=lambda c: c.created_at, reverse=True)


def _locked(method):
    """Run a read-modify-write on a campaign under the store lock."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.store.lock:
            return method(self, *args, **kwargs)
    return wrapper


class ArrowService:
    def __init__(self, store: Store | None = None, strategist: Strategist | None = None,
                 meta: MetaConfig | None = None, seed: int | None = None,
                 finder: OpportunityFinder | None = None):
        self.store = store or Store()
        self.strategist = strategist or default_strategist()
        self.finder = finder or default_finder()
        self.meta_config = meta if meta is not None else MetaConfig.from_env()
        self.rng = random.Random(seed)
        self._sims: dict[str, SimulatedAdPlatform] = {}

    # -- platform ------------------------------------------------------------------
    def platform_for(self, c: Campaign) -> AdPlatform:
        if c.platform == "meta" and self.meta_config:
            return MetaAdsClient(self.meta_config, dry_run=False)
        sim = self._sims.get(c.id)
        if sim is None:  # rebuild simulator state from the stored campaign
            sim = SimulatedAdPlatform(price=c.brief.price)
            for a in c.arms:
                sim.register(a.external_id, a.prior_cvr, a.daily_budget, a.status != "active")
            self._sims[c.id] = sim
        return sim

    # -- lifecycle -----------------------------------------------------------------
    def create(self, brief: Brief, n_angles: int = 8, background: bool = False) -> Campaign:
        """Create a campaign. With ``background=True`` it returns immediately with
        status "generating" and the strategy is filled in by a worker thread."""
        c = Campaign(
            id=f"cmp_{uuid.uuid4().hex[:8]}",
            created_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            status="generating",
            platform="meta" if self.meta_config else "simulator",
            brief=brief,
        )
        self.store.save(c)
        if background:
            threading.Thread(target=self._generate, args=(c.id, n_angles), daemon=True).start()
            return c
        self._generate(c.id, n_angles)
        return self.store.get(c.id)

    def _generate(self, cid: str, n_angles: int) -> None:
        brief = self.store.get(cid).brief
        strategy, error = None, ""
        try:
            strategy = self.strategist.generate(brief, n_angles=n_angles)
        except Exception as e:  # surface the problem in the UI
            error = f"{type(e).__name__}: {e}"[:500]
        with self.store.lock:
            c = self.store.get(cid)
            if strategy:
                c.strategy = strategy
                c.issues = {}
                for angle in strategy.angles:
                    probs = [p for cr in angle.creatives for p in check_creative(cr, brief)]
                    if probs:
                        c.issues[angle.id] = probs
                c.status = "review"
            else:
                c.status, c.error = "failed", error
            self.store.save(c)

    @_locked
    def launch(self, cid: str) -> Campaign:
        c = self.store.get(cid)
        if c.status != "review" or c.strategy is None:
            raise ValueError("campaign is not ready to launch")
        angles = [a for a in c.strategy.angles if a.id not in c.issues]
        if not angles:
            raise ValueError("no angles passed compliance")
        per = round(c.brief.daily_budget / len(angles), 2)
        plans = [
            AdSetPlan(angle_id=a.id, name=f"{c.brief.name} | {a.name}", daily_budget=per,
                      link=tag_link(c.brief.url, c.id, a.id), creatives=a.creatives,
                      prior_cvr=a.prior_cvr)
            for a in angles
        ]
        platform = self.platform_for(c)
        ids = platform.launch(f"Arrow | {c.brief.name}", plans)
        c.arms = [
            ArmState(angle_id=p.angle_id, name=p.name.split(" | ", 1)[1], prior_cvr=p.prior_cvr,
                     external_id=ids[p.angle_id], daily_budget=per)
            for p in plans
        ]
        c.status = "live"
        self.store.save(c)
        return c

    @_locked
    def run_day(self, cid: str) -> Campaign:
        """Fetch yesterday's results, update the model, apply safe budget changes."""
        c = self.store.get(cid)
        if c.status != "live":
            raise ValueError("launch the campaign first")
        platform = self.platform_for(c)
        c.day += 1
        day_spend = day_rev = 0.0
        day_conv = 0
        for a in c.arms:
            if a.status != "active":
                continue
            ins = platform.fetch_insights(a.external_id, c.day)
            a.spend = round(a.spend + ins.spend, 2)
            a.impressions += ins.impressions
            a.clicks += ins.clicks
            a.conversions += ins.conversions
            a.revenue = round(a.revenue + ins.revenue, 2)
            day_spend += ins.spend
            day_rev += ins.revenue
            day_conv += ins.conversions
        c.history.append(DayLog(day=c.day, spend=round(day_spend, 2),
                                conversions=day_conv, revenue=round(day_rev, 2)))

        g = Guardrails(total_daily_budget=c.brief.daily_budget)
        result = optimize(c.arms, c.brief.break_even_cpa, g, self.rng)
        by_id = {a.angle_id: a for a in c.arms}
        for ch in result.auto:
            self._apply(platform, by_id[ch.angle_id], ch)
            c.applied.append(ch)
        c.pending = result.pending
        self.store.save(c)
        return c

    @_locked
    def approve(self, cid: str, angle_id: str, approve: bool = True) -> Campaign:
        c = self.store.get(cid)
        change = next((p for p in c.pending if p.angle_id == angle_id), None)
        if change is None:
            raise KeyError(angle_id)
        c.pending = [p for p in c.pending if p.angle_id != angle_id]
        if approve:
            arm = next(a for a in c.arms if a.angle_id == angle_id)
            headroom = c.brief.daily_budget - sum(
                a.daily_budget for a in c.arms if a.status == "active" and a.angle_id != angle_id)
            change.new = round(min(change.new, max(headroom, arm.daily_budget)), 2)
            self._apply(self.platform_for(c), arm, change)
            c.applied.append(change)
        self.store.save(c)
        return c

    # -- opportunity finder ----------------------------------------------------------
    def find_opportunities(self, cid: str, background: bool = True) -> Campaign:
        with self.store.lock:
            c = self.store.get(cid)
            if c.opp_status == "running" and c.opp_started:
                started = datetime.fromisoformat(c.opp_started)
                if (datetime.now(timezone.utc) - started).total_seconds() < 20 * 60:
                    return c  # still running; older runs are assumed lost (e.g. restart)
            c.opp_status, c.opp_error = "running", ""
            c.opp_started = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.store.save(c)
        if background:
            threading.Thread(target=self._run_finder, args=(cid,), daemon=True).start()
        else:
            self._run_finder(cid)
        return self.store.get(cid)

    def _run_finder(self, cid: str) -> None:
        brief = self.store.get(cid).brief
        try:
            report = self.finder.find(brief)
            error = ""
        except Exception as e:  # surface the problem in the UI
            report, error = None, f"{type(e).__name__}: {e}"[:500]
        with self.store.lock:
            c = self.store.get(cid)
            c.opportunities = report or c.opportunities
            c.opp_status = "failed" if error else "done"
            c.opp_error = error
            self.store.save(c)

    @staticmethod
    def _apply(platform: AdPlatform, arm: ArmState, ch: BudgetChange) -> None:
        if ch.action == "pause":
            platform.pause(arm.external_id)
            arm.status = "paused"
            arm.daily_budget = 0.0
        else:
            platform.set_daily_budget(arm.external_id, ch.new)
            arm.daily_budget = ch.new


def export_json(c: Campaign) -> str:
    return json.dumps(json.loads(c.model_dump_json()), indent=2, ensure_ascii=False)
