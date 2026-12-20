# Strategie předpovědí

Živý dokument. Ranní tým se podle něj řídí a nedělní vylepšovatel ho podle výsledků sám upravuje. Každou změnu zapíše do historie dole i s důvodem a čísly.

## Základní postup
- Vycházej ze **statistického základu** (sekce „TREND A HISTORICKÝ ZÁKLAD“ v kontextu): co se v podobné situaci (trend vůči MA50, momentum, RSI) stalo za 7 dní v posledních 3 letech.
- Od statistiky se odchyl jen s **konkrétním důvodem**: zpráva, událost v kalendáři, extrémní páka nebo likvidace, výrazný posun nálady. Důvod napiš do `reasoning`.
- Když statistika i zprávy ukazují stejným směrem, smíš jít s pravděpodobností nad statistiku. Když si odporují, drž se blíž statistice.

## Pravděpodobnosti
- Tři možné výsledky (růst / do ±2 % / pokles), takže 33 % je náhoda.
- 40–55 % je běžná, poctivá předpověď.
- 55–65 % jen když souhlasí trend, statistika a aktuální zprávy.
- Nad 65 % jen výjimečně, například u silného trendu s nízkou volatilitou nebo u známé události s jasným dopadem.
- Měřítkem kvality je **kalibrace**: když říkáš 60 %, má to vyjít zhruba v 6 z 10 případů. Vyšší čísla bez důkazu kalibraci zhorší.

## Poznatky podle aktiv
- Vzorek (86 vyhodnocení) pochází hlavně z jednoho týdne tržního propadu (BTC −27 %), takže je silně korelovaný. Berte jako signál volatility, ne jako trvalé pravidlo.
- **Zvolená „flat“ (do ±2 %) trefila jen 12 z 38 (32 %)**, přitom uváděla průměrně ~50 %. U volatilních aktiv (krypto, NVDA, TSM, AVGO, META, TSLA) dávej „flat“ jen když statistika sama dává flat nad 60 % a není blízko událost (výsledky, makro); jinak max. 45 %.
- „up“ trefilo jen 3 z 26, „down“ 14 z 22. Po prudkém propadu a v pásmu extrémního strachu nepředpokládej odraz „up“ nad 45 %, dokud trend vůči MA50 nepotvrdí obrat.
- Kalibrace: pásmo 45–55 % uvádělo ~47 %, vyšlo 33 %; pásmo 55–65 % (n=3) vyšlo 33 %. Do doložení lepšího výsledku drž běžné předpovědi do 50 % a 55 %+ jen při shodě trendu, statistiky i zpráv.
- **Aktualizace 2026-12-20 (n=182):** „flat“ trefilo 17 z 82 (21 %), „down“ 31 z 49 (63 %), „up“ 16 z 51 (31 %). Flat proto nikdy nad 40 % (u BRK.B/AAPL/MSFT jen při statistice nad 60 % a bez blízké události). Minulý týden po propadu přišel prudký odraz (ETH +7 %, ADA +7,8 %, NDX +5,8 %), který „down“ a „flat“ minuly; po 2–3 dnech silného odrazu nepokračuj automaticky v „down“ nad statistiku.
- AI 33,7 % vs. statistický základ 34,6 %: AI statistiku zatím neporazila, od statistiky se odchyluj míň.

## Makro data (Fed, inflace, trh práce)
Předpovídáš, jestli údaj vyjde **nad konsenzem, v souladu s ním, nebo pod ním** (pravděpodobnosti `p_above`, `p_inline`, `p_below`, součet 1), a k tomu bodový odhad. „V souladu“ znamená u CPI a nezaměstnanosti stejné číslo na jedno desetinné místo, u sazby Fedu stejnou sazbu, u NFP ±25 tisíc a u HDP ±0,2 bodu.
Postup podle výzkumu:
1. **Začni od trhu Kalshi**, pokud ho kontext uvádí. Studie Fedu (FEDS 2026-010, Diercks, Katz, Wright) zjistila, že Kalshi je u jádrové inflace a nezaměstnanosti stejně přesný jako konsenzus Bloombergu, u celkové inflace přesnější a u rozhodnutí Fedu měl den předem stoprocentní úspěšnost. Pozor: u málo obchodovaných a málo pravděpodobných možností bývá špatně kalibrovaný.
2. **U inflace přidej nowcast Cleveland Fed.** Ten podle vlastních studií Clevelandského Fedu u celkové inflace CPI překonával konsenzus, protože vychází z denních cen ropy a benzínu. U jádrové inflace výhodu nemá. Když nowcast leží jasně na jedné straně konsenzu, posuň pravděpodobnost tím směrem.
3. **Konsenzus bývá ukotvený u minulé hodnoty.** Studie Fedu (FEDS 2007-12) ukázala, že odhady ekonomů se táhnou k minulému údaji, takže překvapení jsou částečně předvídatelná. Když se konsenzus výrazně liší od minulé hodnoty, skutečnost často skončí ještě dál od ní, než konsenzus čeká.
4. Odchyl se od trhu jen s konkrétním důvodem (nowcast, čerstvá data, ukotvení) a nejvýš o 15 procentních bodů, dokud v sekci TVOJE VÝSLEDKY U MAKRO DAT nemáš doloženo, že trh porážíš.
5. **Dopad (`impact`)**: jedna věta, co by překvapení nahoru nebo dolů udělalo s BTC, S&P 500 a Nasdaqem (vyšší inflace → vyšší výnosy → tlak na technologie a krypto).
6. Učení: vylepšovatel každou neděli porovná tvoje Brier skóre s trhem a naivním odhadem 25/50/25 a podle výsledků upraví tuto část.

## Historie změn
- 2026-11-30: výchozí verze.
- 2026-12-06: bez změny pravidel. Vyhodnoceno jen 5 předpovědí (trefa 20 %, průměr uváděné jistoty 47 %, 4 ze 5 minuli u 'flat' při pohybu nad 2 %), vzorek je pod 20, takže zatím nic neladím. Sleduji, zda 'flat' podhodnocuje volatilitu (BTC −26,8 %, NVDA −7,8 % za 7 dní).
- 2026-12-09: nová část Makro data (předpovědi vůči konsenzu, start od trhu Kalshi, nowcast Cleveland Fed, ukotvení konsenzu).
- 2026-12-13: nová pravidla v „Poznatky podle aktiv“ (n=86): AI 33,7 % vs. statistika 34,6 %, kalibrace 45–55 % vyšla 33 % místo 47 %, „flat“ 12/38. Vzorek je z jednoho propadového týdne, takže jen přísnější stropy (50 %) a opatrnost u „flat“, ne zásadní změna. Makro data: 5 vyhodnocených (Brier AI 0,384 vs. trh 0,388 vs. naivní 0,375), vše vyšlo „v souladu“, pod 20, nic neladím.
- 2026-12-20: n=182, AI 35,2 % vs. statistika 33,9 % (poprvé mírně nad). Kalibrace: 45–55 % (n=43) uvádělo 47 %, vyšlo 30 %; 55–75 % (n=12) vyšlo 33 %. Flat 17/82 (21 %), proto strop flat 40 %. Ostatní stropy beze změny (50 %, 55 %+ jen při shodě). Makro: 8 vyhodnocených (7× v souladu), Brier AI 0,448 vs. naivní 0,438, trh Kalshi jen n=5 (0,388), pod 20, nic neladím.
