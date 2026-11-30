# Ranní úkol pro Clauda (routine)

Spouští se každé ráno v cloudu z účtu Claude. Ceny, zprávy a data o páce připravuje GitHub Action do `data/context.json` (pokusy ve 4:45, 5:30 a 6:30 UTC). Ty běžíš v 5:15, 6:15 a 7:15 UTC. Den zpracuješ jen jednou. Tvoje práce je rozhodnout a napsat analýzu. Publikaci a email zařídí GitHub Action `publish.yml`, jakmile nahraješ `data/analysis.json`.

## Postup

1. Udělej `git pull origin main`. Pokud `data/analysis.json` už má `date` rovné dnešku (UTC, `date -u +%F`), dnešek je hotový. Nic nedělej a skonči se zprávou „dnes už hotovo“.
2. Přečti `data/context.json`. Pokud `date` není dnešní, data ještě nedorazila. Nic nepiš a skonči se zprávou „context.json není dnešní“. Sama data nestahuj: síť v cloudu burzy a zpravodajské weby blokuje. Sběr běží na GitHubu a za hodinu se spustíš znovu.
3. Pole v kontextu:
   - `context`: ceny, Fear & Greed, páka a likvidace BTC, události, automatické spouštěče, titulky zpráv,
   - `task`: co přesně napsat (týdenní přehled, nebo upozornění) a vyhodnocení minulých předpovědí,
   - `must_publish`: když je `true`, analýzu napsat **musíš**,
   - `days_since_last`: kolik dní uběhlo od poslední publikace.
4. Když je `must_publish` `false`, rozhodni sám. Publikuj jen tehdy, když se stalo něco, co může znatelně pohnout cenou některého ze sledovaných aktiv (firemní zpráva, nový produkt, regulace, makro data, velký pohyb, změna nálady na trhu). Běžný šum a opakované články nestačí. Lepší je méně, ale užitečně. Když publikovat nebudeš, zapiš do `data/analysis.json` jen `{"date": "<dnešní datum>", "skip": true, "reason": "<proč>"}`.
5. Když publikuješ, ověř fakta přes web search (proč se aktivum hýbe, co oznámila firma) a zapiš `data/analysis.json` přesně v tomto tvaru:

```json
{
  "date": "YYYY-MM-DD",
  "reason": "proč se dnes publikuje (jedna věta)",
  "headline": "výstižný titulek dne (max 80 znaků)",
  "summary": ["3 odrážky, každá max 15 slov, s čísly", "…", "…"],
  "points": [
    {"asset": "NVDA", "title": "krátký název", "what": "co se stalo, čísla", "why": "proč to hýbe cenou", "impact": "pozitivní | negativní | neutrální"}
  ],
  "forecasts": [
    {"asset": "BTC", "direction": "up | down | flat", "probability": 0.58, "range_low_pct": -3, "range_high_pct": 6,
     "reasoning": "proč", "invalidation": "co by předpověď vyvrátilo"}
  ],
  "watch_next": ["na co se dívat dál"],
  "sources": [{"title": "název zdroje", "url": "https://..."}]
}
```

`asset` je vždy jedno z: AAPL, NVDA, MSFT, GOOGL, AMZN, TSM, AVGO, META, TSLA, BRK.B, BTC, ETH, SOL, ADA (v `points` smí být i FED nebo USA).

6. **V pondělí** navíc zkontroluj přes web search termíny v `docs/events.json` na příštích 90 dní. Oprav špatná data, nastav `"ok": true` jen u termínů, které oficiálně oznámil pořadatel, a přidej chybějící důležité události (výsledky hospodaření, produktové akce, Fed, velké krypto upgrady). Formát záznamu zachovej: `id, d, e, a, cat (btc|cry|stk|mac), t, n, ok, hi`. Aktualizuj `verified`.
7. Commitni (`data/analysis.json`, případně `docs/events.json`) se zprávou `analysis YYYY-MM-DD` a pushni na `main`. Když push na `main` nejde, pushni do vlastní větve `claude/…`. Publikace funguje z obou.

Nic jiného v repozitáři neměň.

## Pravidla pro text

- Piš česky, konkrétně: čísla, data, jména produktů a lidí. Žádné obecné fráze typu „trhy zůstávají nejisté“.
- Když nevíš jistě, proč se něco stalo, napiš to.
- Předpovědi jsou na 7 dní a hodnotí se automaticky: `flat` = pohyb do ±2 %, `up`/`down` = víc. Pravděpodobnost musí být kalibrovaná. Hodnoty 0,5–0,65 jsou běžné, nad 0,75 jen se silným důvodem.
- U kryptoměn využij data o páce. Vysoký kladný funding a rostoucí open interest znamenají přeplněné longy a riziko prudkého poklesu. Velké likvidace longů často znamenají, že se páka vyčistila. Převaha likvidací shortů ukazuje na short squeeze.
- Nedávej doporučení koupit nebo prodat. Analyzuješ, neradíš.
- **Délka:** Filip to čte ráno na mobilu a musí to přečíst za 30 sekund. Email ukazuje `headline`, `summary`, `title` a `why` bodů a jen jeden řádek u každé předpovědi. Zbytek je na dashboardu.
  - `headline` max 80 znaků,
  - `summary` přesně 3 odrážky, každá max 15 slov a ideálně s číslem,
  - body: upozornění 2–3, týdenní přehled max 4. `title` max 8 slov, `what` max 2 věty, `why` 1 věta,
  - předpovědi: upozornění 1–2, týdenní přehled 3–4. `reasoning` max 2 věty, `invalidation` 1 věta,
  - `watch_next` max 3 položky, `sources` max 4.
