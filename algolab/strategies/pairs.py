import numpy as np
import pandas as pd

import config

from .base import Decision, Strategy


class PairsTrading(Strategy):
    key = "pairs"
    name = "מסחר בזוגות – 2 מניות עם מגמה זהה"
    theory = ("שתי חברות מאותו תחום (קוקה-קולה ופפסי, ויזה ומאסטרקארד) מושפעות מאותם גורמים, "
              "ולכן המחירים שלהן זזים יחד. כשהפער ביניהן חורג מהרגיל, בדרך כלל זה רעש זמני: "
              "קונים את זו שפיגרה, מוכרים בשורט את זו שקפצה, ומרוויחים כשהפער נסגר. "
              "השיטה ניטרלית לכיוון השוק – לא משנה אם השוק כולו עולה או יורד, רק הפער בין השתיים.")
    rules = [
        "לכל זוג: יחס גידור (β) לפי רגרסיה על 120 יום, ו'פער' = log(A) − β·log(B).",
        "מודדים כמה הפער רחוק מהממוצע שלו ב-60 יום, ביחידות סטיית תקן (Z-score).",
        "כניסה: |Z| > 2 וגם מתאם התשואות היומיות ב-120 יום ≥ 0.7 (הזוג עדיין באמת 'זהה').",
        "Z > 2: A יקרה יחסית → שורט על A, קנייה של B. Z < ‑2: הפוך.",
        "יציאה: |Z| < 0.5 (הפער נסגר). סטופ: |Z| > 3.5 (הקשר כנראה נשבר).",
        "כל זוג מקבל 1/5 מהתיק: חצי ברגל הארוכה, חצי בשורט (ניטרלי בדולרים).",
    ]
    entry_z, exit_z, stop_z, min_corr = 2.0, 0.5, 3.5, 0.7

    def __init__(self, universe):
        super().__init__(universe)
        self.pairs = config.PAIRS

    @property
    def tickers(self):
        return sorted({t for p in self.pairs for t in p})

    def prepare(self, prices):
        super().prepare(prices)
        self.z, self.corr = {}, {}
        for a, b in self.pairs:
            if a not in prices.close or b not in prices.close:
                continue
            la, lb = np.log(prices.close[a]), np.log(prices.close[b])
            beta = la.rolling(120).cov(lb) / lb.rolling(120).var()
            spread = la - beta * lb
            self.z[(a, b)] = (spread - spread.rolling(60).mean()) / spread.rolling(60).std()
            ra, rb = la.diff(), lb.diff()
            self.corr[(a, b)] = ra.rolling(120).corr(rb)

    def decide(self, date, holdings):
        w, why = {}, {}
        leg = 0.5 / len(self.pairs)
        for (a, b), zs in self.z.items():
            z, c = zs.get(date, np.nan), self.corr[(a, b)].get(date, np.nan)
            if pd.isna(z) or pd.isna(c):
                continue
            ha = holdings.get(a, 0.0)
            if ha != 0:  # הזוג פתוח: +1 = לונג A / שורט B
                d = 1 if ha > 0 else -1
                if abs(z) < self.exit_z:
                    why[a] = why[b] = f"יציאה: הפער נסגר (Z={z:+.2f})"
                elif abs(z) > self.stop_z:
                    why[a] = why[b] = f"יציאה: סטופ – הפער התרחב ל-Z={z:+.2f}"
                else:
                    w[a], w[b] = d * leg, -d * leg
            elif c >= self.min_corr and abs(z) > self.entry_z:
                d = -1 if z > 0 else 1
                w[a], w[b] = d * leg, -d * leg
                rich, cheap = (a, b) if z > 0 else (b, a)
                txt = f"{rich} יקרה יחסית ל-{cheap} (Z={z:+.2f}, מתאם {c:.2f})"
                why[rich], why[cheap] = f"שורט: {txt}", f"קנייה: {txt}"
        return Decision(w, why)
