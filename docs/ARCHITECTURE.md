# Arrow Marketing — Architectuur

> Status: fundament (v0.1). Product-agnostisch: er is nog geen product gekozen.
> Dit document beschrijft wat we bouwen, hoe de lagen samenwerken en welke
> grenzen we bewust in het ontwerp hebben ingebakken.

## 1. Missie in één zin

Een zelflerend marketingsysteem dat **eerst begrijpt** waar en waarom mensen
een probleem hebben, daar **relevante, eerlijke content** voor maakt, die via
**eigen en geautoriseerde kanalen** uitvoert en elke euro en elk uur
automatisch verschuift naar wat aantoonbaar converteert.

De kern van de besparing zit niet in "meer posten", maar in **minder
verspillen**: niet betalen voor clicks van mensen die nooit kopen, en
invalshoeken die niet werken binnen dagen in plaats van maanden stoppen.

## 2. Ontwerpprincipes

1. **Intentie boven keywords.** We zoeken naar frictie en vragen in openbare
   data (reviews, forums, Q&A, zoektrends, eigen supporttickets) in plaats van
   te gokken welke zoekwoorden mensen typen.
2. **Elke actie is een experiment.** Iedere post, mail of advertentie draagt
   een attributietag (`angle_id`, `variant_id`, `channel`). Zonder tag geen
   uitvoering.
3. **Bandit, geen buikgevoel.** Budget en aandacht gaan naar invalshoeken via
   Thompson sampling. Verliezers krijgen automatisch minder, winnaars meer.
4. **Compliance als code.** Regels zitten in een aparte `compliance`-laag die
   elke actie moet passeren. Geen enkele agent kan die laag overslaan.
5. **Mens in de lus waar het telt.** Alles wat in andermans community
   verschijnt (reacties op fora, Reddit, Discord) gaat via een
   goedkeuringsrij en is herkenbaar als afkomstig van het merk.

## 3. Wat we bewust níet doen

Dit is een ontwerpkeuze, geen beperking achteraf. Deze technieken zijn in
strijd met de voorwaarden van vrijwel elk platform, vaak met
consumentenrecht (o.a. EU Richtlijn Oneerlijke Handelspraktijken, de Digital
Services Act, FTC-richtlijnen) en ze maken het systeem kwetsbaar: één ban
wist alle opgebouwde waarde.

| Niet                                                   | Wel                                                     |
|--------------------------------------------------------|---------------------------------------------------------|
| Nep-accounts / sockpuppets                             | Eén echt merkaccount per platform, plus echte founders/medewerkers |
| CAPTCHA- en botdetectie omzeilen, residentiële proxies | Officiële API's en toegestane automatisering            |
| Verborgen reclame ("ik ben gewoon een tevreden klant") | Altijd zichtbaar wie er spreekt (disclosure)            |
| Massaal ongevraagd reageren in communities             | Selectief, met menselijke goedkeuring, en alleen waar het echt helpt |
| Scrapen achter logins of tegen robots.txt in           | Openbare data, officiële API's, eigen first-party data  |

Het goede nieuws: de echte winst zit in de andere drie lagen (inzicht,
content, meten), en die zijn volledig legaal te automatiseren.

## 4. De vier lagen

```
                 ┌───────────────────────────────────────────┐
  product brief  │  BRAIN  — inzicht & invalshoeken          │
 ──────────────▶ │  signals → pijnpunten → angles            │
                 └───────────────┬───────────────────────────┘
                                 │ angles (met hypothese)
                                 ▼
                 ┌───────────────────────────────────────────┐
                 │  FACTORY — content per kanaal & variant   │
                 └───────────────┬───────────────────────────┘
                                 │ drafts
                                 ▼
                 ┌───────────────────────────────────────────┐
                 │  COMPLIANCE GATE (altijd, niet over te slaan)│
                 └───────┬──────────────────────┬────────────┘
             eigen kanaal│                      │ community / derden
                         ▼                      ▼
                 ┌───────────────┐      ┌──────────────────────┐
                 │ HANDS (API)   │      │ GOEDKEURINGSRIJ (mens)│
                 └───────┬───────┘      └──────────┬───────────┘
                         └──────────┬──────────────┘
                                    ▼  events (impressie, klik, conversie)
                 ┌───────────────────────────────────────────┐
                 │  NERVOUS SYSTEM — attributie + bandit     │
                 └───────────────┬───────────────────────────┘
                                 │ nieuwe gewichten per angle/kanaal
                                 └──────────▶ terug naar BRAIN & FACTORY
```

### 4.1 Brain — strategische intelligentie

**Input:** een product brief (wat, voor wie, prijs, onderscheidend vermogen,
verboden claims) plus signalen.

**Signaalbronnen (legaal en schaalbaar):**
- Openbare reviews van concurrenten (bijv. app store-reviews, G2/Trustpilot
  waar de voorwaarden dat toestaan) → "waar klagen mensen over?"
- Reddit/Stack Exchange/Hacker News via hun officiële API's → vragen en
  frustraties in de eigen woorden van de doelgroep.
- Google Trends, Search Console, eigen site-zoekopdrachten.
- First-party data: supporttickets, churn-redenen, onboarding-enquêtes.

**Verwerking:**
1. Signalen worden genormaliseerd en geëmbed (pgvector).
2. Clustering → **pijnpunten** (bijv. "export naar Excel kost uren").
3. Een LLM genereert per pijnpunt meerdere **angles**: een hypothese in de
   vorm *"Voor [segment] dat [pijn] ervaart, werkt [boodschap] via [kanaal]"*.
4. Elke angle krijgt een prior (hoe kansrijk denken we dat hij is) die de
   bandit als startpunt gebruikt.

### 4.2 Factory — content

- Genereert per angle × kanaal meerdere varianten (hook, body, CTA, visual
  prompt). Elke variant is een "arm" voor de bandit.
- Kanaalprofielen bepalen lengte, toon en format (LinkedIn-post,
  nieuwsbrief, landingspagina-sectie, advertentietekst, SEO-artikel, korte
  video-script).
- Elke draft bevat verplicht: `angle_id`, `variant_id`, UTM-link en waar
  nodig een disclosure-regel.
- Variatie is bedoeld om **te leren wat werkt**, niet om detectie te
  ontwijken.

### 4.3 Hands — uitvoering

Twee routes:

1. **Automatisch** (na compliance-check): eigen kanalen en betaalde kanalen
   via officiële API's: eigen blog/CMS, nieuwsbrief (bijv. Resend/Mailchimp),
   eigen social accounts via officiële publish-API's, advertentieplatformen
   (Meta, Google, LinkedIn, Reddit Ads) met strakke budgetlimieten.
2. **Met goedkeuring**: alles in communities van anderen. Het systeem vindt
   een relevante discussie, stelt een behulpzaam antwoord op (eerst helpen,
   product alleen noemen als het echt relevant is, met "ik werk bij X"), en
   zet het in de rij. Een mens keurt goed, past aan of verwerpt. Plaatsen
   gebeurt vanaf een echt, herkenbaar account.

Rate limits per kanaal en een dagelijks budgetplafond zitten in de
compliance-laag, niet in de agent.

### 4.4 Nervous System — meten en bijsturen

- **Events:** impressie, klik, aanmelding, aankoop, met `angle_id`/`variant_id`
  via UTM-parameters, server-side events en (waar beschikbaar)
  conversie-API's van advertentieplatformen.
- **Attributie:** start eenvoudig (last-touch met tags), later
  data-driven/Markov-chain attributie zodra er genoeg data is.
- **Bandit:** Thompson sampling met Beta-verdelingen per arm
  (`succes = conversie`, `poging = blootstelling`). Budget per dag wordt
  verdeeld naar de kans dat een arm de beste is.
- **Kill-regel:** arm met voldoende blootstelling en < X% kans om de beste te
  zijn → gepauzeerd. Nieuwe angles uit Brain krijgen altijd een minimum aan
  exploratie.
- **Terugkoppeling:** winnende angles worden als voorbeeld teruggegeven aan
  Brain en Factory, zodat nieuwe varianten voortbouwen op wat werkt.

## 5. Datamodel (kern)

| Tabel             | Belangrijkste velden                                              |
|-------------------|-------------------------------------------------------------------|
| `products`        | id, name, brief, audience, forbidden_claims                       |
| `signals`         | id, source, url, text, embedding (vector), collected_at           |
| `pain_points`     | id, product_id, summary, signal_ids, volume                       |
| `angles`          | id, product_id, pain_point_id, hypothesis, channel, prior         |
| `drafts`          | id, angle_id, variant_id, channel, body, disclosure, utm, status  |
| `approval_queue`  | id, draft_id, target_url, reviewer, decision, decided_at          |
| `events`          | id, variant_id, type (impression/click/convert), value, ts        |
| `arm_stats`       | variant_id, alpha, beta, spend, status                            |

## 6. Technische stack (voorstel)

| Onderdeel            | Keuze                                    | Waarom                                        |
|----------------------|------------------------------------------|-----------------------------------------------|
| Taal                 | Python 3.11+                             | Beste AI-ecosysteem                           |
| Orchestratie         | LangGraph                                | Expliciete state-machine, menselijke onderbreking (interrupt) ingebouwd |
| LLM                  | Claude via Anthropic API (verwisselbaar) | Sterk in toon en nuance; interface is abstract |
| Database             | Postgres + pgvector                      | Eén database voor relationeel én embeddings   |
| Taken/planning       | Postgres-queue of Redis + RQ             | Simpel om te beginnen                         |
| API                  | FastAPI                                  | Goedkeuringsdashboard + webhooks voor events  |
| Dashboard            | Eenvoudige web-UI voor de goedkeuringsrij| Mens in de lus moet snel zijn                 |
| Hosting              | Railway / Vercel / eigen VPS             | Te kiezen; kost geld, dus eerst overleggen    |

In deze eerste versie is alles **zonder externe afhankelijkheden** gebouwd
(stdlib + in-memory/SQLite), zodat het lokaal draait en testbaar is zonder
API-sleutels. LangGraph, Postgres en de LLM worden in de volgende stap
ingeplugd achter dezelfde interfaces.

## 7. Low-CAC tactieken (legaal en schaalbaar)

1. **Pijnpunt-gedreven SEO-content ("answer engine")**
   Brain vindt de exacte vragen die mensen stellen; Factory schrijft per vraag
   een echt goed antwoord op de eigen site. Eén keer maken, jarenlang gratis
   verkeer, en het wordt ook geciteerd door AI-zoekmachines.
2. **Gratis tools / calculators als lead-magneet**
   Voor elk groot pijnpunt een kleine gratis tool (calculator, checker,
   template-generator) op de eigen site. Mensen delen tools veel vaker dan
   advertenties, en de tool kwalificeert de lead meteen.
3. **Behulpzame, openlijke community-aanwezigheid**
   Systeem vindt relevante discussies, stelt een antwoord op dat eerst écht
   helpt; een mens keurt het goed en plaatst het vanaf een herkenbaar
   merk/founder-account. Weinig volume, hoge kwaliteit, hoge conversie.
4. **Bandit-gestuurde micro-advertenties**
   Kleine budgetten (bijv. € 5–20/dag) verdeeld over veel angles; Thompson
   sampling stopt verliezers na dagen en schaalt winnaars. Je betaalt niet
   meer voor premium keywords maar voor bewezen boodschappen.
5. **Referral- en deel-loops in het product zelf**
   Elke tevreden gebruiker krijgt een moment om iets te delen (resultaat,
   rapport, uitnodiging) met een tag. Het systeem test welke beloning en welk
   moment het beste werkt.
6. **Partnerships en co-marketing met niet-concurrenten**
   Brain zoekt bedrijven die dezelfde doelgroep bedienen; Factory schrijft
   gepersonaliseerde voorstellen voor een gezamenlijke webinar, gastblog of
   bundel. Versturen gebeurt na goedkeuring.
7. **Content-hergebruik ("één idee, twintig formats")**
   Een winnende angle wordt automatisch vertaald naar blog, nieuwsbrief,
   LinkedIn-post, korte video-script en advertentie, allemaal getagd zodat
   de bandit per kanaal leert.

## 8. Fasering

| Fase | Inhoud                                                                    |
|------|---------------------------------------------------------------------------|
| 0 (nu) | Architectuur + skelet: Brain → Factory → Compliance → Goedkeuringsrij, bandit |
| 1    | Echte LLM (Claude) + LangGraph-graph + Postgres/pgvector                  |
| 2    | Signaalconnectors (Reddit API, Google Trends, reviews) + goedkeurings-UI  |
| 3    | Eerste kanaal live (eigen blog + nieuwsbrief), event-tracking, dashboard  |
| 4    | Advertentie-API's met budgetplafonds, bandit stuurt budget                |
| 5    | Product kiezen en echte campagne draaien; resultaten meten                |

Alles wat geld kost (API-sleutels, hosting, advertentiebudget) wordt eerst
met de eigenaar afgestemd.

## 9. Code-overzicht (v0.1)

```
arrow/
  models.py       dataclasses: Product, Signal, Angle, Draft, ApprovalItem
  llm.py          LLM-interface + offline stub (geen API-sleutel nodig)
  brain.py        signalen → pijnpunten → angles
  factory.py      angles → drafts per kanaal, met UTM en disclosure
  compliance.py   policy-gate: kanaal-allowlist, disclosure, verboden claims, rate limits
  approval.py     goedkeuringsrij (SQLite)
  bandit.py       Thompson sampling + budgetverdeling
  pipeline.py     orkestratie van de lagen
examples/demo.py  end-to-end demo met een fictief product
tests/            unit tests
```
