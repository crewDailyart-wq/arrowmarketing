# Arrow Marketing

Een zelflerend, grotendeels autonoom marketingsysteem dat begrijpt waar je
doelgroep vastloopt, daar eerlijke en relevante content voor maakt, die via
eigen en geautoriseerde kanalen uitvoert, en budget automatisch verschuift
naar wat aantoonbaar converteert.

> Status: **v0.1 fundament**. Architectuur en een werkend skelet zonder
> externe afhankelijkheden. Er is nog geen product gekozen.

## Hoe het werkt

| Laag               | Wat het doet                                                        |
|--------------------|---------------------------------------------------------------------|
| **Brain**          | Openbare en eigen signalen → pijnpunten → testbare invalshoeken     |
| **Factory**        | Invalshoeken → contentvarianten per kanaal, met tracking-tags       |
| **Compliance**     | Elke draft wordt gecontroleerd: disclosure, verboden claims, limieten |
| **Hands**          | Publiceren via officiële API's; community-content eerst via een mens |
| **Nervous System** | Meet conversies en verdeelt budget met een Thompson-sampling bandit |

Lees [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) voor het volledige ontwerp,
de technische stack, de grenzen die we bewust hanteren en zeven tactieken
om de acquisitiekosten laag te houden.

## Snel starten

Vereist Python 3.11 of hoger. Geen API-sleutels nodig.

```bash
python examples/demo.py      # end-to-end demo met een fictief product
python -m pytest             # tests draaien
```

## Mapstructuur

```
arrow/        de motor (brain, factory, compliance, approval, bandit, pipeline)
docs/         architectuur en ontwerpkeuzes
examples/     demo-scripts
tests/        unit tests
```

## Grenzen

Arrow werkt alleen met echte, herkenbare accounts, officiële API's en
openbare data. Geen nep-accounts, geen omzeiling van botdetectie, geen
verborgen reclame. Zie hoofdstuk 3 van de architectuur voor het waarom.
