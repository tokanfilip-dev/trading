# Kontext pro Clauda

S Filipem mluv vždy česky, i v krátkých průběžných zprávách.

## Co to je
Osobní tržní přehled pro top 10 amerických akcií a BTC, ETH, SOL a ADA. Má dvě části:
- `docs/` je statický dashboard na GitHub Pages: TradingView widgety, páka a likvidace BTC (OKX, Bybit, Hyperliquid), hlídané hladiny, kalendář, halving (mempool.space) a archiv.
- `scripts/briefing.py` spouští každé ráno GitHub Actions (`.github/workflows/briefing.yml`). Stáhne ceny (yfinance), zprávy (Google News, Yahoo a CoinDesk RSS) a data o páce. Pak se Claude rozhodne, jestli se něco děje, a případně napíše analýzu s předpověďmi na 7 dní, uloží ji do `docs/*.json` a pošle email. V pondělí vždy posílá týdenní přehled a ověřuje termíny v `docs/events.json`.

## Pravidla od Filipa
- Všechno musí být zdarma, platí se jen kredity Claude API. Žádný Make.com ani jiné placené služby.
- Všechno musí jít přenést: jeden repozitář na osobním GitHubu (`tokanfilip-dev/trading`), žádná závislost na firemním účtu (OAKS LAB).
- Emaily mají chodit jen tehdy, když se něco děje. Denní souhrn cen nechce.
- Předpovědi se po 7 dnech automaticky vyhodnocují (úspěšnost, Brier skóre), takže je drž kalibrované a měřitelné.
- Analýza není investiční doporučení. Nikdy nepiš „kup“ nebo „prodej“.
- Repozitář je veřejný, takže sem nikdy nepiš jeho pozice ani osobní údaje.

## Technické poznámky
- Claude Artifact (claude.ai) nemůže stahovat externí data kvůli CSP, proto je dashboard na GitHub Pages.
- TradingView widgety potřebují výšku přímo v konfiguraci (`height`), jinak spadnou na 150 px.
- `docs/index.html` nefunguje otevřený přes `file://`. Na lokální test použij `python3 -m http.server` ve složce `docs`.
- Seznam aktiv je na dvou místech: `ASSETS` ve skriptu a `ASSETS` v `docs/index.html`.
- Data zapisovaná botem: `docs/latest.json`, `history.json`, `track.json`, `derivs.json`, `prices.json`, `email-preview.html`, `data/*.json`.
