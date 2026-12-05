"""הגדרות כלליות של המעבדה. משנים כאן ולא בתוך הקוד."""
from pathlib import Path

# המניות שהשיטות סוחרות בהן (Magnificent 7)
UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA"]

# זוגות לשיטת ה-Pairs: שתי מניות מאותו תחום שבדרך כלל זזות יחד
PAIRS = [
    ("KO", "PEP"),      # משקאות
    ("V", "MA"),        # כרטיסי אשראי
    ("XOM", "CVX"),     # נפט
    ("HD", "LOW"),      # רשתות שיפוצים
    ("GOOGL", "META"),  # פרסום דיגיטלי (מתוך Mag 7)
]

# מדד ייחוס – כל שיטה נמדדת מול "קנה והחזק" שלו
BENCHMARK = "SPY"

# סכום פתיחה וירטואלי לכל שיטה (כל שיטה מקבלת תיק נפרד)
INITIAL_CAPITAL = 100_000.0

# עלות לכל צד של עסקה, בנקודות בסיס (עמלה + חלקה). 5 = 0.05%
COST_BPS = 5.0

# כמה ימי מסחר אחורה לטעון במצב יומי (מספיק לממוצע 200 ועוד מרווח)
LIVE_LOOKBACK_DAYS = 450

# מודל ה-AI לשיטת החדשות (צריך משתנה סביבה ANTHROPIC_API_KEY)
LLM_MODEL = "claude-sonnet-5-5"

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / ".cache"            # מטמון מחירים (לא נשמר בגיט)
SITE_DATA = ROOT / "data" / "dashboard.json"  # הנתונים שדף האינטרנט קורא
STATE_DIR = ROOT / "state"
REPORTS_DIR = ROOT / "reports"
