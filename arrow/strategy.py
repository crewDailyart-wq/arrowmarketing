"""Strategy layer: product brief -> personas, angles and ad creatives.

Two interchangeable strategists:
- ``ClaudeStrategist`` calls Claude with structured output (validated JSON).
- ``OfflineStrategist`` produces a deterministic example strategy so the app
  runs end to end without an API key.
"""

from __future__ import annotations

import hashlib
import os
from typing import Literal, Protocol

from pydantic import BaseModel

CTA = Literal["LEARN_MORE", "SHOP_NOW", "SIGN_UP", "GET_OFFER", "DOWNLOAD", "SUBSCRIBE"]

MOTIVES = [
    "verliesaversie",
    "sociaal bewijs",
    "tijdwinst",
    "identiteit",
    "nieuwsgierigheid",
    "eenvoud",
    "autoriteit",
    "schaarste (alleen als het echt waar is)",
]


class Brief(BaseModel):
    name: str
    url: str
    description: str
    audience: str
    price: float
    margin: float = 0.5  # share of the price that is profit before ad spend
    differentiators: str = ""
    forbidden_claims: list[str] = []
    daily_budget: float = 50.0
    country: str = "NL"
    language: str = "nl"

    @property
    def break_even_cpa(self) -> float:
        return round(self.price * self.margin, 2)


class Persona(BaseModel):
    name: str
    description: str
    pain: str
    desire: str
    objection: str


class Creative(BaseModel):
    hook: str
    primary_text: str
    headline: str
    cta: CTA
    image_brief: str


class StrategyAngle(BaseModel):
    id: str = ""
    name: str
    persona: str
    motive: str
    hypothesis: str
    prior_cvr: float  # expected conversion rate per click, e.g. 0.02
    creatives: list[Creative]


class Strategy(BaseModel):
    summary: str
    personas: list[Persona]
    angles: list[StrategyAngle]


class Strategist(Protocol):
    def generate(self, brief: Brief, n_angles: int = 8) -> Strategy: ...


def _finalize(strategy: Strategy, brief: Brief) -> Strategy:
    """Assign stable ids and clamp priors to a sane range."""
    for i, angle in enumerate(strategy.angles):
        digest = hashlib.sha1(f"{brief.name}|{i}|{angle.name}".encode()).hexdigest()[:8]
        angle.id = f"ang_{digest}"
        angle.prior_cvr = min(max(angle.prior_cvr, 0.002), 0.2)
    return strategy


SYSTEM_PROMPT = """Je bent een senior performance-marketeer en consumentenpsycholoog.
Je ontwerpt een teststrategie voor Meta-advertenties (Facebook/Instagram).

Regels:
- Elke invalshoek is gebaseerd op precies één psychologisch motief en één persona.
- Invalshoeken moeten echt van elkaar verschillen; geen kleine variaties op hetzelfde idee.
- Wees origineel: zoek de invalshoeken die gewone marketeers missen.
- Alle claims moeten waar en controleerbaar zijn. Gebruik nooit de verboden claims.
- Geen nepschaarste, geen nep-reviews, geen persoonlijke kenmerken van de lezer
  benoemen ("Ben jij depressief?"), conform het advertentiebeleid van Meta.
- Kop maximaal 40 tekens, hook maximaal 125 tekens.
- prior_cvr is je realistische schatting van de conversiekans per klik (meestal 0.005-0.06).
- Schrijf in de taal van de briefing."""


class ClaudeStrategist:
    """Claude-powered strategist using structured outputs."""

    def __init__(self, model: str = "claude-opus-5-5", client=None):
        import anthropic

        self.client = client or anthropic.Anthropic()
        self.model = model

    def generate(self, brief: Brief, n_angles: int = 8) -> Strategy:
        prompt = (
            f"Briefing (JSON):\n{brief.model_dump_json(indent=2)}\n\n"
            f"Maak 3 tot 5 persona's en precies {n_angles} invalshoeken, "
            f"elk met 2 advertentievarianten. Taal: {brief.language}."
        )
        response = self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "high"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            output_format=Strategy,
        )
        if response.stop_reason == "refusal":
            raise RuntimeError("Claude declined to generate this strategy")
        if response.parsed_output is None:
            raise RuntimeError(f"no strategy returned (stop_reason={response.stop_reason})")
        return _finalize(response.parsed_output, brief)


class OfflineStrategist:
    """Deterministic example strategy. No network, no API key."""

    def generate(self, brief: Brief, n_angles: int = 8) -> Strategy:
        personas = [
            Persona(
                name="De tijdsgebrekkige",
                description=f"{brief.audience}, met een volle agenda",
                pain="Verliest elke week uren aan iets wat sneller kan",
                desire="Rust en tijd voor wat echt telt",
                objection="Weer een tool die ik moet leren",
            ),
            Persona(
                name="De kritische vergelijker",
                description=f"{brief.audience} die eerst alles uitzoekt",
                pain="Bang om geld te verspillen aan iets dat tegenvalt",
                desire="Zekerheid dat het de beste keuze is",
                objection="Is het zijn prijs wel waard?",
            ),
            Persona(
                name="De ambitieuze groeier",
                description=f"{brief.audience} die verder wil komen",
                pain="Loopt achter op anderen die het slimmer doen",
                desire="Voorop lopen en erkend worden",
                objection="Werkt dit ook voor mijn situatie?",
            ),
        ]
        angles = []
        for i in range(n_angles):
            motive = MOTIVES[i % len(MOTIVES)]
            persona = personas[i % len(personas)]
            prior = 0.01 + 0.004 * ((i * 7) % 5)
            angles.append(
                StrategyAngle(
                    name=f"{motive.split(' (')[0].capitalize()} × {persona.name}",
                    persona=persona.name,
                    motive=motive,
                    hypothesis=(
                        f"{persona.name} reageert sterker op {motive} dan op productkenmerken, "
                        f"omdat de pijn '{persona.pain.lower()}' de koopbeslissing domineert."
                    ),
                    prior_cvr=round(prior, 4),
                    creatives=[
                        Creative(
                            hook=f"{persona.pain}? Dat hoeft niet meer.",
                            primary_text=(
                                f"{brief.name}: {brief.description} "
                                f"{brief.differentiators}".strip()
                            ),
                            headline=brief.name[:40],
                            cta="LEARN_MORE",
                            image_brief=f"Beeld dat '{persona.desire.lower()}' laat voelen, zonder tekst",
                        ),
                        Creative(
                            hook=f"Waarom {brief.audience} overstappen op {brief.name}",
                            primary_text=f"{persona.desire}. {brief.description}",
                            headline=f"Probeer {brief.name}"[:40],
                            cta="SHOP_NOW",
                            image_brief="Voor/na-vergelijking, rustige kleuren, product centraal",
                        ),
                    ],
                )
            )
        strategy = Strategy(
            summary=(
                f"Offline voorbeeldstrategie voor {brief.name}: {n_angles} invalshoeken over "
                f"{len(personas)} persona's. Voeg een ANTHROPIC_API_KEY toe voor een echte "
                "Claude-strategie."
            ),
            personas=personas,
            angles=angles,
        )
        return _finalize(strategy, brief)


def default_strategist() -> Strategist:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return ClaudeStrategist()
    return OfflineStrategist()


def check_creative(creative: Creative, brief: Brief) -> list[str]:
    """Pre-upload compliance checks. Returns a list of problems (empty = ok)."""
    issues = []
    text = " ".join([creative.hook, creative.primary_text, creative.headline]).lower()
    for claim in brief.forbidden_claims:
        if claim and claim.lower() in text:
            issues.append(f"verboden claim: '{claim}'")
    if len(creative.headline) > 40:
        issues.append("kop langer dan 40 tekens")
    if len(creative.hook) > 125:
        issues.append("hook langer dan 125 tekens")
    return issues
