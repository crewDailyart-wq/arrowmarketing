# Wat je moet aanmaken om Arrow echt te laten draaien

Zonder deze accounts draait Arrow volledig in **voorbeeld- en simulatiemodus**:
je kunt alles uitproberen en er wordt geen cent uitgegeven. Pas als je de
sleutels hieronder invult, gaat Arrow met echte systemen praten.

> Zet sleutels nooit in de code of in GitHub. Ze horen in een `.env`-bestand
> (staat in `.gitignore`) of in de geheime variabelen van je hosting.

## 1. Claude (strategie en advertentieteksten)

| Wat                 | Waar                                                     | Kosten |
|---------------------|----------------------------------------------------------|--------|
| Anthropic API-sleutel | [console.anthropic.com](https://console.anthropic.com) → API Keys | Betalen per gebruik. Eén strategie (8 invalshoeken) kost grofweg € 0,10–0,50 |

Variabele: `ANTHROPIC_API_KEY`

## 2. Meta (Facebook/Instagram-advertenties)

Stap voor stap:

1. **Facebook-pagina** voor het product (advertenties lopen altijd via een pagina).
2. **Meta Business-portfolio** (Business Manager) op [business.facebook.com](https://business.facebook.com).
3. **Advertentieaccount** in die Business Manager, met betaalmethode.
   *Hier wordt pas geld uitgegeven, en alleen als een campagne actief staat.*
4. **Meta-pixel / dataset** in Events Manager, geïnstalleerd op de website van
   het product (voor het meten van aankopen).
5. **Meta for Developers-app** op [developers.facebook.com](https://developers.facebook.com)
   → type *Business* → product *Marketing API* toevoegen.
6. **Systeemgebruiker** in Business Manager (Instellingen → Gebruikers →
   Systeemgebruikers), geef hem toegang tot het advertentieaccount, de pagina
   en de pixel, en genereer een **toegangstoken** met de rechten
   `ads_management`, `ads_read`, `business_management`, `pages_read_engagement`.
7. Voor gebruik buiten je eigen account later: **App Review** voor
   *Advanced Access* op `ads_management`. Voor je eigen advertentieaccount is
   dat in het begin niet nodig.

Variabelen:

| Variabele            | Voorbeeld              |
|----------------------|------------------------|
| `META_ACCESS_TOKEN`  | token van de systeemgebruiker |
| `META_AD_ACCOUNT_ID` | `1234567890` (zonder `act_`)   |
| `META_PAGE_ID`       | ID van de Facebook-pagina      |
| `META_PIXEL_ID`      | ID van de pixel/dataset        |
| `META_API_VERSION`   | optioneel, standaard `v24.0`   |

Veiligheid die Arrow zelf afdwingt: alles wordt **gepauzeerd** aangemaakt,
het dagbudget is een hard plafond en grote verhogingen wachten op jouw klik.

## 3. Hosting (Railway)

Arrow draait online op Railway (ca. $5–10 per maand). Instellingen van de service:

| Instelling / variabele | Waarde                                  |
|------------------------|-----------------------------------------|
| Startcommando          | `python -m arrow.web`                   |
| `HOST`                 | `0.0.0.0`                               |
| `ARROW_DB`             | `/data/arrow.sqlite` (volume op `/data`) |
| `ARROW_PASSWORD`       | wachtwoord voor de web-app (gebruikersnaam mag alles zijn) |
| `ARROW_DAILY_HOUR`     | uur (Nederlandse tijd) van de dagelijkse optimalisatie, standaard `7` |

De sleutels voor Claude en Meta voeg je toe als variabelen op dezelfde
service. Elke push naar `main` wordt automatisch opnieuw uitgerold.

## Lokaal starten

```bash
pip install -e ".[dev]"
cp .env.example .env        # en vul in wat je hebt
python -m arrow.web         # open http://127.0.0.1:8000
```
