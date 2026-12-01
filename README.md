# Arrow Marketing

Een zelflerend, grotendeels autonoom marketingsysteem dat begrijpt waar je
doelgroep vastloopt, daar eerlijke en relevante content voor maakt, die via
eigen en geautoriseerde kanalen uitvoert, en budget automatisch verschuift
naar wat aantoonbaar converteert.

> Status: **v0.2 MVP**. Web-app: briefing → Claude-strategie → Meta-advertenties
> → dagelijkse Bayesiaanse budgetverdeling. Draait volledig in simulatie tot je
> een Anthropic-sleutel en Meta-account koppelt (zie [docs/SETUP.md](docs/SETUP.md)).

## Hoe het werkt

| Laag               | Wat het doet                                                        |
|--------------------|---------------------------------------------------------------------|
| **Brain**          | Openbare en eigen signalen → pijnpunten → testbare invalshoeken     |
| **Factory**        | Invalshoeken → contentvarianten per kanaal, met tracking-tags       |
| **Compliance**     | Elke draft wordt gecontroleerd: disclosure, verboden claims, limieten |
| **Hands**          | Publiceren via officiële API's; community-content eerst via een mens |
| **Nervous System** | Meet conversies en verdeelt budget met een Thompson-sampling bandit |

Lees [docs/PRODUCT.md](docs/PRODUCT.md) voor wat de app doet en hoe het
rekenhart werkt, en [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) voor het volledige ontwerp,
de technische stack, de grenzen die we bewust hanteren en zeven tactieken
om de acquisitiekosten laag te houden.

## Snel starten

Vereist Python 3.11 of hoger. Geen API-sleutels nodig om te proberen.

```bash
pip install -e ".[dev]"
python -m arrow.web          # web-app op http://127.0.0.1:8000
python -m pytest             # tests draaien
python examples/demo.py      # demo van de onderliggende motor
```

Welke accounts en sleutels je nodig hebt voor echte campagnes staat in
[docs/SETUP.md](docs/SETUP.md).

## Mapstructuur

```
arrow/
  web.py        web-app (FastAPI) + templates/
  service.py    campagnes: aanmaken, lanceren, dagelijks optimaliseren, goedkeuren
  strategy.py   briefing → persona's, invalshoeken, advertenties (Claude of offline)
  optimizer.py  Bayesiaanse winst-bandit met vangrails
  opportunities.py  Kansenzoeker: Claude zoekt op internet de beste plekken per product
  ads/          Meta Marketing API + Conversions API, en een simulator
  brain.py, factory.py, compliance.py, approval.py, bandit.py, pipeline.py
                de oorspronkelijke content-motor (v0.1)
docs/         architectuur en ontwerpkeuzes
examples/     demo-scripts
tests/        unit tests
```

## Grenzen

Arrow werkt alleen met echte, herkenbare accounts, officiële API's en
openbare data. Geen nep-accounts, geen omzeiling van botdetectie, geen
verborgen reclame. Zie hoofdstuk 3 van de architectuur voor het waarom.
