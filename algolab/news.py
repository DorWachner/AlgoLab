"""איסוף חדשות (RSS) ונתוני דוחות (yfinance) עבור שיטת ה-AI."""
from __future__ import annotations

import datetime as dt
import urllib.parse

import pandas as pd

MARKET_QUERIES = [
    "stock market today",
    "S&P 500 Nasdaq",
    "Federal Reserve interest rates",
    "biggest IPO",
    "AI stocks",
]


def _parse_feed(url: str, max_age_days: int, limit: int) -> list[dict]:
    import feedparser

    feed = feedparser.parse(url)
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=max_age_days)
    items = []
    for e in feed.entries:
        published = None
        if getattr(e, "published_parsed", None):
            published = dt.datetime(*e.published_parsed[:6], tzinfo=dt.timezone.utc)
            if published < cutoff:
                continue
        items.append({
            "title": e.get("title", "").strip(),
            "source": (e.get("source") or {}).get("title", "") if isinstance(e.get("source"), dict) else "",
            "published": published.strftime("%Y-%m-%d %H:%M") if published else "",
        })
        if len(items) >= limit:
            break
    return items


def _google_news(query: str, max_age_days: int, limit: int) -> list[dict]:
    q = urllib.parse.quote(f"{query} when:{max_age_days}d")
    return _parse_feed(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en",
                       max_age_days, limit)


def _yahoo_news(ticker: str, max_age_days: int, limit: int) -> list[dict]:
    return _parse_feed(f"https://feeds.finance.yahoo.com/rss/2.0/headline?s={ticker}&region=US&lang=en-US",
                       max_age_days, limit)


def _dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in items:
        k = it["title"].lower()[:80]
        if k and k not in seen:
            seen.add(k)
            out.append(it)
    return out


def ticker_headlines(ticker: str, max_age_days: int = 3, limit: int = 12) -> list[dict]:
    items = []
    for fn, arg in [(_yahoo_news, ticker), (_google_news, f"{ticker} stock")]:
        try:
            items += fn(arg, max_age_days, limit)
        except Exception as e:  # מקור אחד שנפל לא מפיל את השיטה
            print(f"  [news] {ticker}: {e}")
    return _dedupe(items)[:limit]


def market_headlines(max_age_days: int = 2, per_query: int = 6) -> list[dict]:
    items = []
    for q in MARKET_QUERIES:
        try:
            items += _google_news(q, max_age_days, per_query)
        except Exception as e:
            print(f"  [news] market '{q}': {e}")
    return _dedupe(items)


def earnings_context(ticker: str) -> dict:
    """הדוח הקרוב + הפתעות בדוחות האחרונים (EPS בפועל מול תחזית)."""
    import yfinance as yf

    out: dict = {}
    try:
        t = yf.Ticker(ticker)
        ed = t.earnings_dates
        if ed is not None and not ed.empty:
            ed = ed.copy()
            ed.index = pd.to_datetime(ed.index).tz_localize(None)
            now = pd.Timestamp.now()
            future = ed[ed.index > now]
            if not future.empty:
                out["next_earnings"] = future.index.min().strftime("%Y-%m-%d")
            past = ed[ed.index <= now].dropna(subset=["Reported EPS"]).head(4)
            out["recent_reports"] = [
                {"date": d.strftime("%Y-%m-%d"),
                 "eps_estimate": None if pd.isna(r.get("EPS Estimate")) else round(float(r["EPS Estimate"]), 3),
                 "eps_reported": round(float(r["Reported EPS"]), 3),
                 "surprise_pct": None if pd.isna(r.get("Surprise(%)")) else round(float(r["Surprise(%)"]), 2)}
                for d, r in past.iterrows()
            ]
    except Exception as e:
        out["error"] = str(e)[:120]
    return out


def collect(universe: list[str]) -> dict:
    print("  אוסף חדשות שוק...")
    bundle = {"market": market_headlines(), "tickers": {}}
    for t in universe:
        print(f"  אוסף חדשות ודוחות: {t}")
        bundle["tickers"][t] = {"headlines": ticker_headlines(t), "earnings": earnings_context(t)}
    return bundle
