"""נקודת הכניסה של המעבדה.

  python run.py backtest --start 2018-01-01     בדיקה היסטורית של השיטות הקלאסיות
  python run.py daily                           עדכון יומי של התיקים הווירטואליים (להריץ אחרי סגירת וול סטריט)
  python run.py report                          דוח מצב של המסחר על נייר
  python run.py export                          עדכון נתוני דף האינטרנט (data/dashboard.json)
  python run.py reset                           מחיקת התיקים הווירטואליים והתחלה מחדש

  --synthetic   עובד על נתונים מומצאים (לבדיקת הקוד בלי אינטרנט)
  --only trend_sma,ai_news   רק חלק מהשיטות
"""
from __future__ import annotations

import argparse
import datetime as dt
import shutil

import pandas as pd

import config
from algolab import engine, report
from algolab.export import export
from algolab.data import load_prices, synthetic_prices
from algolab.strategies import all_tickers, build


def get_prices(args, start=None):
    tickers = all_tickers(config.UNIVERSE) + [config.BENCHMARK]
    if args.synthetic:
        return synthetic_prices(tickers, days=args.days)
    return load_prices(tickers, start=start)


def cmd_backtest(args):
    # טוענים שנה נוספת אחורה בשביל חימום האינדיקטורים (ממוצע 200)
    warm = (pd.Timestamp(args.start) - pd.DateOffset(years=1)).strftime("%Y-%m-%d")
    prices = get_prices(args, start=warm)
    start = max(pd.Timestamp(args.start), prices.dates[min(250, len(prices.dates) - 1)])
    rows, curves, cards = {}, {}, ""
    for s in build(config.UNIVERSE, args.only):
        if not s.supports_backtest:
            print(f"- {s.name}: מדולג (נמדד רק קדימה)")
            continue
        print(f"- מריץ: {s.name}")
        pf = engine.backtest(s, prices, start=start)
        eq = engine.equity_series(pf.equity)
        inv = pd.Series([e[2] for e in pf.equity])
        rows[s.name] = engine.metrics(eq, pf.trades, inv)
        curves[s.key] = eq
        cards += report.strategy_card(s, pf.trades)
    bench = engine.benchmark_equity(prices, config.BENCHMARK, start)
    rows[f"קנה והחזק {config.BENCHMARK}"] = engine.metrics(bench)
    curves[f"Benchmark {config.BENCHMARK}"] = bench
    _print_table(rows)

    body = ""
    if args.synthetic:
        body += "<p class='note'>⚠️ הדוח הזה מבוסס על נתונים סינתטיים – לבדיקת הקוד בלבד.</p>"
    body += ("<h2>השוואה</h2>" + report.metrics_table(rows) +
             "<h2>שווי התיק לאורך זמן</h2>" + report.equity_chart(curves) +
             "<h2>תשואה חודשית (12 אחרונים)</h2>" + report.monthly_table(curves) +
             "<h2>השיטות</h2>" + cards +
             f"<p class='sub'>הנחות: ביצוע בפתיחה של היום שאחרי ההחלטה, עלות {config.COST_BPS} נק' בסיס לצד, "
             f"הון התחלתי {config.INITIAL_CAPITAL:,.0f}. ביצועי עבר אינם מבטיחים כלום.</p>")
    sub = f"{start:%Y-%m-%d} עד {prices.dates[-1]:%Y-%m-%d} · {', '.join(config.UNIVERSE)}"
    _write("backtest.html", report.page("Backtest – מעבדת האלגו", sub, body))


def cmd_daily(args):
    prices = get_prices(args)
    print(f"יום מסחר אחרון בנתונים: {prices.dates[-1]:%Y-%m-%d}")
    for s in build(config.UNIVERSE, args.only):
        print(f"- {s.name}")
        try:
            print("  " + engine.paper_step(s, prices))
        except Exception as e:
            print(f"  שגיאה: {e}")
    cmd_report(args, prices)
    export(prices)


def cmd_report(args, prices=None):
    prices = prices or get_prices(args)
    rows, curves, cards, starts = {}, {}, "", []
    for s in build(config.UNIVERSE, args.only):
        st = engine.load_state(s.key)
        if not st:
            continue
        pf = engine.Portfolio.from_dict(st["portfolio"])
        eq = engine.equity_series(pf.equity)
        inv = pd.Series([e[2] for e in pf.equity])
        rows[s.name] = engine.metrics(eq, pf.trades, inv)
        rows[s.name]["שווי נוכחי"] = f"{eq.iloc[-1]:,.0f}"
        curves[s.key] = eq
        starts.append(pd.Timestamp(st["started"]))
        hold = pf.weights(prices.close.iloc[-1])
        cards += report.strategy_card(s, pf.trades, hold, st.get("pending"),
                                      report.ai_extra() if s.key == "ai_news" else "")
    if not rows:
        print("אין עדיין תיקים. הרץ: python run.py daily")
        return
    start = min(starts)
    bench = engine.benchmark_equity(prices, config.BENCHMARK, start)
    rows[f"קנה והחזק {config.BENCHMARK}"] = engine.metrics(bench)
    curves[f"Benchmark {config.BENCHMARK}"] = bench
    _print_table(rows)
    days = len(bench)
    body = ""
    if days < 60:
        body += (f"<p class='note'>עברו רק {days} ימי מסחר. בתקופה כזו קצרה התוצאות הן בעיקר רעש – "
                 "אל תסיק מסקנות לפני כמה חודשים.</p>")
    body += ("<h2>השוואה</h2>" + report.metrics_table(rows) +
             "<h2>שווי התיק מאז ההתחלה</h2>" + report.equity_chart(curves) +
             "<h2>תשואה לפי חודש</h2>" + report.monthly_table(curves) +
             "<h2>השיטות – מצב נוכחי</h2>" + cards)
    sub = f"מסחר על נייר מאז {start:%Y-%m-%d} · עודכן {dt.datetime.now():%Y-%m-%d %H:%M}"
    _write("paper.html", report.page("מעבדת האלגו – מסחר על נייר", sub, body))


def cmd_reset(args):
    if config.STATE_DIR.exists():
        shutil.rmtree(config.STATE_DIR)
    print("התיקים הווירטואליים נמחקו.")


def _print_table(rows):
    df = pd.DataFrame(rows).T
    with pd.option_context("display.float_format", "{:.3f}".format, "display.width", 200):
        print(df)


def _write(name, content):
    config.REPORTS_DIR.mkdir(exist_ok=True)
    p = config.REPORTS_DIR / name
    p.write_text(content, encoding="utf-8")
    print(f"דוח נשמר: {p}")


def main():
    ap = argparse.ArgumentParser(description="מעבדת אלגו-טריידינג אישית")
    ap.add_argument("command", choices=["backtest", "daily", "report", "export", "reset"])
    ap.add_argument("--start", default="2018-01-01")
    ap.add_argument("--only", type=lambda s: s.split(","), default=None)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--days", type=int, default=1500)
    args = ap.parse_args()
    {"backtest": cmd_backtest, "daily": cmd_daily, "report": cmd_report, "export": lambda a: export(get_prices(a)), "reset": cmd_reset}[args.command](args)


if __name__ == "__main__":
    main()
