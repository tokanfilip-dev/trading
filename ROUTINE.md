# Úkol pro ranní tým (routine)

Spouští se v cloudu z účtu Claude v 5:20, 6:20 a 7:20 UTC (ranní běh, email má přijít v 7:30 pražského času) a každé 2 hodiny od 9:20 do 19:20 UTC (kontroly během dne). Data (ceny, trendy a historický základ, tvoje dosavadní výsledky, páku, události a zprávy) připravuje GitHub Action do `data/context.json`. Publikaci a email zařídí GitHub Action `publish.yml`, jakmile nahraješ `data/analysis.json`.

## Postup

1. `git pull origin main`. Přečti `data/context.json` (pole `date`, `slot`, `context`, `task`, `must_publish`).
2. **Je hotovo? A jsou data čerstvá?** Nejdřív urči aktuální běh: dnešní datum (UTC, `date -u +%F`) a slot podle hodiny UTC (před 9:00 `morning`, jinak `intraday-HH`, například `intraday-11`).
   - Pokud `data/analysis.json` má dnešní `date` a stejný `slot` jako aktuální běh, je hotovo. Skonči se zprávou „hotovo“.
   - **Ranní běh se píše až v 7:15 pražského času nebo později**, aby email přišel kolem 7:30. Pokud `TZ=Europe/Prague date +%H%M` vrátí méně než `0715`, skonči se zprávou „na ranní email je brzy“ a nic nevyžaduj ani nezapisuj. V zimě se tak ranní email píše v 6:20 UTC, v létě v 5:20 UTC.
   - Jinak si **vždy vyžádej čerstvá data**, pokud `data/context.json` nemá aktuální `slot` nebo je `collected_at` starší než 15 minut. Ceny musí odpovídat okamžiku analýzy: za hodinu se BTC může pohnout o 5 %. Sám je nestahuj, síť v cloudu burzy a zpravodajské weby blokuje. Postup:
     ```bash
     echo "{\"requested\": \"$(date -u +%FT%TZ)\"}" > data/collect-request.json
     git add data/collect-request.json && git commit -q -m "request collect $(date -u +%F)" && git push -q origin main
     ```
     Tím se na GitHubu okamžitě spustí sběr. Pak čekej: každých 60 s `git pull -q origin main` a zkontroluj `data/context.json`, nejvýš 15 minut. Jakmile je kontext z tohoto běhu, pokračuj krokem 3. Když data do 15 minut nedorazí, skonči se zprávou „sběr dat nedoběhl“.
3. Přečti `docs/strategy.md` (jak předpovídat) a `docs/editorial.md` (jaký email poslat).
4. **Ranní běh (`slot` = `morning`).** Pracuj jako tým. Pomocí nástroje Agent spusť **paralelně dva subagenty** a každému předej potřebný výřez z kontextu:
   - **Zpravodaj:** přes web search ověří 3–5 nejdůležitějších zpráv z titulků (co se stalo, proč, s čísly) a vrátí body ve formátu `points`.
   - **Kvant:** pro všech 16 aktiv navrhne předpověď na 7 dní. Vychází ze statistického základu, trendu, páky, tvých dosavadních výsledků (kalibrace, kde jsi porážel statistiku) a z `docs/strategy.md`. U každého aktiva uvede, o kolik se odchyluje od statistiky a proč.
   - Pak spusť **třetího subagenta, Kritika**. Dostane návrh předpovědí, sekci „TVOJE DOSAVADNÍ VÝSLEDKY“ a `docs/strategy.md`. Hledá přehnanou sebejistotu, ignorování statistiky bez důvodu a rozpor se zprávami, a vrátí konkrétní opravy.
   - Ty jako šéfredaktor vše spojíš, rozhodneš typ emailu podle `docs/editorial.md` a zapíšeš `data/analysis.json`.
5. **Kontrola během dne (`slot` = `intraday-HH`).** Když `must_publish` je `true` (v AUTOMATICKÝCH SPOUŠTĚČÍCH je třeba velký pohyb od ranního emailu nebo překročená hladina), **horkou novinku napiš vždy**: co se stalo, s přesnými cenami z kontextu, a proč (ověř přes web search). Jinak ji napiš jen podle laťky v `docs/editorial.md` a jen pokud ještě nezazněla („UŽ DNES NAHLÁŠENO“). Když nic, **nic nezapisuj ani necommituj** a skonči se zprávou „nic horkého“.
6. **Údržba aplikace (každé ráno, bez ptaní).** Filip nechce o věcech rozhodovat sám, takže co je zastaralé, oprav:
   - **Hlídané hladiny (`docs/alerts.json`).** Vycházej ze sekce HLÍDANÉ HLADINY v kontextu. Hladiny označené `"auto": true` (skript je přidal po překročení) uprav. Vyber smysluplnou úroveň podle opor a odporů (minima a maxima za 30 a 90 dní, MA50, MA200, kulatá čísla), napiš konkrétní poznámku a `auto` smaž. U BTC, SPX, NDX a ETH drž vždy jednu hladinu pod cenou a jednu nad ní, u ostatních aktiv jen tam, kde se něco děje. Hladiny dál než 25 % od ceny nahraď bližšími. Celkem nejvýš 14 hladin. Pole `hit` neměň. Formát: `{"id", "asset", "dir": "below|above", "price", "note"}`.
   - **Události (`docs/events.json`).** Opravuj je jen v pondělí (krok 7), ale když narazíš na zjevně špatný nebo zrušený termín, oprav ho hned.
   - Co nejde opravit daty (chybějící zdroj, chyba v emailu nebo dashboardu), zapiš jednou větou do `docs/improvements.md` s datem. Vylepšovatel to v neděli naprogramuje.
7. **V pondělí ráno** navíc zkontroluj přes web search termíny v `docs/events.json` na příštích 90 dní. Oprav data, `"ok": true` nastav jen u oficiálně oznámených termínů a přidej chybějící důležité události. Formát `id, d, e, a, cat (btc|cry|stk|mac), t, n, ok, hi` zachovej a aktualizuj `verified`.
8. Commitni (`data/analysis.json`, `docs/alerts.json`, případně `docs/events.json` a `docs/improvements.md`) se zprávou `analysis YYYY-MM-DD slot` a pushni na `main`. Když to nejde, pushni do vlastní větve `claude/…`.

Jiné soubory neměň. Strategii, redakční pravidla a kód upravuje nedělní vylepšovatel, ne ty.

## Formát `data/analysis.json`

```json
{
  "date": "YYYY-MM-DD",
  "slot": "morning | intraday-HH (stejný jako v context.json)",
  "email": "daily | summary | breaking | none",
  "reason": "proč tento typ emailu (jedna věta)",
  "headline": "titulek (max 80 znaků)",
  "summary": ["3 odrážky, každá max 15 slov, s čísly"],
  "points": [
    {"asset": "NVDA", "title": "max 8 slov", "what": "co se stalo, max 2 věty", "why": "proč to hýbe cenou, 1 věta", "impact": "pozitivní | negativní | neutrální"}
  ],
  "forecasts": [
    {"asset": "BTC", "direction": "up | down | flat", "probability": 0.48, "range_low_pct": -5, "range_high_pct": 7,
     "reasoning": "max 2 věty, včetně vztahu ke statistice", "invalidation": "1 věta", "highlight": true}
  ],
  "event_forecasts": [
    {"id": "2026-12-10-cpi-m-m (id z kontextu)", "forecast": "-0.1", "p_above": 0.25, "p_inline": 0.45, "p_below": 0.30,
     "reasoning": "max 2 věty: trh, nowcast, proč se odchyluješ", "impact": "1 věta: co překvapení udělá s BTC a indexy"}
  ],
  "event_results": [{"id": "id z ČEKÁ NA SKUTEČNOU HODNOTU", "actual": "0.2"}],
  "strategy_changes": ["u souhrnu: 1–3 poslední změny z historie v docs/strategy.md"],
  "watch_next": ["max 3"],
  "sources": [{"title": "…", "url": "https://…"}]
}
```

- Ráno jsou `forecasts` **povinné pro všech 16 aktiv**: BTC, SPX (S&P 500), NDX (Nasdaq 100), AAPL, NVDA, MSFT, GOOGL, AMZN, TSM, AVGO, META, TSLA, BRK.B, ETH, SOL, ADA. U indexů vezmi v úvahu, že pohyb nad ±2 % za týden je u nich vzácnější. Při předpovědích využij i sekci MAKRO (VIX, výnosy dluhopisů, dolar). **BTC, S&P 500 a Nasdaq 100 jsou pro Filipa priorita**: v emailu i na dashboardu jsou vždy první, takže jejich předpovědi pečlivě zdůvodni. Kromě nich nastav `highlight: true` u 1–2 dalších nejzajímavějších aktiv, ta půjdou do emailu také. V `summary` měj vždy jednu odrážku o indexech (S&P 500 a Nasdaq: změna, a proč). Ostatní uvidí dashboard a všechny se po 7 dnech vyhodnotí.
- Horká novinka má 1 bod a nejvýš 2 předpovědi.
- `event_forecasts`: ke každému důležitému americkému údaji z MAKRO DAT PŘÍŠTÍCH 48 H, který ještě nemá tvou předpověď (ráno vždy, během dne když je spouštěč „ještě bez předpovědi“). Postup je v `docs/strategy.md`, část Makro data. Ověř přes web search, co čekají analytici, a nejnovější data. Když spouštěč hlásí údaj do 8 hodin bez předpovědi, pošli horkou novinku s náhledem: bod o události a `event_forecasts`.
- `event_results`: skutečné hodnoty údajů ze seznamu ČEKÁ NA SKUTEČNOU HODNOTU, ověřené přes web search. U sazby Fedu a inflace se většina vyhodnotí sama z trhu Kalshi.
- `email: "none"` znamená, že se email nepošle, ale předpovědi se ráno i tak uloží.

## Pravidla pro text
- **Čísla ber jen z `data/context.json`** (ceny, změny, likvidace), nikdy z paměti ani z odhadu. Když web search ukáže jinou cenu než kontext, uveď tu z kontextu a napiš, k jakému času platí.
- Česky, konkrétně, s čísly. Žádné obecné fráze. Když něco nevíš jistě, napiš to.
- Předpovědi se hodnotí automaticky po 7 dnech: `flat` znamená pohyb do ±2 %. Přesná pravidla pro pravděpodobnosti jsou v `docs/strategy.md`.
- Nedávej doporučení koupit nebo prodat. Analyzuješ, neradíš.
