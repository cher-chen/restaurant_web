const rangeSelect = document.getElementById("range-select");
const statRevenue = document.getElementById("stat-revenue");
const statOrders = document.getElementById("stat-orders");
const statAverage = document.getElementById("stat-average");
const rangeLabel = document.getElementById("range-label");
const chart = document.getElementById("chart");
const chartEmpty = document.getElementById("chart-empty");
const methodList = document.getElementById("method-list");
const methodEmpty = document.getElementById("method-empty");
const topList = document.getElementById("top-list");
const topEmpty = document.getElementById("top-empty");
const toast = document.getElementById("toast");

const RANGES = [
  { label: "今天", days: 1, groupBy: "day" },
  { label: "近 7 天", days: 7, groupBy: "day" },
  { label: "近 30 天", days: 30, groupBy: "day" },
  { label: "近 12 個月", days: 365, groupBy: "month" },
];

const METHOD_LABELS = { cash: "現金", card: "信用卡" };

let selectedRange = RANGES[1];
let summary = null;

async function api(path) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" } });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `請求失敗 (${res.status})`);
  }
  return res.json();
}

let toastTimer;
function showToast(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 2500);
}

function money(value) {
  return `$${Math.round(Number(value)).toLocaleString("zh-TW")}`;
}

function shortLabel(period) {
  // "2026-07-18" -> "7/18",  "2026-07" -> "2026/07"
  const parts = period.split("-");
  return parts.length === 3 ? `${Number(parts[1])}/${Number(parts[2])}` : `${parts[0]}/${parts[1]}`;
}

function renderRanges() {
  rangeSelect.replaceChildren(...RANGES.map((range) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = range === selectedRange ? "chip selected" : "chip";
    button.textContent = range.label;
    button.setAttribute("aria-pressed", String(range === selectedRange));
    button.addEventListener("click", () => {
      selectedRange = range;
      renderRanges();
      load();
    });
    return button;
  }));
}

const SVG_NS = "http://www.w3.org/2000/svg";

function svgEl(name, attrs) {
  const el = document.createElementNS(SVG_NS, name);
  for (const [key, value] of Object.entries(attrs)) el.setAttribute(key, value);
  return el;
}

function renderChart() {
  const series = summary.series;
  const maxRevenue = Math.max(...series.map((p) => Number(p.revenue)), 0);
  chartEmpty.hidden = maxRevenue > 0;

  if (maxRevenue === 0) {
    chart.replaceChildren();
    return;
  }

  // viewBox 固定,靠 CSS 撐滿容器寬度,不需要監聽 resize
  const width = 600;
  const height = 220;
  const padding = { top: 16, right: 8, bottom: 28, left: 8 };
  const plotWidth = width - padding.left - padding.right;
  const plotHeight = height - padding.top - padding.bottom;
  const slot = plotWidth / series.length;
  const barWidth = Math.max(Math.min(slot * 0.62, 48), 3);

  const svg = svgEl("svg", {
    viewBox: `0 0 ${width} ${height}`,
    preserveAspectRatio: "none",
    role: "img",
    "aria-label": "營業額趨勢長條圖",
  });

  // 基準線
  svg.append(svgEl("line", {
    x1: padding.left, y1: padding.top + plotHeight,
    x2: width - padding.right, y2: padding.top + plotHeight,
    class: "chart-axis",
  }));

  series.forEach((point, index) => {
    const revenue = Number(point.revenue);
    const barHeight = revenue > 0 ? Math.max((revenue / maxRevenue) * plotHeight, 2) : 0;
    const x = padding.left + slot * index + (slot - barWidth) / 2;
    const y = padding.top + plotHeight - barHeight;

    if (barHeight > 0) {
      const rect = svgEl("rect", {
        x, y, width: barWidth, height: barHeight, rx: 3, class: "chart-bar",
      });
      const title = document.createElementNS(SVG_NS, "title");
      title.textContent = `${point.period} · ${money(revenue)} · ${point.order_count} 單`;
      rect.append(title);
      svg.append(rect);
    }

    // 標籤太密就間隔顯示,免得糊成一團
    const step = Math.ceil(series.length / 12);
    if (index % step === 0 || index === series.length - 1) {
      const label = svgEl("text", {
        x: x + barWidth / 2,
        y: height - 10,
        "text-anchor": "middle",
        class: "chart-label",
      });
      label.textContent = shortLabel(point.period);
      svg.append(label);
    }
  });

  chart.replaceChildren(svg);
}

function statRow(name, value, meta) {
  const li = document.createElement("li");
  const nameEl = document.createElement("span");
  nameEl.className = "confirm-name";
  nameEl.textContent = name;
  const metaEl = document.createElement("span");
  metaEl.className = "confirm-qty";
  metaEl.textContent = meta;
  const valueEl = document.createElement("span");
  valueEl.className = "confirm-subtotal";
  valueEl.textContent = value;
  li.append(nameEl, metaEl, valueEl);
  return li;
}

function renderBreakdowns() {
  methodEmpty.hidden = summary.by_method.length > 0;
  methodList.replaceChildren(...summary.by_method.map((m) =>
    statRow(METHOD_LABELS[m.method] || m.method, money(m.revenue), `${m.order_count} 單`)
  ));

  topEmpty.hidden = summary.top_items.length > 0;
  topList.replaceChildren(...summary.top_items.map((item) =>
    statRow(item.name, money(item.revenue), `${item.quantity} 份`)
  ));
}

async function load() {
  try {
    summary = await api(
      `/api/reports/summary?days=${selectedRange.days}&group_by=${selectedRange.groupBy}`
    );
    statRevenue.textContent = money(summary.revenue);
    statOrders.textContent = summary.order_count;
    statAverage.textContent = money(summary.average_order);
    rangeLabel.textContent = `${summary.range_start} ~ ${summary.range_end}`;
    renderChart();
    renderBreakdowns();
  } catch (err) {
    showToast(err.message);
  }
}

renderRanges();
load();
