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


CLASSES = ("up", "flat", "down")
AI_MAX_SHIFT = 0.10   # how far the AI may move each probability from the statistics
RECENT = 750          # trading days used for the plain long-run frequencies


def _shares(x) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    return np.array([(x > FLAT_BAND).mean(), (np.abs(x) <= FLAT_BAND).mean(), (x < -FLAT_BAND).mean()])


def base_rates(s: pd.Series, horizon: int) -> dict:
    """Probabilities of up / within ±2 % / down after `horizon` bars, given how volatile the asset is now.

    Average of two estimates: past moves rescaled to today's volatility, and plain frequencies of the last 3 years.
    A 10-year walk-forward test (10 000 forecasts, 16 assets) gave a three-way Brier score of 0.633, against 0.645
    for the former trend/momentum/RSI conditioning, 0.639 for plain frequencies and 0.667 for guessing thirds."""
    s = s.astype(float)
    r = np.log(s).diff() * 100
    fast = np.sqrt((r ** 2).ewm(alpha=0.06).mean())
    slow = r.rolling(250, min_periods=60).std()
    sig = (0.6 * fast + 0.4 * slow).values
    fwd = ((s.shift(-horizon) / s - 1) * 100).values
    known = np.where(~np.isnan(fwd) & ~np.isnan(sig) & (sig > 0))[0]
    if len(known) < MIN_MATCHES * 2 or not sig[-1] > 0:
        return {}
    now = fwd[known] / sig[known] * sig[-1]
    longrun = _shares(fwd[known][-RECENT:])
    p = (_shares(now) + longrun) / 2
    p = dict(zip(CLASSES, (round(float(x), 3) for x in p / p.sum())))
    pick = max(p, key=p.get)
    ratio = sig[-1] / np.median(sig[known])
    cond = "klidnější než obvykle" if ratio < 0.8 else "rozkolísanější než obvykle" if ratio > 1.25 else "běžná rozkolísanost"
    return {
        "condition": cond, "n": int(len(known)), "horizon": horizon, **p,
        "all": dict(zip(CLASSES, (round(float(x), 2) for x in longrun))),
        "median_move": round(float(np.median(fwd[known])), 1),
        "low": round(float(np.quantile(now, 0.1)), 1), "high": round(float(np.quantile(now, 0.9)), 1),
        "baseline": pick, "baseline_p": round(p[pick], 2),
    }


def forecast_probs(f: dict, base: dict | None) -> dict:
    """The AI's three probabilities, at most AI_MAX_SHIFT from the statistics. Also accepts the old
    direction + probability format; the rest is then split in the ratio of the statistics."""
    b = {k: float(base[k]) for k in CLASSES} if base and all(k in base for k in CLASSES) else None
    if all(f.get(f"p_{k}") is not None for k in CLASSES):
        p = {k: max(0.0, float(f[f"p_{k}"])) for k in CLASSES}
    else:
        d, q = f.get("direction"), max(0.0, min(1.0, float(f.get("probability") or 0)))
        rest = {k: (b[k] if b else 1.0) for k in CLASSES if k != d}
        tot = sum(rest.values()) or 1.0
        p = {d: q, **{k: (1 - q) * v / tot for k, v in rest.items()}}
    tot = sum(p.values())
    if tot <= 0:
        return b or {k: 1 / 3 for k in CLASSES}
    p = {k: p[k] / tot for k in CLASSES}
    if b:
        p = {k: min(max(p[k], b[k] - AI_MAX_SHIFT), b[k] + AI_MAX_SHIFT, 1.0) for k in CLASSES}
        p = {k: max(v, 0.0) for k, v in p.items()}
        tot = sum(p.values())
        p = {k: v / tot for k, v in p.items()}
    return {k: round(p[k], 3) for k in CLASSES}


def brier3(probs: dict, actual: str) -> float:
    return round(sum((probs[k] - (k == actual)) ** 2 for k in CLASSES), 4)


def lean(probs: dict) -> str:
    """up / flat / down when one outcome clearly leads, otherwise 'even'."""
    a, b = sorted(probs.values(), reverse=True)[:2]
    return max(probs, key=probs.get) if a - b >= 0.05 else "even"


def learning_stats(preds: list) -> dict:
    """The AI against the statistics on the same forecasts (three-way Brier score), calibration, recent misses."""
    done = [p for p in preds if p.get("resolved") and p.get("probs") and p.get("actual")]
    if not done:
        return {"resolved": 0}
    n = len(done)
    both = [p for p in done if p.get("base_probs")]
    buckets = []
    for lo, hi in [(0, .2), (.2, .3), (.3, .4), (.4, .5), (.5, .6), (.6, 1.01)]:
        b = [(p["probs"][k], p["actual"] == k) for p in done for k in CLASSES if lo <= p["probs"][k] < hi]
        if b:
            buckets.append({"range": f"{int(lo*100)}–{min(int(hi*100), 100)} %", "n": len(b),
                            "said": round(sum(x for x, _ in b) / len(b) * 100), "actual": round(sum(h for _, h in b) / len(b) * 100)})
    per = {}
    for p in both:
        a = per.setdefault(p["asset"], [0, 0.0, 0.0])
        a[0] += 1
        a[1] += brier3(p["probs"], p["actual"])
        a[2] += brier3(p["base_probs"], p["actual"])
    misses = [{"date": p["created"], "asset": p["asset"], "said": p["direction"], "prob": p["probability"],
               "actual": p["actual"], "change": p["change"], "why": p.get("reasoning", "")[:160]}
              for p in done if not p["hit"]][-8:]
    ai = sum(brier3(p["probs"], p["actual"]) for p in both) / len(both) if both else None
    st = sum(brier3(p["base_probs"], p["actual"]) for p in both) / len(both) if both else None
    fresh = [p for p in both if not p.get("derived")]
    return {
        "resolved": n, "days": len({p["created"] for p in done}),
        "ai_hit": round(sum(p["hit"] for p in done) / n * 100, 1),
        "base_hit": round(sum(max(p["base_probs"], key=p["base_probs"].get) == p["actual"] for p in both) / len(both) * 100, 1) if both else None,
        "ai_brier": round(ai, 3) if both else None, "base_brier": round(st, 3) if both else None, "random_brier": 0.667,
        "new_format": len(fresh),
        "outcomes": {k: sum(p["actual"] == k for p in done) for k in CLASSES},
        "calibration": buckets,
        "per_asset": {k: {"n": v[0], "ai": round(v[1] / v[0], 3), "base": round(v[2] / v[0], 3)}
                      for k, v in sorted(per.items(), key=lambda kv: -kv[1][0])},
        "recent_misses": misses,
    }


def verdict(ls: dict) -> str:
    if ls["ai_brier"] >= ls["random_brier"] - 0.01:
        return "Předpovědi zatím nejsou lepší než náhoda"
    if ls["ai_brier"] >= ls["base_brier"]:
        return "Předpovědi jsou lepší než náhoda, ale AI zatím nepřekonává samotnou statistiku"
    return "AI zatím vede nad statistikou, ale dat je ještě málo" if ls["days"] < 40 else "AI je přesnější než samotná statistika"


def fmt_learning(ls: dict) -> str:
    if not ls.get("resolved"):
        return "Zatím žádná vyhodnocená předpověď. Opírej se o statistiku."
    o = ls["outcomes"]
    lines = [f"Vyhodnoceno {ls['resolved']} předpovědí z {ls['days']} dnů (sousední dny se překrývají, takže nezávislých pozorování je mnohem míň). "
             f"Skutečnost: růst {o['up']}×, do ±2 % {o['flat']}×, pokles {o['down']}×."]
    if ls.get("ai_brier") is not None:
        lines.append(f"Brier skóre (nižší je lepší, náhoda 0,667): ty {ls['ai_brier']}, samotná statistika {ls['base_brier']}. "
                     + verdict(ls) + ". Odchyluj se od statistiky jen s konkrétním důvodem.")
    lines.append("Kalibrace všech tří pravděpodobností (říkal jsi → skutečnost): " + "; ".join(
        f"{b['said']} % → {b['actual']} % (n={b['n']})" for b in ls["calibration"]))
    lines.append("Brier podle aktiv (ty / statistika): " + "; ".join(
        f"{k} {v['ai']}/{v['base']}" for k, v in ls["per_asset"].items()))
    if ls["recent_misses"]:
        lines.append("Poslední chyby: " + " | ".join(
            f"{m['date']} {m['asset']} čekal {m['said']} {m['prob']:.0%}, bylo {m['change']:+.1f} %" for m in ls["recent_misses"]))
    return "\n".join(lines)
