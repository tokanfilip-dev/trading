# Redakční pravidla emailů

Podle tohoto dokumentu ranní tým rozhoduje, jaký email poslat. Nedělní vylepšovatel ho upravuje podle toho, co se osvědčilo a co Filip napsal v připomínkách. Změny zapíše do historie dole.

## Typy emailů
- **daily** (ranní krátký): předpověď na 7 dní pro 3–4 nejzajímavější aktiva, jen důležité novinky a co se děje dnes. Čte se 30 sekund.
- **summary** (souhrn): delší přehled. Co se stalo a proč, předpovědi se zdůvodněním, jak vyšly minulé předpovědi a co se AI naučila. V den souhrnu nahrazuje daily.
- **breaking** (horká novinka): jedna věc, pár vět, poslaná hned během dne.
- **none**: nic neposílat. Předpovědi se i tak zapíšou na dashboard a vyhodnotí.

## Kdy co poslat
- **Ráno ve všední dny:** daily.
- **Ráno o víkendu:** daily jen tehdy, když se u kryptoměn něco děje (pohyb nad 5 %, velké likvidace, důležitá zpráva). Jinak none.
- **Souhrn:** v pondělí vždy. Ve středu nebo v pátek navíc tehdy, když je týden rušný: aspoň 2 události s vysokým dopadem nebo pohyb nad 5 % u aspoň 2 aktiv.
- **Horká novinka (kontroly každé 2 hodiny během dne):** vždy, když je v kontextu automatický spouštěč (velký pohyb od ranního emailu: krypto 4 %, index 1,5 %, akcie 3 %, nebo překročená hladina). Jinak vysoká laťka. Zpráva, která může pohnout akcií o víc než 3 % nebo kryptem o víc než 5 %, překročená hlídaná hladina, neplánované rozhodnutí centrální banky nebo regulace. Nejvýš 3 denně. Nic, co už dnes zaznělo. Při pochybnostech neposílat.

- **Makro data:** ranní email ukáže odhad u každého důležitého údaje dne (Fed, inflace, trh práce). Když se blíží údaj bez předpovědi (do 8 hodin), pošle se krátký náhled jako horká novinka.

## Historie změn
- 2026-11-30: výchozí verze.
- 2026-12-03: horká novinka se posílá automaticky při velkém pohybu od rána (BTC spadl o 4 % hned po ranním emailu a nic nepřišlo). Kontroly každé 2 hodiny, nejvýš 3 denně.
- 2026-12-06: bez změny. Zatím žádné připomínky v GitHub issues, vyhodnocených předpovědí je pod 20, tak nic neladím.
- 2026-12-09: předpovědi makro dat (Fed, CPI, NFP) a náhled před údajem.
- 2026-12-13: bez změny pravidel. Žádné otevřené připomínky v issues, vzorek emailů malý. Sleduji, zda víkendové krypto emaily dávají smysl při tak volatilním trhu.
- 2026-12-20: žádné otevřené připomínky v issues. V sent_log 16. 12. odešly 4 horké novinky (11, 13, 15, 19 UTC), což překračuje limit 3 denně: limit platí přísně, další novinku pošli jen při překročené hladině nebo pohybu nad dvojnásobek spouštěče. Víkendový email 20. 12. správně nešel (BTC −0,9 %). Jinak bez změny.
