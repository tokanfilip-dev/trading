# Strategie předpovědí

Živý dokument. Ranní tým se podle něj řídí a nedělní vylepšovatel ho podle výsledků sám upravuje. Každou změnu zapíše do historie dole i s důvodem a čísly.

## Základní postup
- Předpověď jsou **tři pravděpodobnosti**: růst nad 2 %, pohyb do ±2 %, pokles pod −2 % za 7 dní. Jejich součet je 1.
- **Začni přesně na číslech ze sekce TREND A STATISTIKA.** Počítají se z 10 let dat a ze současné rozkolísanosti aktiva. Na zhruba 10 000 zpětných předpovědích měl tenhle výpočet Brier skóre 0,633. Dřívější statistika podle trendu, momenta a RSI měla 0,645, tedy hůř než obyčejný dlouhodobý průměr (0,639).
- **Trend, momentum a RSI samy o sobě nejsou důvod k odchylce.** Právě to zpětný test vyvrátil.
- Odchyl se jen s konkrétním důvodem, který v minulých cenách není: čerstvá zpráva, výsledky nebo rozhodnutí v příštích 7 dnech, extrémní páka či likvidace. Důvod napiš do `reasoning`.

## O kolik se odchýlit
- Běžný důvod: do 3–5 procentních bodů. Silný a ověřený: do 10. Víc skript nepustí (`AI_MAX_SHIFT` v `scripts/learning.py`).
- Blížící se událost většinou zvyšuje šanci na velký pohyb **oběma** směry: uber z „do ±2 %“ a přidej na obě strany.
- Bez důvodu nech čísla statistiky. Je to poctivá předpověď, ne chyba.
- Směr na týden je skoro nepředvídatelný: i nejlepší model ve zpětném testu trefil nejpravděpodobnější možnost jen ve 43–44 % případů. Hodnota je v dobře odhadnutých šancích a rozpětí.

## Jak se učíme
- Měřítkem je **Brier skóre přes všechny tři možnosti** proti samotné statistice na stejných předpovědích (náhoda 0,667, nižší je lepší), pak kalibrace.
- Předpovědi ze sousedních dnů se překrývají a aktiva se hýbou spolu. 16 aktiv denně tedy **není** 16 nezávislých pokusů. Pravidla neměň podle méně než 40 různých dnů a nikdy podle jednoho propadu nebo odrazu.
- Limit odchylky smí vylepšovatel zvednout (o 0,05), až AI statistiku porazí na aspoň 60 dnech. Když je po 60 dnech horší, ať ho o 0,05 sníží.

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
- 2026-12-23: nový model statistiky a tři pravděpodobnosti místo jedné. Zrušené stropy a poučky (např. „flat nikdy nad 40 %“), protože vznikly z 16 překrývajících se dnů jednoho propadu a odrazu. Opravené vstupní ceny u 26 předpovědí, které vycházely ze starých uzávěrek akcií, a výsledek u 5 z nich.
- 2026-12-27: bez změny pravidel. Jen 20 různých dnů (pod 40), AI Brier 0,673 vs. statistika 0,689 (náhoda 0,667), rozdíl v mezích šumu. Žádné otevřené připomínky (issues).
