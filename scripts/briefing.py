#!/usr/bin/env python3
"""Market briefing: a daily check that emails only when something matters, plus a Monday weekly overview.

Usage: python scripts/briefing.py [--mode auto|daily|weekly] [--force] [--dry-run]
"""
from __future__ import annotations

import argparse
import html
import json
import os
import smtplib
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote_plus

import requests
import yfinance as yf

ROOT = Path(__file__).resolve().parent.parent
EVENTS_FILE = ROOT / "docs" / "events.json"
LATEST_FILE = ROOT / "docs" / "latest.json"
TRACK_FILE = ROOT / "docs" / "track.json"
PREDICTIONS_FILE = ROOT / "data" / "predictions.json"
STATE_FILE = ROOT / "data" / "state.json"

DERIVS_FILE = ROOT / "docs" / "derivs.json"
HISTORY_FILE = ROOT / "docs" / "history.json"
ALERTS_FILE = ROOT / "docs" / "alerts.json"
PRICES_FILE = ROOT / "docs" / "prices.json"
CONTEXT_FILE = ROOT / "data" / "context.json"
ANALYSIS_FILE = ROOT / "data" / "analysis.json"
EMAIL_PREVIEW_FILE = ROOT / "docs" / "email-preview.html"

MODEL = os.environ.get("CLAUDE_MODEL") or "claude-opus-5-5"
DASHBOARD_URL = os.environ.get("DASHBOARD_URL", "")
EMAIL_ENABLED = os.environ.get("EMAIL_ENABLED", "").lower() in ("1", "true", "yes")

ASSETS = [
    # sym, yfinance ticker, name, kind, alert threshold (% daily move)
    {"sym": "AAPL",  "yf": "AAPL",    "name": "Apple",              "kind": "stock",  "th": 4},
    {"sym": "NVDA",  "yf": "NVDA",    "name": "NVIDIA",             "kind": "stock",  "th": 4},
    {"sym": "MSFT",  "yf": "MSFT",    "name": "Microsoft",          "kind": "stock",  "th": 4},
    {"sym": "GOOGL", "yf": "GOOGL",   "name": "Alphabet",           "kind": "stock",  "th": 4},
    {"sym": "AMZN",  "yf": "AMZN",    "name": "Amazon",             "kind": "stock",  "th": 4},
    {"sym": "TSM",   "yf": "TSM",     "name": "TSMC",               "kind": "stock",  "th": 4},
    {"sym": "AVGO",  "yf": "AVGO",    "name": "Broadcom",           "kind": "stock",  "th": 4},
    {"sym": "META",  "yf": "META",    "name": "Meta",               "kind": "stock",  "th": 4},
    {"sym": "TSLA",  "yf": "TSLA",    "name": "Tesla",              "kind": "stock",  "th": 5},
    {"sym": "BRK.B", "yf": "BRK-B",   "name": "Berkshire Hathaway", "kind": "stock",  "th": 3},
    {"sym": "BTC",   "yf": "BTC-USD", "name": "Bitcoin",            "kind": "crypto", "th": 5},
    {"sym": "ETH",   "yf": "ETH-USD", "name": "Ethereum",           "kind": "crypto", "th": 6},
    {"sym": "SOL",   "yf": "SOL-USD", "name": "Solana",             "kind": "crypto", "th": 8},
    {"sym": "ADA",   "yf": "ADA-USD", "name": "Cardano",            "kind": "crypto", "th": 8},
]
BY_SYM = {a["sym"]: a for a in ASSETS}
NEWS_QUERIES = {
    # group label: (Google News query, how many, time window)
    "AI čipy (NVDA, TSM, AVGO)": ("Nvidia OR TSMC OR Broadcom stock", 8, "1d"),
    "Big tech (AAPL, MSFT, GOOGL, META)": ("Apple OR Microsoft OR Alphabet OR Meta stock", 8, "1d"),
    "AMZN, TSLA, BRK.B": ("Amazon OR Tesla OR \"Berkshire Hathaway\" stock", 8, "1d"),
    "Krypto": ("bitcoin OR ethereum OR solana OR cardano", 8, "1d"),
    "Makro": ("\"Federal Reserve\" OR inflation OR \"jobs report\" markets", 6, "1d"),
    "Bitcoin a kvantové počítače": ("bitcoin quantum", 4, "3d"),
}
YAHOO_RSS = ("https://feeds.finance.yahoo.com/rss/2.0/headline?s="
             + ",".join(a["yf"] for a in ASSETS if a["kind"] == "stock") + "&region=US&lang=en-US")
CRYPTO_RSS = ["https://www.coindesk.com/arc/outboundfeeds/rss/", "https://cointelegraph.com/rss"]

FLAT_BAND = 2.0  # % move within which a forecast counts as "flat"
HORIZON_DAYS = 7
LAST_HALVING = datetime(2024, 4, 20, 0, 9, 27, tzinfo=timezone.utc)
LAST_HALVING_HEIGHT, NEXT_HALVING_HEIGHT = 840_000, 1_050_000
NEXT_HALVING = (LAST_HALVING + timedelta(minutes=210_000 * 10)).date()  # refined from live block height in main()


def halving_estimate():
    """Next halving date from the live block height and the average block time since the last halving."""
    try:
        height = int(requests.get("https://mempool.space/api/blocks/tip/height", timeout=10).text)
    except Exception as e:
        print(f"mempool.space failed, using 10-min estimate: {e}")
        return NEXT_HALVING, None
    now = datetime.now(timezone.utc)
    avg = (now - LAST_HALVING) / (height - LAST_HALVING_HEIGHT)
    return (now + avg * (NEXT_HALVING_HEIGHT - height)).date(), height

UA = {"User-Agent": "Mozilla/5.0 (compatible; market-briefing/1.0)"}


# ── Storage ────────────────────────────────────────────────────────────────
def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ── Market data ────────────────────────────────────────────────────────────
def fetch_prices() -> dict:
    df = yf.download([a["yf"] for a in ASSETS], period="3mo", interval="1d",
                     progress=False, auto_adjust=False, threads=False)["Close"]
    out = {}
    for a in ASSETS:
        s = df[a["yf"]].dropna() if a["yf"] in df else []
        if len(s) < 6:
            try:
                s = yf.Ticker(a["yf"]).history(period="3mo", interval="1d", auto_adjust=False)["Close"].dropna()
            except Exception as e:
                print(f"price retry failed {a['sym']}: {e}")
                continue
        if len(s) < 6:
            continue
        last, prev = float(s.iloc[-1]), float(s.iloc[-2])
        out[a["sym"]] = {
            "price": last,
            "d1": (last / prev - 1) * 100,
            "d5": (last / float(s.iloc[-6]) - 1) * 100,
            "vs50": (last / float(s.tail(50).mean()) - 1) * 100,
            "date": str(s.index[-1].date()),
        }
    return out


def fetch_fear_greed():
    try:
        d = requests.get("https://api.alternative.me/fng/?limit=1", timeout=10).json()["data"][0]
        return {"value": int(d["value"]), "label": d["value_classification"]}
    except Exception as e:
        print(f"fear&greed failed: {e}")
        return None


def _rss(url: str, limit: int, max_age_h: int) -> list:
    root = None
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=15, headers=UA)
            if r.status_code == 429:
                time.sleep(15 * (attempt + 1))
                continue
            r.raise_for_status()
            root = ET.fromstring(r.content)
            break
        except Exception as e:
            print(f"rss failed {url[:60]}: {e}")
            return []
    if root is None:
        print(f"rss rate-limited {url[:60]}")
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age_h)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        pub = it.findtext("pubDate")
        try:
            when = parsedate_to_datetime(pub) if pub else None
        except (TypeError, ValueError):
            when = None
        if when and when.tzinfo and when < cutoff:
            continue
        src = it.find("source")
        items.append({"title": title, "source": src.text if src is not None else "", "link": it.findtext("link") or ""})
        if len(items) >= limit:
            break
    return items


def google_news(query: str, limit: int = 5, window: str = "1d") -> list:
    url = f"https://news.google.com/rss/search?q={quote_plus(query + ' when:' + window)}&hl=en-US&gl=US&ceid=US:en"
    return _rss(url, limit, int(window[:-1]) * 24 + 12)


def fetch_news() -> dict:
    news, seen = {}, set()

    def add(key, items):
        for it in items:
            k = it["title"].lower()[:80]
            if k and k not in seen:
                seen.add(k)
                news.setdefault(key, []).append(it)

    add("Akcie (Yahoo Finance)", _rss(YAHOO_RSS, 20, 30))
    for label, (q, n, window) in NEWS_QUERIES.items():
        time.sleep(3)
        add(label, google_news(q, n, window))
    for url in CRYPTO_RSS:
        add("Krypto", _rss(url, 8, 30))
    return news


# ── BTC derivatives: leverage and liquidations ─────────────────────────────
def _get(url: str, **kw):
    r = requests.get(url, timeout=15, headers=UA, **kw)
    r.raise_for_status()
    return r.json()


def okx_liquidations_24h() -> dict:
    """Filled BTC-USDT perpetual liquidations on OKX over the last 24 h, in USD (contract = 0.01 BTC)."""
    since = (time.time() - 86400) * 1000
    longs = shorts = 0.0
    biggest = None
    hourly = {}
    after = None
    for _ in range(40):
        url = "https://www.okx.com/api/v5/public/liquidation-orders?instType=SWAP&uly=BTC-USDT&state=filled&limit=100"
        rows = _get(url + (f"&after={after}" if after else ""))["data"]
        details = rows[0]["details"] if rows else []
        if not details:
            break
        for d in details:
            ts = int(d["ts"])
            if ts < since:
                break
            usd = float(d["sz"]) * 0.01 * float(d["bkPx"])
            hour = int(ts // 3_600_000)
            h = hourly.setdefault(hour, [0.0, 0.0])
            if d["posSide"] == "long":
                longs += usd
                h[0] += usd
            else:
                shorts += usd
                h[1] += usd
            if not biggest or usd > biggest["usd"]:
                biggest = {"usd": round(usd), "side": d["posSide"], "price": float(d["bkPx"])}
        else:
            after = details[-1]["ts"]
            continue
        break
    return {"long_usd": round(longs), "short_usd": round(shorts), "biggest": biggest,
            "hourly": [[h * 3600, round(v[0]), round(v[1])] for h, v in sorted(hourly.items())]}


def fetch_derivs() -> dict:
    out = {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes")}
    try:
        out["okx_liq"] = okx_liquidations_24h()
    except Exception as e:
        print(f"okx liquidations failed: {e}")
    try:
        f = _get("https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP")["data"][0]
        out["okx_funding"] = float(f["fundingRate"])
        oi = _get("https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId=BTC-USDT-SWAP")["data"][0]
        out["okx_oi_usd"] = float(oi["oiUsd"])
        ls = _get("https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy=BTC&period=1H")["data"]
        out["okx_long_short"] = {"now": float(ls[0][1]), "day_ago": float(ls[min(24, len(ls) - 1)][1])}
    except Exception as e:
        print(f"okx stats failed: {e}")
    try:
        meta, ctxs = requests.post("https://api.hyperliquid.xyz/info", json={"type": "metaAndAssetCtxs"}, timeout=15).json()
        i = next(i for i, u in enumerate(meta["universe"]) if u["name"] == "BTC")
        c = ctxs[i]
        out["hl_funding_1h"] = float(c["funding"])
        out["hl_oi_usd"] = float(c["openInterest"]) * float(c["markPx"])
    except Exception as e:
        print(f"hyperliquid failed: {e}")
    return out


def fmt_derivs_for_prompt(d: dict) -> str:
    lines = []
    liq = d.get("okx_liq")
    if liq:
        lines.append(f"Likvidace BTC na OKX za 24 h: longy ${liq['long_usd']/1e6:.1f} M, shorty ${liq['short_usd']/1e6:.1f} M"
                     + (f", největší {liq['biggest']['side']} ${liq['biggest']['usd']/1e6:.2f} M při {liq['biggest']['price']:,.0f}" if liq.get("biggest") else "")
                     + " (OKX je jen část trhu, poměr je ale vypovídající)")
    if "okx_funding" in d:
        lines.append(f"Funding OKX (8 h): {d['okx_funding']*100:+.4f} % (ročně {d['okx_funding']*3*365*100:+.1f} %)")
    if "hl_funding_1h" in d:
        lines.append(f"Funding Hyperliquid (1 h): {d['hl_funding_1h']*100:+.5f} % (ročně {d['hl_funding_1h']*24*365*100:+.1f} %)")
    if "okx_long_short" in d:
        ls = d["okx_long_short"]
        lines.append(f"Poměr účtů long/short OKX: {ls['now']:.2f} (před 24 h {ls['day_ago']:.2f})")
    oi = sum(d.get(k, 0) for k in ("okx_oi_usd", "hl_oi_usd"))
    if oi:
        lines.append(f"Open interest BTC perp (OKX + Hyperliquid): ${oi/1e9:.2f} mld.")
    return "\n".join(lines) or "nedostupné"


# ── Events ─────────────────────────────────────────────────────────────────
def last_friday(y: int, m: int) -> date:
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    while d.weekday() != 4:
        d -= timedelta(days=1)
    return d


def all_events(today: date) -> list:
    evs = list(load_json(EVENTS_FILE, {"events": []})["events"])
    for back, title, hi in [(30, "Měsíc do Bitcoin halvingu", False), (7, "Týden do Bitcoin halvingu", True),
                            (0, "Bitcoin halving: odměna 3,125 → 1,5625 BTC", True)]:
        evs.append({"id": f"halving-{back}", "d": str(NEXT_HALVING - timedelta(days=back)), "a": "BTC",
                    "cat": "btc", "t": title, "n": "Odhad z aktuální výšky bloku a průměrné doby bloku.", "ok": False, "hi": hi})
    for i in range(4):
        y, m = today.year + (today.month - 1 + i) // 12, (today.month - 1 + i) % 12 + 1
        if m % 3 == 0:
            d = last_friday(y, m)
            evs.append({"id": f"btc-qexp-{d}", "d": str(d), "a": "BTC", "cat": "btc",
                        "t": "Čtvrtletní expirace BTC opcí a futures", "n": "Deribit 9:00 SEČ, CME 16:00 SEČ.",
                        "ok": True, "hi": True})
    return evs


def days_until(ev: dict, today: date) -> int:
    return (date.fromisoformat(ev["d"]) - today).days


def events_window(evs: list, today: date, start: int, end: int) -> list:
    out = [e for e in evs if start <= days_until(e, today) <= end]
    return sorted(out, key=lambda e: e["d"])


# ── Forecast scoring ───────────────────────────────────────────────────────
def resolve_predictions(preds: list, prices: dict, today: date) -> list:
    resolved_now = []
    for p in preds:
        if p.get("resolved") or date.fromisoformat(p["due"]) > today:
            continue
        cur = prices.get(p["asset"])
        if not cur:
            continue
        change = (cur["price"] / p["price_at"] - 1) * 100
        actual = "flat" if abs(change) < FLAT_BAND else ("up" if change > 0 else "down")
        hit = actual == p["direction"]
        p.update(resolved=True, price_end=cur["price"], change=round(change, 2), actual=actual, hit=hit,
                 brier=round((p["probability"] - (1 if hit else 0)) ** 2, 4))
        resolved_now.append(p)
    return resolved_now


def track_stats(preds: list) -> dict:
    done = [p for p in preds if p.get("resolved")]
    if not done:
        return {"resolved": 0, "open": len(preds)}
    hits = sum(1 for p in done if p["hit"])
    per_asset = {}
    for p in done:
        a = per_asset.setdefault(p["asset"], {"n": 0, "hits": 0, "brier_sum": 0.0})
        a["n"] += 1
        a["hits"] += p["hit"]
        a["brier_sum"] += p["brier"]
    return {
        "resolved": len(done),
        "open": len(preds) - len(done),
        "hit_rate": round(hits / len(done) * 100, 1),
        "brier": round(sum(p["brier"] for p in done) / len(done), 3),
        "per_asset": {k: {"n": v["n"], "hit_rate": round(v["hits"] / v["n"] * 100, 1), "brier": round(v["brier_sum"] / v["n"], 3)}
                      for k, v in sorted(per_asset.items(), key=lambda kv: -kv[1]["n"])},
    }


# ── Claude ─────────────────────────────────────────────────────────────────
def claude_json(system: str, prompt: str, schema: dict, effort: str, web_search: bool = False) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    kwargs = dict(
        model=MODEL,
        max_tokens=16000,
        system=system,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": effort, "format": {"type": "json_schema", "schema": schema}},
    )
    if web_search:
        kwargs["tools"] = [{"type": "web_search_20260209", "name": "web_search", "max_uses": 6}]
    messages = [{"role": "user", "content": prompt}]
    for _ in range(5):
        resp = client.beta.messages.create(messages=messages, **kwargs)
        if resp.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": resp.content})
    print(f"claude {MODEL} effort={effort}: in={resp.usage.input_tokens} out={resp.usage.output_tokens} stop={resp.stop_reason}")
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"Claude odmítl odpovědět: {resp.stop_details}")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("Odpověď Claude byla useknutá (max_tokens).")
    last_tool = max((i for i, b in enumerate(resp.content) if "tool" in b.type), default=-1)
    text = "".join(b.text for b in resp.content[last_tool + 1:] if b.type == "text")
    return json.loads(text)


TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "send": {"type": "boolean"},
        "reason": {"type": "string"},
        "important": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["send", "reason", "important"],
    "additionalProperties": False,
}

ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "points": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "asset": {"type": "string"},
                "title": {"type": "string"},
                "what": {"type": "string"},
                "why": {"type": "string"},
                "impact": {"type": "string", "enum": ["pozitivní", "negativní", "neutrální"]},
            },
            "required": ["asset", "title", "what", "why", "impact"],
            "additionalProperties": False,
        }},
        "forecasts": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "asset": {"type": "string", "enum": [a["sym"] for a in ASSETS]},
                "direction": {"type": "string", "enum": ["up", "down", "flat"]},
                "probability": {"type": "number"},
                "range_low_pct": {"type": "number"},
                "range_high_pct": {"type": "number"},
                "reasoning": {"type": "string"},
                "invalidation": {"type": "string"},
            },
            "required": ["asset", "direction", "probability", "range_low_pct", "range_high_pct", "reasoning", "invalidation"],
            "additionalProperties": False,
        }},
        "watch_next": {"type": "array", "items": {"type": "string"}},
        "sources": {"type": "array", "items": {
            "type": "object",
            "properties": {"title": {"type": "string"}, "url": {"type": "string"}},
            "required": ["title", "url"],
            "additionalProperties": False,
        }},
    },
    "required": ["headline", "points", "forecasts", "watch_next", "sources"],
    "additionalProperties": False,
}

EVENTS_UPDATE_SCHEMA = {
    "type": "object",
    "properties": {
        "updates": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": {"type": "string"}, "d": {"type": "string"}, "e": {"type": "string"},
                "ok": {"type": "boolean"}, "n": {"type": "string"},
            },
            "required": ["id", "d", "e", "ok", "n"],
            "additionalProperties": False,
        }},
        "new_events": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "d": {"type": "string"}, "e": {"type": "string"},
                "a": {"type": "string", "enum": [a["sym"] for a in ASSETS] + ["FED", "USA"]},
                "cat": {"type": "string", "enum": ["btc", "cry", "stk", "mac"]},
                "t": {"type": "string"}, "n": {"type": "string"},
                "ok": {"type": "boolean"}, "hi": {"type": "boolean"},
            },
            "required": ["d", "e", "a", "cat", "t", "n", "ok", "hi"],
            "additionalProperties": False,
        }},
    },
    "required": ["updates", "new_events"],
    "additionalProperties": False,
}

ANALYST_SYSTEM = """Jsi zkušený tržní analytik. Píšeš česky pro jednoho čtenáře, který sleduje 10 největších amerických akcií, Bitcoin, Ethereum, Solanu a Cardano. Chce vědět, co se stalo, proč to hýbe cenou a co čekat dál. Obecný komentář o trzích ho nezajímá.

Pravidla:
- Piš konkrétně: čísla, data, jména produktů a lidí. Žádné fráze typu "trhy zůstávají nejisté".
- Fakta si ověř přes web_search. Když něco nevíš jistě, napiš to.
- Předpovědi jsou na 7 dní a hodnotí se automaticky: "flat" = pohyb do ±2 %, "up"/"down" = víc. Pravděpodobnost musí být kalibrovaná. Hodnoty 0,5–0,65 jsou běžné, nad 0,75 jen se silným důvodem. Krátkodobý pohyb je z velké části náhoda, tak to přiznej.
- Ke každé předpovědi napiš, co by ji vyvrátilo.
- U kryptoměn využij data o páce. Vysoký kladný funding a rostoucí open interest znamenají přeplněné longy a riziko prudkého poklesu. Velké likvidace longů často znamenají, že se páka vyčistila. Převaha likvidací shortů ukazuje na short squeeze.
- Nedávej doporučení koupit nebo prodat. Analyzuješ, neradíš.
- Body piš stručně: 1–3 věty."""


def fmt_price(x: float) -> str:
    return f"{x:,.4f}" if x < 10 else f"{x:,.2f}"


def fmt_prices_for_prompt(prices: dict) -> str:
    rows = []
    for a in ASSETS:
        p = prices.get(a["sym"])
        if p:
            rows.append(f"{a['sym']:6} {a['name']:20} {fmt_price(p['price']):>12}  1d {p['d1']:+6.2f}%  5d {p['d5']:+6.2f}%  vs 50d průměr {p['vs50']:+6.2f}%  (k {p['date']})")
    return "\n".join(rows)


def fmt_news_for_prompt(news: dict) -> str:
    parts = []
    for key, items in news.items():
        parts.append(f"[{key}]")
        parts += [f"- {it['title']} ({it['source']})" if it["source"] else f"- {it['title']}" for it in items]
    return "\n".join(parts)


def fmt_events_for_prompt(evs: list, today: date) -> str:
    return "\n".join(
        f"- {e['d']} (za {days_until(e, today)} d) [{e['a']}] {e['t']}{' — VYSOKÝ DOPAD' if e.get('hi') else ''}{' (potvrzeno)' if e.get('ok') else ' (odhad)'}"
        for e in evs) or "- nic"


# ── Email ──────────────────────────────────────────────────────────────────
C = {"up": "#15803D", "dn": "#B91C1C", "na": "#6B7280", "bt": "#EA580C", "bd": "#E5E7EB", "mut": "#6B7280"}
DIR_CZ = {"up": ("▲ růst", C["up"]), "down": ("▼ pokles", C["dn"]), "flat": ("● do ±2 %", C["na"])}
IMPACT_C = {"pozitivní": C["up"], "negativní": C["dn"], "neutrální": C["na"]}


def esc(s) -> str:
    return html.escape(str(s))


def section(title: str, body: str) -> str:
    return (f'<div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;'
            f'color:{C["mut"]};margin:22px 0 8px">{esc(title)}</div>{body}')


def build_email(kind: str, analysis: dict, prices: dict, upcoming: list, today: date,
                resolved: list, stats: dict, fg) -> str:
    pts = "".join(
        f'<div style="padding:10px 0;border-bottom:1px solid {C["bd"]}">'
        f'<div style="font-size:14px;font-weight:600"><span style="color:{IMPACT_C.get(p["impact"], C["na"])}">●</span> '
        f'<span style="font-family:monospace;color:{C["mut"]}">{esc(p["asset"])}</span> {esc(p["title"])}</div>'
        f'<div style="font-size:14px;line-height:1.55;margin-top:4px">{esc(p["what"])}</div>'
        f'<div style="font-size:13px;line-height:1.55;color:#374151;margin-top:4px"><b>Proč:</b> {esc(p["why"])}</div></div>'
        for p in analysis["points"])

    fc_rows = ""
    for f in analysis["forecasts"]:
        label, col = DIR_CZ[f["direction"]]
        price = prices.get(f["asset"], {}).get("price")
        price_html = f'<div style="font-weight:400;font-size:11px;color:{C["mut"]}">{fmt_price(price)}</div>' if price else ""
        fc_rows += (
            f'<tr><td style="padding:10px 8px;border-bottom:1px solid {C["bd"]};vertical-align:top;font-family:monospace;font-weight:700">'
            f'{esc(f["asset"])}{price_html}</td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid {C["bd"]};vertical-align:top;white-space:nowrap">'
            f'<b style="color:{col}">{label}</b><div style="font-size:12px;color:{C["mut"]}">{f["probability"]*100:.0f} % · {f["range_low_pct"]:+.0f} až {f["range_high_pct"]:+.0f} %</div></td>'
            f'<td style="padding:10px 8px;border-bottom:1px solid {C["bd"]};font-size:13px;line-height:1.5">{esc(f["reasoning"])}'
            f'<div style="font-size:12px;color:{C["mut"]};margin-top:3px">Vyvrátí to: {esc(f["invalidation"])}</div></td></tr>')
    forecasts = (f'<table style="width:100%;border-collapse:collapse;font-size:14px">{fc_rows}</table>'
                 f'<div style="font-size:11px;color:{C["mut"]};margin-top:6px">Horizont 7 dní. Analýza, ne investiční doporučení.</div>') if fc_rows else ""

    track = ""
    if resolved:
        rows = "".join(
            f'<tr><td style="padding:6px 8px;font-family:monospace">{esc(p["asset"])}</td>'
            f'<td style="padding:6px 8px">{DIR_CZ[p["direction"]][0]} ({p["probability"]*100:.0f} %)</td>'
            f'<td style="padding:6px 8px">skutečnost {p["change"]:+.1f} %</td>'
            f'<td style="padding:6px 8px;font-weight:700;color:{C["up"] if p["hit"] else C["dn"]}">{"✓ trefa" if p["hit"] else "✗ vedle"}</td></tr>'
            for p in resolved)
        track += f'<table style="width:100%;border-collapse:collapse;font-size:13px">{rows}</table>'
    if stats.get("resolved"):
        track += (f'<div style="font-size:13px;margin-top:8px">Celkem vyhodnoceno <b>{stats["resolved"]}</b> předpovědí, '
                  f'úspěšnost <b>{stats["hit_rate"]} %</b>, Brier skóre <b>{stats["brier"]}</b> '
                  f'<span style="color:{C["mut"]}">(0 = dokonalé, 0,25 = hod mincí)</span>.</div>')

    hi_html = f' <b style="color:{C["dn"]}">· vysoký dopad</b>'
    ev_rows = "".join(
        f'<div style="font-size:13px;padding:5px 0;border-bottom:1px solid {C["bd"]}">'
        f'<b style="font-family:monospace">{date.fromisoformat(e["d"]).strftime("%-d. %-m.")}</b> '
        f'<span style="font-family:monospace;color:{C["mut"]}">{esc(e["a"])}</span> {esc(e["t"])}'
        f'{hi_html if e.get("hi") else ""}'
        f'<span style="color:{C["mut"]}">{"" if e.get("ok") else " · odhad"}</span></div>'
        for e in upcoming)

    watch = "".join(f'<li style="margin:4px 0">{esc(w)}</li>' for w in analysis["watch_next"])
    watch_html = f'<ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.5">{watch}</ul>' if watch else ""

    price_tbl = ""
    if kind == "weekly":
        rows = "".join(
            f'<tr><td style="padding:5px 8px;font-family:monospace;font-weight:700">{a["sym"]}</td>'
            f'<td style="padding:5px 8px;text-align:right;font-family:monospace">{fmt_price(prices[a["sym"]]["price"])}</td>'
            f'<td style="padding:5px 8px;text-align:right;font-family:monospace;color:{C["up"] if prices[a["sym"]]["d5"] >= 0 else C["dn"]}">{prices[a["sym"]]["d5"]:+.1f} %</td></tr>'
            for a in ASSETS if a["sym"] in prices)
        price_tbl = section("Týden v číslech (5 obchodních dní)", f'<table style="width:100%;border-collapse:collapse;font-size:13px">{rows}</table>')

    srcs = " · ".join(f'<a href="{esc(s["url"])}" style="color:{C["mut"]}">{esc(s["title"][:60])}</a>'
                      for s in analysis["sources"][:8] if s["url"].startswith("https://"))
    fg_txt = f' · Fear &amp; Greed {fg["value"]} ({esc(fg["label"])})' if fg else ""
    hv_days = (NEXT_HALVING - today).days
    dash = f' · <a href="{esc(DASHBOARD_URL)}" style="color:{C["mut"]}">dashboard</a>' if DASHBOARD_URL.startswith("https://") else ""
    tag = "Týdenní přehled" if kind == "weekly" else "Upozornění"
    tag_c = "#1D4ED8" if kind == "weekly" else C["bt"]

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:16px;background:#F7F9FC;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;color:#0D1117">
<div style="max-width:620px;margin:0 auto;background:#fff;border:1px solid {C['bd']};border-radius:12px;overflow:hidden">
<div style="padding:20px 22px 16px;border-bottom:1px solid {C['bd']}">
<div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:{tag_c}">{tag} · {today.strftime('%-d. %-m. %Y')}</div>
<div style="font-size:20px;font-weight:700;line-height:1.3;margin-top:6px">{esc(analysis['headline'])}</div></div>
<div style="padding:4px 22px 20px">
{section('Co se stalo', pts)}
{section('Předpověď', forecasts) if forecasts else ''}
{section('Jak vyšly minulé předpovědi', track) if track else ''}
{section('Co sledovat dál', watch_html) if watch_html else ''}
{section('Kalendář — příštích 7 dní', ev_rows) if ev_rows else ''}
{price_tbl}
</div>
<div style="padding:12px 22px;border-top:1px solid {C['bd']};font-size:11px;color:{C['mut']};line-height:1.6">
Halving za {hv_days} dní{fg_txt}{dash}<br>{srcs}</div>
</div></body></html>"""


def send_email(html_body: str, subject: str) -> None:
    user = os.environ["SMTP_USER"]
    sender = os.environ.get("EMAIL_FROM") or user
    to = os.environ["EMAIL_TO"]
    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, f"Market Briefing <{sender}>", to
    msg.attach(MIMEText(html_body, "html", "utf-8"))
    port = int(os.environ.get("SMTP_PORT", "587"))
    host = os.environ["SMTP_HOST"]
    smtp = smtplib.SMTP_SSL(host, port) if port == 465 else smtplib.SMTP(host, port)
    with smtp as s:
        if port != 465:
            s.starttls()
        s.login(user, os.environ["SMTP_PASS"])
        s.sendmail(sender, [to], msg.as_string())
    print(f"email sent to {to}")


# ── Main flow ──────────────────────────────────────────────────────────────
def crossed_alerts(prices: dict) -> list:
    out = []
    for al in load_json(ALERTS_FILE, {"alerts": []})["alerts"]:
        p = prices.get(al.get("asset"))
        if not p or not isinstance(al.get("price"), (int, float)):
            continue
        if (al["dir"] == "below" and p["price"] <= al["price"]) or (al["dir"] == "above" and p["price"] >= al["price"]):
            out.append(al)
    return out


def hard_triggers(prices: dict, evs: list, today: date, state: dict) -> list:
    out = []
    for al in crossed_alerts(prices):
        if al["id"] not in state.get("alerts_on", []):
            word = "pod" if al["dir"] == "below" else "nad"
            out.append({"key": f"alert:{al['id']}:{today}",
                        "text": f"{BY_SYM[al['asset']]['name']} {word} hlídanou hladinou {format(al['price'], ',').replace(',', ' ')} ({al.get('note', '')})"})
    for a in ASSETS:
        p = prices.get(a["sym"])
        if p and abs(p["d1"]) >= a["th"] and f"{a['sym']}:{p['date']}" not in state["alerted"]:
            out.append({"key": f"{a['sym']}:{p['date']}", "text": f"{a['name']} {p['d1']:+.1f} % za den"})
    for e in evs:
        du = days_until(e, today)
        if e.get("hi") and du in (-1, 0, 1) and f"ev:{e['id']}:{du}" not in state["alerted"]:
            when = {-1: "proběhlo včera", 0: "je dnes", 1: "je zítra"}[du]
            out.append({"key": f"ev:{e['id']}:{du}", "text": f"{e['t']} {when}"})
    return out


def apply_event_updates(upd: dict, today: date) -> int:
    data = load_json(EVENTS_FILE, {"events": []})
    by_id = {e["id"]: e for e in data["events"]}
    n = 0
    for u in upd["updates"]:
        e = by_id.get(u["id"])
        if not e:
            continue
        try:
            date.fromisoformat(u["d"])
        except ValueError:
            continue
        e["d"], e["ok"], e["n"] = u["d"], u["ok"], u["n"] or e["n"]
        if u["e"]:
            e["e"] = u["e"]
        n += 1
    for ne in upd["new_events"]:
        try:
            d = date.fromisoformat(ne["d"])
        except ValueError:
            continue
        if d < today:
            continue
        ev = {k: ne[k] for k in ("d", "a", "cat", "t", "n", "ok", "hi")}
        if ne["e"]:
            ev["e"] = ne["e"]
        ev["id"] = f"{ne['a'].lower()}-{ne['d']}-{abs(hash(ne['t'])) % 10000}"
        if not any(x["a"] == ev["a"] and x["d"] == ev["d"] for x in data["events"]):
            data["events"].append(ev)
            n += 1
    data["events"] = sorted([e for e in data["events"] if date.fromisoformat(e.get("e", e["d"])) >= today - timedelta(days=7)],
                            key=lambda e: e["d"])
    data["verified"] = str(today)
    save_json(EVENTS_FILE, data)
    return n


def save_track(preds: list, today: date) -> dict:
    stats = track_stats(preds)
    save_json(TRACK_FILE, {
        "updated": str(today), "stats": stats,
        "recent": [{k: p.get(k) for k in ("created", "due", "asset", "direction", "probability", "resolved", "change", "hit", "reasoning")}
                   for p in preds[-40:]][::-1],
    })
    return stats


def analysis_task(mode: str, resolved: list) -> str:
    task = (
        "Napiš TÝDENNÍ PŘEHLED: hlavní události minulého týdne a proč hýbaly cenou, co přijde tento týden "
        "a předpovědi na 7 dní pro 4–6 aktiv, kde máš nejvíc co říct. Vždy zahrň BTC."
        if mode == "weekly" else
        "Napiš UPOZORNĚNÍ: jen k tomu, co se dnes stalo a proč to je důležité (2–5 bodů). "
        "Předpovědi na 7 dní dej jen pro aktiva, kterých se zprávy týkají (1–4)."
    )
    if resolved:
        task += "\n\nVYHODNOCENÍ MINULÝCH PŘEDPOVĚDÍ:\n" + "\n".join(
            f"- {p['asset']}: čekal jsem {p['direction']} ({p['probability']:.0%}), skutečnost {p['change']:+.1f} % → {'trefa' if p['hit'] else 'vedle'}"
            for p in resolved) + "\nPokud ses spletl, krátce zvaž proč a zohledni to."
    return task


def publish_analysis(mode: str, analysis: dict, reason: str, prices: dict, upcoming: list, today: date,
                     resolved: list, fg, triggers: list, state: dict) -> None:
    preds = load_json(PREDICTIONS_FILE, [])
    for f in analysis["forecasts"]:
        p = prices.get(f["asset"])
        if not p or f.get("direction") not in ("up", "down", "flat"):
            continue
        preds = [x for x in preds if x["id"] != f"{today}-{f['asset']}"]
        preds.append({
            "id": f"{today}-{f['asset']}", "created": str(today), "due": str(today + timedelta(days=HORIZON_DAYS)),
            "asset": f["asset"], "direction": f["direction"],
            "probability": max(0.0, min(1.0, float(f["probability"]))), "price_at": p["price"],
            "range": [f["range_low_pct"], f["range_high_pct"]], "reasoning": f["reasoning"], "resolved": False,
        })
    save_json(PREDICTIONS_FILE, preds)
    stats = save_track(preds, today)

    subject = ("📊 Týden na trzích: " if mode == "weekly" else "⚡ ") + analysis["headline"]
    body = build_email(mode, analysis, prices, upcoming, today, resolved, stats, fg)
    EMAIL_PREVIEW_FILE.write_text(body, encoding="utf-8")
    if EMAIL_ENABLED:
        send_email(body, subject[:150])
    else:
        print("email disabled (EMAIL_ENABLED not set) — analysis published to dashboard only")
    state["last_sent"] = str(today)
    state["alerted"] = (state.get("alerted", []) + [t["key"] for t in triggers])[-300:]
    latest = {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "kind": mode, "reason": reason,
              **{k: analysis[k] for k in ("headline", "points", "forecasts", "watch_next", "sources")}}
    save_json(LATEST_FILE, latest)
    history = load_json(HISTORY_FILE, [])
    history.insert(0, {k: latest[k] for k in ("generated", "kind", "headline", "points", "forecasts")})
    save_json(HISTORY_FILE, history[:60])


def validate_analysis(an: dict) -> list:
    errs = []
    for k in ("headline", "points", "forecasts", "watch_next", "sources"):
        if k not in an:
            errs.append(f"chybí pole {k}")
    for p in an.get("points", []):
        for k in ("asset", "title", "what", "why", "impact"):
            if k not in p:
                errs.append(f"bod bez pole {k}")
    for f in an.get("forecasts", []):
        for k in ("asset", "direction", "probability", "range_low_pct", "range_high_pct", "reasoning", "invalidation"):
            if k not in f:
                errs.append(f"předpověď bez pole {k}")
        if f.get("asset") not in BY_SYM:
            errs.append(f"neznámé aktivum {f.get('asset')}")
    return errs


def publish_from_files() -> int:
    """Publish an analysis written by a Claude routine into data/analysis.json for today's data/context.json."""
    ctx = load_json(CONTEXT_FILE, None)
    an = load_json(ANALYSIS_FILE, None)
    if not ctx or not an:
        print("no context or analysis, nothing to publish")
        return 0
    state = load_json(STATE_FILE, {"alerted": [], "last_sent": None})
    if an.get("date") != ctx["date"]:
        print(f"analysis date {an.get('date')} != context date {ctx['date']}, skipping")
        return 0
    if state.get("published") == ctx["date"]:
        print(f"{ctx['date']} already published")
        return 0
    state["published"] = ctx["date"]
    if an.get("skip"):
        print(f"routine decided not to publish: {an.get('reason', '')}")
        save_json(STATE_FILE, state)
        return 0
    errs = validate_analysis(an)
    if errs:
        print("invalid analysis: " + "; ".join(errs))
        return 1
    today = date.fromisoformat(ctx["date"])
    publish_analysis(ctx["mode"], an, an.get("reason") or ctx["reason"], ctx["prices"], ctx["upcoming"], today,
                     ctx["resolved"], ctx["fg"], ctx["triggers"], state)
    save_json(STATE_FILE, state)
    print(f"published {ctx['date']} ({ctx['mode']})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="auto", choices=["auto", "daily", "weekly"])
    ap.add_argument("--force", action="store_true", help="publish even if nothing important happened")
    ap.add_argument("--dry-run", action="store_true", help="no Claude call, no email; writes preview.html")
    ap.add_argument("--collect", action="store_true", help="only gather data into data/context.json for a Claude routine")
    ap.add_argument("--publish", action="store_true", help="publish data/analysis.json written by a Claude routine")
    args = ap.parse_args()

    if args.publish:
        return publish_from_files()

    global NEXT_HALVING
    today = datetime.now(timezone.utc).date()
    mode = args.mode if args.mode != "auto" else ("weekly" if today.weekday() == 0 else "daily")
    print(f"mode={mode} today={today}")
    NEXT_HALVING, height = halving_estimate()
    print(f"halving estimate: {NEXT_HALVING} (block {height})")

    state = load_json(STATE_FILE, {"alerted": [], "last_sent": None})
    preds = load_json(PREDICTIONS_FILE, [])

    prices = fetch_prices()
    print(f"prices: {len(prices)}/{len(ASSETS)}")
    fg = fetch_fear_greed()
    news = fetch_news()
    print(f"news: {sum(len(v) for v in news.values())} headlines")
    derivs = fetch_derivs()
    print(f"derivs: {', '.join(k for k in derivs if k != 'updated') or 'none'}")

    evs = all_events(today)
    upcoming = events_window(evs, today, 0, 7)
    recent = events_window(evs, today, -2, -1)
    resolved = resolve_predictions(preds, prices, today)
    triggers = hard_triggers(prices, evs, today, state)

    weekday = ["po", "út", "st", "čt", "pá", "so", "ne"][today.weekday()]
    context = (
        f"Dnes je {today} ({weekday}).\n\n"
        f"CENY (zavírací, změny v %):\n{fmt_prices_for_prompt(prices) or 'nepodařilo se stáhnout'}\n\n"
        f"Fear & Greed (krypto): {(str(fg['value']) + ' ' + fg['label']) if fg else 'nedostupné'}\n\n"
        f"BTC PÁKA A LIKVIDACE:\n{fmt_derivs_for_prompt(derivs)}\n\n"
        f"UDÁLOSTI PŘÍŠTÍCH 7 DNÍ:\n{fmt_events_for_prompt(upcoming, today)}\n\n"
        f"UDÁLOSTI POSLEDNÍCH 2 DNÍ:\n{fmt_events_for_prompt(recent, today)}\n\n"
        f"AUTOMATICKÉ SPOUŠTĚČE: {'; '.join(t['text'] for t in triggers) or 'žádné'}\n\n"
        f"TITULKY ZPRÁV (posledních ~24 h, Google News / CoinDesk / Cointelegraph):\n{fmt_news_for_prompt(news)}"
    )
    must = mode == "weekly" or args.force or bool(triggers)
    reason = "; ".join(t["text"] for t in triggers) if triggers else ("týdenní přehled" if mode == "weekly" else "")

    if args.dry_run:
        print(context[:3000])
        analysis = {"headline": "Náhled (dry run, bez Claude)",
                    "points": [{"asset": t["text"].split()[0], "title": t["text"], "what": "—", "why": "—", "impact": "neutrální"} for t in triggers] or
                              [{"asset": "-", "title": "Žádný spouštěč", "what": "—", "why": "—", "impact": "neutrální"}],
                    "forecasts": [{"asset": "BTC", "direction": "flat", "probability": 0.5, "range_low_pct": -3,
                                   "range_high_pct": 3, "reasoning": "ukázka", "invalidation": "ukázka"}],
                    "watch_next": ["ukázka"], "sources": []}
        (ROOT / "preview.html").write_text(build_email(mode, analysis, prices, upcoming, today, resolved, track_stats(preds), fg), encoding="utf-8")
        print("wrote preview.html")
        return 0

    state["alerts_on"] = [al["id"] for al in crossed_alerts(prices)]
    save_json(PREDICTIONS_FILE, preds)
    save_json(DERIVS_FILE, derivs)
    save_json(PRICES_FILE, {"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"),
                            "prices": {k: {"price": v["price"], "d1": round(v["d1"], 2), "date": v["date"]} for k, v in prices.items()}})
    save_track(preds, today)

    if args.collect:
        last = state.get("last_sent")
        save_json(CONTEXT_FILE, {
            "date": str(today), "mode": mode, "must_publish": must, "reason": reason,
            "days_since_last": (today - date.fromisoformat(last)).days if last else None,
            "context": context, "task": analysis_task(mode, resolved),
            "triggers": triggers, "resolved": resolved, "upcoming": upcoming, "fg": fg,
            "prices": prices, "asset_symbols": [a["sym"] for a in ASSETS],
        })
        save_json(STATE_FILE, state)
        print(f"context written ({'must publish' if must else 'routine decides'})")
        return 0

    send = must
    if not send:
        last = state.get("last_sent")
        days_quiet = (today - date.fromisoformat(last)).days if last else 99
        triage = claude_json(
            ANALYST_SYSTEM,
            context + f"\n\nOd posledního emailu uběhlo {days_quiet} dní. Rozhodni, jestli dnes stojí za to poslat email. "
            "Poslat ano jen tehdy, když se stalo něco, co může znatelně pohnout cenou některého ze sledovaných aktiv "
            "(firemní zpráva, nový produkt, regulace, makro data, velký pohyb, změna nálady). Běžný šum a "
            "opakované články o tomtéž nestačí. Lepší je poslat méně emailů, ale každý užitečný.",
            TRIAGE_SCHEMA, effort="low")
        print(f"triage: send={triage['send']} reason={triage['reason']}")
        send, reason = triage["send"], triage["reason"]
        if send:
            context += "\n\nPROČ SE DNES POSÍLÁ: " + reason + "\n" + "\n".join(f"- {i}" for i in triage["important"])

    if send:
        analysis = claude_json(ANALYST_SYSTEM, context + "\n\n" + analysis_task(mode, resolved), ANALYSIS_SCHEMA,
                               effort="high", web_search=True)
        publish_analysis(mode, analysis, reason, prices, upcoming, today, resolved, fg, triggers, state)
    else:
        print("nothing important, no email")

    if mode == "weekly":
        try:
            upd = claude_json(
                "Ověřuješ termíny tržních událostí. Používej jen oficiální zdroje (investor relations, Fed, pořadatelé) "
                "nebo velká média. Datum ve formátu YYYY-MM-DD. ok=true jen pokud termín oficiálně oznámil pořadatel.",
                f"Dnes je {today}. Zkontroluj termíny těchto událostí v příštích 90 dnech a oprav, co je špatně nebo co už "
                f"bylo oficiálně potvrzeno. Přidej chybějící důležité události (výsledky hospodaření, produktové akce, "
                f"Fed, velké krypto upgrady) pro sledovaná aktiva: {', '.join(a['sym'] for a in ASSETS)}. "
                f"Pole 'e' (konec) nech prázdné, pokud jde o jednodenní akci.\n\n"
                + json.dumps(events_window(load_json(EVENTS_FILE, {"events": []})["events"], today, 0, 90), ensure_ascii=False),
                EVENTS_UPDATE_SCHEMA, effort="medium", web_search=True)
            print(f"events updated: {apply_event_updates(upd, today)}")
        except Exception as e:
            print(f"event update failed (non-fatal): {e}")

    save_json(STATE_FILE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
