"""בדיקת עשן: Backtest ומסחר על נייר על נתונים סינתטיים. הרצה: python -m tests.test_synthetic"""
import shutil
import tempfile
from pathlib import Path

import config
from algolab import engine
from algolab.data import slice_until, synthetic_prices
from algolab.strategies import all_tickers, build


def main():
    config.STATE_DIR = Path(tempfile.mkdtemp())
    tickers = all_tickers(config.UNIVERSE) + [config.BENCHMARK]
    prices = synthetic_prices(tickers, days=700)

    # 1. Backtest – חשבונאות תקינה
    for s in build(config.UNIVERSE):
        if not s.supports_backtest:
            continue
        pf = engine.backtest(s, prices)
        assert pf.cash > -1, f"{s.key}: מזומן שלילי {pf.cash}"
        last_val = pf.value(prices.close.iloc[-1])
        assert abs(last_val - pf.equity[-1][1]) < 1, s.key
        print(f"OK backtest {s.key}: {len(pf.trades)} עסקאות, שווי {last_val:,.0f}")

    # 2. מסחר על נייר – 10 ימי ריצה, כולל דילוג על יומיים (כאילו המחשב היה כבוי)
    run_days = [prices.dates[-12 + i] for i in range(12) if i not in (5, 6)]
    for d in run_days:
        p = slice_until(prices, d)
        for s in build(config.UNIVERSE, ["trend_sma", "rsi_reversion", "donchian_breakout",
                                         "momentum_rotation", "pairs"]):
            engine.paper_step(s, p)
    for s in build(config.UNIVERSE):
        st = engine.load_state(s.key)
        if st:
            n = len(st["portfolio"]["equity"])
            assert n == 12, f"{s.key}: {n} ימי שווי במקום 12"
            print(f"OK paper {s.key}: {n} ימים, {len(st['portfolio']['trades'])} עסקאות")

    # 3. אותו יום פעמיים – לא אמור לשנות כלום
    s = build(config.UNIVERSE, ["trend_sma"])[0]
    assert "אין יום מסחר חדש" in engine.paper_step(s, prices)
    shutil.rmtree(config.STATE_DIR)
    print("כל הבדיקות עברו")


if __name__ == "__main__":
    main()
