# Nápady na vylepšení

Sem zapisuje nedělní vylepšovatel nápady na vylepšení kódu a odkazy na připravené větve `claude/improve-…`.

- 2026-11-30: start. Statistický základ (3 roky), denní předpovědi pro 14 aktiv, tři typy emailů.
- 2026-12-04: hotovo na main. Překročené hladiny se samy posouvají (`roll_alerts`), ranní tým je ladí, vylepšovatel smí po prošlém `scripts/selftest.py` měnit kód.
- 2026-12-04: hotovo na main. Návrhy vylepšení ve dvou variantách (docs/lab/), Filip vybírá tlačítkem v emailu nebo na dashboardu, choose.yml vybranou variantu nasadí, vkus se zapisuje do docs/preferences.md.
- 2026-12-06: kontrola vylepšovatele. Hladiny v docs/alerts.json odpovídají cenám (BTC 46 488 je blízko hladiny 46 000), události v docs/events.json jsou aktuální, selftest prochází. Návrh vzhledu tento týden nepřipraven (žádný otevřený návrh; málo dat o Filipově vkusu). Příště zvážit přehlednější kartu předpovědí.
- 2026-12-09: hotovo na main. Předpovědi makro dat (Fed, CPI, NFP…) vůči konsenzu, s trhem Kalshi a nowcastem Cleveland Fed, automatické vyhodnocení (scripts/econ.py).
