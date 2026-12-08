"""מייצא את מצב כל השיטות ל-data/dashboard.json – הקובץ שדף האינטרנט קורא."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

import config
from algolab import engine
from algolab.data import Prices
from algolab.strategies import build

SIDE_HE = {"BUY": "קנייה", "SELL": "מכירה", "SHORT": "שורט", "COVER": "כיסוי שורט"}


def _pct(a, b):
    return None if not b else round((a / b - 1) * 100, 3)


def _clean(x):
    if isinstance(x, float) and (pd.isna(x) or x in (float("inf"), float("-inf"))):
        return None
    return round(float(x), 4) if isinstance(x, float) else x


def _json_safe(x):
    """NaN/Infinity אינם JSON תקין – הדפדפן נכשל בקריאת כל הקובץ. הופכים אותם ל-null."""
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    if isinstance(x, float) and (x != x or x in (float("inf"), float("-inf"))):
        return None
    return x


def _latest_ai() -> dict | None:
    d = config.STATE_DIR / "news"
    files = sorted(d.glob("*.json")) if d.exists() else []
    if not files:
        return None
    a = json.loads(files[-1].read_text())
    return {"date": files[-1].stem, "engine": a.get("engine"),
            "market": {k: a.get("market", {}).get(k) for k in ("score", "reason", "key_events")},
            "tickers": {t: {k: v.get(k) for k in ("score", "confidence", "reason")}
                        for t, v in a.get("tickers", {}).items()}}


def export(prices: Prices) -> dict:
    out = {"updated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"),
           "last_market_day": prices.dates[-1].strftime("%Y-%m-%d"),
           "initial_capital": config.INITIAL_CAPITAL, "strategies": []}
    starts = []
    for s in build(config.UNIVERSE):
        st = engine.load_state(s.key)
        if not st:
            continue
        pf = engine.Portfolio.from_dict(st["portfolio"])
        eq = pf.equity
        last, prev, first = eq[-1][1], (eq[-2][1] if len(eq) > 1 else eq[-1][1]), eq[0][1]
        trades = pf.trades
        m = engine.metrics(engine.equity_series(eq), trades)
        closed = [t for t in trades if "pnl" in t]
        hold = pf.weights(prices.close.ffill().iloc[-1])
        starts.append(st["started"])
        out["strategies"].append({
            "key": s.key, "name": s.name, "theory": s.theory, "rules": s.rules,
            "started": st["started"], "last_date": st["last_date"],
            "value": round(last, 2),
            "change_1d_pct": _pct(last, prev),
            "change_total_pct": _pct(last, first),
            "max_drawdown_pct": _clean(m.get("ירידה מקסימלית", float("nan")) * 100),
            "trades_count": len(trades),
            "win_rate_pct": round(100 * sum(t["pnl"] > 0 for t in closed) / len(closed), 1) if closed else None,
            "equity": [[d, v] for d, v, _ in eq],
            "holdings": [{"ticker": t, "weight_pct": round(w * 100, 1)} for t, w in
                         sorted(hold.items(), key=lambda kv: -abs(kv[1]))],
            "pending": st.get("pending"),
            "recent_trades": [{**{k: t.get(k) for k in ("date", "ticker", "price", "value", "pnl_pct", "reason")},
                               "side": SIDE_HE[t["side"]]} for t in trades[-12:][::-1]],
            "ai": _latest_ai() if s.key == "ai_news" else None,
        })
    if starts:
        c = prices.close[config.BENCHMARK].loc[pd.Timestamp(min(starts)):].dropna()
        out["benchmark"] = {
            "ticker": config.BENCHMARK,
            "equity": [[d.strftime("%Y-%m-%d"), round(float(v), 4)] for d, v in c.items()],
            "change_1d_pct": _pct(float(c.iloc[-1]), float(c.iloc[-2])) if len(c) > 1 else 0.0,
            "change_total_pct": _pct(float(c.iloc[-1]), float(c.iloc[0])),
        }
    config.SITE_DATA.parent.mkdir(exist_ok=True)
    config.SITE_DATA.write_text(json.dumps(_json_safe(out), ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"נתוני האתר נשמרו: {config.SITE_DATA}")
    return out
