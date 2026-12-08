"""טעינת מחירים: yfinance עם מטמון מקומי, או נתונים סינתטיים לבדיקות."""
from __future__ import annotations

import hashlib
import pickle
import time
from dataclasses import dataclass

import numpy as np
import pandas as pd

import config


@dataclass
class Prices:
    """טבלאות רחבות: שורה = תאריך, עמודה = טיקר."""
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame

    @property
    def dates(self) -> pd.DatetimeIndex:
        return self.close.index


def _from_yf(raw: pd.DataFrame) -> Prices:
    fields = {}
    for f in ["Open", "High", "Low", "Close", "Volume"]:
        df = raw[f].copy()
        if isinstance(df, pd.Series):
            df = df.to_frame()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        fields[f.lower()] = df.sort_index()
    close = fields["close"].dropna(how="all")
    fields = {k: v.reindex(close.index).ffill() for k, v in fields.items()}
    return Prices(**fields)


def load_prices(tickers: list[str], start: str | None = None,
                max_age_hours: float = 6.0) -> Prices:
    """מוריד מחירים מותאמים (דיבידנדים/פיצולים) מ-Yahoo, עם מטמון."""
    import yfinance as yf

    config.DATA_DIR.mkdir(exist_ok=True)
    key = "_".join(sorted(tickers)) + f"_{start or 'live'}"
    cache = config.DATA_DIR / f"prices_{hashlib.md5(key.encode()).hexdigest()[:10]}.pkl"
    if cache.exists() and (time.time() - cache.stat().st_mtime) < max_age_hours * 3600:
        with open(cache, "rb") as f:
            return pickle.load(f)

    if start is None:
        start = (pd.Timestamp.today() - pd.Timedelta(days=int(config.LIVE_LOOKBACK_DAYS * 1.5))).strftime("%Y-%m-%d")
    prices = None
    for attempt in range(3):
        raw = yf.download(tickers, start=start, auto_adjust=True, progress=False, group_by="column")
        if raw is None or raw.empty:
            missing = list(tickers)
        else:
            prices = _from_yf(raw)
            last = prices.close.ffill().iloc[-1]
            missing = [t for t in tickers if t not in last.index or pd.isna(last[t])]
        if not missing:
            break
        print(f"חסרים מחירים עבור {missing} – ניסיון {attempt + 1}/3")
        time.sleep(10 * (attempt + 1))
    if missing:
        # לא ממשיכים עם נתונים חלקיים: זה היה מעוות את שווי התיקים ושובר את קובץ האתר
        raise RuntimeError(f"Yahoo לא החזיר מחירים עבור: {', '.join(missing)}")
    with open(cache, "wb") as f:
        pickle.dump(prices, f)
    return prices


def synthetic_prices(tickers: list[str], days: int = 1500, seed: int = 7) -> Prices:
    """נתונים מומצאים עם מגמות ותנודתיות – רק לבדיקת הקוד, לא למחקר."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    market = rng.normal(0.0004, 0.011, days)
    # תקופות של ירידה חדה כדי שיהיה מה לבדוק
    for s in rng.choice(days - 60, 3, replace=False):
        market[s:s + 40] -= 0.006
    cl, op, hi, lo, vo = {}, {}, {}, {}, {}
    for i, t in enumerate(tickers):
        beta = 0.8 + 0.6 * rng.random()
        drift = rng.normal(0.0002, 0.0003)
        r = drift + beta * market + rng.normal(0, 0.014, days)
        c = 100 * np.exp(np.cumsum(r))
        o = c * np.exp(rng.normal(0, 0.004, days))
        h = np.maximum(c, o) * np.exp(np.abs(rng.normal(0, 0.006, days)))
        l = np.minimum(c, o) * np.exp(-np.abs(rng.normal(0, 0.006, days)))
        cl[t], op[t], hi[t], lo[t] = c, o, h, l
        vo[t] = rng.integers(1e6, 5e6, days)
    # זוגות: B = A × פער שחוזר לממוצע (תהליך OU) – כדי ששיטת הזוגות תקבל מה לבדוק
    for a, b in getattr(config, "PAIRS", []):
        if a in cl and b in cl:
            gap = np.zeros(days)
            for k in range(1, days):
                gap[k] = 0.95 * gap[k - 1] + rng.normal(0, 0.012)
            f = np.exp(gap)
            cl[b], op[b], hi[b], lo[b] = cl[a] * f, op[a] * f, hi[a] * f, lo[a] * f
    mk = lambda d: pd.DataFrame(d, index=idx)
    return Prices(mk(op), mk(hi), mk(lo), mk(cl), mk(vo))


def slice_until(prices: Prices, end: pd.Timestamp) -> Prices:
    return Prices(*(getattr(prices, f).loc[:end] for f in ["open", "high", "low", "close", "volume"]))
