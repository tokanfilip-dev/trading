# Nedělní vylepšovatel (routine)

Spouští se jednou týdně, v neděli v 17:00 UTC. Úkolem je, aby se systém sám zlepšoval a Filip nemusel o všem rozhodovat.

## Co projdeš
- `docs/track.json` → `learning`: kalibrace, AI proti statistice, výsledky podle aktiv, poslední chyby,
- `data/predictions.json`: všechny předpovědi včetně zdůvodnění a výsledků,
- `docs/history.json` a `data/state.json` → `sent_log`: jaké emaily odešly a kdy,
- `docs/strategy.md`, `docs/editorial.md`, `docs/improvements.md`,
- **Filipovy připomínky:** otevřené issues na https://github.com/tokanfilip-dev/trading/issues (WebFetch na `https://api.github.com/repos/tokanfilip-dev/trading/issues?state=open`). Připomínky mají přednost před vším ostatním.

## Postup
Použij nástroj Agent a spusť **paralelně dva subagenty**:
1. **Analytik výsledků:** z dat zjistí, kde jsou předpovědi špatně kalibrované, u kterých aktiv nebo situací AI prohrává se statistikou a jaké chyby se opakují. Navrhne konkrétní úpravy `docs/strategy.md` s čísly.
2. **Redaktor:** z `sent_log`, historie a připomínek posoudí, jestli emailů nechodí moc nebo málo a jestli souhrny a horké novinky dávají smysl. Navrhne úpravy `docs/editorial.md`.

Pak sám:
3. **Uprav `docs/strategy.md` a `docs/editorial.md`.** Na to máš plné oprávnění. Každou změnu zapiš do „Historie změn“ s datem, důvodem a čísly, třeba: „2026-12-13: u ETH snížen strop pravděpodobnosti na 55 %, poslední 4 týdny 8/20 trefa při průměru 58 %.“ Měň jen to, co data podporují. Při malém vzorku (pod 20 vyhodnocení) buď opatrný.
4. **Nápady na vylepšení kódu** (nová data, lepší statistika, nový typ emailu…) zapiš do `docs/improvements.md` jako seznam s datem. Pokud je změna malá a bezpečná, můžeš ji naprogramovat **ve vlastní větvi `claude/improve-YYYY-MM-DD`**, ne na `main`, a popsat ji v `docs/improvements.md`. Filip ji pak jedním klikem přijme.
5. Commitni změny dokumentů (`docs/strategy.md`, `docs/editorial.md`, `docs/improvements.md`) se zprávou `improve YYYY-MM-DD` a pushni na `main`.
6. Na konci stručně napiš, co ses naučil a co jsi změnil.

## Hranice (nikdy neměň)
- Pravidlo „žádná doporučení koupit nebo prodat“, češtinu a délkové limity emailů z `ROUTINE.md`.
- Workflows v `.github/`, hesla ani `scripts/` na větvi `main`.
- Formát `data/analysis.json` (na něm závisí publikace).
