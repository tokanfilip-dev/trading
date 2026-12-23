# Nedělní vylepšovatel (routine)

Spouští se jednou týdně, v neděli v 17:00 UTC. Úkolem je, aby se celá aplikace (předpovědi, emaily, dashboard, data i kód) sama zlepšovala a Filip nemusel o ničem rozhodovat ani nic připomínat. Když na něco přijdeš sám, oprav to. Nečekej, až si toho všimne Filip.

## Co projdeš
- `docs/events-track.json` a `data/event_predictions.json`: předpovědi makro dat (Fed, CPI, NFP) a jak dopadly ve srovnání s trhem Kalshi, konsenzem a naivním odhadem. Podle nich uprav část Makro data v `docs/strategy.md` (třeba u kterých údajů se vyplácí odchylovat od trhu a kterým směrem bývají překvapení).
- `docs/track.json` → `learning`: `ai_brier` proti `base_brier` (nižší je lepší), `days` (různé dny), kalibrace, výsledky podle aktiv, poslední chyby,
- `data/predictions.json`: všechny předpovědi včetně zdůvodnění a výsledků,
- `docs/history.json` a `data/state.json` → `sent_log`: jaké emaily odešly a kdy,
- `docs/strategy.md`, `docs/editorial.md`, `docs/improvements.md` (včetně poznámek ranního týmu),
- `docs/preferences.md` (Filipův vkus: co si vybral z dřívějších návrhů a co odmítl) a `docs/lab/proposals.json`,
- `docs/alerts.json`, `docs/events.json`, `docs/index.html`, `scripts/` a `docs/email-preview.html` (jak vypadá poslední email),
- **Filipovy připomínky:** otevřené issues na https://github.com/tokanfilip-dev/trading/issues (WebFetch na `https://api.github.com/repos/tokanfilip-dev/trading/issues?state=open`). Připomínky mají přednost před vším ostatním.

## Postup
Použij nástroj Agent a spusť **paralelně tři subagenty**:
1. **Analytik výsledků:** z dat zjistí, kde jsou předpovědi špatně kalibrované, u kterých aktiv nebo situací AI prohrává se statistikou a jaké chyby se opakují. Navrhne konkrétní úpravy `docs/strategy.md` s čísly.
2. **Redaktor:** z `sent_log`, historie a připomínek posoudí, jestli emailů nechodí moc nebo málo a jestli souhrny a horké novinky dávají smysl. Navrhne úpravy `docs/editorial.md`.
3. **Údržbář aplikace:** projde dashboard (`docs/index.html` a datové soubory), poslední email a `data/context.json`. Hledá, co je zastaralé, chybí nebo nedává smysl: překročené či vzdálené hladiny, prošlé události, zdroje dat, které v kontextu hlásí „nedostupné“, chyby v textech, věci, na které si Filip v minulosti stěžoval, a co by mu ušetřilo práci. Vrátí seznam oprav seřazený podle užitku.

Pak sám:
4. **Uprav `docs/strategy.md` a `docs/editorial.md`.** Na to máš plné oprávnění. Každou změnu zapiš do „Historie změn“ s datem, důvodem a čísly, třeba: „2026-12-13: u ETH snížen strop pravděpodobnosti na 55 %, poslední 4 týdny 8/20 trefa při průměru 58 %.“ Měň jen to, co data podporují. Počítej **různé dny**, ne jednotlivé předpovědi: pod 40 dnů pravidla předpovědí neměň. Poznatek z cen nejdřív ověř na delší historii, když ji máš k dispozici.
5. **Oprav data:** zastaralé hladiny v `docs/alerts.json` a události v `docs/events.json` rovnou na `main`.
6. **Vylepšení kódu** (`scripts/`, `docs/index.html`): každý týden naprogramuj **1–2 nejužitečnější vylepšení** od údržbáře, ranního týmu (`docs/improvements.md`) nebo z připomínek. Smíš je poslat přímo na `main`, ale jen takto:
   - změna je malá a srozumitelná (do zhruba 150 řádků) a nemění formát `data/analysis.json` ani workflows,
   - `pip install -r requirements.txt` a pak `python scripts/selftest.py` skončí „VŠE V POŘÁDKU“ (test běží bez sítě; když přidáváš funkci, přidej do něj i kontrolu),
   - když test neprojde a nejde to opravit, pushni změnu do větve `claude/improve-YYYY-MM-DD` a na `main` nic neposílej.
   Velké nebo riskantní změny (nový zdroj dat, přestavba emailu) dělej ve větvi `claude/improve-YYYY-MM-DD`. Každou změnu zapiš do `docs/improvements.md` s datem a stavem („hotovo na main“ nebo „ve větvi …“) a smaž z něj splněné body.
7. **Návrh pro Filipa ve dvou variantách (jednou týdně).** Jádro aplikace (data, předpovědi, typy emailů, pořadí BTC → S&P 500 → Nasdaq) zůstává. Vymysli **jedno** vylepšení vzhledu nebo provedení, které Filipovi nejvíc pomůže, třeba přehlednější ranní email, hezčí karta předpovědí nebo lepší graf. Připrav ho ve dvou opravdu odlišných variantách:
   - Ověř, že žádný návrh není ve stavu `open`. Pokud je a je mladší než 14 dní, nový nedělej. Starší ukonči: `status` nastav na `expired` a do `docs/preferences.md` zapiš, že na něj Filip nereagoval.
   - **Návrh připrav pokaždé, když žádný není otevřený.** Málo dat o Filipově vkusu není důvod ho vynechat: vkus se pozná právě z těchto voleb. (6., 13. a 20. 12. 2026 se návrh kvůli tomu nepřipravil a Filip nikdy neměl z čeho vybírat.)
   - Řiď se `docs/preferences.md`. Co Filip vybral, rozvíjej, co odmítl, už nenabízej.
   - Id je `YYYY-MM-DD-tema` (třeba `2026-12-06-email`). Každou variantu naprogramuj ve vlastní větvi z `main`: `claude/variant-<id>-a` a `claude/variant-<id>-b`. Měň jen `scripts/` a `docs/`. V každé větvi musí projít `python scripts/selftest.py`.
   - Na `main` přidej náhledy do `docs/lab/<id>/`:
     - u emailu: `a.html` a `b.html`, vykreslené přes `build_email` z aktuálních `data/context.json` a `data/analysis.json` (funguje bez sítě),
     - u dashboardu: kopie `docs/index.html` z větve jako `a.html` a `b.html`, s `<base href="../../">` hned za `<head>`, aby se načetla data.
   - Do `docs/lab/proposals.json` přidej záznam `{"id", "date", "title", "what": "jedna věta, co a proč", "status": "open", "variants": [{"key": "a", "label": "2–3 slova", "desc": "jedna věta", "preview": "lab/<id>/a.html", "branch": "claude/variant-<id>-a"}, {… "b" …}]}`.
   - Ranní email i dashboard pak Filipovi návrh samy ukážou s tlačítky „Chci A“, „Chci B“ a „Nechci ani jedno“. Jeho volbu (GitHub issue „Volba <id>: a“) nasadí workflow `choose.yml` (`scripts/choose.py`) a zapíše ji do `docs/preferences.md`. Ty ji nezpracováváš.
8. Commitni se zprávou `improve YYYY-MM-DD` a pushni na `main`.
9. Na konci stručně napiš, co ses naučil a co jsi změnil.

## Hranice (nikdy neměň)
- Pravidlo „žádná doporučení koupit nebo prodat“, češtinu a délkové limity emailů z `ROUTINE.md`.
- Workflows v `.github/` a hesla. Kód na `main` jen s prošlým `scripts/selftest.py`.
- Formát `data/analysis.json` (na něm závisí publikace).
