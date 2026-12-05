"""דוח HTML בעברית: טבלת השוואה, גרף שווי, תשואה חודשית, והעסקאות עם הסיבות."""
from __future__ import annotations

import base64
import html
import io
import json
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config

PCT_KEYS = {"תשואה כוללת", "תשואה שנתית (CAGR)", "ירידה מקסימלית", "תנודתיות שנתית",
            "% עסקאות מרוויחות", "זמן בשוק"}

CSS = """
body{font-family:system-ui,-apple-system,'Segoe UI',Arial,sans-serif;direction:rtl;margin:0;background:#f6f7f9;color:#1d2330}
main{max-width:1000px;margin:auto;padding:20px}
h1{font-size:24px;margin:8px 0} h2{font-size:19px;margin-top:32px} h3{margin:0 0 6px}
.sub{color:#5d6675;font-size:14px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:14px;margin:8px 0}
th,td{padding:7px 9px;border-bottom:1px solid #e6e8ec;text-align:right;white-space:nowrap}
th{background:#eef0f4;font-weight:600} td.r{white-space:normal}
.pos{color:#11795a} .neg{color:#c0392b}
.card{background:#fff;border:1px solid #e3e6eb;border-radius:10px;padding:16px;margin:14px 0}
.card ul{margin:6px 0;padding-right:20px} .theory{color:#3b4454}
img{max-width:100%;background:#fff;border-radius:10px;border:1px solid #e3e6eb}
.scroll{overflow-x:auto} .note{background:#fff8e1;border:1px solid #f0dc9a;padding:10px 14px;border-radius:8px;font-size:14px}
"""


def _fmt(k, v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "—"
    if k in {"תנודתיות שנתית", "% עסקאות מרוויחות", "זמן בשוק"}:
        return f"{v * 100:.1f}%"
    if k in PCT_KEYS:
        cls = "pos" if v > 0 else "neg" if v < 0 else ""
        return f'<span class="{cls}" dir="ltr">{v * 100:+.1f}%</span>'
    if isinstance(v, float):
        return f"{v:.2f}"
    return str(v)


def metrics_table(rows: dict[str, dict]) -> str:
    cols = list(next(iter(rows.values())).keys())
    for r in rows.values():
        cols += [c for c in r if c not in cols]
    h = "<div class='scroll'><table><tr><th>שיטה</th>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr>"
    for name, r in rows.items():
        h += f"<tr><td><b>{html.escape(name)}</b></td>" + "".join(f"<td>{_fmt(c, r.get(c))}</td>" for c in cols) + "</tr>"
    return h + "</table></div>"


def equity_chart(series: dict[str, pd.Series]) -> str:
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=110)
    for label, s in series.items():
        if len(s):
            ax.plot(s.index, s.values / s.iloc[0] * 100, label=label,
                    lw=2.4 if label.startswith("Benchmark") else 1.5,
                    ls="--" if label.startswith("Benchmark") else "-")
    ax.set_ylabel("Value (start = 100)")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8, ncol=3)
    for sp in ["top", "right"]:
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return f'<img alt="equity" src="data:image/png;base64,{base64.b64encode(buf.getvalue()).decode()}">'


def monthly_table(series: dict[str, pd.Series], last_n: int = 12) -> str:
    rows = {}
    for label, s in series.items():
        m = s.resample("ME").last()
        first = s.iloc[:1]
        m = pd.concat([first, m]).pct_change().dropna().tail(last_n)
        rows[label] = m
    df = pd.DataFrame(rows)
    if df.empty:
        return "<p class='sub'>עוד אין חודש שלם של נתונים.</p>"
    h = "<div class='scroll'><table><tr><th>חודש</th>" + "".join(f"<th>{html.escape(c)}</th>" for c in df.columns) + "</tr>"
    for d, r in df.iloc[::-1].iterrows():
        h += f"<tr><td>{d:%Y-%m}</td>" + "".join(
            f"<td>{_fmt('תשואה כוללת', v)}</td>" for v in r.values) + "</tr>"
    return h + "</table></div>"


def strategy_card(strat, trades, holdings=None, pending=None, extra="") -> str:
    h = f"<div class='card'><h3>{html.escape(strat.name)}</h3>"
    h += f"<p class='theory'><b>התאוריה:</b> {html.escape(strat.theory)}</p>"
    h += "<b>החוקים:</b><ul>" + "".join(f"<li>{html.escape(r)}</li>" for r in strat.rules) + "</ul>"
    if holdings is not None:
        h += "<p><b>מחזיק עכשיו:</b> " + (", ".join(
            f"{t} ({abs(w):.0%}{' שורט' if w < 0 else ''})" for t, w in holdings.items()) or "מזומן") + "</p>"
    if pending:
        h += ("<p><b>הוראות לפתיחה הבאה:</b> " +
              (", ".join(f"{t} {abs(w):.0%}{' שורט' if w < 0 else ''}" for t, w in pending["weights"].items())
               or "להיות במזומן") + "</p>")
    h += extra
    if trades:
        h += "<details><summary>עסקאות אחרונות</summary><div class='scroll'><table><tr><th>תאריך</th><th>מניה</th><th>פעולה</th><th>מחיר</th><th>סכום</th><th>רווח</th><th>סיבה</th></tr>"
        for t in trades[-15:][::-1]:
            pnl = _fmt("תשואה כוללת", t["pnl_pct"] / 100) if "pnl_pct" in t else ""
            side = {"BUY": "קנייה", "SELL": "מכירה", "SHORT": "שורט", "COVER": "כיסוי שורט"}[t["side"]]
            h += (f"<tr><td>{t['date']}</td><td>{t['ticker']}</td><td>{side}</td><td>{t['price']:.2f}</td>"
                  f"<td>{t['value']:,.0f}</td><td>{pnl}</td><td class='r'>{html.escape(t.get('reason') or '')}</td></tr>")
        h += "</table></div></details>"
    return h + "</div>"


def ai_extra() -> str:
    d = config.STATE_DIR / "news"
    files = sorted(d.glob("*.json")) if d.exists() else []
    if not files:
        return ""
    a = json.loads(files[-1].read_text())
    m = a.get("market", {})
    h = (f"<p><b>ניתוח אחרון ({files[-1].stem}, מנוע: {html.escape(str(a.get('engine', '')))}):</b> "
         f"ציון שוק {float(m.get('score', 0)):+.2f} – {html.escape(str(m.get('reason', '')))}</p>")
    ev = m.get("key_events") or []
    if ev:
        h += "<ul>" + "".join(f"<li>{html.escape(str(e))}</li>" for e in ev[:6]) + "</ul>"
    rows = "".join(f"<tr><td>{t}</td><td>{_fmt('תשואה כוללת', float(v.get('score', 0)))}</td>"
                   f"<td>{float(v.get('confidence', 0)):.1f}</td><td class='r'>{html.escape(str(v.get('reason', '')))}</td></tr>"
                   for t, v in a.get("tickers", {}).items())
    if rows:
        h += "<div class='scroll'><table><tr><th>מניה</th><th>ציון</th><th>ביטחון</th><th>נימוק</th></tr>" + rows + "</table></div>"
    return h


def page(title: str, subtitle: str, body: str) -> str:
    return (f"<!DOCTYPE html><html lang='he' dir='rtl'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{html.escape(title)}</title>"
            f"<style>{CSS}</style></head><body><main><h1>{html.escape(title)}</h1>"
            f"<p class='sub'>{html.escape(subtitle)}</p>{body}</main></body></html>")
