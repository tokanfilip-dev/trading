# Nápady na vylepšení

Sem zapisuje nedělní vylepšovatel nápady na vylepšení kódu a odkazy na připravené větve `claude/improve-…`.

- 2026-11-30: start. Statistický základ (3 roky), denní předpovědi pro 14 aktiv, tři typy emailů.
- 2026-12-04: hotovo na main. Překročené hladiny se samy posouvají (`roll_alerts`), ranní tým je ladí, vylepšovatel smí po prošlém `scripts/selftest.py` měnit kód.
- 2026-12-04: hotovo na main. Návrhy vylepšení ve dvou variantách (docs/lab/), Filip vybírá tlačítkem v emailu nebo na dashboardu, choose.yml vybranou variantu nasadí, vkus se zapisuje do docs/preferences.md.
- 2026-12-06: kontrola vylepšovatele. Hladiny v docs/alerts.json odpovídají cenám (BTC 46 488 je blízko hladiny 46 000), události v docs/events.json jsou aktuální, selftest prochází. Návrh vzhledu tento týden nepřipraven (žádný otevřený návrh; málo dat o Filipově vkusu). Příště zvážit přehlednější kartu předpovědí.
- 2026-12-09: hotovo na main. Předpovědi makro dat (Fed, CPI, NFP…) vůči konsenzu, s trhem Kalshi a nowcastem Cleveland Fed, automatické vyhodnocení (scripts/econ.py).
- 2026-12-13: kontrola vylepšovatele. Hladiny v alerts.json odpovídají cenám (BTC 47 898 mezi 46 000 a 50 000, SPX 7 066 nad 7 000, NDX 26 313), události aktuální, selftest prochází. Kód tento týden beze změny (žádná připomínka ani poznámka ranního týmu, kterou by šlo bezpečně udělat do 150 řádků). Návrh vzhledu nepřipraven: Filip zatím nezvolil nic, vzorek vkusu je malý. Nápad do příště: v kartě předpovědí zvýraznit, že „flat“ u volatilních aktiv historicky netrefuje.
- 2026-12-16: Kontext ráno ukazoval u akcií ceny k 14. 12. (ranní SPX 6 985 vs. uzávěrka 15. 12. 6 893) – zkontrolovat stáhnutí cen yfinance při sběru.
- 2026-12-20: hotovo na main. `build_email('breaking')` už nepadá, když analýza nemá `points` (spadl i selftest při ranní analýze s email=none); přidána kontrola do selftestu. Hladiny v alerts.json odpovídají cenám (BTC 46 618 mezi 44 000 a 48 000), události aktuální. Návrh vzhledu nepřipraven: Filip zatím žádný nevybral, vzorek vkusu je prázdný. Nápad: v kartě předpovědí varovat u „flat“ (historicky 21 %). Zbývá ověřit starý bod ze 16. 12. (stáhnutí cen yfinance).
- 2026-12-22: ROUTINE.md krok 2 posílá požadavek na sběr přes `git push -q` bez kontroly výsledku, takže když push tiše selže, routine čeká 15 minut zbytečně. Ověřit push (např. `git ls-remote origin main` proti `git rev-parse HEAD`), při neúspěchu zopakovat a při `git pull` používat `--rebase`.
