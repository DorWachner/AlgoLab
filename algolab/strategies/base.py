"""מחלקת הבסיס לכל שיטה. שיטה חדשה = קובץ חדש שיורש מ-Strategy."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pandas as pd

from algolab.data import Prices


@dataclass
class Decision:
    """משקלי היעד בתיק (0..1 לכל מניה, סכום ≤ 1) והסיבה לכל אחד."""
    weights: dict[str, float]
    reasons: dict[str, str] = field(default_factory=dict)


class Strategy(ABC):
    key: str = "base"           # מזהה קצר (שם קובץ המצב)
    name: str = ""              # שם לתצוגה
    theory: str = ""            # התאוריה – למה זה אמור לעבוד
    rules: list[str] = []       # החוקים, בשפה פשוטה
    supports_backtest: bool = True  # שיטת החדשות לא ניתנת לבדיקה היסטורית

    def __init__(self, universe: list[str]):
        self.universe = universe
        self.cost_basis: dict[str, float] = {}  # מחיר קנייה ממוצע – המנוע מעדכן לפני כל החלטה

    def prepare(self, prices: Prices) -> None:
        """חישוב אינדיקטורים מראש (רק חלונות מתגלגלים – בלי הצצה לעתיד)."""
        self.prices = prices

    @abstractmethod
    def decide(self, date: pd.Timestamp, holdings: dict[str, float]) -> Decision:
        """מחליט בסגירת `date` מה התיק הרצוי. הביצוע – בפתיחה של יום המסחר הבא.
        holdings = המשקלים הנוכחיים בתיק (כדי לדעת אם כבר מחזיקים)."""

    # עזר: משקל שווה לכל "משבצת" בתיק
    @property
    def slot(self) -> float:
        return 1.0 / len(self.universe)
