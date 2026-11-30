"""Trend features, historical base rates and forecast-accuracy stats that the morning analysis learns from."""
from __future__ import annotations

import numpy as np
import pandas as pd

FLAT_BAND = 2.0  # same rule as forecast scoring: |move| < 2 % counts as "flat"
MIN_MATCHES = 40


def _rsi(s: pd.Series, n: int = 14) -> pd.Series:
    d = s.diff()
    gain = d.clip(lower=0).rolling(n).mean()
    loss = (-d.clip(upper=0)).rolling(n).mean()
    return 100 - 100 / (1 + gain / loss.replace(0, np.nan))


def _states(s: pd.Series) -> pd.DataFrame:
    rsi = _rsi(s)
    return pd.DataFrame({
        "trend": np.where(s > s.rolling(50).mean(), "nad MA50", "pod MA50"),
        "mom": np.where(s.pct_change(20) > 0, "momentum ↑", "momentum ↓"),
        "zone": pd.cut(rsi, [-1, 30, 70, 101], labels=["RSI<30", "RSI 30–70", "RSI>70"]).astype(str),
        "valid": s.rolling(50).mean().notna() & rsi.notna(),
    }, index=s.index)


def features(s: pd.Series) -> dict:
    last = float(s.iloc[-1])

    def dist(n):
        return round((last / float(s.tail(n).mean()) - 1) * 100, 1) if len(s) >= n else None

    st = _states(s).iloc[-1]
    return {
        "vs_ma20": dist(20), "vs_ma50": dist(50), "vs_ma200": dist(200),
        "mom20": round((last / float(s.iloc[-21]) - 1) * 100, 1) if len(s) > 21 else None,
        "rsi": round(float(_rsi(s).iloc[-1]), 0),
        "vol": round(float(s.pct_change().tail(20).std() * 100), 1),
        "state": f"{st['trend']}, {st['mom']}, {st['zone']}",
    }


def base_rates(s: pd.Series, horizon: int) -> dict:
    """How the next `horizon` bars turned out historically in the same trend/momentum/RSI state as today."""
    st = _states(s)
    fwd = (s.shift(-horizon) / s - 1) * 100
    df = st.assign(fwd=fwd)[st["valid"]].dropna(subset=["fwd"])
    if len(df) < MIN_MATCHES:
        return {}
    df["out"] = np.where(df["fwd"] > FLAT_BAND, "up", np.where(df["fwd"] < -FLAT_BAND, "down", "flat"))
    cur = st.iloc[-1]
    m = df[(df.trend == cur.trend) & (df.mom == cur.mom) & (df.zone == cur.zone)]
    cond = f"{cur.trend}, {cur.mom}, {cur.zone}"
    if len(m) < MIN_MATCHES:
        m = df[(df.trend == cur.trend) & (df.mom == cur.mom)]
        cond = f"{cur.trend}, {cur.mom}"
    if len(m) < MIN_MATCHES:
        m, cond = df, "bez podmínky"
    rates = m["out"].value_counts(normalize=True)
    allr = df["out"].value_counts(normalize=True)
    pick = rates.idxmax()
    return {
        "condition": cond, "n": int(len(m)), "horizon": horizon,
        "up": round(float(rates.get("up", 0)), 2), "flat": round(float(rates.get("flat", 0)), 2),
        "down": round(float(rates.get("down", 0)), 2),
        "all": {k: round(float(allr.get(k, 0)), 2) for k in ("up", "flat", "down")},
        "median_move": round(float(m["fwd"].median()), 1),
        "baseline": pick, "baseline_p": round(float(rates[pick]), 2),
    }


def learning_stats(preds: list) -> dict:
    """Calibration, the AI vs the statistical baseline, per-asset results and recent misses."""
    done = [p for p in preds if p.get("resolved")]
    if not done:
        return {"resolved": 0}
    buckets = []
    for lo, hi in [(0, .45), (.45, .55), (.55, .65), (.65, .75), (.75, 1.01)]:
        b = [p for p in done if lo <= p["probability"] < hi]
        if b:
            buckets.append({"range": f"{int(lo*100)}–{min(int(hi*100), 100)} %", "n": len(b),
                            "said": round(sum(p["probability"] for p in b) / len(b) * 100),
                            "actual": round(sum(p["hit"] for p in b) / len(b) * 100)})
    with_base = [p for p in done if "baseline_hit" in p]
    per = {}
    for p in done:
        a = per.setdefault(p["asset"], {"n": 0, "ai": 0, "base_n": 0, "base": 0})
        a["n"] += 1
        a["ai"] += p["hit"]
        if "baseline_hit" in p:
            a["base_n"] += 1
            a["base"] += p["baseline_hit"]
    misses = [{"date": p["created"], "asset": p["asset"], "said": p["direction"], "prob": p["probability"],
               "actual": p["actual"], "change": p["change"], "why": p.get("reasoning", "")[:160]}
              for p in done if not p["hit"]][-8:]
    return {
        "resolved": len(done),
        "ai_hit": round(sum(p["hit"] for p in done) / len(done) * 100, 1),
        "base_hit": round(sum(p["baseline_hit"] for p in with_base) / len(with_base) * 100, 1) if with_base else None,
        "calibration": buckets,
        "per_asset": {k: {"n": v["n"], "ai": round(v["ai"] / v["n"] * 100),
                          "base": round(v["base"] / v["base_n"] * 100) if v["base_n"] else None}
                      for k, v in sorted(per.items(), key=lambda kv: -kv[1]["n"])},
        "recent_misses": misses,
    }


def fmt_learning(ls: dict) -> str:
    if not ls.get("resolved"):
        return "Zatím žádná vyhodnocená předpověď. Opírej se o historický základ."
    lines = [f"Vyhodnoceno {ls['resolved']} předpovědí. Ty: {ls['ai_hit']} % trefa"
             + (f", samotná statistika (základní předpověď): {ls['base_hit']} %." if ls.get("base_hit") is not None else ".")]
    if ls["calibration"]:
        lines.append("Kalibrace (říkal jsi → skutečnost): " + "; ".join(
            f"{b['range']}: {b['said']} % → {b['actual']} % (n={b['n']})" for b in ls["calibration"]))
    lines.append("Podle aktiv (ty / statistika): " + "; ".join(
        f"{k} {v['ai']} %/{v['base'] if v['base'] is not None else '–'} % (n={v['n']})" for k, v in ls["per_asset"].items()))
    if ls["recent_misses"]:
        lines.append("Poslední chyby: " + " | ".join(
            f"{m['date']} {m['asset']} čekal {m['said']} {m['prob']:.0%}, bylo {m['change']:+.1f} %" for m in ls["recent_misses"]))
    return "\n".join(lines)
