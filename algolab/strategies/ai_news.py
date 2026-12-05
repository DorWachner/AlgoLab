"""השיטה החכמה: Claude קורא חדשות ונתוני דוחות ומדרג כל מניה ואת השוק כולו."""
from __future__ import annotations

import json
import os
import re

import pandas as pd

import config
from algolab import news

from .base import Decision, Strategy

SYSTEM_PROMPT = """You are a disciplined equity analyst running a daily paper-trading experiment.
You receive recent news headlines (market-wide and per ticker), recent earnings results
(EPS vs estimates) and the next earnings date, plus simple price context.

Score what the NEWS implies for the next 1-10 trading days:
- market_score: -1 (strong risk-off: crisis, crash, war, severe macro shock) .. +1 (strong risk-on).
  Consider macro (Fed, inflation, jobs), regulation/export controls, geopolitics, and major
  market events such as huge IPOs of important companies (which can lift sentiment in the sector).
- per ticker score: -1 (clearly negative: lawsuit, export ban, guidance cut, earnings miss, product failure)
  .. +1 (clearly positive: earnings beat + raised guidance, major deal, new product success).
  0 = nothing material / mixed. Do not invent facts that are not in the headlines.
  Remember that news already known for days is probably priced in - favour fresh, material news.
- confidence 0..1 for each score.
- reason: ONE short sentence in Hebrew explaining the score.

Reply with JSON only, no prose, in exactly this shape:
{"market": {"score": 0.0, "confidence": 0.0, "reason": "...", "key_events": ["..."]},
 "tickers": {"NVDA": {"score": 0.0, "confidence": 0.0, "reason": "..."}}}"""

POS_WORDS = ["beat", "beats", "record", "surge", "soar", "jump", "rally", "upgrade", "raises guidance",
             "strong demand", "partnership", "deal", "approval", "buyback", "outperform", "ipo"]
NEG_WORDS = ["miss", "misses", "plunge", "tumble", "slump", "downgrade", "lawsuit", "probe", "ban",
             "export control", "cuts guidance", "recall", "antitrust", "fine", "layoffs", "crash", "selloff"]


class AINews(Strategy):
    key = "ai_news"
    @property
    def name(self):
        # השם משקף מה באמת רץ: Claude אם יש מפתח API, אחרת ספירת מילים בכותרות
        if os.environ.get("ANTHROPIC_API_KEY"):
            return "AI – קורא חדשות ודוחות"
        return "חדשות – ספירת מילים בכותרות"
    supports_backtest = False
    theory = ("שוק מגיב לאירועים: דוחות שמפתיעים, רגולציה, הנפקות גדולות, משברים. "
              "מודל שפה קורא כל יום את הכותרות האחרונות ונתוני הדוחות של כל מניה ושל השוק, "
              "ומדרג מ-(-1) עד (+1). השאלה המחקרית: האם הוא מזהה אירועים מהר מספיק, "
              "לפני שהשוק כבר תמחר אותם?")
    rules = [
        "כל יום אחרי הסגירה: איסוף כותרות (Yahoo/Google News), תוצאות EPS מול תחזית ומועד הדוח הבא, ודירוג ע\"י Claude.",
        "ציון שוק ≤ ‎-0.5: יציאה מלאה למזומן (Risk-off).",
        "כניסה למניה: ציון ≥ 0.3 עם ביטחון ≥ 0.5. יציאה: ציון ≤ ‎-0.2. בין לבין – לא משנים (מונע ריצוד).",
        "חשיפה כוללת: 100% כשציון השוק ≥ 0.2, אחרת 60%. המשקלים בין המניות לפי עוצמת הציון.",
        "בלי מפתח API: גיבוי פשוט של ספירת מילים חיוביות/שליליות בכותרות.",
        "לא ניתנת ל-Backtest (אין חדשות היסטוריות אמינות) – נמדדת רק קדימה.",
    ]

    def prepare(self, prices):
        super().prepare(prices)
        self.close = prices.close

    # --- ניתוח ---
    def _cache_path(self, date):
        d = config.STATE_DIR / "news"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{date:%Y-%m-%d}.json"

    def _price_context(self, date) -> dict:
        ctx = {}
        for t in self.universe:
            c = self.close[t].loc[:date].dropna()
            if len(c) > 21:
                ctx[t] = {"last_close": round(float(c.iloc[-1]), 2),
                          "chg_1d_pct": round(float(c.iloc[-1] / c.iloc[-2] - 1) * 100, 2),
                          "chg_1m_pct": round(float(c.iloc[-1] / c.iloc[-21] - 1) * 100, 2)}
        return ctx

    def _llm(self, bundle: dict, price_ctx: dict) -> dict:
        import anthropic

        client = anthropic.Anthropic()
        payload = {"tickers": self.universe, "price_context": price_ctx, **bundle}
        msg = client.messages.create(
            model=config.LLM_MODEL, max_tokens=3000, system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        m = re.search(r"\{.*\}", text, re.S)
        return json.loads(m.group(0))

    @staticmethod
    def _keyword_score(headlines: list[dict]) -> tuple[float, str]:
        pos = neg = 0
        for h in headlines:
            t = h["title"].lower()
            pos += sum(w in t for w in POS_WORDS)
            neg += sum(w in t for w in NEG_WORDS)
        if pos + neg == 0:
            return 0.0, "אין כותרות משמעותיות"
        return (pos - neg) / (pos + neg), f"מילות מפתח: {pos} חיוביות, {neg} שליליות"

    def _fallback(self, bundle: dict) -> dict:
        ms, mr = self._keyword_score(bundle["market"])
        out = {"market": {"score": ms * 0.6, "confidence": 0.4, "reason": mr, "key_events": []},
               "tickers": {}, "engine": "keywords"}
        for t, d in bundle["tickers"].items():
            s, r = self._keyword_score(d["headlines"])
            out["tickers"][t] = {"score": s, "confidence": 0.5 if d["headlines"] else 0.0, "reason": r}
        return out

    def analyze(self, date) -> dict:
        path = self._cache_path(date)
        if path.exists():  # הרצה חוזרת באותו יום לא עולה עוד קריאת API
            return json.loads(path.read_text())
        bundle = news.collect(self.universe)
        analysis = None
        if os.environ.get("ANTHROPIC_API_KEY"):
            try:
                print("  שולח ל-Claude לניתוח...")
                analysis = self._llm(bundle, self._price_context(date))
                analysis["engine"] = config.LLM_MODEL
            except Exception as e:
                print(f"  [ai] קריאה ל-Claude נכשלה ({e}) – עובר לגיבוי מילות מפתח")
        if analysis is None:
            analysis = self._fallback(bundle)
        analysis["inputs"] = bundle  # שומרים גם את מה שהמודל ראה – לחקירה בהמשך
        path.write_text(json.dumps(analysis, ensure_ascii=False, indent=1))
        return analysis

    # --- החלטה ---
    def decide(self, date, holdings):
        a = self.analyze(date)
        m = a.get("market", {})
        mscore = float(m.get("score", 0))
        if mscore <= -0.5:
            return Decision({}, {t: f"Risk-off: ציון שוק {mscore:+.2f} – {m.get('reason', '')}"
                                 for t in holdings})
        keep, why = {}, {}
        for t in self.universe:
            d = a.get("tickers", {}).get(t, {})
            s, c, r = float(d.get("score", 0)), float(d.get("confidence", 0)), d.get("reason", "")
            held = holdings.get(t, 0) > 0
            if s >= 0.3 and c >= 0.5:
                keep[t] = s
                why[t] = f"ציון {s:+.2f} (ביטחון {c:.1f}): {r}"
            elif held and s > -0.2:
                keep[t] = max(s, 0.1)
                why[t] = f"ממשיך להחזיק, ציון {s:+.2f}: {r}"
            elif held:
                why[t] = f"יציאה: ציון {s:+.2f}: {r}"
        if not keep:
            return Decision({}, why)
        exposure = 1.0 if mscore >= 0.2 else 0.6
        total = sum(keep.values())
        w = {t: exposure * v / total for t, v in keep.items()}
        # תקרה: לא יותר מ-35% במניה אחת
        w = {t: min(x, 0.35) for t, x in w.items()}
        return Decision(w, why)
