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
_(doplňuje vylepšovatel podle výsledků)_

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
