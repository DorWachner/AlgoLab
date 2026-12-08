// AlgoLab dashboard: reads data/dashboard.json (written by the daily GitHub Action) and draws it.

const $ = (sel, root = document) => root.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const money = (v) => "$" + Math.round(v).toLocaleString("en-US");
const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const pctClass = (v) => (v == null || Math.abs(v) < 0.005 ? "flat" : v > 0 ? "up" : "down");
const pct = (v) => {
  if (v == null) return '<span class="pct flat">—</span>';
  const sign = v > 0.005 ? "+" : v < -0.005 ? "−" : "";
  return `<span class="pct ${pctClass(v)}">${sign}${Math.abs(v).toFixed(2)}%</span>`;
};
const fmtShort = (iso) => {
  const [, m, d] = iso.split("-");
  return `${+d}/${+m}`;
};
const fmtDate = (iso) => {
  const [y, m, d] = iso.split("-");
  return `${d}/${m}/${y.slice(2)}`;
};

const charts = [];

function summaryRows(data) {
  const rows = [...data.strategies].sort((a, b) => (b.change_total_pct ?? -1e9) - (a.change_total_pct ?? -1e9));
  let html = rows
    .map((s, i) => `
      <tr data-target="${s.key}">
        <td class="rank">${i + 1}</td>
        <td>${esc(s.name.split(" – ")[0])}</td>
        <td class="num">${pct(s.change_1d_pct)}</td>
        <td class="num">${pct(s.change_total_pct)}</td>
        <td class="num">${money(s.value)}</td>
      </tr>`)
    .join("");
  if (data.benchmark) {
    const b = data.benchmark;
    html += `
      <tr class="benchmark">
        <td class="rank"></td>
        <td>קנה והחזק ${esc(b.ticker)} (להשוואה)</td>
        <td class="num">${pct(b.change_1d_pct)}</td>
        <td class="num">${pct(b.change_total_pct)}</td>
        <td class="num">${money(data.initial_capital * (1 + b.change_total_pct / 100))}</td>
      </tr>`;
  }
  $("#summary-body").innerHTML = html;
  document.querySelectorAll("#summary-body tr[data-target]").forEach((tr) =>
    tr.addEventListener("click", () => document.getElementById(`s-${tr.dataset.target}`)?.scrollIntoView({ behavior: "smooth" }))
  );
}

function holdingsHtml(s) {
  const chips = s.holdings.length
    ? s.holdings.map((h) => `<span class="chip ${h.weight_pct < 0 ? "short" : ""}">${esc(h.ticker)} ${h.weight_pct == null ? "?" : Math.abs(h.weight_pct) + "%"}${h.weight_pct < 0 ? " שורט" : ""}</span>`).join("")
    : '<span class="chip">מזומן</span>';
  let html = `<div class="holdings"><b>מחזיק:</b> ${chips}</div>`;
  if (s.pending) {
    const p = Object.entries(s.pending.weights);
    const next = p.length ? p.map(([t, w]) => `${esc(t)} ${Math.abs(Math.round(w * 1000) / 10)}%${w < 0 ? " שורט" : ""}`).join(", ") : "מזומן";
    html += `<div class="meta"><span>תיק יעד לפתיחה הבאה: ${next}</span></div>`;
  }
  return html;
}

function aiHtml(ai) {
  if (!ai) return "";
  const m = ai.market || {};
  const rows = Object.entries(ai.tickers || {})
    .sort((a, b) => (b[1].score ?? 0) - (a[1].score ?? 0))
    .map(([t, v]) => `<tr><td>${esc(t)}</td><td class="num">${(v.score ?? 0).toFixed(2)}</td><td class="reason">${esc(v.reason)}</td></tr>`)
    .join("");
  const events = (m.key_events || []).map((e) => `<li>${esc(e)}</li>`).join("");
  return `
    <div class="ai-box">
      <b>ניתוח ה-AI (${fmtDate(ai.date)}):</b> ציון שוק <span dir="ltr">${(m.score ?? 0).toFixed(2)}</span> – ${esc(m.reason)}
      ${events ? `<ul>${events}</ul>` : ""}
      <details><summary>ציונים לפי מניה</summary>
        <div class="table-scroll"><table class="trades"><tbody>${rows}</tbody></table></div>
      </details>
    </div>`;
}

function tradesHtml(trades) {
  if (!trades.length) return "";
  const rows = trades
    .map((t) => `<tr>
        <td class="num">${fmtDate(t.date)}</td><td>${esc(t.side)}</td><td>${esc(t.ticker)}</td>
        <td class="num">${t.price.toFixed(2)}</td>
        <td class="num">${t.pnl_pct == null ? "" : pct(t.pnl_pct)}</td>
        <td class="reason">${esc(t.reason)}</td></tr>`)
    .join("");
  return `<details><summary>עסקאות אחרונות</summary>
      <div class="table-scroll"><table class="trades"><tbody>${rows}</tbody></table></div></details>`;
}

function card(s) {
  const el = document.createElement("article");
  el.className = "card strategy";
  el.id = `s-${s.key}`;
  el.innerHTML = `
    <div class="strategy-head"><h2>${esc(s.name)}</h2><span class="value">${money(s.value)}</span></div>
    <div class="stats">
      <div class="stat ${pctClass(s.change_1d_pct)}"><span class="label">24 שעות אחרונות</span>${pct(s.change_1d_pct)}<small>יום מסחר ${fmtDate(s.last_date)}</small></div>
      <div class="stat ${pctClass(s.change_total_pct)}"><span class="label">מאז ההתחלה</span>${pct(s.change_total_pct)}<small>מ-${fmtDate(s.started)}</small></div>
    </div>
    ${s.equity.length > 1
      ? `<div class="chart-box"><canvas aria-label="תשואה מצטברת של ${esc(s.name)} מול SPY"></canvas></div>`
      : '<div class="chart-empty">הגרף יופיע אחרי יום המסחר הראשון</div>'}
    <div class="meta">
      <span>ירידה מקסימלית: ${pct(s.max_drawdown_pct)}</span>
      <span>עסקאות: ${s.trades_count}</span>
      ${s.win_rate_pct != null ? `<span>מרוויחות: ${s.win_rate_pct}%</span>` : ""}
    </div>
    ${holdingsHtml(s)}
    ${aiHtml(s.ai)}
    <details><summary>התאוריה והחוקים</summary>
      <p>${esc(s.theory)}</p><ul>${s.rules.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    </details>
    ${tradesHtml(s.recent_trades)}`;
  return el;
}

function drawChart(canvas, s, benchmark) {
  const labels = s.equity.map((e) => e[0]);
  const first = s.equity[0][1];
  const strat = s.equity.map((e) => +((e[1] / first - 1) * 100).toFixed(3));
  let bench = null;
  if (benchmark) {
    const map = new Map(benchmark.equity);
    const base = map.get(labels[0]);
    if (base) bench = labels.map((d) => (map.has(d) ? +((map.get(d) / base - 1) * 100).toFixed(3) : null));
  }
  const datasets = [{
    label: "השיטה", data: strat, borderColor: css("--series-1"), backgroundColor: css("--series-1"),
    borderWidth: 2, pointRadius: 0, pointHoverRadius: 4, tension: 0.15,
  }];
  if (bench) datasets.push({
    label: `${benchmark.ticker} (השוואה)`, data: bench, borderColor: css("--benchmark"), backgroundColor: css("--benchmark"),
    borderWidth: 1.5, borderDash: [5, 4], pointRadius: 0, pointHoverRadius: 3, tension: 0.15, spanGaps: true,
  });
  const signed = (v) => `\u200E${v > 0 ? "+" : ""}${v.toFixed(2)}%`;
  return new window.Chart(canvas, {
    type: "line",
    data: { labels, datasets },
    options: {
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { position: "bottom", rtl: true, labels: { color: css("--muted"), boxWidth: 14, boxHeight: 2 } },
        tooltip: { rtl: true, callbacks: { title: (it) => fmtDate(it[0].label), label: (c) => ` ${c.dataset.label}: ${signed(c.parsed.y)}` } },
      },
      scales: {
        x: { ticks: { color: css("--muted"), maxTicksLimit: window.innerWidth < 600 ? 4 : 6, maxRotation: 0, autoSkipPadding: 12, callback(v) { return fmtShort(this.getLabelForValue(v)); } }, grid: { display: false } },
        y: { position: "right", ticks: { color: css("--muted"), callback: (v) => `\u200E${v}%` }, grid: { color: css("--grid") } },
      },
    },
  });
}

function render(data) {
  const upd = new Date(data.updated_at);
  $("#updated-at").textContent = `עודכן ${upd.toLocaleString("he-IL", { dateStyle: "short", timeStyle: "short" })} · יום מסחר אחרון ${fmtDate(data.last_market_day)}`;
  if (!data.strategies.length) {
    $("#strategies").innerHTML = '<p class="note">עוד אין נתונים. ההרצה היומית הראשונה תמלא את הדף.</p>';
    return;
  }
  summaryRows(data);
  const days = Math.max(...data.strategies.map((s) => s.equity.length));
  if (days < 21) {
    const note = $("#young-note");
    note.hidden = false;
    note.textContent = `עברו רק ${days} ימי מסחר מאז ההתחלה. בתקופה כזו קצרה התוצאות הן בעיקר רעש – שווה לחכות כמה חודשים לפני מסקנות.`;
  }
  const root = $("#strategies");
  root.innerHTML = "";
  charts.splice(0).forEach((c) => c.destroy());
  for (const s of data.strategies) {
    const el = card(s);
    root.appendChild(el);
    const canvas = el.querySelector("canvas");
    if (canvas) charts.push(drawChart(canvas, s, data.benchmark));
  }
}

async function main() {
  try {
    const res = await fetch(`data/dashboard.json?t=${Date.now()}`);
    if (!res.ok) throw new Error(res.status);
    const data = await res.json();
    await new Promise((r) => (window.Chart ? r() : window.addEventListener("load", r)));
    render(data);
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => render(data));
  } catch (e) {
    console.error(e);
    const notFound = e.message === "404";
    $("#updated-at").textContent = notFound ? "לא נמצאו נתונים עדיין" : "שגיאה בטעינת הנתונים";
    $("#strategies").innerHTML = notFound
      ? '<p class="note">הקובץ data/dashboard.json עוד לא נוצר. הרץ את ה-Action "daily-paper-trading" פעם אחת.</p>'
      : `<p class="note">לא הצלחתי להציג את הנתונים: ${esc(e.message)}</p>`;
  }
}

main();
