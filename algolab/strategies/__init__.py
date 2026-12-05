from .ai_news import AINews
from .donchian_breakout import DonchianBreakout
from .momentum_rotation import MomentumRotation
from .pairs import PairsTrading
from .rsi_reversion import RSIReversion
from .trend_sma import TrendSMA

# להוספת שיטה: כותבים קובץ חדש ומוסיפים את המחלקה לרשימה
ALL = [TrendSMA, RSIReversion, MomentumRotation, DonchianBreakout, PairsTrading, AINews]


def build(universe, only: list[str] | None = None):
    return [cls(universe) for cls in ALL if not only or cls.key in only]


def all_tickers(universe) -> list[str]:
    """כל הטיקרים שצריך להוריד – כולל מניות של שיטות עם רשימה משלהן (כמו הזוגות)."""
    out = set(universe)
    for s in build(universe):
        out |= set(getattr(s, "tickers", []))
    return sorted(out)
