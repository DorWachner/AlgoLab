import pandas as pd

from .base import Decision, Strategy


class MomentumRotation(Strategy):
    key = "momentum_rotation"
    name = "רוטציית מומנטום – 3 החזקות של החודש"
    theory = ("'המנצחים ממשיכים לנצח': מניות שעלו הכי הרבה ב-6 החודשים האחרונים נוטות "
              "להמשיך להוביל עוד כמה חודשים (אפקט מתועד היטב במחקר האקדמי). "
              "מסנן 'מומנטום מוחלט' מוציא לכסף כשגם החזקות בירידה.")
    rules = [
        "פעם בחודש (יום המסחר הראשון): מדרגים את המניות לפי תשואת 126 ימי מסחר (~6 חודשים), בלי 5 הימים האחרונים.",
        "מחזיקים את 3 המובילות, כל אחת שליש מהתיק.",
        "מניה עם תשואה שלילית לא נכנסת – המשבצת שלה נשארת במזומן.",
        "בין תאריכי הדירוג לא נוגעים בתיק.",
    ]
    top_n = 3

    def prepare(self, prices):
        super().prepare(prices)
        c = prices.close[self.universe]
        self.mom = c.shift(5) / c.shift(126) - 1
        idx = c.index
        self.rebalance_days = set(idx[1:][idx[1:].month != idx[:-1].month])
        self._last = Decision({})

    def decide(self, date, holdings):
        if date not in self.rebalance_days:
            # בין דירוגים: שומרים על המצב הקיים בתיק
            if not self._last.weights and holdings:
                return Decision({t: 1 / self.top_n for t in holdings}, {})
            return Decision(self._last.weights, {})
        m = self.mom.loc[date].dropna().sort_values(ascending=False)
        w, why = {}, {}
        for rank, (t, r) in enumerate(m.items(), 1):
            if rank <= self.top_n and r > 0:
                w[t] = 1 / self.top_n
                why[t] = f"מקום {rank} במומנטום ({r:+.1%} ב-6 חודשים)"
            elif holdings.get(t, 0) > 0:
                why[t] = f"יציאה: ירד למקום {rank} ({r:+.1%})"
        self._last = Decision(w, why)
        return self._last
