import numpy as np
import pandas as pd

from .base import Decision, Strategy


def rsi(close: pd.DataFrame, n: int) -> pd.DataFrame:
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = up / down.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100)


class RSIReversion(Strategy):
    key = "rsi_reversion"
    name = "חזרה לממוצע – RSI(2) של קונורס"
    theory = ("בטווח הקצר מניות חזקות 'נמתחות' יותר מדי בגלל פאניקה רגעית ואז חוזרות. "
              "קונים ירידה חדה של יום-יומיים, אבל רק כשהמגמה הארוכה חיובית – "
              "כדי לא לתפוס סכין נופלת. אחוז הצלחה גבוה, רווח קטן לעסקה.")
    rules = [
        "קנייה: RSI של 2 ימים מתחת ל-10 וגם המחיר מעל ממוצע 200 יום.",
        "מכירה: המחיר נסגר מעל ממוצע 5 ימים (החזרה הושלמה).",
        "עצירת חירום: מכירה אם המחיר ירד מתחת לממוצע 200.",
        "משבצת קבועה של 1/7 לכל מניה.",
    ]

    def prepare(self, prices):
        super().prepare(prices)
        c = prices.close[self.universe]
        self.c = c
        self.rsi2 = rsi(c, 2)
        self.sma5 = c.rolling(5).mean()
        self.sma200 = c.rolling(200).mean()

    def decide(self, date, holdings):
        w, why = {}, {}
        for t in self.universe:
            c, r = self.c.at[date, t], self.rsi2.at[date, t]
            s5, s200 = self.sma5.at[date, t], self.sma200.at[date, t]
            if pd.isna(s200):
                continue
            held = holdings.get(t, 0) > 0
            if held:
                if c < s200:
                    why[t] = "יציאה: עצירת חירום – מתחת לממוצע 200"
                elif c > s5:
                    why[t] = f"יציאה: חזר מעל ממוצע 5 ({s5:.2f})"
                else:
                    w[t] = self.slot
                    why[t] = "ממתין לחזרה לממוצע 5"
            elif r < 10 and c > s200:
                w[t] = self.slot
                why[t] = f"RSI2={r:.1f} (מכירת יתר) במגמה עולה"
        return Decision(w, why)
