const pendingList = document.getElementById("pending-list");
const pendingEmpty = document.getElementById("pending-empty");
const detailPanel = document.getElementById("detail-panel");
const detailOrderId = document.getElementById("detail-order-id");
const detailTable = document.getElementById("detail-table");
const detailTime = document.getElementById("detail-time");
const detailDelivery = document.getElementById("detail-delivery");
const detailItems = document.getElementById("detail-items");
const detailTotal = document.getElementById("detail-total");
const methodSelect = document.getElementById("method-select");
const confirmPayment = document.getElementById("confirm-payment");
const cancelCheckout = document.getElementById("cancel-checkout");
const toast = document.getElementById("toast");

const METHODS = [
  { value: "cash", label: "現金" },
  { value: "card", label: "信用卡" },
];

let orders = [];
let selectedOrder = null;
let selectedMethod = null;

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `請求失敗 (${res.status})`);
  }
  return res.status === 204 ? null : res.json();
}

let toastTimer;
function showToast(message) {
  toast.textContent = message;
  toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toast.hidden = true; }, 2500);
}

function money(value) {
  return `$${Number(value).toFixed(0)}`;
}

function formatTime(isoString) {
  if (!isoString) return "";
  return new Date(isoString).toLocaleString("zh-TW", {
    month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function renderPendingList() {
  pendingEmpty.hidden = orders.length > 0;

  pendingList.replaceChildren(...orders.map((order) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = selectedOrder && selectedOrder.id === order.id
      ? "checkout-row selected"
      : "checkout-row";

    const no = document.createElement("span");
    no.className = "order-card-no";
    no.textContent = `#${order.id}`;

    const table = document.createElement("span");
    table.className = "order-card-table";
    table.textContent = order.table_name || "—";

    const count = document.createElement("span");
    count.className = "muted-text";
    count.textContent = `${order.items.reduce((n, i) => n + i.quantity, 0)} 項`;

    const total = document.createElement("span");
    total.className = "checkout-row-total";
    total.textContent = money(order.total);

    button.append(no, table, count, total);
    button.addEventListener("click", () => selectOrder(order));
    return button;
  }));
}

function renderMethods() {
  methodSelect.replaceChildren(...METHODS.map((m) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = selectedMethod === m.value ? "chip selected" : "chip";
    button.textContent = m.label;
    button.setAttribute("aria-pressed", String(selectedMethod === m.value));
    button.addEventListener("click", () => {
      selectedMethod = m.value;
      renderMethods();
      confirmPayment.disabled = false;
    });
    return button;
  }));
}

function selectOrder(order) {
  selectedOrder = order;
  selectedMethod = null;
  confirmPayment.disabled = true;

  detailOrderId.textContent = `#${order.id}`;
  detailTable.textContent = order.table_name || "—";
  detailTime.textContent = formatTime(order.created_at);
  detailTotal.textContent = money(order.total);

  detailDelivery.replaceChildren();
  detailDelivery.hidden = !order.is_delivery;
  if (order.is_delivery) {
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

  detailPanel.hidden = false;
  renderPendingList();
  renderMethods();
  detailPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function clearSelection() {
  selectedOrder = null;
  selectedMethod = null;
  detailPanel.hidden = true;
  confirmPayment.disabled = true;
  renderPendingList();
}

cancelCheckout.addEventListener("click", clearSelection);

confirmPayment.addEventListener("click", async () => {
  if (!selectedOrder || !selectedMethod) return;
  confirmPayment.disabled = true;
  try {
    const payment = await api(`/api/orders/${selectedOrder.id}/payment`, {
      method: "POST",
      body: JSON.stringify({ method: selectedMethod }),
    });
    const label = METHODS.find((m) => m.value === payment.method).label;
    showToast(`訂單 #${payment.order_id} 已結帳 · ${label} ${money(payment.amount)}`);
    clearSelection();
    await loadOrders();
  } catch (err) {
    showToast(err.message);
    confirmPayment.disabled = false;
    // 可能是別台已經先結掉了,重新拉一次清單
    await loadOrders();
  }
});

async function loadOrders() {
  try {
    orders = await api("/api/orders?status_filter=completed");
    // 選中的單若已被結掉,把明細收起來免得結到不存在的單
    if (selectedOrder && !orders.some((o) => o.id === selectedOrder.id)) {
      clearSelection();
    }
    renderPendingList();
  } catch (err) {
    showToast(err.message);
  }
}

loadOrders();
