const STATIC = !!window.STATIC_MODE;
const state = { market: "us", years: 3, showComps: false, filter: "all", summary: null, history: {}, headlines: {}, charts: {} };
const COLORS = { fear: "#e5534b", fear2: "#f0883e", neutral: "#d4b84a", greed2: "#7fc35a", greed: "#2ea043" };
const COMP_COLORS = ["#58a6ff", "#bc8cff", "#f778ba", "#ffa657", "#56d4dd"];
const $ = (id) => document.getElementById(id);
const fmt = (v, d = 1) => (v === null || v === undefined || isNaN(v) ? "–" : Number(v).toFixed(d));
const num = (v) => (v === null || v === undefined ? "–" : Number(v).toLocaleString("en-US", { maximumFractionDigits: 2 }));

function scoreColor(s) {
  if (s < 25) return COLORS.fear;
  if (s < 45) return COLORS.fear2;
  if (s < 55) return COLORS.neutral;
  if (s < 75) return COLORS.greed2;
  return COLORS.greed;
}
function scoreLabel(s) {
  return s < 25 ? "極度恐懼" : s < 45 ? "恐懼" : s < 55 ? "中性" : s < 75 ? "貪婪" : "極度貪婪";
}
async function api(path, opts) {
  const r = await fetch(path, opts);
  const j = await r.json();
  if (j.error) throw new Error(j.error);
  return j;
}
Chart.defaults.color = "#8b93a7";
Chart.defaults.borderColor = "#2a3140";
Chart.defaults.font.family = '-apple-system, "PingFang TC", sans-serif';

// ---------------- 儀表 ----------------
function drawGauge(score) {
  const c = $("gauge"), ctx = c.getContext("2d");
  const dpr = window.devicePixelRatio || 1, W = 320, H = 190;
  c.width = W * dpr; c.height = H * dpr; c.style.width = W + "px"; c.style.height = H + "px";
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const cx = W / 2, cy = 165, r = 135;
  const segs = [[0, 25, COLORS.fear], [25, 45, COLORS.fear2], [45, 55, COLORS.neutral], [55, 75, COLORS.greed2], [75, 100, COLORS.greed]];
  const ang = (v) => Math.PI + (v / 100) * Math.PI;
  ctx.lineWidth = 22;
  for (const [a, b, col] of segs) {
    ctx.beginPath(); ctx.strokeStyle = col; ctx.globalAlpha = score >= a && score < b + (b === 100 ? 1 : 0) ? 1 : 0.3;
    ctx.arc(cx, cy, r, ang(a) + 0.01, ang(b) - 0.01); ctx.stroke();
  }
  ctx.globalAlpha = 1;
  ctx.fillStyle = "#8b93a7"; ctx.font = "11px sans-serif"; ctx.textAlign = "center";
  [0, 25, 50, 75, 100].forEach((v) => {
    const a = ang(v); ctx.fillText(v, cx + Math.cos(a) * (r - 26), cy + Math.sin(a) * (r - 26) + 4);
  });
  if (score === null || score === undefined) return;
  const a = ang(score);
  ctx.strokeStyle = "#fff"; ctx.lineWidth = 3; ctx.beginPath();
  ctx.moveTo(cx + Math.cos(a) * (r - 40), cy + Math.sin(a) * (r - 40));
  ctx.lineTo(cx + Math.cos(a) * (r + 14), cy + Math.sin(a) * (r + 14)); ctx.stroke();
}

// ---------------- 摘要 ----------------
function renderSummary() {
  const s = state.summary;
  const lu = s.last_update ? s.last_update.replace("T", " ") : "尚未更新";
  $("lastUpdate").textContent = (s.updating ? "更新中… " : "") + "最後更新：" + lu + (s.errors ? "（部分來源失敗）" : "");
  $("lastUpdate").title = s.errors || "";
  if (STATIC) {
    $("btnUpdate").style.display = "none";
  } else {
    $("btnUpdate").disabled = s.updating;
  }
  const m = s.markets[state.market];
  if (!m) { $("scoreVal").textContent = "–"; return; }
  $("scoreDate").textContent = m.date;
  $("scoreVal").textContent = fmt(m.score, 0);
  $("scoreVal").style.color = scoreColor(m.score);
  $("scoreLabel").textContent = m.label;
  $("scoreLabel").style.color = scoreColor(m.score);
  drawGauge(m.score);
  $("prevTable").innerHTML = Object.entries(m.prev).map(([k, v]) =>
    `<tr><td>${k}</td><td style="color:${v === null ? "" : scoreColor(v)}">${v === null ? "–" : fmt(v, 0) + "　" + scoreLabel(v)}</td></tr>`).join("");
  $("components").innerHTML = m.components.map((c) => c.value === null || c.value === undefined
    ? `<div class="comp na"><div>${c.name}</div><div class="bar-wrap"><div class="bar"></div></div><div class="val">–</div></div>`
    : `<div class="comp"><div>${c.name}</div><div class="bar-wrap"><div class="bar"></div><div class="marker" style="left:${c.value}%"></div></div><div class="val" style="color:${scoreColor(c.value)}">${fmt(c.value, 0)}</div></div>`).join("");
  const ch = m.index_change, h = m.headlines_7d;
  $("facts").innerHTML = `
    <div class="fact"><div class="k">${m.index_name}</div><div class="v">${num(m.index_close)}
      <span class="${ch >= 0 ? "up" : "down"}" style="font-size:13px">${ch >= 0 ? "+" : ""}${fmt(ch, 2)}%</span></div></div>
    <div class="fact"><div class="k">VIX 恐慌指數</div><div class="v">${s.vix ? fmt(s.vix.close, 2) : "–"}</div></div>
    <div class="fact"><div class="k">近 7 日標題 樂觀 / 悲觀</div><div class="v"><span class="up">${h.pos}</span> / <span class="down">${h.neg}</span>
      <span style="font-size:12px;color:var(--muted)">共 ${h.n}</span></div></div>`;
}

// ---------------- 歷史圖 ----------------
const bandsPlugin = {
  id: "bands",
  beforeDatasetsDraw(chart) {
    const y = chart.scales.y, x = chart.scales.x, ctx = chart.ctx;
    [[0, 25, COLORS.fear], [25, 45, COLORS.fear2], [45, 55, COLORS.neutral], [55, 75, COLORS.greed2], [75, 100, COLORS.greed]].forEach(([a, b, col]) => {
      ctx.save(); ctx.globalAlpha = 0.07; ctx.fillStyle = col;
      ctx.fillRect(x.left, y.getPixelForValue(b), x.right - x.left, y.getPixelForValue(a) - y.getPixelForValue(b));
      ctx.restore();
    });
  },
};

function renderHistory() {
  const h = state.history[state.market];
  if (!h) return;
  let start = 0;
  if (state.years > 0 && h.dates.length) {
    const last = new Date(h.dates[h.dates.length - 1]);
    last.setFullYear(last.getFullYear() - state.years);
    const iso = last.toISOString().slice(0, 10);
    start = h.dates.findIndex((d) => d >= iso);
    if (start < 0) start = 0;
  }
  const pts = (arr) => arr.slice(start).map((v, i) => ({ x: h.dates[start + i], y: v }));
  const idxName = state.summary?.markets[state.market]?.index_name || "指數";
  const datasets = [
    { label: "綜合情緒分數", data: pts(h.score), yAxisID: "y", borderColor: "#e6e9ef", borderWidth: 1.4, pointRadius: 0, tension: 0.1 },
    { label: idxName, data: pts(h.index), yAxisID: "y1", borderColor: "#58a6ff", backgroundColor: "rgba(88,166,255,.08)", fill: true, borderWidth: 1.2, pointRadius: 0 },
  ];
  if (state.showComps) {
    Object.keys(h.components).forEach((k, i) => datasets.push({
      label: h.component_names[k], data: pts(h.components[k]), yAxisID: "y", borderColor: COMP_COLORS[i % 5],
      borderWidth: 1, pointRadius: 0, spanGaps: false, borderDash: [3, 2],
    }));
  }
  state.charts.history?.destroy();
  state.charts.history = new Chart($("history"), {
    type: "line", data: { datasets }, plugins: [bandsPlugin],
    options: {
      responsive: true, maintainAspectRatio: false, animation: false, parsing: { xAxisKey: "x", yAxisKey: "y" },
      interaction: { mode: "index", intersect: false },
      scales: {
        x: { type: "time", time: { tooltipFormat: "yyyy-MM-dd" }, ticks: { maxTicksLimit: 12 } },
        y: { min: 0, max: 100, position: "left", title: { display: true, text: "情緒分數" } },
        y1: { position: "right", grid: { display: false }, title: { display: true, text: idxName } },
      },
      plugins: {
        legend: { labels: { boxWidth: 12 } },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}：${c.dataset.yAxisID === "y1" ? num(c.parsed.y) : fmt(c.parsed.y, 1)}` } },
      },
    },
  });
}

// ---------------- 統計 ----------------
function renderStats(st) {
  $("statsNote").textContent = st.since ? `${st.since} 起` : "";
  const head = `<tr><th>情緒分組</th><th>天數</th>${st.horizons.map((h) => `<th>${h}後</th>`).join("")}</tr>`;
  const body = st.buckets.map((b) => `<tr><td style="color:${scoreColor((parseInt(b.bucket.match(/\d+/)[0]) + 1))}">${b.bucket}</td><td>${b.days}</td>${
    st.horizons.map((h) => { const v = b.horizons[h]; return v ? `<td class="${v.avg >= 0 ? "up" : "down"}">${v.avg >= 0 ? "+" : ""}${fmt(v.avg)}% <span style="color:var(--muted)">(${fmt(v.up, 0)}%)</span></td>` : "<td>–</td>"; }).join("")}</tr>`).join("");
  $("stats").innerHTML = head + body;
}

// ---------------- 新聞 ----------------
function renderNews(data) {
  const d = data.daily.slice(-60);
  state.charts.news?.destroy();
  state.charts.news = new Chart($("newsDaily"), {
    data: {
      labels: d.map((r) => r.date.slice(5)),
      datasets: [
        { type: "bar", label: "樂觀", data: d.map((r) => r.pos), backgroundColor: "rgba(46,160,67,.6)", stack: "s", yAxisID: "y" },
        { type: "bar", label: "悲觀", data: d.map((r) => -r.neg), backgroundColor: "rgba(229,83,75,.6)", stack: "s", yAxisID: "y" },
        { type: "line", label: "平均分數", data: d.map((r) => r.tone), borderColor: "#d4b84a", pointRadius: 2, yAxisID: "y1" },
      ],
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: "index", intersect: false },
      scales: {
        y: { stacked: true, title: { display: true, text: "則數" }, ticks: { callback: (v) => Math.abs(v) } },
        y1: { position: "right", min: -1.1, max: 1.1, grid: { display: false }, title: { display: true, text: "平均分數" },
          ticks: { stepSize: 0.5, callback: (v) => (Math.abs(v) <= 1 ? v : "") } },
        x: { stacked: true, ticks: { maxTicksLimit: 15 } },
      },
      plugins: { legend: { labels: { boxWidth: 12 } },
        tooltip: { callbacks: { label: (c) => `${c.dataset.label}：${c.dataset.yAxisID === "y1" ? fmt(c.parsed.y, 2) : Math.abs(c.parsed.y)}` } } },
    },
  });
  const esc = (s) => s.replace(/[&<>"]/g, (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));
  $("headlines").innerHTML = data.items.map((it) => {
    const cls = it.score > 0 ? "p" : it.score < 0 ? "n" : "z";
    const t = new Date(it.published).toLocaleString("zh-TW", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
    return `<li><div class="hscore ${cls}">${it.score > 0 ? "+" : ""}${fmt(it.score, 2)}</div><div>
      <a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
      <div class="hmeta">${esc(it.source || "")}　${t}<span class="hits">${esc(it.hits.join(" "))}</span></div></div></li>`;
  }).join("") || "<li>尚無新聞標題</li>";
}

async function loadHeadlines() {
  if (STATIC) {
    if (!state.headlines[state.market]) {
      state.headlines[state.market] = await api(`api/headlines_${state.market}.json`);
    }
    const raw = state.headlines[state.market];
    const items = raw.items.filter((it) =>
      state.filter === "pos" ? it.score > 0 : state.filter === "neg" ? it.score < 0 : true
    );
    renderNews({ items, daily: raw.daily });
  } else {
    renderNews(await api(`/api/headlines?market=${state.market}&limit=150&filter=${state.filter}`));
  }
}

async function loadMarket() {
  renderSummary();
  if (!state.history[state.market]) {
    const url = STATIC ? `api/history_${state.market}.json` : `/api/history?market=${state.market}`;
    state.history[state.market] = await api(url);
  }
  renderHistory();
  const statsUrl = STATIC ? `api/stats_${state.market}.json` : `/api/stats?market=${state.market}`;
  const [st] = await Promise.all([api(statsUrl), loadHeadlines()]);
  renderStats(st);
}

async function refreshSummary() {
  state.summary = await api(STATIC ? "api/summary.json" : "/api/summary");
  renderSummary();
}

// ---------------- 事件 ----------------
function bindGroup(id, attr, fn) {
  $(id).addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    [...$(id).children].forEach((x) => x.classList.toggle("active", x === b));
    fn(b.dataset[attr]);
  });
}
bindGroup("tabs", "m", (m) => { state.market = m; loadMarket(); });
bindGroup("range", "y", (y) => { state.years = +y; renderHistory(); });
bindGroup("hfilter", "f", (f) => { state.filter = f; loadHeadlines(); });
$("showComps").addEventListener("change", (e) => { state.showComps = e.target.checked; renderHistory(); });
$("btnUpdate").addEventListener("click", async () => {
  $("btnUpdate").disabled = true;
  await api("/api/update", { method: "POST" });
  const timer = setInterval(async () => {
    await refreshSummary();
    if (!state.summary.updating) {
      clearInterval(timer);
      state.history = {};
      loadMarket();
    }
  }, 3000);
});

(async () => {
  try {
    await refreshSummary();
    await loadMarket();
    setInterval(refreshSummary, 5 * 60 * 1000);
  } catch (e) {
    $("lastUpdate").textContent = "載入失敗：" + e.message;
  }
})();
