#!/usr/bin/env python3
"""Market briefing: a daily check that emails only when something matters, plus a Monday weekly overview.

Usage: python scripts/briefing.py [--mode auto|daily|weekly] [--force] [--dry-run]
"""
from __future__ import annotations

import argparse
import html
import json
import math
import os
import re
import smtplib
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import quote, quote_plus

import pandas as pd
import requests
import yfinance as yf

from learning import CLASSES, base_rates, brier3, features, fmt_learning, forecast_probs, lean, learning_stats, verdict
import econ as econ_mod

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
    # sym, yfinance ticker, name, kind, alert threshold (% daily move); order = display order
    {"sym": "BTC",   "yf": "BTC-USD", "name": "Bitcoin",            "kind": "crypto", "th": 5},
    {"sym": "SPX",   "yf": "^GSPC",   "name": "S&P 500",            "kind": "index",  "th": 2},
    {"sym": "NDX",   "yf": "^NDX",    "name": "Nasdaq 100",         "kind": "index",  "th": 2.5},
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
    {"sym": "ETH",   "yf": "ETH-USD", "name": "Ethereum",           "kind": "crypto", "th": 6},
    {"sym": "SOL",   "yf": "SOL-USD", "name": "Solana",             "kind": "crypto", "th": 8},
    {"sym": "ADA",   "yf": "ADA-USD", "name": "Cardano",            "kind": "crypto", "th": 8},
]
# Watched for context only, no forecasts.
MACRO = [
    {"sym": "VIX",   "yf": "^VIX",     "name": "VIX (strach na akciích)"},
    {"sym": "US10Y", "yf": "^TNX",     "name": "Výnos 10letých US dluhopisů (%)"},
    {"sym": "DXY",   "yf": "DX-Y.NYB", "name": "Dolarový index"},
]
MACRO_NOW: dict = {}
BY_SYM = {a["sym"]: a for a in ASSETS}
NEWS_QUERIES = {
    # group label: (Google News query, how many, time window)
    "AI čipy (NVDA, TSM, AVGO)": ("Nvidia OR TSMC OR Broadcom stock", 8, "1d"),
    "Big tech (AAPL, MSFT, GOOGL, META)": ("Apple OR Microsoft OR Alphabet OR Meta stock", 8, "1d"),
    "AMZN, TSLA, BRK.B": ("Amazon OR Tesla OR \"Berkshire Hathaway\" stock", 8, "1d"),
    "Krypto": ("bitcoin OR ethereum OR solana OR cardano", 8, "1d"),
    "Akciové indexy (SPX, NDX)": ("\"S&P 500\" OR Nasdaq stock market", 8, "1d"),
    "Makro": ("\"Federal Reserve\" OR inflation OR \"jobs report\" OR \"Treasury yields\" markets", 6, "1d"),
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
SERIES: dict = {}  # sym -> 3 years of daily closes, used for trend features and base rates


STALE = set()


def quote_day(m: dict) -> date:
    """Trading day of a quote. regularMarketTime is epoch seconds or a Timestamp, depending on the yfinance version."""
    raw = m["regularMarketTime"]
    when = pd.Timestamp(raw) if isinstance(raw, (datetime, str)) else pd.Timestamp(float(raw), unit="s")
    if when.tzinfo is None:
        when = when.tz_localize("UTC")
    return when.tz_convert(m.get("exchangeTimezoneName") or "America/New_York").date()


def with_latest_close(a: dict, s):
    """Yahoo sometimes leaves the newest daily close empty for hours, which silently showed the day before
    (2026-12-23: NVDA 141.44 instead of 134.93). Take the newest price from the quote and add or replace that day."""
    try:
        t = yf.Ticker(a["yf"])
        t.history(period="5d", interval="1d", auto_adjust=False)
        m = t.history_metadata
        day = quote_day(m)
        return put_close(s, day, float(m["regularMarketPrice"]))
    except Exception as e:
        print(f"latest close failed {a['sym']}: {e!r}")
        STALE.add(a["sym"])
        return s


def put_close(s, day: date, price: float):
    last = s.index[-1].date()
    if day < last or price <= 0:
        return s
    s = s.copy()
    if day == last:
        s.iloc[-1] = price
    else:
        s.loc[pd.Timestamp(day, tz=s.index.tz)] = price
        print(f"added missing close {day}: {price:.2f}")
    return s


def close_before(sym: str, day: date):
    """Last close before the morning of `day`, so results do not depend on when the evaluation runs."""
    s = SERIES.get(sym)
    if s is None:
        return None
    s = s[[d.date() < day for d in s.index]]
    return float(s.iloc[-1]) if len(s) else None


def fetch_prices() -> dict:
    df = yf.download([a["yf"] for a in ASSETS + MACRO], period="10y", interval="1d",
                     progress=False, auto_adjust=False, threads=False)["Close"]
    out = {}
    for a in ASSETS:
        s = df[a["yf"]].dropna() if a["yf"] in df else []
        if len(s) < 6:
            try:
                s = yf.Ticker(a["yf"]).history(period="10y", interval="1d", auto_adjust=False)["Close"].dropna()
            except Exception as e:
                print(f"price retry failed {a['sym']}: {e}")
                continue
        if len(s) < 6:
            continue
        if a["sym"] not in COINBASE:
            s = with_latest_close(a, s)
        SERIES[a["sym"]] = s
        last, prev = float(s.iloc[-1]), float(s.iloc[-2])
        out[a["sym"]] = {
            "price": last,
            "d1": (last / prev - 1) * 100,
            "d5": (last / float(s.iloc[-6]) - 1) * 100,
            "vs50": (last / float(s.tail(50).mean()) - 1) * 100,
            "date": str(s.index[-1].date()), "stale": a["sym"] in STALE,
        }
    for m in MACRO:
        s = df[m["yf"]].dropna() if m["yf"] in df else []
        if len(s) >= 6:
            s = with_latest_close(m, s)
            last = float(s.iloc[-1])
            MACRO_NOW[m["sym"]] = {"value": round(last, 2), "d1": round(last - float(s.iloc[-2]), 2),
                                   "d5": round(last - float(s.iloc[-6]), 2), "y_pct": round(float((s.tail(252) < last).mean()) * 100)}
    apply_live_crypto(out)
    return out


COINBASE = {"BTC": "BTC-USD", "ETH": "ETH-USD", "SOL": "SOL-USD", "ADA": "ADA-USD"}
CORE = ["BTC", "SPX", "NDX"]  # always shown first in emails and on the dashboard
MOVE_ALERT = {"crypto": 4.0, "index": 1.5, "stock": 3.0}   # % move since the morning email that counts as hot news
LIVE_WARN = {"crypto": 2.0, "index": 1.0, "stock": 2.0}    # % move between data collection and sending that the email flags


def coinbase_stats(product: str) -> dict:
    d = requests.get(f"https://api.exchange.coinbase.com/products/{product}/stats", headers=UA, timeout=10).json()
    return {"last": float(d["last"]), "open": float(d["open"]), "high": float(d["high"]), "low": float(d["low"])}


def apply_live_crypto(out: dict) -> None:
    """Yahoo's crypto data lags and has missing days; take the live price and 24 h change from Coinbase."""
    for sym, product in COINBASE.items():
        try:
            st = coinbase_stats(product)
        except Exception as e:
            print(f"coinbase failed {sym}: {e}")
            continue
        p = out.setdefault(sym, {"d5": 0.0, "vs50": 0.0})
        if sym in SERIES:
            s = SERIES[sym]
            p["d5"] = (st["last"] / float(s.iloc[-6]) - 1) * 100
            p["vs50"] = (st["last"] / float(s.tail(50).mean()) - 1) * 100
        p.update(price=st["last"], d1=(st["last"] / st["open"] - 1) * 100, high24=st["high"], low24=st["low"],
                 date=str(datetime.now(timezone.utc).date()), live=True)


def live_snapshot(syms: list) -> dict:
    """Current prices right before sending: Coinbase for crypto, latest 5-minute bar from Yahoo for the rest."""
    snap = {}
    for sym in syms:
        if sym in COINBASE:
            try:
                snap[sym] = coinbase_stats(COINBASE[sym])["last"]
            except Exception as e:
                print(f"snapshot failed {sym}: {e}")
    rest = [BY_SYM[s]["yf"] for s in syms if s not in COINBASE and s in BY_SYM]
    if rest:
        try:
            df = yf.download(rest, period="1d", interval="5m", progress=False, auto_adjust=False, threads=False)["Close"]
            for sym in syms:
                t = BY_SYM.get(sym, {}).get("yf")
                if t in df and df[t].dropna().size:
                    snap[sym] = float(df[t].dropna().iloc[-1])
        except Exception as e:
            print(f"snapshot failed (stocks): {e}")
    return snap


def fmt_macro_for_prompt() -> str:
    return "\n".join(
        f"{m['sym']:6} {m['name']}: {MACRO_NOW[m['sym']]['value']} (za den {MACRO_NOW[m['sym']]['d1']:+}, za 5 dní "
        f"{MACRO_NOW[m['sym']]['d5']:+}; výš než {MACRO_NOW[m['sym']]['y_pct']} % dní za poslední rok)"
        for m in MACRO if m["sym"] in MACRO_NOW) or "nedostupné"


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
        due = date.fromisoformat(p["due"])
        end = cur["price"] if p["asset"] in COINBASE and due == today else close_before(p["asset"], due) or cur["price"]
        change = (end / p["price_at"] - 1) * 100
        actual = "flat" if abs(change) < FLAT_BAND else ("up" if change > 0 else "down")
        hit = actual == p["direction"]
        p.setdefault("probs", forecast_probs(p, p.get("base_probs")))
        p.update(resolved=True, price_end=end, change=round(change, 2), actual=actual, hit=hit, brier=brier3(p["probs"], actual))
        if p.get("base_probs"):
            p["base_brier"] = brier3(p["base_probs"], actual)
        if p.get("baseline"):
            p["baseline_hit"] = actual == p["baseline"]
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


ANALYSIS_SCHEMA = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "summary": {"type": "array", "items": {"type": "string"}},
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
    "required": ["headline", "summary", "points", "forecasts", "watch_next", "sources"],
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
    if x < 10:
        return f"{x:.4f}".replace(".", ",")
    if x < 1000:
        return f"{x:.2f}".replace(".", ",")
    return f"{x:,.0f}".replace(",", " ")


def fmt_prices_for_prompt(prices: dict) -> str:
    rows = []
    for a in ASSETS:
        p = prices.get(a["sym"])
        if p:
            rows.append(f"{a['sym']:6} {a['name']:20} {fmt_price(p['price']):>12}  1d {p['d1']:+6.2f}%  5d {p['d5']:+6.2f}%  vs 50d průměr {p['vs50']:+6.2f}%  (k {p['date']}){' POZOR: cenu se nepodařilo ověřit, může být stará' if p.get('stale') else ''}")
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
C = {"up": "#0B7548", "dn": "#C4351A", "na": "#5A607A", "bd": "#DFE2EC", "mut": "#5A607A", "ink": "#10142B",
     "hero": "#1B36C9", "hm": "#D3DBFF", "soft": "#F1F3FA", "flat": "#C3C8D8"}


def esc(s) -> str:
    return html.escape(str(s))


def section(title: str, body: str) -> str:
    return f'<h2 style="font-size:21px;line-height:1.2;font-weight:700;color:{C["ink"]};margin:28px 0 12px">{esc(title)}</h2>{body}'


def open_proposals(today: date) -> list:
    """Improvement proposals waiting for Filip's pick (docs/lab/proposals.json), at most 14 days old."""
    out = []
    for p in load_json(ROOT / "docs" / "lab" / "proposals.json", {"proposals": []})["proposals"]:
        try:
            fresh = (today - date.fromisoformat(p["date"])).days <= 14
        except (KeyError, ValueError):
            fresh = False
        if p.get("status") == "open" and fresh and len(p.get("variants", [])) >= 2:
            out.append(p)
    return out


def event_rows(analysis: dict, ctx: dict) -> str:
    """Macro release forecasts: consensus vs my estimate, probabilities above / in line / below, what it would do."""
    by_id = {e["id"]: e for e in (ctx.get("econ") or {}).get("upcoming", [])}
    out = ""
    for f in analysis.get("event_forecasts", [])[:4]:
        e = by_id.get(f.get("id"))
        if not e:
            continue
        t = datetime.fromisoformat(e["time"]).astimezone(ZoneInfo("Europe/Prague"))
        pa, pi, pb = (float(f.get(k, 0)) for k in ("p_above", "p_inline", "p_below"))
        m = e.get("market")
        mk = (f' · trh {m["above"]*100:.0f}/{m["inline"]*100:.0f}/{m["below"]*100:.0f}' if m else "")
        out += (f'<div style="padding:14px 0;border-top:1px solid {C["bd"]}"><div style="display:flex;justify-content:space-between;gap:8px">'
                f'<b>{esc(e["cz"])}</b><span style="color:{C["mut"]};font-size:14px">{t.strftime("%-d. %-m. %H:%M")}</span></div>'
                f'<div style="font-size:14px;margin-top:2px">Konsenzus <b>{esc(e["consensus_raw"] or "—")}</b>'
                + (f' · můj odhad <b>{esc(f.get("forecast"))}</b>' if f.get("forecast") not in (None, "") else "")
                + f' · nad / v souladu / pod: <b>{pa*100:.0f} / {pi*100:.0f} / {pb*100:.0f} %</b>'
                f'<span style="color:{C["mut"]}">{mk}</span></div>'
                f'<div style="font-size:14px;color:#5A607A;margin-top:2px">{esc(f.get("reasoning", ""))}'
                + (f' <b>Dopad:</b> {esc(f["impact"])}' if f.get("impact") else "") + '</div></div>')
    st = ctx.get("econ_stats") or (ctx.get("econ") or {}).get("stats") or {}
    if out and st.get("resolved"):
        out += (f'<div style="font-size:14px;color:{C["mut"]};padding-top:6px">U makro dat zatím trefa {st["hit_rate"]} % '
                f'z {st["resolved"]} údajů' + (f', blíž než konsenzus v {st["beat_consensus"]} %' if st.get("beat_consensus") is not None else '') + '.</div>')
    return out


def proposal_box(repo: str, today: date) -> str:
    props = open_proposals(today)[:1]
    if not props:
        return ""
    p = props[0]
    base = DASHBOARD_URL.rstrip("/") + "/" if DASHBOARD_URL.startswith("https://") else f"https://{repo.split('/')[0]}.github.io/{repo.split('/')[1]}/"
    pick = lambda k: f"https://github.com/{repo}/issues/new?title=" + quote(f"Volba {p['id']}: {k}")
    btn = "display:inline-block;margin:6px 6px 0 0;padding:11px 16px;border-radius:8px;text-decoration:none;font-weight:600;font-size:14px"
    rows = "".join(
        f'<div style="margin-top:8px;font-size:14px"><b>{esc(v["key"].upper())}: {esc(v["label"])}</b> · {esc(v["desc"])}<br>'
        f'<a href="{esc(base + v["preview"])}" style="{btn};background:#fff;border:1px solid {C["bd"]};color:#1B36C9">Prohlédnout</a>'
        f'<a href="{esc(pick(v["key"]))}" style="{btn};background:#1B36C9;color:#fff">Chci {esc(v["key"].upper())}</a></div>'
        for v in p["variants"])
    return (f'<div style="margin-top:22px;padding:12px 14px;border:2px solid #1B36C9;border-radius:8px">'
            f'<div style="font-size:21px;font-weight:700;color:#10142B">Vyber vylepšení</div>'
            f'<div style="font-size:16px;font-weight:600;margin-top:4px">{esc(p["title"])}</div>'
            f'<div style="font-size:14px;color:#5A607A;margin-top:2px">{esc(p.get("what", ""))}</div>{rows}'
            f'<div style="font-size:14px;color:{C["mut"]};margin-top:8px">Kliknutím se otevře GitHub, stačí dát „Create“. Do textu můžeš napsat, co by se ti líbilo jinak. '
            f'<a href="{esc(pick("nic"))}" style="color:{C["mut"]}">Nechci ani jedno</a></div></div>')


def cz_day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{d.day}. {d.month}."


def prague(hhmm: str, day: date) -> str:
    """'06:30' in UTC as Prague time."""
    try:
        t = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time(), timezone.utc)
        return t.astimezone(ZoneInfo("Europe/Prague")).strftime("%-H:%M")
    except ValueError:
        return hhmm


def build_email(kind: str, analysis: dict, ctx: dict, stats: dict) -> str:
    """kind: daily (short morning email), summary (longer overview) or breaking (one hot news item)."""
    today = date.fromisoformat(ctx["date"])
    upcoming, resolved = ctx.get("upcoming", []), ctx.get("resolved", [])
    row = f'padding:14px 0;border-top:1px solid {C["bd"]}'
    note = f'font-size:14px;line-height:1.5;color:{C["mut"]}'
    repo = os.environ.get("GITHUB_REPOSITORY", "tokanfilip-dev/trading")
    feedback = f"https://github.com/{repo}/issues/new?title=P%C5%99ipom%C3%ADnka"
    pct = lambda x, d=1: f"{abs(x):.{d}f}".replace(".", ",").join(("+" if x >= 0 else "−", "&nbsp;%"))
    table = 'role="presentation" cellpadding="0" cellspacing="0" style="width:100%;border-collapse:collapse"'

    cp = {k: dict(v) for k, v in ctx.get("prices", {}).items()}
    for k, now_p in ((ctx.get("live_check") or {}).get("prices") or {}).items():  # show the prices verified right before sending
        if k in cp and cp[k].get("price"):
            prev = cp[k]["price"] / (1 + cp[k]["d1"] / 100)
            cp[k].update(price=now_p, d1=(now_p / prev - 1) * 100)

    def forecast_rows(items, with_reason=False):
        out = ""
        for f in items:
            p = {k: float(f[f"p_{k}"]) for k in CLASSES} if f.get("p_up") is not None else forecast_probs(f, None)
            at = f.get("price_at") or ctx.get("prices", {}).get(f["asset"], {}).get("price")
            lo, hi = f.get("range_low_pct"), f.get("range_high_pct")
            if lo is None or hi is None:  # forecast without a range (e.g. unnormalized analysis): show no range instead of crashing
                rng = ""
            else:
                rng = (f'{fmt_price(at * (1 + lo / 100))} až {fmt_price(at * (1 + hi / 100))}' if at else f'{pct(lo, 0)} až {pct(hi, 0)}')
            cells = "".join(
                f'<td style="width:{max(p[k] * 100, 1):.0f}%;height:10px;font-size:0;line-height:0;background:{c};border-right:2px solid #fff">&nbsp;</td>'
                for k, c in (("down", C["dn"]), ("flat", C["flat"]), ("up", C["up"])))
            out += (f'<div style="{row}"><table {table}><tr><td style="font-size:16px;font-weight:700">{esc(BY_SYM[f["asset"]]["name"])}</td>'
                    f'<td style="text-align:right;font-size:16px;white-space:nowrap">{rng}</td></tr></table>'
                    f'<table {table}><tr><td colspan="3" style="height:7px;font-size:0;line-height:0">&nbsp;</td></tr><tr>{cells}</tr></table>'
                    f'<table {table}><tr><td style="{note};padding-top:5px;width:33%">pokles {p["down"]*100:.0f}&nbsp;%</td>'
                    f'<td style="{note};padding-top:5px;text-align:center">do ±2&nbsp;% {p["flat"]*100:.0f}&nbsp;%</td>'
                    f'<td style="{note};padding-top:5px;text-align:right;width:33%">růst {p["up"]*100:.0f}&nbsp;%</td></tr></table>'
                    + (f'<div style="font-size:16px;line-height:1.5;color:{C["mut"]};margin-top:6px">{esc(f["reasoning"])}</div>' if with_reason else "")
                    + '</div>')
        return out

    def news_rows(points, keys):
        return "".join(
            f'<div style="{row}"><div style="font-size:17px;font-weight:700;line-height:1.3">'
            f'<span style="color:{C["hero"]}">{esc(name)}:</span> {esc(title)}</div>'
            + "".join(f'<div style="font-size:16px;line-height:1.5;color:{C["mut"]};margin-top:4px">{esc(p[k])}</div>' for k in keys)
            + '</div>' for p in points
            for name in [BY_SYM.get(p["asset"], {}).get("name", p["asset"])]
            for title in [re.sub(rf"^{re.escape(name)}:\s*", "", p["title"], flags=re.I) or p["title"]])

    forecasts = analysis.get("forecasts", [])
    # BTC, S&P 500 and Nasdaq 100 always come first, then the AI's highlights
    core = [f for k in CORE for f in forecasts if f["asset"] == k]
    top = core + [f for f in forecasts if f.get("highlight") and f["asset"] not in CORE]
    top = top or forecasts
    strip = "".join(
        f'<td style="width:33%;vertical-align:top;padding:18px 8px 0 0"><div style="font-size:14px;color:{C["hm"]}">{esc(BY_SYM[k]["name"])}</div>'
        f'<div style="font-size:23px;font-weight:700;line-height:1.2;color:#fff;white-space:nowrap">{fmt_price(cp[k]["price"])}</div>'
        f'<div style="font-size:14px;color:#fff;white-space:nowrap">{"▲" if cp[k]["d1"] >= 0 else "▼"} {pct(cp[k]["d1"])}</div>'
        f'<div style="font-size:13px;color:{C["hm"]};white-space:nowrap">{"za 24 h" if k in COINBASE else "k " + cz_day(cp[k]["date"])}</div></td>'
        for k in CORE if k in cp)
    strip = f'<table {table}><tr>{strip}</tr></table>' if strip else ""
    summary = analysis.get("summary") or [p["title"] for p in analysis.get("points", [])[:3]]
    lede = "" if kind == "breaking" else esc(analysis["lede"]) if analysis.get("lede") else "<br>".join(esc(s) for s in summary[:3])
    lede = f'<div style="font-size:16px;line-height:1.5;color:#fff;margin-top:12px">{lede}</div>' if lede else ""
    learn = ""
    ls = load_json(TRACK_FILE, {}).get("learning", {})
    if ls.get("ai_brier") is not None:
        learn = (f'<div style="{note};padding-top:4px">{verdict(ls)} ({ls["resolved"]} vyhodnocených předpovědí). '
                 f'Směr na týden je hodně nejistý, náhoda je 33&nbsp;%.</div>')
    lab = proposal_box(repo, today) if kind != "breaking" else ""
    econ_rows = event_rows(analysis, ctx)
    econ_html = section('Makro data: můj odhad', econ_rows) if econ_rows else ''

    if kind == "breaking":
        p = (analysis.get("points") or [{"what": analysis.get("headline", ""), "why": analysis.get("reason", "")}])[0]
        body = (f'<div style="font-size:17px;line-height:1.5">{esc(p["what"])}</div>'
                + section('Proč na tom záleží', f'<div style="font-size:16px;line-height:1.5;color:{C["mut"]}">{esc(p["why"])}</div>')
                + (section('Kde může být cena za týden', forecast_rows(forecasts[:2])) if forecasts else '') + econ_html)
        tag = "Horká novinka"
    elif kind == "summary":
        res = ""
        if resolved:
            hits = sum(1 for p in resolved if p["hit"])
            res = (f'<div style="{note};padding-top:6px">Vyhodnoceno {len(resolved)}, vyšlo {hits}: '
                   + ", ".join(f'{esc(p["asset"])} {"✓" if p["hit"] else "✗"}' for p in resolved) + '</div>')
        ch = "".join(f'<li style="margin:0 0 4px">{esc(c)}</li>' for c in (analysis.get("strategy_changes") or [])[:4])
        body = (section('Co hýbe trhem', news_rows(analysis["points"][:6], ("what", "why")))
                + section('Kde může být cena za týden', forecast_rows(top[:7], with_reason=True) + learn + res) + econ_html
                + (section('Co se AI naučila', f'<ul style="margin:0;padding-left:20px;font-size:16px;line-height:1.5">{ch}</ul>') if ch else ''))
        tag = "Souhrn"
    else:
        today_ev = [e for e in upcoming if days_until(e, today) == 0 or (e.get("hi") and days_until(e, today) <= 2)][:3]
        ev = "".join(f'<div style="{row};font-size:16px;line-height:1.4"><b>{cz_day(e["d"])}</b> {esc(e["t"])}</div>' for e in today_ev)
        pts = news_rows(analysis.get("points", [])[:3], ("why",))
        body = ((section('Co hýbe trhem', pts) if pts else '')
                + section('Kde může být cena za týden', forecast_rows(top[:5]) + learn) + econ_html
                + (section('Co přijde', ev) if ev else ''))
        tag = "Ranní briefing"

    button = (f'<a href="{esc(DASHBOARD_URL)}" style="display:block;margin-top:28px;padding:14px 16px;text-align:center;'
              f'background:{C["hero"]};color:#fff;border-radius:8px;text-decoration:none;font-weight:700;font-size:16px">'
              f'Otevřít celý přehled</a>') if DASHBOARD_URL.startswith("https://") else ""
    lc = ctx.get("live_check") or {}
    warn = ""
    if lc.get("moves"):
        rows = "".join(
            f'<div style="margin-top:4px"><b>{esc(m["name"])}</b> {pct(m["pct"])}: {fmt_price(m["was"])} → <b>{fmt_price(m["now"])}</b></div>'
            for m in lc["moves"])
        warn = (f'<div style="background:#FFE14D;border-radius:8px;padding:12px 14px;margin:24px 0 0;font-size:16px;line-height:1.45;color:{C["ink"]}">'
                f'<b>Od sběru dat v {prague(lc.get("collected", ""), today)} se cena výrazně pohnula.</b> Text níže to ještě nezahrnuje.{rows}</div>')
    live_txt = f'Ceny ověřeny v {prague(lc["asof"], today)}, akcie k poslední uzávěrce. ' if lc.get("asof") else ""
    day = f'{["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"][today.weekday()]} {cz_day(str(today))}'
    page = f"""<!DOCTYPE html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:0;background:{C['soft']};font-family:'Schibsted Grotesk',-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;color:{C['ink']}">
<div style="max-width:600px;margin:0 auto;background:#fff">
<div style="background:{C['hero']};padding:24px 24px 22px">
<div style="font-size:15px;color:#fff"><b>{tag}</b>, {day}</div>
<h1 style="font-size:28px;font-weight:700;line-height:1.15;letter-spacing:-.01em;margin:12px 0 0;color:#fff">{esc(analysis['headline'])}</h1>
{lede}
{strip}
</div>
<div style="padding:0 24px 28px">
{warn}
<div style="{'padding-top:24px' if kind == 'breaking' else ''}">{body}</div>
{lab}
{button}
<div style="font-size:14px;line-height:1.5;color:{C['mut']};margin-top:20px">{live_txt}Není to investiční doporučení.
<a href="{feedback}" style="color:{C['mut']}">Napiš připomínku</a></div>
</div></div></body></html>"""
    page = re.sub(r"(?<=\d) (?=%)", "&nbsp;", page)
    return re.sub(r"(?<=\d) (?=\d{3}(?![\d%p]))", "&nbsp;", page)  # keep "27 898" on one line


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


def _nice_step(price: float) -> float:
    """Round-number spacing for levels, about 5 % of the price (BTC 52k -> 2 500, NVDA 150 -> 10)."""
    raw = price * 0.05
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw * 0.8:
            return m * mag
    return 10 * mag


def roll_alerts(prices: dict, today: date) -> list:
    """A crossed level is no longer interesting: archive it, add the next round level further in the same
    direction and a 'back across' level at the broken price. The morning team then refines the notes."""
    cfg = load_json(ALERTS_FILE, {"alerts": []})
    crossed = {al["id"] for al in crossed_alerts(prices)}
    if not crossed:
        return []
    keep, changes = [], []
    hist = cfg.get("hit", [])
    for al in cfg["alerts"]:
        if al["id"] not in crossed:
            keep.append(al)
            continue
        cur = prices[al["asset"]]["price"]
        hist.insert(0, {**al, "hit_date": str(today), "hit_price": round(cur, 4)})
        step = _nice_step(cur)
        if al["dir"] == "below":
            nxt = math.floor(cur * 0.97 / step) * step
        else:
            nxt = math.ceil(cur * 1.03 / step) * step
        nxt = int(nxt) if nxt >= 10 else round(nxt, 4)
        word, back = ("pod", "nad") if al["dir"] == "below" else ("nad", "pod")
        lvl = fmt_price(al["price"])
        new = [
            {"id": f"{al['asset'].lower()}-{al['dir']}-{nxt}", "asset": al["asset"], "dir": al["dir"], "price": nxt,
             "note": f"Další hladina po prolomení {lvl} ({today})", "auto": True},
            {"id": f"{al['asset'].lower()}-{'above' if al['dir'] == 'below' else 'below'}-{al['price']}", "asset": al["asset"],
             "dir": "above" if al["dir"] == "below" else "below", "price": al["price"],
             "note": f"Návrat {back} prolomenou hladinu {lvl}", "auto": True},
        ]
        ids = {a["id"] for a in cfg["alerts"]} | {a["id"] for a in keep}
        for n in new:
            if n["id"] not in ids:
                keep.append(n)
                ids.add(n["id"])
        changes.append(f"{al['asset']} {word} {lvl} překročeno → nově hlídám {word} {fmt_price(nxt)} a návrat {back} {lvl}")
    cfg["alerts"], cfg["hit"] = keep, hist[:20]
    save_json(ALERTS_FILE, cfg)
    return changes


def fmt_levels_for_prompt(prices: dict) -> str:
    """Current watched levels plus recent highs/lows and averages, so the team can choose sensible new levels."""
    rows = []
    for al in load_json(ALERTS_FILE, {"alerts": []})["alerts"]:
        p = prices.get(al["asset"])
        dist = f"{(al['price'] / p['price'] - 1) * 100:+.1f} % od ceny" if p else "cena chybí"
        rows.append(f"- {al['id']}: {al['asset']} {'pod' if al['dir'] == 'below' else 'nad'} {fmt_price(al['price'])} ({dist})"
                    f"{' [automaticky, uprav poznámku nebo úroveň]' if al.get('auto') else ''} · {al.get('note', '')}")
    rows.append("Opěry a odpory (min/max za 30 a 90 dní, průměr 50 a 200 dní):")
    for a in ASSETS:
        s = SERIES.get(a["sym"])
        if s is None or len(s) < 200:
            continue
        rows.append(f"  {a['sym']:6} 30d {fmt_price(s.tail(30).min())}–{fmt_price(s.tail(30).max())} · "
                    f"90d {fmt_price(s.tail(90).min())}–{fmt_price(s.tail(90).max())} · "
                    f"MA50 {fmt_price(s.tail(50).mean())} · MA200 {fmt_price(s.tail(200).mean())}")
    return "\n".join(rows)


def move_limit(a: dict, base: float) -> float:
    """BTC, S&P 500 and Nasdaq keep fixed limits. For the rest a move must also be unusual for that asset now:
    at least twice its normal daily move, otherwise volatile weeks bring an email every two hours."""
    s = SERIES.get(a["sym"])
    if a["sym"] in CORE or s is None or len(s) < 21:
        return base
    return max(base, 2 * float(s.pct_change().tail(20).std() * 100))


def hard_triggers(prices: dict, evs: list, today: date, state: dict) -> list:
    out = []
    for al in crossed_alerts(prices):
        # One level at most once a day, whichever way it is crossed (2026-12-23: ETH went back and forth over 1500).
        key = f"alert:{al['asset']}:{al['price']:g}:{today}"
        if al["id"] not in state.get("alerts_on", []) and key not in state.get("alerted", []):
            word = "pod" if al["dir"] == "below" else "nad"
            out.append({"key": key, "asset": al["asset"],
                        "text": f"{BY_SYM[al['asset']]['name']} {word} hlídanou hladinou {format(al['price'], ',').replace(',', ' ')} ({al.get('note', '')})"})
    for a in ASSETS:
        p = prices.get(a["sym"])
        if p and abs(p["d1"]) >= move_limit(a, a["th"]) and f"{a['sym']}:{p['date']}" not in state["alerted"]:
            out.append({"key": f"{a['sym']}:{p['date']}", "asset": a["sym"], "text": f"{a['name']} {p['d1']:+.1f} % za den"})
    for e in evs:
        du = days_until(e, today)
        if e.get("hi") and du in (-1, 0, 1) and f"ev:{e['id']}:{du}" not in state["alerted"]:
            when = {-1: "proběhlo včera", 0: "je dnes", 1: "je zítra"}[du]
            out.append({"key": f"ev:{e['id']}:{du}", "text": f"{e['t']} {when}"})
    return out


def intraday_triggers(prices: dict, state: dict, today: date) -> list:
    """Big move since the morning analysis, e.g. BTC −4 % between 6:00 and noon."""
    base = state.get("morning_prices", {}) if state.get("morning_date") == str(today) else {}
    out = []
    for a in ASSETS:
        p, b = prices.get(a["sym"]), base.get(a["sym"])
        if not p or not b:
            continue
        move = (p["price"] / b - 1) * 100
        key = f"move:{a['sym']}:{today}:{'up' if move > 0 else 'down'}"
        if abs(move) >= move_limit(a, MOVE_ALERT[a["kind"]]) and key not in state.get("alerted", []):
            out.append({"key": key, "asset": a["sym"], "text": f"{a['name']} {move:+.1f} % od ranního emailu ({fmt_price(b)} → {fmt_price(p['price'])})"})
    return out


def save_track(preds: list, today: date) -> dict:
    stats = track_stats(preds)
    save_json(TRACK_FILE, {
        "updated": str(today), "stats": stats, "learning": learning_stats(preds),
        "recent": [{k: p.get(k) for k in ("created", "due", "asset", "direction", "probability", "probs", "resolved", "change", "actual", "hit",
                                          "baseline", "baseline_p", "baseline_hit", "reasoning")}
                   for p in preds[-60:]][::-1],
    })
    return stats


def current_slot(now: datetime, state: dict | None = None) -> str:
    """Until 15:00 UTC a missed morning run is made up for (on 2026-12-13 and 12-22 it silently never happened)."""
    missed = state is not None and f"{now.date()}-morning" not in state.get("published_keys", [])
    return "morning" if now.hour < 9 or (now.hour < 15 and missed) else f"intraday-{now.hour:02d}"


def analysis_task(slot: str, mode: str, resolved: list) -> str:
    if slot == "morning":
        task = ("RANNÍ BĚH. Napiš předpovědi na 7 dní pro všech 16 aktiv (forecasts: p_up, p_flat, p_down, součet 1) a kromě BTC, SPX a NDX označ 1–2 nejzajímavější highlight=true. "
                "Typ emailu (email) vyber podle docs/editorial.md: daily, summary, nebo none."
                + (" Je pondělí: podle docs/editorial.md zvaž summary." if mode == "weekly" else ""))
    else:
        task = ("KONTROLA BĚHEM DNE. Napiš jen tehdy, když je tu horká novinka podle docs/editorial.md (email=breaking, "
                "1 bod, nejvýš 2 předpovědi k dotčeným aktivům). Jinak nic nezapisuj. Nic, co už bylo dnes nahlášeno, neopakuj.")
    task += ("\n\nMAKRO DATA: ke každé události ze sekce MAKRO DATA PŘÍŠTÍCH 48 H, která ještě nemá tvou předpověď, "
             "přidej do event_forecasts odhad (postup v docs/strategy.md, část Makro data). Skutečné hodnoty minulých "
             "údajů ze seznamu ČEKÁ NA SKUTEČNOU HODNOTU doplň do event_results.")
    task += ("\n\nDÉLKA: headline max 80 znaků. summary = 3 odrážky, každá max 15 slov, s čísly. Body: title max 8 slov, "
             "what max 2 věty, why 1 věta. reasoning max 2 věty, invalidation 1 věta.")
    if resolved:
        task += "\n\nPRÁVĚ VYHODNOCENÉ PŘEDPOVĚDI:\n" + "\n".join(
            f"- {p['asset']}: nejvíc jsi čekal {p['direction']} ({p['probability']:.0%}), statistika {p.get('baseline', '?')}, "
            f"skutečnost {p['change']:+.1f} % → {'trefa' if p['hit'] else 'vedle'}" for p in resolved)
    return task


def fmt_tech_for_prompt(tech: dict, base: dict) -> str:
    lines = []
    for a in ASSETS:
        t, b = tech.get(a["sym"]), base.get(a["sym"])
        if not t:
            continue
        line = (f"{a['sym']:6} vs MA20 {t['vs_ma20']:+.1f} %, MA50 {t['vs_ma50']:+.1f} %, "
                f"MA200 {t['vs_ma200']:+.1f} % | momentum 20d {t['mom20']:+.1f} % | RSI {t['rsi']:.0f} | volatilita {t['vol']} %/den"
                if t.get("vs_ma200") is not None else f"{a['sym']:6} {t['state']}")
        if b:
            line += (f"\n       statistika na 7 dní: růst {b['up']:.0%}, do ±2 % {b['flat']:.0%}, pokles {b['down']:.0%} "
                     f"({b['condition']}); v 8 z 10 případů skončí mezi {b['low']:+.0f} % a {b['high']:+.0f} %")
        lines.append(line)
    return "\n".join(lines)


def live_check(ctx: dict, analysis: dict) -> dict:
    """Compare prices at sending time with the ones the analysis was written from."""
    syms = list(dict.fromkeys(["BTC", "SPX", "NDX"] + [f["asset"] for f in analysis.get("forecasts", []) if f.get("highlight")]
                              + [p["asset"] for p in analysis.get("points", []) if p.get("asset") in BY_SYM]))
    snap = live_snapshot(syms)
    moves = []
    for sym, now_p in snap.items():
        was = ctx["prices"].get(sym, {}).get("price")
        if was:
            pct = (now_p / was - 1) * 100
            if abs(pct) >= LIVE_WARN[BY_SYM[sym]["kind"]]:
                moves.append({"sym": sym, "name": BY_SYM[sym]["name"], "was": was, "now": now_p, "pct": round(pct, 2)})
    print(f"live check: {len(snap)} prices, {len(moves)} big moves since collection")
    return {"asof": datetime.now(timezone.utc).strftime("%H:%M"), "collected": ctx.get("collected_at", "")[11:16],
            "prices": snap, "moves": moves}


def normalize_forecasts(analysis: dict, ctx: dict) -> None:
    """Three probabilities within reach of the statistics; direction, probability and range follow from them."""
    for f in analysis.get("forecasts", []):
        b = (ctx.get("base_rates") or {}).get(f["asset"]) or None
        p = forecast_probs(f, b)
        f.update({f"p_{k}": p[k] for k in CLASSES})
        f["direction"] = max(p, key=p.get)
        f["probability"] = p[f["direction"]]
        if b and b.get("low") is not None:
            f["range_low_pct"], f["range_high_pct"] = b["low"], b["high"]
        f["price_at"] = (ctx.get("prices") or {}).get(f["asset"], {}).get("price")


MAX_BREAKING = 3        # hot-news emails a day; BTC, S&P 500, Nasdaq and macro releases may add up to 2 more


def breaking_allowed(state: dict, today, triggers: list) -> bool:
    sent = sum(e["kind"] == "breaking" and e["date"] == str(today) for e in state.get("sent_log", []))
    core = any(t.get("asset") in CORE or t["key"].startswith("econ:") for t in triggers)
    return sent < MAX_BREAKING + (2 if core else 0)


def publish_analysis(ctx: dict, analysis: dict, state: dict) -> None:
    today = date.fromisoformat(ctx["date"])
    slot = ctx.get("slot", "morning")
    kind = analysis.get("email") or ("summary" if ctx.get("mode") == "weekly" else "daily")
    if kind == "breaking" and not breaking_allowed(state, today, ctx.get("triggers", [])):
        print("daily limit of hot-news emails reached, dashboard only")
        kind, quiet = "none", True
    else:
        quiet = False
    normalize_forecasts(analysis, ctx)
    preds = load_json(PREDICTIONS_FILE, [])
    if slot == "morning":
        for f in analysis.get("forecasts", []):
            p = ctx["prices"].get(f["asset"])
            if not p or f.get("direction") not in ("up", "down", "flat"):
                continue
            b = ctx.get("baselines", {}).get(f["asset"], {})
            preds = [x for x in preds if x["id"] != f"{today}-{f['asset']}"]
            preds.append({
                "id": f"{today}-{f['asset']}", "created": str(today), "due": str(today + timedelta(days=HORIZON_DAYS)),
                "asset": f["asset"], "direction": f["direction"], "probability": f["probability"], "price_at": p["price"],
                "probs": {k: f[f"p_{k}"] for k in CLASSES},
                "base_probs": {k: ctx["base_rates"][f["asset"]][k] for k in CLASSES} if ctx.get("base_rates", {}).get(f["asset"]) else None,
                "range": [f["range_low_pct"], f["range_high_pct"]], "reasoning": f["reasoning"], "resolved": False,
                "baseline": b.get("baseline"), "baseline_p": b.get("baseline_p"),
            })
        save_json(PREDICTIONS_FILE, preds)
    stats = save_track(preds, today)
    try:
        n = econ_mod.record(analysis.get("event_forecasts", []), ctx.get("econ", {}), ctx.get("collected_at", str(today)))
        if analysis.get("event_results"):
            preds_e = json.loads(econ_mod.EVENT_PREDS_FILE.read_text(encoding="utf-8")) if econ_mod.EVENT_PREDS_FILE.exists() else []
            manual = {r["id"]: r for r in analysis["event_results"] if r.get("id")}
            econ_mod.resolve(preds_e, datetime.now(timezone.utc), manual)
            econ_mod.EVENT_PREDS_FILE.write_text(json.dumps(preds_e, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        ctx["econ_stats"] = econ_mod.save_track(datetime.now(timezone.utc))
        print(f"event forecasts stored: {n}")
    except Exception as e:
        print(f"event forecasts failed: {e}")

    if kind != "none":
        prefix = {"breaking": "🔥 ", "summary": "📊 Souhrn: ", "daily": "☀️ "}.get(kind, "")
        ctx["live_check"] = live_check(ctx, analysis)
        body = build_email(kind, analysis, ctx, stats)
        EMAIL_PREVIEW_FILE.write_text(body, encoding="utf-8")
        if EMAIL_ENABLED:
            send_email(body, (prefix + analysis["headline"])[:150])
        else:
            print("email disabled (EMAIL_ENABLED not set) — analysis published to dashboard only")
        state["last_sent"] = str(today)
        state.setdefault("sent_log", []).append({"date": str(today), "slot": slot, "kind": kind, "headline": analysis["headline"]})
        state["sent_log"] = state["sent_log"][-60:]
    state["alerted"] = (state.get("alerted", []) + [t["key"] for t in ctx.get("triggers", [])])[-300:]

    entry = {"generated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "kind": "breaking" if quiet else kind if kind != "none" else "daily",
             "slot": slot, "reason": analysis.get("reason") or ctx.get("reason", ""),
             **{k: analysis.get(k, []) for k in ("headline", "lede", "summary", "points", "forecasts", "watch_next", "sources", "strategy_changes")}}
    if slot == "morning" or kind == "breaking" or quiet:
        if slot == "morning":
            save_json(LATEST_FILE, entry)
        history = load_json(HISTORY_FILE, [])
        history.insert(0, {k: entry[k] for k in ("generated", "kind", "headline", "summary", "points", "forecasts")})
        save_json(HISTORY_FILE, history[:90])


def validate_analysis(an: dict, slot: str) -> list:
    errs = []
    for k in ("headline", "points"):
        if k not in an:
            errs.append(f"chybí pole {k}")
    if an.get("email", "daily") not in ("none", "daily", "summary", "breaking"):
        errs.append(f"neznámý typ emailu {an.get('email')}")
    if slot == "morning" and not an.get("forecasts"):
        errs.append("ranní analýza bez předpovědí")
    for p in an.get("points", []):
        for k in ("asset", "title", "what", "why", "impact"):
            if k not in p:
                errs.append(f"bod bez pole {k}")
    for f in an.get("event_forecasts", []):
        for k in ("id", "p_above", "p_inline", "p_below", "reasoning"):
            if k not in f:
                errs.append(f"předpověď makro dat bez pole {k}")
    for f in an.get("forecasts", []):
        for k in ("asset", "reasoning", "invalidation"):
            if k not in f:
                errs.append(f"předpověď bez pole {k}")
        if not all(isinstance(f.get(f"p_{k}"), (int, float)) for k in CLASSES) \
                and not (f.get("direction") in CLASSES and isinstance(f.get("probability"), (int, float))):
            errs.append(f"předpověď {f.get('asset')} bez p_up, p_flat, p_down")
        if f.get("asset") not in BY_SYM:
            errs.append(f"neznámé aktivum {f.get('asset')}")
    return errs


def publish_from_files() -> int:
    """Publish what a Claude routine wrote into data/analysis.json for the current data/context.json."""
    ctx = load_json(CONTEXT_FILE, None)
    an = load_json(ANALYSIS_FILE, None)
    if not ctx or not an:
        print("no context or analysis, nothing to publish")
        return 0
    slot = ctx.get("slot", "morning")
    key = f"{ctx['date']}-{slot}"
    state = load_json(STATE_FILE, {"alerted": [], "last_sent": None})
    if an.get("date") != ctx["date"] or an.get("slot", "morning") != slot:
        print(f"analysis {an.get('date')}/{an.get('slot', 'morning')} != context {ctx['date']}/{slot}, skipping")
        return 0
    if key in state.get("published_keys", []):
        print(f"{key} already published")
        return 0
    state["published_keys"] = (state.get("published_keys", []) + [key])[-30:]
    if an.get("skip"):
        print(f"routine decided not to publish: {an.get('reason', '')}")
        save_json(STATE_FILE, state)
        return 0
    errs = validate_analysis(an, slot)
    if errs:
        print("invalid analysis: " + "; ".join(errs))
        return 1
    publish_analysis(ctx, an, state)
    save_json(STATE_FILE, state)
    print(f"published {key} ({an.get('email', 'daily')})")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="auto", choices=["auto", "daily", "weekly"])
    ap.add_argument("--slot", default="auto", help="morning or intraday-HH (default: from the current UTC hour)")
    ap.add_argument("--force", action="store_true", help="publish even if nothing important happened")
    ap.add_argument("--dry-run", action="store_true", help="no Claude call, no email; writes preview.html")
    ap.add_argument("--collect", action="store_true", help="only gather data into data/context.json for a Claude routine")
    ap.add_argument("--publish", action="store_true", help="publish data/analysis.json written by a Claude routine")
    args = ap.parse_args()

    if args.publish:
        return publish_from_files()

    global NEXT_HALVING
    now = datetime.now(timezone.utc)
    today = now.date()
    mode = args.mode if args.mode != "auto" else ("weekly" if today.weekday() == 0 else "daily")
    slot = args.slot if args.slot != "auto" else current_slot(now, load_json(STATE_FILE, {}))
    print(f"mode={mode} slot={slot} today={today}")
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

    tech, base = {}, {}
    for a in ASSETS:
        s = SERIES.get(a["sym"])
        if s is None or len(s) < 60:
            continue
        try:
            tech[a["sym"]] = features(s)
            base[a["sym"]] = base_rates(s, 7 if a["kind"] == "crypto" else 5)
        except Exception as e:
            print(f"features failed {a['sym']}: {e}")
    print(f"base rates: {sum(1 for b in base.values() if b)}/{len(ASSETS)}")

    evs = all_events(today)
    upcoming = events_window(evs, today, 0, 7)
    recent = events_window(evs, today, -2, -1)
    resolved = resolve_predictions(preds, prices, today) if slot == "morning" else []
    triggers = hard_triggers(prices, evs, today, state)
    try:
        econ = econ_mod.collect(now)
    except Exception as e:
        print(f"econ failed: {e}")
        econ = {"upcoming": [], "stats": {}, "unforecast_soon": []}
    print(f"econ: {len(econ['upcoming'])} releases in 48 h, {len(econ['unforecast_soon'])} soon without forecast")
    for eid in econ.get("unforecast_soon", []):
        e = next(x for x in econ["upcoming"] if x["id"] == eid)
        key = f"econ:{eid}"
        if key not in state.get("alerted", []):
            triggers.append({"key": key, "text": f"{e['cz']} do 8 hodin ({e['time'][11:16]} ET), ještě bez předpovědi"})
    rolled = roll_alerts(prices, today)
    if rolled:
        print("alerts rolled: " + "; ".join(rolled))
    if slot == "morning":
        state["morning_prices"] = {k: v["price"] for k, v in prices.items()}
        state["morning_date"] = str(today)
    else:
        triggers += intraday_triggers(prices, state, today)
    ls = learning_stats(preds)
    reported_today = [h["headline"] for h in load_json(HISTORY_FILE, []) if h.get("generated", "").startswith(str(today))]

    weekday = ["po", "út", "st", "čt", "pá", "so", "ne"][today.weekday()]
    can_send = slot == "morning" or breaking_allowed(state, today, triggers)
    context = (
        f"Dnes je {today} ({weekday}), běh: {slot}.\n\n"
        f"CENY (stav k {now.strftime('%H:%M')} UTC; krypto živě z Coinbase, změna za 24 h; akcie poslední uzávěrka):\n{fmt_prices_for_prompt(prices) or 'nepodařilo se stáhnout'}\n\n"
        f"TREND A STATISTIKA (pravděpodobnosti pro příštích 7 dní podle 10 let dat a současné rozkolísanosti; tohle je tvůj výchozí bod):\n"
        f"{fmt_tech_for_prompt(tech, base) or 'nedostupné'}\n\n"
        f"TVOJE DOSAVADNÍ VÝSLEDKY:\n{fmt_learning(ls)}\n\n"
        f"MAKRO (jen pro kontext, bez předpovědí):\n{fmt_macro_for_prompt()}\n\n"
        f"Fear & Greed (krypto): {(str(fg['value']) + ' ' + fg['label']) if fg else 'nedostupné'}\n\n"
        f"BTC PÁKA A LIKVIDACE:\n{fmt_derivs_for_prompt(derivs)}\n\n"
        f"MAKRO DATA PŘÍŠTÍCH 48 H (konsenzus z Forex Factory, pravděpodobnosti ze sázkového trhu Kalshi, nowcast Cleveland Fed):\n{econ_mod.fmt_for_prompt(econ, now)}\n\n"
        f"TVOJE VÝSLEDKY U MAKRO DAT:\n{econ_mod.fmt_stats(econ.get('stats', {}))}\n\n"
        f"UDÁLOSTI PŘÍŠTÍCH 7 DNÍ:\n{fmt_events_for_prompt(upcoming, today)}\n\n"
        f"UDÁLOSTI POSLEDNÍCH 2 DNÍ:\n{fmt_events_for_prompt(recent, today)}\n\n"
        f"HLÍDANÉ HLADINY{(' (dnes posunuto: ' + '; '.join(rolled) + ')') if rolled else ''}:\n{fmt_levels_for_prompt(prices)}\n\n"
        f"AUTOMATICKÉ SPOUŠTĚČE: {'; '.join(t['text'] for t in triggers) or 'žádné'}\n\n"
        + ("" if can_send else "LIMIT HORKÝCH NOVINEK NA DNES JE VYČERPANÝ, nic nezapisuj.\n\n") +
        f"UŽ DNES NAHLÁŠENO: {' | '.join(reported_today) or 'nic'}\n\n"
        f"POSLEDNÍ EMAILY: {'; '.join(e['date'] + ' ' + e['kind'] for e in state.get('sent_log', [])[-10:]) or 'žádné'}\n\n"
        f"TITULKY ZPRÁV (posledních ~24 h, Google News / Yahoo / CoinDesk / Cointelegraph):\n{fmt_news_for_prompt(news)}"
    )
    must = (slot == "morning" and (mode == "weekly" or args.force)) or (bool(triggers) and can_send)
    reason = "; ".join(t["text"] for t in triggers) if triggers else ("týdenní přehled" if mode == "weekly" else "")
    last = state.get("last_sent")
    ctx = {
        "date": str(today), "slot": slot, "mode": mode, "must_publish": must, "reason": reason,
        "collected_at": now.isoformat(timespec="minutes"),
        "days_since_last": (today - date.fromisoformat(last)).days if last else None,
        "context": context, "task": analysis_task(slot, mode, resolved),
        "econ": {k: econ.get(k) for k in ("upcoming", "stats")},
        "triggers": triggers, "resolved": resolved, "upcoming": upcoming, "fg": fg,
        "prices": prices, "asset_symbols": [a["sym"] for a in ASSETS],
        "baselines": {k: {"baseline": v["baseline"], "baseline_p": v["baseline_p"]} for k, v in base.items() if v},
        "tech": tech, "base_rates": base,
    }

    if args.dry_run:
        print(context[:5000])
        analysis = {"headline": "Náhled (dry run, bez Claude)", "email": "daily",
                    "summary": ["ukázka"] * 3,
                    "points": [{"asset": "BTC", "title": "ukázka", "what": "—", "why": "—", "impact": "neutrální"}],
                    "forecasts": [{"asset": k, "direction": v["baseline"], "probability": v["baseline_p"], "range_low_pct": -3,
                                   "range_high_pct": 3, "reasoning": "statistický základ", "invalidation": "—"}
                                  for k, v in base.items() if v][:4],
                    "watch_next": [], "sources": []}
        (ROOT / "preview.html").write_text(build_email("daily", analysis, ctx, track_stats(preds)), encoding="utf-8")
        print("wrote preview.html")
        return 0

    state["alerts_on"] = [al["id"] for al in crossed_alerts(prices)]
    save_json(PREDICTIONS_FILE, preds)
    save_json(DERIVS_FILE, derivs)
    save_json(PRICES_FILE, {"updated": now.isoformat(timespec="minutes"),
                            "prices": {k: {"price": v["price"], "d1": round(v["d1"], 2), "date": v["date"]} for k, v in prices.items()},
                            "tech": tech, "base_rates": base, "macro": MACRO_NOW})
    save_track(preds, today)

    if args.collect:
        save_json(CONTEXT_FILE, ctx)
        save_json(STATE_FILE, state)
        print(f"context written ({slot}, {'must publish' if must else 'routine decides'})")
        return 0

    analysis = claude_json(ANALYST_SYSTEM, context + "\n\n" + ctx["task"], ANALYSIS_SCHEMA, effort="high", web_search=True)
    publish_analysis(ctx, analysis, state)
    save_json(STATE_FILE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
