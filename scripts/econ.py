"""Forecasts of macro data releases (Fed decision, CPI, payrolls…) and how they turned out.

Inputs, all free and without keys:
- Forex Factory weekly calendar (consensus and previous value),
- Kalshi prediction markets: a full probability ladder for each release, and the settled result afterwards
  (Fed research FEDS 2026-010: Kalshi is as accurate as the Bloomberg consensus for core CPI and unemployment,
  better for headline CPI, and had a perfect record on the Fed decision the day before),
- Cleveland Fed inflation nowcast (beat consensus for headline CPI in its own studies).

Every forecast is scored against three benchmarks: the consensus, the market (Kalshi) and a naive prior.
Outcomes are classed relative to the consensus: above, in line, below.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
EVENT_PREDS_FILE = ROOT / "data" / "event_predictions.json"
EVENT_TRACK_FILE = ROOT / "docs" / "events-track.json"
FF_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
CLEVELAND = "https://www.clevelandfed.org/-/media/files/webcharts/inflationnowcasting/nowcast_{}.json"
UA = {"User-Agent": "Mozilla/5.0 (market-briefing)"}

# Forex Factory title → Kalshi series, the release's resolution step, the "in line" band around consensus
# (lo, hi: actual counts as in line when consensus-lo < actual <= consensus+hi), czech name, Cleveland series.
MAP = {
    "Federal Funds Rate":         {"series": "KXFED", "lo": 0.25, "hi": 0.0, "cz": "Fed: úroková sazba"},
    "CPI m/m":                    {"series": "KXCPI", "lo": 0.1, "hi": 0.0, "cz": "Inflace CPI m/m", "cle": ("month", "CPI Inflation")},
    "Core CPI m/m":               {"series": "KXCPICORE", "lo": 0.1, "hi": 0.0, "cz": "Jádrová inflace m/m", "cle": ("month", "Core CPI Inflation")},
    "CPI y/y":                    {"series": "KXCPIYOY", "lo": 0.1, "hi": 0.0, "cz": "Inflace CPI y/y", "cle": ("year", "CPI Inflation")},
    "Core CPI y/y":               {"series": "KXCPICOREYOY", "lo": 0.1, "hi": 0.0, "cz": "Jádrová inflace y/y", "cle": ("year", "Core CPI Inflation")},
    "Non-Farm Employment Change": {"series": "KXPAYROLLS", "lo": 25, "hi": 25, "cz": "Nová pracovní místa (NFP)"},
    "Unemployment Rate":          {"series": "KXU3", "lo": 0.1, "hi": 0.0, "cz": "Nezaměstnanost"},
    "Advance GDP q/q":            {"series": "KXGDP", "lo": 0.2, "hi": 0.2, "cz": "HDP (první odhad)"},
}
CZ_EXTRA = {"Core PCE Price Index m/m": "Jádrová inflace PCE", "Retail Sales m/m": "Maloobchodní tržby",
            "ISM Manufacturing PMI": "ISM průmysl", "ISM Services PMI": "ISM služby", "PPI m/m": "Výrobní ceny PPI",
            "Unemployment Claims": "Žádosti o podporu", "JOLTS Job Openings": "Volná místa JOLTS"}
NAIVE = {"above": 0.25, "inline": 0.5, "below": 0.25}


def _num(s) -> float | None:
    """'4.25%' → 4.25, '-0.1%' → -0.1, '50K' → 50, '1.2M' → 1200."""
    if s in (None, ""):
        return None
    m = re.match(r"^\s*(-?[\d.]+)\s*([KMB%]?)", str(s))
    if not m:
        return None
    v = float(m.group(1))
    return v * 1000 if m.group(2) == "M" else v


def _get(url, **kw):
    r = requests.get(url, headers=UA, timeout=25, **kw)
    r.raise_for_status()
    return r.json()


def event_id(e: dict) -> str:
    return e["date"][:10] + "-" + re.sub(r"[^a-z0-9]+", "-", e["title"].lower()).strip("-")


def fetch_calendar() -> list:
    try:
        rows = _get(FF_URL)
    except Exception as e:
        print(f"forex factory failed: {e}")
        return []
    out = []
    for r in rows:
        if r.get("country") != "USD" or r.get("impact") != "High":
            continue
        t = r["title"]
        if t.startswith(("FOMC Statement", "FOMC Economic Projections", "FOMC Press Conference")):
            continue  # the rate decision carries the forecast; the rest is commentary
        out.append({"id": event_id(r), "title": t, "cz": MAP.get(t, {}).get("cz") or CZ_EXTRA.get(t, t),
                    "time": r["date"], "consensus_raw": r.get("forecast", ""), "previous_raw": r.get("previous", ""),
                    "consensus": _num(r.get("forecast")), "previous": _num(r.get("previous"))})
    return out


def _ladder(markets: list) -> list:
    """[(strike, P(actual > strike))] sorted by strike, from Kalshi 'Above X' markets."""
    lad = []
    for m in markets:
        k = m.get("floor_strike")
        if k is None:
            continue
        bid, ask = float(m.get("yes_bid_dollars") or 0), float(m.get("yes_ask_dollars") or 0)
        p = (bid + ask) / 2 if ask > 0 else float(m.get("last_price_dollars") or 0)
        lad.append((float(k), p))
    lad.sort()
    # probabilities of "above higher strike" must not increase
    fixed, cur = [], 1.0
    for k, p in lad:
        cur = min(cur, p)
        fixed.append((k, round(cur, 4)))
    return fixed


def _gt(lad: list, x: float) -> float:
    """P(actual > x), linear between strikes."""
    if not lad:
        return float("nan")
    if x <= lad[0][0]:
        return lad[0][1] if abs(x - lad[0][0]) < 1e-9 else max(lad[0][1], 0.99)
    for (k0, p0), (k1, p1) in zip(lad, lad[1:]):
        if abs(x - k1) < 1e-9:
            return p1
        if k0 <= x < k1:
            return p0 + (p1 - p0) * (x - k0) / (k1 - k0)
    return lad[-1][1] if abs(x - lad[-1][0]) < 1e-9 else min(lad[-1][1], 0.01)


def _median(lad: list) -> float | None:
    for (k0, p0), (k1, p1) in zip(lad, lad[1:]):
        if p0 >= 0.5 >= p1 and p0 != p1:
            return round(k0 + (k1 - k0) * (p0 - 0.5) / (p0 - p1), 3)
    return None


def kalshi_event(series: str, when: str, status: str = "open") -> dict | None:
    """The Kalshi event of a series whose markets close within a day of the release."""
    try:
        evs = _get(f"{KALSHI}/events", params={"series_ticker": series, "status": status,
                                               "with_nested_markets": "true", "limit": 10}).get("events", [])
    except Exception as e:
        print(f"kalshi {series} failed: {e}")
        return None
    t = datetime.fromisoformat(when)
    for ev in evs:
        closes = [datetime.fromisoformat(m["close_time"].replace("Z", "+00:00")) for m in ev.get("markets", []) if m.get("close_time")]
        if closes and abs((min(closes) - t).total_seconds()) < 36 * 3600:
            return ev
    return None


def market_view(e: dict) -> dict | None:
    cfg = MAP.get(e["title"])
    if not cfg or e["consensus"] is None:
        return None
    ev = kalshi_event(cfg["series"], e["time"])
    if not ev:
        return None
    lad = _ladder(ev["markets"])
    c = e["consensus"]
    above = _gt(lad, c + cfg["hi"])
    below = 1 - _gt(lad, c - cfg["lo"])
    above, below = max(0.0, above), max(0.0, below)
    inline = max(0.0, 1 - above - below)
    return {"ticker": ev["event_ticker"], "above": round(above, 3), "inline": round(inline, 3), "below": round(below, 3),
            "median": _median(lad) if cfg["hi"] > 0 else None, "ladder": lad}


_CLE = {}


def cleveland(e: dict) -> float | None:
    cfg = MAP.get(e["title"], {}).get("cle")
    if not cfg:
        return None
    kind, name = cfg
    try:
        if kind not in _CLE:
            _CLE[kind] = _get(CLEVELAND.format(kind))
        t = datetime.fromisoformat(e["time"])
        ref = (t.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")  # CPI released in Dec is for Nov
        for block in reversed(_CLE[kind]):
            if block["chart"].get("subcaption") == ref:
                for ds in block["dataset"]:
                    if ds.get("seriesname") == name:
                        vals = [x.get("value") for x in ds["data"] if x.get("value") not in (None, "")]
                        return round(float(vals[-1]), 2) if vals else None
    except Exception as ex:
        print(f"cleveland nowcast failed: {ex}")
    return None


def classify(actual: float, consensus: float, title: str) -> str:
    cfg = MAP.get(title, {"lo": 0.0, "hi": 0.0})
    if actual > consensus + cfg["hi"] + 1e-9:
        return "above"
    if actual <= consensus - cfg["lo"] + 1e-9 and cfg["lo"] > 0 or (cfg["lo"] == 0 and actual < consensus - 1e-9):
        return "below"
    return "inline"


def kalshi_result(p: dict) -> str | None:
    """Outcome class from settled Kalshi markets, when the strikes around the consensus exist."""
    cfg, t = MAP.get(p["title"]), p.get("kalshi_ticker")
    if not cfg or not t or p.get("consensus") is None:
        return None
    try:
        ev = _get(f"{KALSHI}/events/{t}", params={"with_nested_markets": "true"})
    except Exception as e:
        print(f"kalshi result {t} failed: {e}")
        return None
    res = {float(m["floor_strike"]): m.get("result") for m in ev.get("markets", []) if m.get("floor_strike") is not None}
    c = p["consensus"]
    hi, lo = res.get(round(c + cfg["hi"], 4)), res.get(round(c - cfg["lo"], 4))
    if hi not in ("yes", "no") or lo not in ("yes", "no"):
        return None
    if hi == "yes":
        return "above"
    return "below" if lo == "no" else "inline"


def brier(probs: dict, outcome: str) -> float:
    return round(sum((probs.get(k, 0) - (1.0 if k == outcome else 0.0)) ** 2 for k in ("above", "inline", "below")), 4)


def resolve(preds: list, now: datetime, manual: dict | None = None) -> list:
    """Score predictions whose release time has passed. manual: {id: {"actual": x, "outcome": "above|inline|below"}}."""
    done = []
    for p in preds:
        if p.get("resolved") or datetime.fromisoformat(p["time"]) > now - timedelta(minutes=30):
            continue
        out, actual = None, None
        m = (manual or {}).get(p["id"])
        if m:
            actual = _num(m.get("actual"))
            out = m.get("outcome") or (classify(actual, p["consensus"], p["title"]) if actual is not None and p.get("consensus") is not None else None)
        if not out:
            out = kalshi_result(p)
        if out not in ("above", "inline", "below"):
            if datetime.fromisoformat(p["time"]) < now - timedelta(days=10):
                p["resolved"], p["outcome"] = True, None  # give up, never scored
            continue
        p.update(resolved=True, outcome=out, actual=actual if actual is not None else p.get("actual"),
                 ai_brier=brier(p["probs"], out), naive_brier=brier(NAIVE, out),
                 market_brier=brier(p["market"], out) if p.get("market") else None,
                 hit=max(p["probs"], key=p["probs"].get) == out)
        if actual is not None and p.get("forecast") is not None and p.get("consensus") is not None:
            p["ai_err"], p["cons_err"] = round(abs(p["forecast"] - actual), 4), round(abs(p["consensus"] - actual), 4)
        done.append(p)
    return done


def stats(preds: list) -> dict:
    r = [p for p in preds if p.get("resolved") and p.get("outcome")]
    if not r:
        return {"resolved": 0, "open": sum(1 for p in preds if not p.get("resolved"))}
    mk = [p for p in r if p.get("market_brier") is not None]
    er = [p for p in r if p.get("ai_err") is not None]
    outc = {k: sum(1 for p in r if p["outcome"] == k) for k in ("above", "inline", "below")}
    return {
        "resolved": len(r), "open": sum(1 for p in preds if not p.get("resolved")),
        "hit_rate": round(100 * sum(p["hit"] for p in r) / len(r)),
        "ai_brier": round(sum(p["ai_brier"] for p in r) / len(r), 3),
        "naive_brier": round(sum(p["naive_brier"] for p in r) / len(r), 3),
        "market_brier": round(sum(p["market_brier"] for p in mk) / len(mk), 3) if mk else None,
        "ai_brier_vs_market": round(sum(p["ai_brier"] for p in mk) / len(mk), 3) if mk else None,
        "n_market": len(mk),
        "beat_consensus": round(100 * sum(p["ai_err"] < p["cons_err"] for p in er) / len(er)) if er else None,
        "tie_consensus": round(100 * sum(p["ai_err"] == p["cons_err"] for p in er) / len(er)) if er else None,
        "outcomes": outc,
        "per_event": {t: {"n": len(xs), "hit": round(100 * sum(x["hit"] for x in xs) / len(xs)),
                          "above": sum(x["outcome"] == "above" for x in xs), "below": sum(x["outcome"] == "below" for x in xs)}
                      for t in sorted({p["title"] for p in r}) for xs in [[p for p in r if p["title"] == t]]},
    }


def fmt_stats(s: dict) -> str:
    if not s.get("resolved"):
        return f"Zatím nic vyhodnoceného ({s.get('open', 0)} čeká)."
    line = (f"Vyhodnoceno {s['resolved']}, trefa nejpravděpodobnějšího výsledku {s['hit_rate']} %. "
            f"Brier (3 možnosti, nižší = lepší): ty {s['ai_brier']}, naivní 25/50/25 {s['naive_brier']}")
    if s.get("market_brier") is not None:
        line += f", trh Kalshi {s['market_brier']} (ty na stejných {s['n_market']} událostech {s['ai_brier_vs_market']})"
    line += "."
    if s.get("beat_consensus") is not None:
        line += f" Tvůj bodový odhad byl blíž než konsenzus v {s['beat_consensus']} % případů (stejně v {s['tie_consensus']} %)."
    o = s["outcomes"]
    line += f" Výsledky vůči konsenzu: nad {o['above']}, v souladu {o['inline']}, pod {o['below']}."
    for t, v in s.get("per_event", {}).items():
        line += f"\n  {t}: {v['n']}× (nad {v['above']}, pod {v['below']}), tvoje trefa {v['hit']} %"
    return line


def collect(now: datetime) -> dict:
    """Calendar for the next 48 h enriched with market probabilities and nowcasts, plus scoring of past forecasts."""
    cal = fetch_calendar()
    upcoming = []
    for e in cal:
        t = datetime.fromisoformat(e["time"])
        if now - timedelta(minutes=5) <= t <= now + timedelta(hours=48):
            e["market"] = market_view(e)
            e["nowcast"] = cleveland(e)
            upcoming.append(e)
    preds = json.loads(EVENT_PREDS_FILE.read_text(encoding="utf-8")) if EVENT_PREDS_FILE.exists() else []
    scored = resolve(preds, now)
    EVENT_PREDS_FILE.write_text(json.dumps(preds, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    st = stats(preds)
    have = {p["id"] for p in preds}
    soon = [e for e in upcoming if datetime.fromisoformat(e["time"]) <= now + timedelta(hours=8) and e["id"] not in have]
    return {"upcoming": upcoming, "scored": scored, "stats": st, "unforecast_soon": [e["id"] for e in soon],
            "pending": [{"id": p["id"], "title": p["title"], "consensus": p.get("consensus")} for p in preds
                        if not p.get("resolved") and datetime.fromisoformat(p["time"]) < now]}


def _pct(x):
    return f"{x * 100:.0f} %"


def fmt_for_prompt(econ: dict, now: datetime) -> str:
    rows = []
    for e in econ.get("upcoming", []):
        t = datetime.fromisoformat(e["time"]).astimezone(timezone.utc)
        hrs = (t - now).total_seconds() / 3600
        line = (f"- id {e['id']} · {e['title']} ({e['cz']}) · {t:%d.%m. %H:%M} UTC (za {hrs:.0f} h) · "
                f"konsenzus {e['consensus_raw'] or '—'}, minule {e['previous_raw'] or '—'}")
        m = e.get("market")
        if m:
            line += (f"\n    trh Kalshi: nad konsenzem {_pct(m['above'])}, v souladu {_pct(m['inline'])}, pod {_pct(m['below'])}"
                     f"{', medián ' + str(m['median']) if m.get('median') is not None else ''}")
        if e.get("nowcast") is not None:
            line += f"\n    nowcast Cleveland Fed: {e['nowcast']}"
        rows.append(line)
    out = "\n".join(rows) or "žádné důležité americké údaje v příštích 48 h"
    if econ.get("scored"):
        out += "\nPRÁVĚ VYHODNOCENO: " + "; ".join(
            f"{p['title']} {({'above': 'nad', 'inline': 'v souladu s', 'below': 'pod'})[p['outcome']]} konsenzem"
            f" (čekal jsi nad/souhlas/pod {_pct(p['probs']['above'])}/{_pct(p['probs']['inline'])}/{_pct(p['probs']['below'])})"
            for p in econ["scored"])
    if econ.get("pending"):
        out += "\nČEKÁ NA SKUTEČNOU HODNOTU (doplň do event_results, když ji znáš z web search): " + "; ".join(
            f"{p['id']} (konsenzus {p['consensus']})" for p in econ["pending"])
    return out


def record(forecasts: list, econ: dict, created: str) -> int:
    """Store the routine's event forecasts with the market and consensus at that moment. Never overwrite after release."""
    preds = json.loads(EVENT_PREDS_FILE.read_text(encoding="utf-8")) if EVENT_PREDS_FILE.exists() else []
    by_id = {e["id"]: e for e in econ.get("upcoming", [])}
    n = 0
    for f in forecasts:
        e = by_id.get(f.get("id"))
        if not e:
            continue
        probs = {k: float(f.get(f"p_{k}", 0)) for k in ("above", "inline", "below")}
        s = sum(probs.values())
        if s <= 0:
            continue
        probs = {k: round(v / s, 3) for k, v in probs.items()}
        preds = [p for p in preds if p["id"] != e["id"] or p.get("resolved")]
        if any(p["id"] == e["id"] for p in preds):
            continue
        m = e.get("market")
        preds.append({"id": e["id"], "title": e["title"], "cz": e["cz"], "time": e["time"], "created": created,
                      "consensus": e["consensus"], "consensus_raw": e["consensus_raw"], "previous": e["previous"],
                      "forecast": _num(f.get("forecast")), "probs": probs,
                      "market": {k: m[k] for k in ("above", "inline", "below")} if m else None,
                      "market_median": m.get("median") if m else None, "kalshi_ticker": m.get("ticker") if m else None,
                      "nowcast": e.get("nowcast"), "reasoning": f.get("reasoning", ""), "impact": f.get("impact", ""),
                      "resolved": False})
        n += 1
    EVENT_PREDS_FILE.write_text(json.dumps(preds, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return n


def save_track(now: datetime) -> dict:
    preds = json.loads(EVENT_PREDS_FILE.read_text(encoding="utf-8")) if EVENT_PREDS_FILE.exists() else []
    st = stats(preds)
    keep = ("id", "title", "cz", "time", "consensus_raw", "forecast", "probs", "market", "nowcast", "reasoning",
            "impact", "resolved", "outcome", "actual", "hit")
    EVENT_TRACK_FILE.write_text(json.dumps({"updated": now.isoformat(timespec="minutes"), "stats": st,
                                            "recent": [{k: p.get(k) for k in keep} for p in sorted(preds, key=lambda p: p["time"], reverse=True)[:40]]},
                                           ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return st
