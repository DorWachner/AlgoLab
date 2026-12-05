import pandas as pd

from .base import Decision, Strategy


class TrendSMA(Strategy):
    key = "trend_sma"
    name = "מעקב מגמה – חציית ממוצעים 50/200"
    theory = ("מגמות בשוק נוטות להימשך יותר ממה שמצופה (התנהגות עדר, תגובה איטית למידע). "
              "כשהממוצע הקצר מעל הארוך – המניה במגמת עלייה ושווה להיות בפנים. "
              "השיטה מוותרת על תחילת ועל סוף התנועה, אבל אמורה לחסוך את הירידות הגדולות.")
    rules = [
        "קנייה: ממוצע נע 50 יום חוצה מעל ממוצע נע 200 יום (Golden Cross).",
        "מכירה: ממוצע 50 יורד מתחת לממוצע 200 (Death Cross).",
        "כל מניה מקבלת משבצת קבועה של 1/7 מהתיק; משבצת לא מנוצלת נשארת במזומן.",
    ]

    def prepare(self, prices):
        super().prepare(prices)
        c = prices.close[self.universe]
        self.fast = c.rolling(50).mean()
        self.slow = c.rolling(200).mean()

    def decide(self, date, holdings):
        w, why = {}, {}
        for t in self.universe:
            f, s = self.fast.at[date, t], self.slow.at[date, t]
            if pd.isna(s):
                continue
            if f > s:
                w[t] = self.slot
                why[t] = f"SMA50 ({f:.2f}) מעל SMA200 ({s:.2f})"
            elif holdings.get(t, 0) > 0:
                why[t] = f"יציאה: SMA50 ({f:.2f}) מתחת ל-SMA200 ({s:.2f})"
        return Decision(w, why)
