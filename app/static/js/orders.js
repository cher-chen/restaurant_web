const statusFilter = document.getElementById("status-filter");
const paymentFilter = document.getElementById("payment-filter");
const resultCount = document.getElementById("result-count");
const orderTable = document.getElementById("order-table");
const orderTableBody = document.querySelector("#order-table tbody");
const listEmpty = document.getElementById("list-empty");
const loadMore = document.getElementById("load-more");
const detailPanel = document.getElementById("detail-panel");
const detailOrderId = document.getElementById("detail-order-id");
const detailStatus = document.getElementById("detail-status");
const detailTable = document.getElementById("detail-table");
const detailCreated = document.getElementById("detail-created");
const detailStaff = document.getElementById("detail-staff");
const detailPaymentRow = document.getElementById("detail-payment-row");
const detailPayment = document.getElementById("detail-payment");
const detailDelivery = document.getElementById("detail-delivery");
const detailItems = document.getElementById("detail-items");
const detailTotal = document.getElementById("detail-total");
const closeDetail = document.getElementById("close-detail");
const toast = document.getElementById("toast");

const PAGE_SIZE = 30;

const STATUS_LABELS = {
  pending: "新建立",
  in_kitchen: "製作中",
  completed: "已出餐",
};

const METHOD_LABELS = { cash: "現金", card: "信用卡" };

// 出餐與付款是獨立的兩個維度,篩選也分成兩排
const FILTERS = [
  { label: "全部", status: null },
  { label: "新建立", status: "pending" },
  { label: "製作中", status: "in_kitchen" },
  { label: "已出餐", status: "completed" },
];

const PAYMENT_FILTERS = [
  { label: "不限", isPaid: null },
  { label: "未付款", isPaid: false },
  { label: "已付款", isPaid: true },
];

let selectedFilter = FILTERS[0];
let selectedPaymentFilter = PAYMENT_FILTERS[0];
let orders = [];
let offset = 0;
let reachedEnd = false;
let selectedOrderId = null;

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

function formatTime(isoString) {
  if (!isoString) return "—";
  return new Date(isoString).toLocaleString("zh-TW", {
    month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function statusBadge(status) {
  const badge = document.createElement("span");
  badge.className = `status-badge status-${status}`;
  badge.textContent = STATUS_LABELS[status] || status;
  return badge;
}

function paymentBadge(isPaid) {
  const badge = document.createElement("span");
  badge.className = isPaid ? "status-badge paid" : "status-badge unpaid";
  badge.textContent = isPaid ? "已付款" : "未付款";
  return badge;
}

function filterChips(container, options, selected, onSelect) {
  container.replaceChildren(...options.map((option) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = option === selected ? "chip selected" : "chip";
    button.textContent = option.label;
    button.setAttribute("aria-pressed", String(option === selected));
    button.addEventListener("click", () => onSelect(option));
    return button;
  }));
}

function renderFilters() {
  filterChips(statusFilter, FILTERS, selectedFilter, (option) => {
    selectedFilter = option;
    renderFilters();
    reload();
  });
  filterChips(paymentFilter, PAYMENT_FILTERS, selectedPaymentFilter, (option) => {
    selectedPaymentFilter = option;
    renderFilters();
    reload();
  });
}

function renderList() {
  const hasOrders = orders.length > 0;
  orderTable.hidden = !hasOrders;
  listEmpty.hidden = hasOrders;
  loadMore.hidden = !hasOrders || reachedEnd;
  resultCount.textContent = hasOrders
    ? `顯示 ${orders.length} 筆${reachedEnd ? "(已全部載入)" : ""}`
    : "";

  orderTableBody.replaceChildren(...orders.map((order) => {
    const tr = document.createElement("tr");
    tr.className = order.id === selectedOrderId ? "order-row selected" : "order-row";
    tr.tabIndex = 0;
    tr.dataset.orderId = order.id;

    const no = document.createElement("td");
    no.className = "order-no-cell";
    no.textContent = `#${order.id}`;

    const table = document.createElement("td");
    table.textContent = order.table_name || "—";

    const time = document.createElement("td");
    time.textContent = formatTime(order.created_at);

    const status = document.createElement("td");
    status.className = "badge-cell";
    status.append(statusBadge(order.status), paymentBadge(order.is_paid));

    const total = document.createElement("td");
    total.className = "amount-cell";
    total.textContent = money(order.total);

    tr.append(no, table, time, status, total);
    tr.addEventListener("click", () => openDetail(order.id));
    tr.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDetail(order.id); }
    });
    return tr;
  }));
}

function renderDeliveryInfo(order) {
  detailDelivery.replaceChildren();
  detailDelivery.hidden = !order.is_delivery;
  if (!order.is_delivery) return;

  for (const [label, value] of [
    ["電話", order.customer_phone],
    ["地址", order.delivery_address],
    ["送達", order.scheduled_at ? formatTime(order.scheduled_at) : "越快越好"],
  ]) {
    if (!value) continue;
    const row = document.createElement("div");
    const key = document.createElement("span");
    key.className = "delivery-key";
    key.textContent = label;
    const val = document.createElement("span");
    val.textContent = value;
    row.append(key, val);
    detailDelivery.append(row);
  }
}

async function openDetail(orderId) {
  try {
    // 重新抓一次而不是用列表裡的資料 —— 列表可能已經過期
    const order = await api(`/api/orders/${orderId}`);
    selectedOrderId = order.id;

    detailOrderId.textContent = `#${order.id}`;
    detailStatus.replaceChildren(statusBadge(order.status), paymentBadge(order.is_paid));
    detailTable.textContent = order.table_name || "—";
    detailCreated.textContent = formatTime(order.created_at);
    detailStaff.textContent = order.created_by_name || "—";

    detailPaymentRow.hidden = !order.payment_method;
    if (order.payment_method) {
      const label = METHOD_LABELS[order.payment_method] || order.payment_method;
      detailPayment.textContent = `${label} · ${formatTime(order.paid_at)}`;
    }

    renderDeliveryInfo(order);

    detailItems.replaceChildren(...order.items.map((item) => {
      const li = document.createElement("li");

      const name = document.createElement("span");
      name.className = "confirm-name";
      name.textContent = item.menu_item_name;
      if (item.is_custom) {
        const tag = document.createElement("small");
        tag.className = "custom-tag";
        tag.textContent = "客製";
        name.append(tag);
      }

      const qty = document.createElement("span");
      qty.className = "confirm-qty";
      qty.textContent = `×${item.quantity}`;

      const subtotal = document.createElement("span");
      subtotal.className = "confirm-subtotal";
      subtotal.textContent = money(Number(item.unit_price) * item.quantity);

      li.append(name, qty, subtotal);

      if (item.note) {
        const note = document.createElement("span");
        note.className = "confirm-note";
        note.textContent = item.note;
        li.append(note);
      }
      return li;
    }));

    detailTotal.textContent = money(order.total);
    detailPanel.hidden = false;
    renderList();
    detailPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch (err) {
    showToast(err.message);
  }
}

closeDetail.addEventListener("click", () => {
  detailPanel.hidden = true;
  selectedOrderId = null;
  renderList();
});

function buildQuery() {
  const params = new URLSearchParams({ limit: PAGE_SIZE, offset });
  if (selectedFilter.status) params.set("status_filter", selectedFilter.status);
  if (selectedPaymentFilter.isPaid !== null) {
    params.set("is_paid", selectedPaymentFilter.isPaid);
  }
  return `/api/orders?${params}`;
}

async function loadPage() {
  try {
    const page = await api(buildQuery());
    orders = orders.concat(page);
    offset += page.length;
    // 拿回來的比一頁少,代表沒有更多了
    reachedEnd = page.length < PAGE_SIZE;
    renderList();
  } catch (err) {
    showToast(err.message);
  }
}

function reload() {
  orders = [];
  offset = 0;
  reachedEnd = false;
  loadPage();
}

loadMore.addEventListener("click", loadPage);

renderFilters();
reload();
