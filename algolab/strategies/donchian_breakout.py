import pandas as pd

from .base import Decision, Strategy


class DonchianBreakout(Strategy):
    key = "donchian_breakout"
    name = "פריצת שיא – שיטת הצבים (Turtles)"
    theory = ("כשמחיר פורץ שיא של 55 יום, כנראה קרה משהו חדש (דוח, מוצר, זרימת כסף) "
              "והשוק עוד לא סיים לתמחר. נכנסים לפריצה ויוצאים מהר עם סטופ מבוסס תנודתיות. "
              "השיטה המקורית של ריצ'רד דניס משנות ה-80.")
    rules = [
        "קנייה: סגירה מעל השיא של 55 הימים הקודמים.",
        "מכירה: סגירה מתחת לשפל של 20 הימים הקודמים.",
        "סטופ: מכירה אם המחיר ירד 2×ATR(20) מתחת למחיר הכניסה.",
        "משבצת קבועה של 1/7 לכל מניה.",
    ]

    def prepare(self, prices):
        super().prepare(prices)
        u = self.universe
        c, h, l = prices.close[u], prices.high[u], prices.low[u]
        self.c = c
        self.hi55 = h.rolling(55).max().shift(1)
        self.lo20 = l.rolling(20).min().shift(1)
        tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()]).groupby(level=0).max()
        self.atr = tr.rolling(20).mean()

    def decide(self, date, holdings):
        w, why = {}, {}
        for t in self.universe:
            c, hi, lo, atr = (self.c.at[date, t], self.hi55.at[date, t],
                              self.lo20.at[date, t], self.atr.at[date, t])
            if pd.isna(hi) or pd.isna(atr):
                continue
            held = holdings.get(t, 0) > 0
            if held:
                ep = self.cost_basis.get(t, c)  # מחיר הכניסה בפועל מהתיק
                if c < ep - 2 * atr:
                    why[t] = f"יציאה: סטופ 2×ATR (כניסה {ep:.2f})"
                elif c < lo:
                    why[t] = f"יציאה: שבר שפל 20 יום ({lo:.2f})"
                else:
                    w[t] = self.slot
            elif c > hi:
                w[t] = self.slot
                why[t] = f"פריצת שיא 55 יום ({hi:.2f})"
        return Decision(w, why)
