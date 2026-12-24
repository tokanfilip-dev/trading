# Úkol pro ranní tým (routine)

Spouští se v cloudu z účtu Claude v 5:20, 6:20 a 7:20 UTC (ranní běh, email má přijít v 7:30 pražského času) a každé 2 hodiny od 9:20 do 19:20 UTC (kontroly během dne). Data (ceny, trendy a historický základ, tvoje dosavadní výsledky, páku, události a zprávy) připravuje GitHub Action do `data/context.json`. Publikaci a email zařídí GitHub Action `publish.yml`, jakmile nahraješ `data/analysis.json`.

## Postup

1. **Připrav data.** Spusť `python3 scripts/routine.py prepare` s časovým limitem nástroje Bash 600000 ms. Skript určí, který běh je na řadě, vyžádá si z GitHubu čerstvá data, ověří nahrání a počká na ně. Data sám nestahuj, síť v cloudu burzy a zpravodajské weby blokuje. Řiď se posledním řádkem:
   - `KONEC důvod`: skonči a napiš ten důvod.
   - `CEKEJ`: spusť stejný příkaz znovu, nejvýš třikrát. Pak skonči se zprávou „sběr dat nedoběhl“.
   - `POKRACUJ slot`: pokračuj. Platí tenhle slot, i když je `morning` až dopoledne: ranní běh dnes vypadl a doháníš ho.
2. Přečti `data/context.json` (pole `date`, `slot`, `context`, `task`, `must_publish`).
3. Přečti `docs/strategy.md` (jak předpovídat) a `docs/editorial.md` (jaký email poslat).
4. **Ranní běh (`slot` = `morning`).** Pracuj jako tým. Pomocí nástroje Agent spusť **paralelně dva subagenty** a každému předej potřebný výřez z kontextu:
   - **Zpravodaj:** přes web search ověří 3–5 nejdůležitějších zpráv z titulků (co se stalo, proč, s čísly) a vrátí body ve formátu `points`.
   - **Kvant:** pro všech 16 aktiv navrhne předpověď na 7 dní. Dá tři pravděpodobnosti (`p_up`, `p_flat`, `p_down`). Vychází ze sekce TREND A STATISTIKA a odchyluje se jen s konkrétním důvodem podle `docs/strategy.md`. U každého aktiva uvede, o kolik se odchyluje a proč.
   - Pak spusť **třetího subagenta, Kritika**. Dostane návrh předpovědí, sekci „TVOJE DOSAVADNÍ VÝSLEDKY“ a `docs/strategy.md`. Hledá přehnanou sebejistotu, ignorování statistiky bez důvodu a rozpor se zprávami, a vrátí konkrétní opravy.
   - Ty jako šéfredaktor vše spojíš, rozhodneš typ emailu podle `docs/editorial.md` a zapíšeš `data/analysis.json`.
5. **Kontrola během dne (`slot` = `intraday-HH`).** Když `must_publish` je `true` (v AUTOMATICKÝCH SPOUŠTĚČÍCH je třeba velký pohyb od ranního emailu nebo překročená hladina), **horkou novinku napiš vždy** (když je vyčerpaný denní limit, `must_publish` je `false` a nic nepiš): co se stalo, s přesnými cenami z kontextu, a proč (ověř přes web search). Jinak ji napiš jen podle laťky v `docs/editorial.md` a jen pokud ještě nezazněla („UŽ DNES NAHLÁŠENO“). Když nic, **nic nezapisuj ani necommituj** a skonči se zprávou „nic horkého“.
6. **Údržba aplikace (každé ráno, bez ptaní).** Filip nechce o věcech rozhodovat sám, takže co je zastaralé, oprav:
   - **Hlídané hladiny (`docs/alerts.json`).** Vycházej ze sekce HLÍDANÉ HLADINY v kontextu. Hladiny označené `"auto": true` (skript je přidal po překročení) uprav. Vyber smysluplnou úroveň podle opor a odporů (minima a maxima za 30 a 90 dní, MA50, MA200, kulatá čísla), napiš konkrétní poznámku a `auto` smaž. U BTC, SPX, NDX a ETH drž vždy jednu hladinu pod cenou a jednu nad ní, u ostatních aktiv jen tam, kde se něco děje. Hladiny dál než 25 % od ceny nahraď bližšími. Celkem nejvýš 14 hladin. Pole `hit` neměň. Formát: `{"id", "asset", "dir": "below|above", "price", "note"}`.
   - **Události (`docs/events.json`).** Opravuj je jen v pondělí (krok 7), ale když narazíš na zjevně špatný nebo zrušený termín, oprav ho hned.
   - Co nejde opravit daty (chybějící zdroj, chyba v emailu nebo dashboardu), zapiš jednou větou do `docs/improvements.md` s datem. Vylepšovatel to v neděli naprogramuje.
7. **V pondělí ráno** navíc zkontroluj přes web search termíny v `docs/events.json` na příštích 90 dní. Oprav data, `"ok": true` nastav jen u oficiálně oznámených termínů a přidej chybějící důležité události. Formát `id, d, e, a, cat (btc|cry|stk|mac), t, n, ok, hi` zachovej a aktualizuj `verified`.
8. **Nahraj výsledek:** `python3 scripts/routine.py submit "analysis YYYY-MM-DD slot"` (až po úpravách z kroků 6 a 7). Vezme `data/analysis.json`, `docs/alerts.json`, `docs/events.json` a `docs/improvements.md`, nahraje je a ověří, že na GitHubu opravdu jsou. Když skončí `CHYBA`, zkus to jednou znovu a chybu uveď v závěrečné zprávě.

Jiné soubory neměň. Strategii, redakční pravidla a kód upravuje nedělní vylepšovatel, ne ty.

## Formát `data/analysis.json`

```json
{
  "date": "YYYY-MM-DD",
  "slot": "morning | intraday-HH (stejný jako v context.json)",
  "email": "daily | summary | breaking | none",
  "reason": "proč tento typ emailu (jedna věta)",
  "headline": "titulek běžnou češtinou, max 70 znaků (je velkým písmem nahoře v emailu i na dashboardu)",
  "lede": "přesně 2 krátké věty pod titulek, dohromady max 35 slov: co se děje s BTC a co s indexy a proč. Bez zkratek a žargonu (ne F&G, strike, put; piš index strachu, opce). Ceny nevypisuj, jsou hned vedle",
  "summary": ["3 odrážky, každá max 15 slov, s čísly"],
  "points": [
    {"asset": "NVDA", "title": "max 8 slov", "what": "co se stalo, max 2 věty", "why": "proč to hýbe cenou, 1 věta", "impact": "pozitivní | negativní | neutrální"}
  ],
  "forecasts": [
    {"asset": "BTC", "p_up": 0.38, "p_flat": 0.31, "p_down": 0.31,
     "reasoning": "max 2 věty běžnou češtinou: proč zrovna tyhle pravděpodobnosti", "invalidation": "1 věta", "highlight": true}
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
- Předpovědi se hodnotí automaticky po 7 dnech: `flat` znamená pohyb do ±2 %. Součet tří pravděpodobností je 1. Skript je ořízne na nejvýš 10 procentních bodů od statistiky a rozpětí doplní sám.
- Časy piš v pražském čase, nikdy v UTC.
- Piš pro člověka, který nezná zkratky z kontextu: místo „F&G 10“ napiš „extrémní strach (10 ze 100)“.
- Nedávej doporučení koupit nebo prodat. Analyzuješ, neradíš.
