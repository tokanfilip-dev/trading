# Kontext pro Clauda

S Filipem mluv vždy česky, i v krátkých průběžných zprávách.

## Co to je
Osobní tržní přehled pro S&P 500, Nasdaq 100, top 10 amerických akcií a BTC, ETH, SOL a ADA. Má dvě části:
- `docs/` je statický dashboard na GitHub Pages: TradingView widgety, páka a likvidace BTC (OKX, Bybit, Hyperliquid), hlídané hladiny, kalendář, halving (mempool.space) a archiv.
- Ranní běh má tři kroky:
  1. Sběr dat spouští hlavně **routine sama**: když data chybí, pushne `data/collect-request.json`, to během vteřin spustí workflow, a počká na něj. GitHub plánovač (4:45, 5:30, 6:30 UTC) je jen záloha, umí se zpozdit o hodiny. Workflow `.github/workflows/briefing.yml` příkaz `scripts/briefing.py --collect`. Ten stáhne ceny (yfinance), zprávy (Google News, Yahoo a CoinDesk RSS), páku a likvidace a zapíše `data/context.json`.
  2. **5:20, 6:20 a 7:20 UTC** běží Claude jako routine (ranní email píše až od 7:15 pražského času, aby přišel v 7:30; tak to funguje v létě i v zimě) v cloudu podle `ROUTINE.md` (den zpracuje jednou; v cloudu nemá přístup na burzy, data musí přijít z GitHubu). Rozhodne, jestli se něco děje, a zapíše `data/analysis.json`. V pondělí navíc ověří `docs/events.json`.
  3. Push souboru `data/analysis.json` spustí `.github/workflows/publish.yml` (`--publish`). Ten aktualizuje data dashboardu, uloží předpovědi a pošle email.
- Během dne: routine každé 2 h (9:20–19:20 UTC, `slot` intraday-HH) si vyžádá čerstvá data a pošle horkou novinku. Automaticky ji pošle při velkém pohybu od ranního emailu (krypto 4 %, index 1,5 %, akcie 3 %). Krypto ceny jsou živé z Coinbase. Před každým emailem se ceny znovu ověří (`live_check`), a když se mezitím výrazně pohnuly, email nahoře upozorní.
- Hlídané hladiny (`docs/alerts.json`): když cena hladinu překročí, sběr dat (`roll_alerts`) ji ohlásí, přesune do `hit` a přidá další kulatou hladinu stejným směrem a hladinu návratu. Ranní tým je pak každé ráno doladí podle opor a odporů (sekce HLÍDANÉ HLADINY v kontextu).
- Učení: `scripts/learning.py` počítá statistiku pro příštích 7 dní (`base_rates`: 10 let dat přepočtených na současnou rozkolísanost, průměr s dlouhodobými četnostmi; ověřeno zpětným testem), kalibraci a srovnání AI se statistikou. Předpověď jsou tři pravděpodobnosti (`p_up`, `p_flat`, `p_down`), AI se smí odchýlit nejvýš o `AI_MAX_SHIFT` (10 bodů) a měří se Brier skóre přes všechny tři možnosti (náhoda 0,667). Ráno vznikají předpovědi pro všech 16 aktiv (BTC, S&P 500, Nasdaq 100, top 10 akcií, ETH, SOL, ADA). VIX, výnos 10letých dluhopisů a dolarový index jsou jen kontext (MACRO ve skriptu). Ranní tým (zpravodaj, kvant, kritik) se řídí `docs/strategy.md` a typ emailu (daily/summary/breaking/none) vybírá podle `docs/editorial.md`.
- Nedělní vylepšovatel (`IMPROVER.md`, routine v neděli 17:00 UTC) podle výsledků a Filipových připomínek (GitHub issues) sám přepisuje `docs/strategy.md` a `docs/editorial.md`. Údržbář navíc hledá, co je v aplikaci zastaralé nebo chybí. Malá vylepšení kódu smí poslat rovnou na `main`, pokud projde `python scripts/selftest.py` (offline test). Velká dělá ve větvi `claude/improve-…`. Seznam je v `docs/improvements.md`. Jednou týdně připraví vylepšení vzhledu nebo provedení ve dvou variantách (větve `claude/variant-<id>-a/b`, náhledy v `docs/lab/`, seznam v `docs/lab/proposals.json`). Filip vybírá tlačítkem v emailu nebo na dashboardu: otevře se GitHub issue „Volba <id>: a“ a workflow `choose.yml` (`scripts/choose.py`) vybranou variantu po prošlém selftestu sloučí do `main`. Volby se zapisují do `docs/preferences.md` (Filipův vkus), podle kterého vylepšovatel navrhuje dál.
- Alternativa bez routine: `briefing.yml` s volbou `standalone`, kdy celý běh jde přes Claude API klíč (Secret `ANTHROPIC_API_KEY` s kreditem).
- Routines teď běží na firemním účtu Claude (OAKS LAB). Při přechodu na osobní účet vytvoř stejné dvě, obě s repem `tokanfilip-dev/trading`, bez konektorů, s nástroji Bash, Read, Write, Edit, Glob, Grep, WebSearch, WebFetch a Agent, model Sonnet:
  - ranní tým: cron `20 5,6,7,9,11,13,15,17,19 * * *`, prompt „Postupuj podle ROUTINE.md“,
  - vylepšovatel: cron `0 17 * * 0`, prompt „Postupuj podle IMPROVER.md“.
  Firemní routines pak vypni na claude.ai/code/routines.

- Routine používá `scripts/routine.py`: `prepare` určí běh, vyžádá data a počká, `submit` nahraje výsledek a ověří, že na GitHubu opravdu je. Zmeškaný ranní běh se dožene do 15:00 UTC (`current_slot` a `routine.plan` musí mít stejné pravidlo, hlídá to selftest).
- Uzávěrky akcií: Yahoo ráno někdy nemá poslední denní cenu, proto ji `with_latest_close` bere z aktuální kotace. Výsledky předpovědí se počítají k datu (`close_before`), ne k okamžiku běhu.
- Horké novinky: nejvýš 3 denně, BTC, indexy a makro data do 5 (`breaking_allowed`). Ostatní aktiva musí mít pohyb aspoň 2× větší než běžný den (`move_limit`).

## Pravidla od Filipa
- Priorita je BTC, pak S&P 500 a Nasdaq 100 (`CORE` ve skriptu). V emailu, na dashboardu i v hladinách jsou vždy první.
- Všechno musí být zdarma. Platí se jen stávající předplatné Claude, žádné API kredity navíc. Žádný Make.com ani jiné placené služby.
- Všechno musí jít přenést: jeden repozitář na osobním GitHubu (`tokanfilip-dev/trading`), žádná závislost na firemním účtu (OAKS LAB).
- Emaily mají chodit jen tehdy, když se něco děje. Denní souhrn cen nechce.
- Předpovědi se po 7 dnech automaticky vyhodnocují (úspěšnost, Brier skóre), takže je drž kalibrované a měřitelné.
- Analýza není investiční doporučení. Nikdy nepiš „kup“ nebo „prodej“.
- Repozitář je veřejný, takže sem nikdy nepiš jeho pozice ani osobní údaje.

## Technické poznámky
- Claude Artifact (claude.ai) nemůže stahovat externí data kvůli CSP, proto je dashboard na GitHub Pages.
- TradingView widgety potřebují výšku přímo v konfiguraci (`height`), jinak spadnou na 150 px.
- Vzhled (schválený 24. 12. 2026): barvy jsou jako proměnné v `:root` v `docs/index.html` a v `C` ve `scripts/briefing.py`, měň je na obou místech. Nahoře je měřítko pro BTC, S&P 500 a Nasdaq (`ruler`), méně důležité věci patří do sbalených `details` v části Podrobnosti.
- `docs/index.html` nefunguje otevřený přes `file://`. Na lokální test použij `python3 -m http.server` ve složce `docs`.
- Seznam aktiv je na dvou místech: `ASSETS` ve skriptu a `ASSETS` v `docs/index.html`.
- Data zapisovaná botem: `docs/latest.json`, `history.json`, `track.json`, `derivs.json`, `prices.json`, `email-preview.html`, `data/*.json`.
