"""Opportunity finder: where on the internet should this product show up?

Step 1 (research): Claude searches the web for places where the audience
discusses the problem, compares solutions, learns or prepares a purchase.
Step 2 (structure): the findings are turned into a validated list of
opportunities, each with a reason, cost, test duration, success metric,
confidence and a ready-to-use draft.

Nothing is posted or sent: every opportunity is a proposal for a human.
"""

from __future__ import annotations

import json
from typing import Literal, Protocol

from pydantic import BaseModel

from .strategy import Brief

ActionType = Literal["advertentie", "sponsoring", "samenwerking", "tool", "content", "community"]


class Opportunity(BaseModel):
    title: str
    channel: str               # e.g. "Reddit", "Nieuwsbrief", "YouTube", "Google Search"
    where: str                 # concrete place: subreddit, newsletter, video, query cluster
    url: str                   # source or target URL ("" if none)
    action_type: ActionType
    why_it_fits: str
    proposed_action: str
    est_cost_eur: float
    test_days: int
    success_metric: str
    confidence: float          # 0..1, how sure we are this works
    uncertainty: str           # what we do not know yet
    automatable: bool          # can run via an official ads API without human contact
    draft: str                 # ad copy, pitch email or post, ready to edit


class OpportunityReport(BaseModel):
    summary: str
    starting_routes: list[str]  # the 3 routes to start with
    opportunities: list[Opportunity]


class OpportunityFinder(Protocol):
    def find(self, brief: Brief, n: int = 12) -> OpportunityReport: ...


RESEARCH_SYSTEM = """Je bent een onderzoeker voor groeimarketing. Je zoekt op internet naar
de concrete plekken waar de doelgroep van een product een probleem bespreekt,
oplossingen vergelijkt, iets leert of een aankoop voorbereidt.

Zoek gericht en specifiek. Twintig kleine, relevante plekken zijn waardevoller
dan algemeen bereik. Kijk onder meer naar:
- Reddit-communities en terugkerende vragen; fora en vakwebsites
- Google-zoekvragen met koopintentie ("alternatief voor", "beste ... voor ...")
- nichenieuwsbrieven, podcasts, YouTube-kanalen en kleine creators
- koopgidsen en vergelijkingsartikelen die al goed gevonden worden
- verouderde of kapotte gratis tools/calculators die mensen nog zoeken
- de aankoop of handeling die vlak vóór de behoefte aan dit product komt,
  en bedrijven/communities rond die eerdere stap
- communities (Discord, Facebookgroepen, Slack) waar een nuttige tool welkom is

Regels: alleen eerlijke, toegestane aanpakken. Geen nep-accounts, geen
verborgen reclame, geen spam. Bijdragen in communities zijn altijd herkenbaar
van het merk en alleen met toestemming van beheerders waar dat nodig is.

Noteer bij elke vondst de URL, waarom het past, en wat je nog niet weet."""

STRUCTURE_SYSTEM = """Zet het onderzoek om in concrete kansen voor een marketingteam.
Gebruik alleen plekken die in het onderzoek voorkomen; verzin geen URL's.
Schat kosten en looptijd realistisch en wees eerlijk over onzekerheid
(confidence 0-1). 'automatable' is alleen waar als het via een officiële
advertentie-API kan (Google, Microsoft, Reddit, Meta, Pinterest, Quora,
LinkedIn, TikTok, YouTube-plaatsingen). Schrijf voor elke kans een concept
(advertentietekst, sponsorvoorstel of bericht aan een beheerder) dat eerlijk
is, het merk noemt en geen beloftes doet die niet in de briefing staan.
Kies 3 startroutes: één met duidelijke koopintentie, één samenwerking met een
passend publiek en één nuttig hulpmiddel dat mensen kunnen delen.
Schrijf in het Nederlands."""


class ClaudeOpportunityFinder:
    def __init__(self, model: str = "claude-opus-5-5", client=None, max_searches: int = 15):
        import anthropic

        self.client = client or anthropic.Anthropic()
        self.model = model
        self.max_searches = max_searches

    def research(self, brief: Brief) -> str:
        tools = [{"type": "web_search_20260209", "name": "web_search",
                  "max_uses": self.max_searches}]
        messages = [{"role": "user", "content": (
            f"Product (JSON):\n{brief.model_dump_json(indent=2)}\n\n"
            "Zoek de beste plekken op internet om dit product onder de aandacht te brengen. "
            f"Markt: {brief.country}. Geef een overzicht van je vondsten met URL's."
        )}]
        response = None
        for _ in range(5):  # resume server-side loop on pause_turn
            with self.client.messages.stream(
                model=self.model, max_tokens=32000, system=RESEARCH_SYSTEM,
                output_config={"effort": "high"}, tools=tools, messages=messages,
            ) as stream:
                response = stream.get_final_message()
            if response.stop_reason != "pause_turn":
                break
            messages = [messages[0], {"role": "assistant", "content": response.content}]
        if response is None or response.stop_reason == "refusal":
            raise RuntimeError("onderzoek mislukt")
        text = "\n".join(b.text for b in response.content if b.type == "text")
        sources = []
        for b in response.content:
            if b.type == "web_search_tool_result" and isinstance(b.content, list):
                sources += [f"- {r.title}: {r.url}" for r in b.content]
        return text + "\n\nBronnen:\n" + "\n".join(dict.fromkeys(sources))

    def structure(self, brief: Brief, research: str, n: int) -> OpportunityReport:
        response = self.client.messages.parse(
            model=self.model, max_tokens=16000, system=STRUCTURE_SYSTEM,
            output_config={"effort": "medium"},
            messages=[{"role": "user", "content": (
                f"Product:\n{brief.model_dump_json(indent=2)}\n\nOnderzoek:\n{research}\n\n"
                f"Maak {n} kansen, de beste eerst."
            )}],
            output_format=OpportunityReport,
        )
        if response.parsed_output is None:
            raise RuntimeError(f"geen kansen ontvangen (stop_reason={response.stop_reason})")
        return response.parsed_output

    def find(self, brief: Brief, n: int = 12) -> OpportunityReport:
        report = self.structure(brief, self.research(brief), n)
        for o in report.opportunities:
            o.confidence = min(max(o.confidence, 0.0), 1.0)
        return report


class OfflineOpportunityFinder:
    """Example report so the feature can be tried without an API key."""

    def find(self, brief: Brief, n: int = 12) -> OpportunityReport:
        base = [
            ("Google Search", "zoekvragen 'alternatief voor …'", "advertentie", True, 150, 14),
            ("Reddit", "community rond het probleem", "advertentie", True, 100, 14),
            ("Nieuwsbrief", "nichenieuwsbrief voor de doelgroep", "sponsoring", False, 250, 7),
            ("Gratis tool", "calculator die het probleem oplost", "tool", False, 0, 30),
        ]
        opps = [
            Opportunity(
                title=f"{ch}: {where}", channel=ch, where=where, url="", action_type=kind,
                why_it_fits=f"Voorbeeld: {brief.audience} zoekt hier actief naar oplossingen.",
                proposed_action="Voorbeeldmodus: voeg een ANTHROPIC_API_KEY toe voor echt onderzoek.",
                est_cost_eur=cost, test_days=days, success_metric="conversies per euro",
                confidence=0.3, uncertainty="Niet onderzocht (voorbeeldmodus).",
                automatable=auto, draft=f"{brief.name}: {brief.description}",
            )
            for ch, where, kind, auto, cost, days in base
        ]
        return OpportunityReport(
            summary="Voorbeeldrapport zonder echt internetonderzoek.",
            starting_routes=[o.title for o in opps[:3]],
            opportunities=opps[:n],
        )


def default_finder() -> OpportunityFinder:
    import os

    return ClaudeOpportunityFinder() if os.environ.get("ANTHROPIC_API_KEY") else OfflineOpportunityFinder()


def report_json(report: OpportunityReport) -> str:
    return json.dumps(report.model_dump(), indent=2, ensure_ascii=False)
