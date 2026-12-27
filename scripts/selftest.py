"""Offline self-test: no network, no email. Run before pushing any code change:
    python scripts/selftest.py
Checks that the script imports, an email of every type renders from the current data,
an analysis validates, crossed price levels roll forward and the statistics compute."""
import json
import shutil
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import briefing as b  # noqa: E402
from learning import base_rates, brier3, features, forecast_probs, learning_stats  # noqa: E402

ok = True


def check(name, cond, detail=""):
    global ok
    print(("OK   " if cond else "FAIL ") + name + (f" — {detail}" if detail and not cond else ""))
    ok &= bool(cond)


ctx = b.load_json(b.CONTEXT_FILE, None)
an = b.load_json(b.ANALYSIS_FILE, None)
check("data/context.json a data/analysis.json existují", ctx and an)
if ctx and an:
    check("analysis.json je platná", not b.validate_analysis(an, an.get("slot", "morning")), b.validate_analysis(an, an.get("slot", "morning")))
    ctx["live_check"] = {"asof": "00:00", "collected": "00:00", "prices": {}, "moves": []}
    stats = b.track_stats(b.load_json(b.PREDICTIONS_FILE, []))
    html = b.build_email("breaking", {**an, "points": []}, ctx, stats)
    check("breaking email bez bodů se vykreslí (záloha na headline)", len(html) > 500)
    nr = {**an, "forecasts": [{k: v for k, v in f.items() if k not in ("range_low_pct", "range_high_pct")} for f in an.get("forecasts", [])]}
    check("email se vykreslí i u předpovědi bez rozpětí", len(b.build_email("summary", nr, ctx, stats)) > 500)
    for kind in ("daily", "summary", "breaking"):
        try:
            html = b.build_email(kind, an, ctx, stats)
            check(f"email {kind} se vykreslí", len(html) > 500)
        except Exception as e:
            check(f"email {kind} se vykreslí", False, repr(e))

# Improvement proposal box in the morning email
if ctx and an:
    fake = {"id": "2099-01-01-test", "date": ctx["date"], "title": "Test", "what": "x", "status": "open",
            "variants": [{"key": k, "label": k, "desc": "d", "preview": f"lab/t/{k}.html", "branch": f"claude/variant-t-{k}"} for k in ("a", "b")]}
    real_open = b.open_proposals
    b.open_proposals = lambda today: [fake]
    try:
        h = b.build_email("daily", an, ctx, b.track_stats([]))
        check("návrh vylepšení se ukáže v ranním emailu", "Vyber vylepšení" in h and "Volba%202099-01-01-test%3A%20a" in h)
        check("horká novinka je bez návrhu", "Vyber vylepšení" not in b.build_email("breaking", an, ctx, b.track_stats([])))
    except Exception as e:
        check("návrh vylepšení se ukáže v ranním emailu", False, repr(e))
    b.open_proposals = real_open
try:
    lab = json.loads((b.ROOT / "docs" / "lab" / "proposals.json").read_text(encoding="utf-8"))
    check("docs/lab/proposals.json má platný formát", all({"id", "date", "title", "status", "variants"} <= set(p) for p in lab["proposals"]))
except Exception as e:
    check("docs/lab/proposals.json má platný formát", False, repr(e))

# Macro release forecasts: probabilities from a Kalshi ladder, recording, scoring
import econ  # noqa: E402
lad = econ._ladder([{"floor_strike": k, "yes_bid_dollars": p, "yes_ask_dollars": p} for k, p in
                    [(-0.3, .93), (-0.2, .71), (-0.1, .22), (0.0, .03), (0.1, .01)]])
check("pravděpodobnost z trhu Kalshi", abs(econ._gt(lad, -0.1) - 0.22) < 1e-6 and abs(econ._gt(lad, -0.2) - 0.71) < 1e-6)
check("zařazení výsledku vůči konsenzu", econ.classify(-0.2, -0.1, "CPI m/m") == "below" and econ.classify(0.0, -0.1, "CPI m/m") == "above"
      and econ.classify(-0.1, -0.1, "CPI m/m") == "inline" and econ.classify(4.5, 4.25, "Federal Funds Rate") == "above")
tmp2 = Path(tempfile.mkdtemp())
orig_e = econ.EVENT_PREDS_FILE
econ.EVENT_PREDS_FILE = tmp2 / "ep.json"
ev = {"id": "2026-01-01-cpi-m-m", "title": "CPI m/m", "cz": "Inflace", "time": "2026-01-01T08:30:00-05:00", "consensus": -0.1,
      "consensus_raw": "-0.1%", "previous": 0.4, "market": {"above": .22, "inline": .49, "below": .29, "median": None, "ticker": None}, "nowcast": -0.06}
n = econ.record([{"id": ev["id"], "forecast": "-0.1", "p_above": .3, "p_inline": .45, "p_below": .25, "reasoning": "x"}],
                {"upcoming": [ev]}, "2026-01-01")
preds_t = json.loads(econ.EVENT_PREDS_FILE.read_text())
from datetime import datetime as _dt, timezone as _tz  # noqa: E402
done = econ.resolve(preds_t, _dt(2026, 1, 2, tzinfo=_tz.utc), {ev["id"]: {"actual": "0.1"}})
st_e = econ.stats(preds_t)
check("předpověď makro dat se uloží a vyhodnotí", n == 1 and len(done) == 1 and preds_t[0]["outcome"] == "above"
      and st_e["resolved"] == 1 and st_e["market_brier"] is not None, str(st_e))
econ.EVENT_PREDS_FILE = orig_e
shutil.rmtree(tmp2)
if ctx and an:
    an2 = dict(an, event_forecasts=[{"id": ev["id"], "forecast": "-0.1", "p_above": .3, "p_inline": .45, "p_below": .25, "reasoning": "x", "impact": "y"}])
    ctx2 = dict(ctx, econ={"upcoming": [ev], "stats": st_e})
    check("makro data v ranním emailu", "Makro data" in b.build_email("daily", an2, ctx2, b.track_stats([])))
    check("analýza s makro daty je platná", not b.validate_analysis(an2, an2.get("slot", "morning")))

# Price levels roll forward after being crossed
tmp = Path(tempfile.mkdtemp())
orig = b.ALERTS_FILE
b.ALERTS_FILE = tmp / "alerts.json"
b.save_json(b.ALERTS_FILE, {"alerts": [{"id": "btc-55k", "asset": "BTC", "dir": "below", "price": 55000, "note": "x"},
                                       {"id": "nvda-200", "asset": "NVDA", "dir": "above", "price": 200, "note": "y"}]})
ch = b.roll_alerts({"BTC": {"price": 51817.0}, "NVDA": {"price": 150.0}}, date(2026, 12, 4))
cfg = b.load_json(b.ALERTS_FILE, {})
levels = {(a["asset"], a["dir"], a["price"]) for a in cfg["alerts"]}
check("překročená hladina se posune", ("BTC", "below", 50000) in levels and ("BTC", "above", 55000) in levels, str(levels))
check("nepřekročená hladina zůstane", ("NVDA", "above", 200) in levels)
check("překročená hladina jde do historie", cfg["hit"][0]["id"] == "btc-55k" and len(ch) == 1)
check("druhé spuštění nic nemění", b.roll_alerts({"BTC": {"price": 51817.0}, "NVDA": {"price": 150.0}}, date(2026, 12, 4)) == [])
b.ALERTS_FILE = orig
shutil.rmtree(tmp)
real = b.load_json(b.ALERTS_FILE, {"alerts": []})
check("docs/alerts.json má platný formát", all({"id", "asset", "dir", "price"} <= set(a) and a["asset"] in b.BY_SYM
                                               and a["dir"] in ("below", "above") for a in real["alerts"]))

# Statistics on a synthetic series
rng = np.random.default_rng(1)
s = pd.Series(100 * np.exp(np.cumsum(rng.normal(0, 0.02, 800))))
check("trend a statistický základ", "rsi" in features(s) and "baseline" in base_rates(s, 7))
check("vyhodnocení učení", isinstance(learning_stats(b.load_json(b.PREDICTIONS_FILE, [])), dict))
br = base_rates(s, 7)
check("pravděpodobnosti statistiky dávají 1", abs(br["up"] + br["flat"] + br["down"] - 1) < 0.005 and br["low"] < 0 < br["high"])
base = {"up": .3, "flat": .4, "down": .3}
fp = forecast_probs({"p_up": .9, "p_flat": .05, "p_down": .05}, base)
check("AI se odchýlí nejvýš o 10 bodů a součet je 1", fp["up"] <= .45 and abs(sum(fp.values()) - 1) < 0.005, str(fp))
fp = forecast_probs({"direction": "up", "probability": .35}, base)
check("starý formát předpovědi se převede", abs(fp["up"] - .35) < .001 and abs(sum(fp.values()) - 1) < 0.005, str(fp))
check("Brier skóre tří možností", brier3({"up": 1, "flat": 0, "down": 0}, "up") == 0 and brier3({"up": 1, "flat": 0, "down": 0}, "down") == 2)

# Missing newest close (2026-12-23), missed morning run, limit of hot-news emails
idx = pd.DatetimeIndex(["2026-12-18", "2026-12-21"])
pc = b.put_close(pd.Series([10.0, 11.0], index=idx), date(2026, 12, 22), 9.0)
check("chybějící uzávěrka se doplní", len(pc) == 3 and pc.iloc[-1] == 9.0)
check("dnešní uzávěrka se přepíše, starší ne", b.put_close(pc, date(2026, 12, 22), 9.5).iloc[-1] == 9.5 and len(b.put_close(pc, date(2026, 12, 21), 5)) == 3)
ts = pd.Timestamp("2026-12-22 16:00", tz="America/New_York")
check("den kotace z obou formátů času", {b.quote_day({"regularMarketTime": x, "exchangeTimezoneName": "America/New_York"})
                                         for x in (int(ts.timestamp()), ts, ts.tz_convert("UTC"))} == {date(2026, 12, 22)})
b.SERIES["_T"] = pc
check("vyhodnocení bere uzávěrku před termínem", b.close_before("_T", date(2026, 12, 22)) == 11.0)
b.ALERTS_FILE = Path(tempfile.mkdtemp()) / "alerts.json"
b.save_json(b.ALERTS_FILE, {"alerts": [{"id": "eth-above-1500", "asset": "ETH", "dir": "above", "price": 1500, "note": "x"}]})
px, st = {"ETH": {"price": 1510.0, "d1": 0.5, "date": "2026-12-23"}}, {"alerted": []}
t1 = b.hard_triggers(px, [], date(2026, 12, 23), st)
st["alerted"] = [t["key"] for t in t1]
b.save_json(b.ALERTS_FILE, {"alerts": [{"id": "eth-below-1500", "asset": "ETH", "dir": "below", "price": 1500, "note": "x"}]})
px["ETH"]["price"] = 1490.0
check("stejná hladina se hlásí jednou denně", len(t1) == 1 and not b.hard_triggers(px, [], date(2026, 12, 23), st)
      and len(b.hard_triggers(px, [], date(2026, 12, 24), st)) == 1)
b.ALERTS_FILE = orig
import routine  # noqa: E402
at = lambda h: _dt(2026, 12, 22, h, 25, tzinfo=_tz.utc)  # noqa: E731
done = {"published_keys": ["2026-12-22-morning"]}
check("zmeškané ráno se dožene", b.current_slot(at(11), {"published_keys": []}) == "morning" and b.current_slot(at(11), done) == "intraday-11"
      and b.current_slot(at(17), {"published_keys": []}) == "intraday-17")
check("routine a sběr dat určí stejný běh", all(routine.plan(at(h), st)[0] == b.current_slot(at(h), st) for h in range(24) for st in (done, {"published_keys": []})))
check("před 7:15 se nepíše", routine.plan(at(5), {})[1] is not None and routine.plan(at(6), {})[1] is None)
sent = {"sent_log": [{"date": "2026-12-22", "kind": "breaking"}] * 3}
check("limit horkých novinek", not b.breaking_allowed(sent, date(2026, 12, 22), [{"key": "ADA:x", "asset": "ADA"}])
      and b.breaking_allowed(sent, date(2026, 12, 22), [{"key": "BTC:x", "asset": "BTC"}]))
for f in ("events.json", "alerts.json", "prices.json", "track.json", "events-track.json"):
    try:
        json.loads((b.ROOT / "docs" / f).read_text(encoding="utf-8"))
        check(f"docs/{f} je platný JSON", True)
    except Exception as e:
        check(f"docs/{f} je platný JSON", False, repr(e))

print("\nVŠE V POŘÁDKU" if ok else "\nNĚCO SELHALO, neposílej to na main")
sys.exit(0 if ok else 1)
