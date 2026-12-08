"""מנוע הסימולציה: תיק וירטואלי, Backtest, מסחר על נייר קדימה, ומדדים.

עיקרון חשוב: ההחלטה מתקבלת בסגירה של יום t, והביצוע במחיר הפתיחה של יום המסחר הבא.
ככה אין 'הצצה לעתיד', וה-Backtest והמסחר החי עובדים בדיוק באותה דרך.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

import config
from algolab.data import Prices
from algolab.strategies.base import Decision, Strategy

REBALANCE_BAND = 0.05  # לא מתקנים סטייה של פחות מ-5% מהתיק (חוסך עמלות)


class Portfolio:
    def __init__(self, cash: float):
        self.cash = cash
        self.shares: dict[str, float] = {}
        self.cost_basis: dict[str, float] = {}
        self.trades: list[dict] = []
        self.equity: list[tuple[str, float, float]] = []  # תאריך, שווי, חלק מושקע

    # --- מצב ---
    def value(self, px: pd.Series) -> float:
        return self.cash + sum(q * float(px[t]) for t, q in self.shares.items() if not pd.isna(px.get(t)))

    def weights(self, px: pd.Series) -> dict[str, float]:
        v = self.value(px)
        return {t: q * float(px[t]) / v for t, q in self.shares.items()
                if v > 0 and not pd.isna(px.get(t))}

    def mark(self, date, px: pd.Series):
        v = self.value(px)
        gross = sum(abs(q * float(px[t])) for t, q in self.shares.items() if not pd.isna(px.get(t)))
        invested = gross / v if v else 0.0  # חשיפה ברוטו (לונג + שורט)
        self.equity.append((pd.Timestamp(date).strftime("%Y-%m-%d"), round(v, 2), round(invested, 4)))

    # --- מסחר ---
    def _trade(self, date, t, qty, price, reason, cost_bps):
        value = qty * price
        cost = abs(value) * cost_bps / 1e4
        old = self.shares.get(t, 0.0)
        new = old + qty
        reducing = old != 0 and (old > 0) != (qty > 0)
        if qty > 0:
            side = "COVER" if old < 0 else "BUY"
        else:
            side = "SELL" if old > 0 else "SHORT"
        rec = {"date": pd.Timestamp(date).strftime("%Y-%m-%d"), "ticker": t,
               "side": side, "shares": round(abs(qty), 4),
               "price": round(price, 4), "value": round(abs(value), 2), "cost": round(cost, 2),
               "reason": reason}
        avg = self.cost_basis.get(t, price)
        if reducing:  # סגירה (מלאה או חלקית) – רושמים רווח/הפסד
            direction = 1 if old > 0 else -1
            closed = min(abs(qty), abs(old))
            rec["pnl"] = round((price - avg) * closed * direction - cost, 2)
            rec["pnl_pct"] = round((price / avg - 1) * 100 * direction, 2)
            if abs(qty) > abs(old):  # התהפכות כיוון
                self.cost_basis[t] = price
        else:  # פתיחה או הגדלה
            self.cost_basis[t] = (avg * abs(old) + price * abs(qty)) / abs(new)
        self.cash -= value + cost
        if abs(new) <= 1e-9:
            self.shares.pop(t, None)
            self.cost_basis.pop(t, None)
        else:
            self.shares[t] = new
        self.trades.append(rec)

    def rebalance(self, decision: Decision, px: pd.Series, date, cost_bps: float):
        equity = self.value(px)
        cur = self.weights(px)
        orders = []
        for t in set(cur) | set(decision.weights):
            p = px.get(t)
            if p is None or pd.isna(p) or p <= 0:
                continue
            tw, cw = decision.weights.get(t, 0.0), cur.get(t, 0.0)
            entering, exiting = cw == 0 and tw != 0, tw == 0 and cw != 0
            flipping = tw * cw < 0
            if entering or exiting or flipping or abs(tw - cw) > REBALANCE_BAND:
                qty = (tw * equity - cw * equity) / float(p)
                reason = decision.reasons.get(t, "איזון משקל" if not (entering or exiting) else "")
                orders.append((t, qty, float(p), reason))
        # קודם מוכרים (משחרר מזומן), אחר כך קונים
        for t, q, p, r in sorted(orders, key=lambda o: o[1]):
            if q > 0:
                q = min(q, max(self.cash, 0) / (p * (1 + cost_bps / 1e4)))
                if q * p < 1:
                    continue
            self._trade(date, t, q, p, r, cost_bps)

    # --- שמירה ---
    def to_dict(self):
        return {"cash": self.cash, "shares": self.shares, "cost_basis": self.cost_basis,
                "trades": self.trades, "equity": self.equity}

    @classmethod
    def from_dict(cls, d):
        p = cls(d["cash"])
        p.shares, p.cost_basis = d["shares"], d["cost_basis"]
        p.trades, p.equity = d["trades"], [tuple(e) for e in d["equity"]]
        return p


# ---------------- Backtest ----------------
def backtest(strategy: Strategy, prices: Prices, start=None,
             capital=config.INITIAL_CAPITAL, cost_bps=config.COST_BPS) -> Portfolio:
    strategy.prepare(prices)
    dates = prices.dates
    start = pd.Timestamp(start) if start else dates[min(250, len(dates) - 1)]
    pf, pending = Portfolio(capital), None
    for d in dates[dates >= start]:
        if pending is not None:
            pf.rebalance(pending, prices.open.loc[d], d, cost_bps)
        c = prices.close.loc[d]
        pf.mark(d, c)
        strategy.cost_basis = dict(pf.cost_basis)
        pending = strategy.decide(d, pf.weights(c))
    return pf


# ---------------- מסחר על נייר קדימה ----------------
def _state_path(key):
    config.STATE_DIR.mkdir(exist_ok=True)
    return config.STATE_DIR / f"{key}.json"


def load_state(key) -> dict | None:
    p = _state_path(key)
    return json.loads(p.read_text()) if p.exists() else None


def paper_step(strategy: Strategy, prices: Prices, cost_bps=config.COST_BPS) -> str:
    """מעדכן את התיק הווירטואלי של השיטה עד יום המסחר האחרון שיש בנתונים."""
    strategy.prepare(prices)
    latest = prices.dates[-1]
    state = load_state(strategy.key)

    if state is None:  # יום ראשון: רק מחליטים. הביצוע מחר בפתיחה.
        pf = Portfolio(config.INITIAL_CAPITAL)
        pf.mark(latest, prices.close.loc[latest])
        dec = strategy.decide(latest, {})
        state = {"strategy": strategy.key, "started": latest.strftime("%Y-%m-%d")}
        msg = f"התחיל. החלטה ראשונה: {', '.join(dec.weights) or 'מזומן'}"
    else:
        pf = Portfolio.from_dict(state["portfolio"])
        last = pd.Timestamp(state["last_date"])
        pending = state.get("pending")
        dec = Decision(pending["weights"], pending["reasons"]) if pending else None
        new_dates = prices.dates[prices.dates > last]
        if len(new_dates) == 0:
            return "אין יום מסחר חדש – לא בוצע דבר"
        n_before = len(pf.trades)
        for d in new_dates:
            if dec is not None:
                pf.rebalance(dec, prices.open.loc[d], d, cost_bps)
                dec = None
            c = prices.close.loc[d]
            pf.mark(d, c)
            if d == latest or strategy.supports_backtest:
                strategy.cost_basis = dict(pf.cost_basis)
                dec = strategy.decide(d, pf.weights(c))
        msg = f"{len(new_dates)} ימים חדשים, {len(pf.trades) - n_before} עסקאות. שווי: {pf.equity[-1][1]:,.0f}"

    state["last_date"] = latest.strftime("%Y-%m-%d")
    state["portfolio"] = pf.to_dict()
    state["pending"] = {"weights": dec.weights, "reasons": dec.reasons,
                        "decided_on": latest.strftime("%Y-%m-%d")} if dec else None
    _state_path(strategy.key).write_text(json.dumps(state, ensure_ascii=False, indent=1))
    return msg


# ---------------- מדדים ----------------
def equity_series(pf_equity) -> pd.Series:
    if not pf_equity:
        return pd.Series(dtype=float)
    return pd.Series([e[1] for e in pf_equity], index=pd.to_datetime([e[0] for e in pf_equity]))


def metrics(eq: pd.Series, trades: list[dict] | None = None, invested: pd.Series | None = None) -> dict:
    eq = eq.dropna()
    if len(eq) < 2:
        return {"תשואה כוללת": float("nan")}
    r = eq.pct_change().dropna()
    years = max((eq.index[-1] - eq.index[0]).days / 365.25, 1 / 365.25)
    total = eq.iloc[-1] / eq.iloc[0] - 1
    dd = (eq / eq.cummax() - 1).min()
    out = {
        "תשואה כוללת": total,
        "תשואה שנתית (CAGR)": (1 + total) ** (1 / years) - 1 if years >= 0.25 else float("nan"),
        "ירידה מקסימלית": dd,
        "Sharpe": (r.mean() / r.std() * math.sqrt(252)) if r.std() > 0 else float("nan"),
        "תנודתיות שנתית": r.std() * math.sqrt(252),
    }
    if trades is not None:
        sells = [t for t in trades if "pnl" in t]  # עסקאות סגירה (מכירה או כיסוי שורט)
        out["מספר עסקאות"] = len(trades)
        out["% עסקאות מרוויחות"] = (sum(t["pnl"] > 0 for t in sells) / len(sells)) if sells else float("nan")
    if invested is not None and len(invested):
        out["זמן בשוק"] = float(invested.mean())
    return out


def benchmark_equity(prices: Prices, ticker: str, start, end=None, capital=config.INITIAL_CAPITAL) -> pd.Series:
    c = prices.close[ticker].loc[pd.Timestamp(start):end].dropna()
    return capital * c / c.iloc[0] if len(c) else c
