# Arrow — productspecificatie (MVP)

> Je vertelt Arrow wat er verkocht moet worden. Arrow bedenkt de strategie,
> maakt de advertenties, zet ze klaar in Meta Ads, meet tot op de euro wat
> elke invalshoek oplevert en verschuift elke dag het budget naar wat
> aantoonbaar winst maakt.

## 1. Het probleem dat we oplossen

Bij gewone online advertenties betaal je voor aandacht, niet voor
resultaat. Een marketeer bedenkt drie advertenties, zet er een budget op en
kijkt na twee weken in een dashboard vol "kliks" en "bereik". Dan gaat het
mis op drie plekken:

1. **Te weinig invalshoeken getest.** De beste boodschap zit vaak niet bij
   de eerste drie ideeën.
2. **Te traag bijgestuurd.** Verliezers blijven dagen of weken geld kosten.
3. **Verkeerde maatstaf.** Optimaliseren op kliks of "ROAS volgens Meta"
   telt ook klanten mee die toch al zouden kopen.

Arrow pakt alle drie tegelijk aan.

## 2. Wat Arrow anders doet

| Gewone aanpak                               | Arrow                                                                 |
|---------------------------------------------|-----------------------------------------------------------------------|
| 3 advertenties op gevoel                    | 10–30 invalshoeken per product, elk gebaseerd op een psychologisch motief en een concreet doelgroepsegment |
| Budget handmatig per week aanpassen         | Elke dag automatisch, met een Bayesiaans model dat onzekerheid meeneemt |
| Sturen op kliks / CTR                       | Sturen op **winst per euro** (omzet × marge − advertentiekosten)       |
| Platformrapportage geloven                  | Eigen server-side meting (Conversions API + UTM) en **incrementaliteitstests** met een controlegroep |
| "Deze advertentie werkt goed"               | "Deze advertentie is met 94% kans de beste; verwachte winst € 312 per € 100" |
| Verliezer blijft lopen                      | Automatisch gepauzeerd zodra hij aantoonbaar verliest                   |

## 3. De gebruikersreis

1. **Briefing** (2 minuten): productnaam, URL, prijs, marge, doelgroep in
   gewone taal, wat het onderscheidt, wat je níet mag beloven, dagbudget.
2. **Strategie** (Claude): Arrow levert
   - 3–5 **persona's** met hun pijn, verlangen en bezwaar;
   - per persona meerdere **invalshoeken** gebaseerd op één motief
     (verliesaversie, sociaal bewijs, tijdwinst, identiteit, nieuwsgierigheid,
     autoriteit, eenvoud…);
   - per invalshoek **advertentieteksten** (hook, primaire tekst, kop, CTA) en
     een **beeldbriefing**;
   - per invalshoek een **hypothese** en een verwachte conversiekans (prior).
3. **Review**: je ziet alles op één scherm, kunt teksten aanpassen of
   invalshoeken schrappen. Niets gaat live zonder jouw klik.
4. **Lancering**: Arrow maakt in Meta één campagne met één ad set per
   invalshoek, elk met een klein testbudget. Alles wordt **gepauzeerd**
   aangemaakt; jij zet hem aan.
5. **Leren** (dagelijks):
   - resultaten ophalen via de Meta Insights API en eigen conversiemeting;
   - Bayesiaans model bijwerken;
   - budgetvoorstel maken: winnaars omhoog, twijfelgevallen gelijk,
     verliezers omlaag of pauze.
6. **Uitvoeren met vangrails**: verschuivingen binnen je dagbudget en pauzes
   gaan automatisch. Grote verhogingen wachten op jouw goedkeuring.
7. **Doorbouwen**: winnende invalshoeken gaan terug naar Claude, die er
   nieuwe varianten op bouwt. Zo verbetert de pool zich elke week.

## 4. Het rekenhart

### 4.1 Bayesiaanse winst-bandit

Per ad set (= invalshoek) houden we bij: uitgaven, vertoningen, kliks,
conversies, omzet.

- Conversiekans per klik: **Beta(α, β)**, met de prior van Claude als
  startpunt (zwak, zodat echte data snel wint).
- Kosten per klik: gemeten gemiddelde (later: Gamma-posterior).
- **Winst per euro** = (conversiekans / CPC) × orderwaarde × marge − 1.
- We trekken duizenden steekproeven uit de posteriors en berekenen per
  invalshoek de **kans dat hij de beste is** en de **verwachte winst per euro**.
- Budget wordt verdeeld naar die kans (Thompson sampling), met een
  minimum per invalshoek zodat nieuwe ideeën altijd een eerlijke kans
  krijgen.

### 4.2 Vangrails (niet uit te zetten door de AI)

| Vangrail                    | Standaard                                                        |
|-----------------------------|------------------------------------------------------------------|
| Dagbudget-plafond           | Nooit meer dan het ingestelde totaal per dag                     |
| Maximale stap per dag       | Een ad set gaat hooguit +50% / −50% per dag (Meta's leerfase)    |
| Minimaal testbudget         | Elke actieve invalshoek minstens € 2/dag of 5% van het totaal    |
| Stop-regel                  | Uitgaven > 3× doel-CPA zonder conversie → pauze                   |
| Goedkeuring                 | Verschuiven binnen het dagbudget gaat automatisch; een verhoging van > € 20/dag voor één ad set wacht op een mens. Het totale dagbudget verhogen kan alleen een mens |
| Lancering                   | Alles wordt gepauzeerd aangemaakt                                |
| Compliance                  | Verboden claims uit de briefing worden geblokkeerd vóór upload   |

### 4.3 Incrementaliteit ("geen onzinresultaten")

Platformen rekenen zichzelf graag rijk. Arrow meet daarom ook de **echte
extra verkoop**:

- **Conversion Lift / holdout**: een willekeurige controlegroep ziet de
  advertenties niet. Verschil in conversie tussen de groepen = echt effect.
  (Meta biedt hiervoor officiële Conversion Lift-studies; voor kleinere
  budgetten doen we een tijd- of regio-holdout.)
- Het model gebruikt de gemeten lift als correctiefactor op de
  platform-conversies, zodat het budget naar **echte** winst gaat.

## 5. Integraties

| Integratie            | Waarvoor                                                     | MVP-status |
|-----------------------|--------------------------------------------------------------|------------|
| Claude (Anthropic API)| Strategie, persona's, invalshoeken, advertentieteksten       | Ingebouwd; zonder sleutel draait een offline voorbeeldmodus |
| Meta Marketing API    | Campagnes, ad sets, creatives, ads, budgetten, insights      | Ingebouwd als client; tot er een account is draait een **simulator** |
| Meta Conversions API  | Server-side aankopen terugmelden (betrouwbaarder dan pixel)  | Client aanwezig |
| UTM + eigen events    | Onafhankelijke controle op de platformcijfers                | Elke advertentielink krijgt tags |
| Google Ads, TikTok, LinkedIn, Reddit Ads | Meer kanalen onder hetzelfde brein         | Later (zelfde interface) |

## 6. Wat Arrow bewust niet doet

Arrow werkt alleen via officiële API's, met je eigen Business Manager en
advertentieaccount. Geen nep-accounts, geen omzeiling van Meta's
advertentiebeleid of review, geen misleidende claims. Dat is niet alleen
netjes: een geblokkeerd advertentieaccount kost veel meer dan elke
denkbare besparing.

## 7. Techniek

- **Backend:** Python, FastAPI, SQLite (later Postgres).
- **AI:** Claude via de officiële Anthropic SDK met gestructureerde output
  (gevalideerde JSON), dus geen losse tekst die we moeten "raden".
- **Web-UI:** server-side HTML (geen build-stap), werkt op telefoon en laptop.
- **Planning:** een dagelijkse taak (`arrow optimize`) die kan draaien op
  Railway, een VPS of je eigen computer.

## 8. Roadmap

| Stap | Wat                                                                       |
|------|---------------------------------------------------------------------------|
| 1 ✔  | Briefing → Claude-strategie → advertenties → Meta-plan, met simulator en bandit (deze PR) |
| 2    | Echte Meta-koppeling testen op een sandbox-/testaccount                   |
| 3    | Conversions API + eigen conversiepixel op de site van het product         |
| 4    | Beeldgeneratie voor creatives + automatisch nieuwe varianten van winnaars |
| 5    | Holdout-/lifttests en lift-gecorrigeerde optimalisatie                     |
| 6    | Google Ads en TikTok onder dezelfde motor                                 |
