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
- **Horká novinka (kontroly každé 2 hodiny během dne):** vždy, když je `must_publish` = `true`. Spouštěče hlídá skript: BTC a krypto 4 %, S&P 500 a Nasdaq 1,5 %, akcie 3 % od rána nebo překročená hladina. U ostatních aktiv než BTC, S&P 500 a Nasdaq musí být pohyb navíc aspoň dvojnásobek jejich běžného denního pohybu. Jinak jen zpráva, která opravdu mění situaci (neplánované rozhodnutí centrální banky, regulace, velká událost u firmy). Při pochybnostech neposílat a neopakovat, co dnes zaznělo.
- **Limit:** nejvýš 3 horké novinky denně, u BTC, S&P 500, Nasdaq a makro dat nejvýš 5. Hlídá ho skript, další zůstanou jen na dashboardu.
- **Stejná hladina** se hlásí nejvýš jednou denně, ať ji cena překročí kterýmkoli směrem. Hlídá to skript.
- **Titulek a úvod** (`headline`, `lede`): běžná čeština, titulek do 70 znaků, úvod dvě krátké věty bez žargonu.
- **Makro data:** ranní email ukáže odhad u každého důležitého údaje dne (Fed, inflace, trh práce). Když se blíží údaj bez předpovědi (do 8 hodin), pošle se krátký náhled jako horká novinka.

## Historie změn
- 2026-11-30: výchozí verze.
- 2026-12-03: horká novinka se posílá automaticky při velkém pohybu od rána (BTC spadl o 4 % hned po ranním emailu a nic nepřišlo). Kontroly každé 2 hodiny, nejvýš 3 denně.
- 2026-12-06: bez změny. Zatím žádné připomínky v GitHub issues, vyhodnocených předpovědí je pod 20, tak nic neladím.
- 2026-12-09: předpovědi makro dat (Fed, CPI, NFP) a náhled před údajem.
- 2026-12-13: bez změny pravidel. Žádné otevřené připomínky v issues, vzorek emailů malý. Sleduji, zda víkendové krypto emaily dávají smysl při tak volatilním trhu.
- 2026-12-20: žádné otevřené připomínky v issues. V sent_log 16. 12. odešly 4 horké novinky (11, 13, 15, 19 UTC), což překračuje limit 3 denně: limit platí přísně, další novinku pošli jen při překročené hladině nebo pohybu nad dvojnásobek spouštěče. Víkendový email 20. 12. správně nešel (BTC −0,9 %). Jinak bez změny.
- 2026-12-23: limit horkých novinek hlídá skript (9. 12. jich odešlo 5, 16. 12. čtyři). Jednotlivé akcie a menší krypto se hlásí jen při pohybu, který je pro ně neobvyklý.
- 2026-12-24: nový vzhled emailů, úvod ze dvou vět (`lede`) místo tří odrážek, stejná hladina nejvýš jednou denně (23. 12. chodilo ETH 1 500 tam a zpět).
