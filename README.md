# Trading platform

Osobní tržní přehled pro top 10 amerických akcií a BTC, ETH, SOL a ADA.

- **Dashboard** (`docs/`): běží na GitHub Pages zdarma. Živé ceny a grafy z TradingView, poslední AI analýza a předpovědi, páka a likvidace BTC (živě z OKX, Bybit a Hyperliquid), kalendář událostí a halving.
- **Briefing** (`scripts/briefing.py`): GitHub Actions ho spouští každé ráno.
  - **Po–ne:** skript stáhne ceny a zprávy. Email přijde jen tehdy, když se něco děje: velký pohyb ceny, důležitá událost včera, dnes nebo zítra, nebo zpráva, kterou Claude vyhodnotí jako důležitou.
  - **Pondělí:** vždy přijde týdenní přehled. Claude navíc na webu ověří termíny událostí v `docs/events.json`.
  - Každá předpověď (směr na 7 dní a pravděpodobnost) se uloží a po 7 dnech se automaticky vyhodnotí proti skutečné ceně. Úspěšnost uvidíš v emailu i na dashboardu.

## Náklady

- GitHub Actions a Pages, TradingView widgety, Yahoo Finance a Google News jsou zdarma.
- Jediný náklad jsou kredity Claude API. Odhad je zhruba 5–8 USD měsíčně: denní kontrola za pár centů, analýza s vyhledáváním na webu za 0,20–0,40 USD a obvykle 2–4 emaily týdně.
- Model se dá změnit bez úpravy kódu proměnnou `CLAUDE_MODEL` (viz níže), třeba na levnější `claude-sonnet-5-5`.

## Nastavení (jednorázově, asi 15 minut)

1. **Repozitář:** na github.com založ nový **veřejný** repozitář, třeba `trading`. GitHub Pages je zdarma jen pro veřejné repozitáře. Hesla jsou v Secrets, ta nikdo nevidí. Veřejně budou jen analýzy a kalendář.
2. **Nahraj kód** (z této složky):
   ```bash
   git init && git add . && git commit -m "Trading platform"
   git branch -M main
   git remote add origin https://github.com/TVUJ-UCET/trading.git
   git push -u origin main
   ```
3. **Secrets:** Settings → Secrets and variables → Actions → *New repository secret*:

   | Secret | Hodnota |
   |---|---|
   | `ANTHROPIC_API_KEY` | volitelné, jen pro režim `standalone` (klíč s kreditem z console.anthropic.com). Analýzu jinak píše routine (viz `ROUTINE.md`). |
   | `SMTP_HOST` | SMTP server tvého emailu (např. `smtp.gmail.com` nebo server hostingu tokan.cz) |
   | `SMTP_PORT` | `587` (nebo `465`) |
   | `SMTP_USER` | přihlašovací email |
   | `SMTP_PASS` | heslo; u Gmailu „heslo aplikace“ |
   | `EMAIL_TO` | kam posílat |
   | `EMAIL_FROM` | volitelné, jinak se použije `SMTP_USER` |

4. **Proměnné (volitelné):** na stejné stránce, záložka *Variables*. Emaily jsou zapnuté. Pokud je chceš dočasně vypnout, přidej proměnnou `EMAIL_ENABLED` = `false`. Analýza se pak objeví jen na dashboardu a náhled emailu se uloží do `docs/email-preview.html`. Další proměnné:
   - `DASHBOARD_URL`: adresa dashboardu (odkaz v patičce emailu)
   - `CLAUDE_MODEL`: jiný model, výchozí je `claude-opus-5-5`
5. **Dashboard:** Settings → Pages → *Deploy from a branch* → `main` / `/docs`. Za minutu poběží na `https://TVUJ-UCET.github.io/trading/`.
6. **Test:** Actions → *Market briefing* → *Run workflow*. Pro zkušební email zaškrtni „Poslat email i když se nic neděje“.

## Přenos (při odchodu z firmy)

Celý systém je tenhle jeden repozitář na osobním GitHubu `tokanfilip-dev`. Na firemním účtu Claude ani na firemním počítači nezávisí. Co udělat:

1. **AI (dvě routines).** Teď běží na firemním účtu Claude. Na osobním účtu (claude.ai, tarif s Claude Code) propoj GitHub účet `tokanfilip-dev` (v claude.ai/code nebo claude.ai/connect-github) a vytvoř na claude.ai/code/routines dvě routines. Obě mají repo `tokanfilip-dev/trading`, žádné konektory, nástroje Bash, Read, Write, Edit, Glob, Grep, WebSearch, WebFetch a Agent a model Sonnet:
   - **ranní tým:** cron `20 5,6,7,9,11,13,15,17,19 * * *` (UTC), prompt „Postupuj podle ROUTINE.md“,
   - **vylepšovatel:** cron `0 17 * * 0`, prompt „Postupuj podle IMPROVER.md“.
   Pak firemní routines smaž. Jednodušší cesta: otevři repo v Claude Code na osobním účtu a napiš „přenes routines na tento účet podle README“. Když bude mít osobní tarif nižší denní limit spuštění, sniž počet kontrol během dne v cronu.
   Jiná možnost bez routines: osobní API klíč s kreditem (`gh secret set ANTHROPIC_API_KEY`) a `briefing.yml` s volbou `standalone`. Ta se ale platí zvlášť.
2. **Email.** Když se změní schránka, přepiš `SMTP_*` a `EMAIL_TO` stejným příkazem.
3. **Nový počítač nebo osobní Claude:** `gh repo clone tokanfilip-dev/trading` a složku otevři v Claude Code. Soubor `CLAUDE.md` mu řekne, jak všechno funguje.
4. **Starý Claude Artifact** na firemním claude.ai už není potřeba. Nahrazuje ho dashboard na GitHub Pages.

Automatizace mezitím běží dál na GitHubu, i když je počítač vypnutý.

## Úpravy

- **Sledovaná aktiva:** `ASSETS` v `scripts/briefing.py` a stejný seznam `ASSETS` v `docs/index.html`.
- **Prahy pro upozornění:** pole `th` u každého aktiva (denní pohyb v %).
- **Hlídané cenové hladiny:** `docs/alerts.json`. Na GitHubu stačí kliknout na „Upravit hladiny“ na dashboardu. Každá hladina má `asset`, `dir` (`below` = pod, `above` = nad), `price` a poznámku. Překročení se ohlásí jednou, znovu až po návratu ceny zpět.
- **Události:** `docs/events.json`. Claude je každé pondělí ověřuje sám, ale ručně je upravit jde taky.
- **Lokální náhled** bez Claude a bez emailu: `python scripts/briefing.py --dry-run` (vytvoří `preview.html`).

Analýzy jsou informativní, nejde o investiční doporučení.
