const board = document.getElementById("order-board");
const boardEmpty = document.getElementById("board-empty");
const connStatus = document.getElementById("conn-status");
const orderCount = document.getElementById("order-count");
const toast = document.getElementById("toast");

const ACTIVE_STATUSES = ["pending", "in_kitchen"];

let orders = [];
let socket = null;
let reconnectDelay = 1000;  // 斷線後退避重連,最長 15 秒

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

function setConnectionState(state, label) {
  connStatus.dataset.state = state;
  connStatus.textContent = label;
}

function formatDateTime(isoString) {
  if (!isoString) return "";
  return new Date(isoString).toLocaleString("zh-TW", {
    month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function elapsedLabel(isoString) {
  if (!isoString) return "";
  const minutes = Math.floor((Date.now() - new Date(isoString).getTime()) / 60000);
  if (minutes < 1) return "剛剛";
  if (minutes < 60) return `${minutes} 分鐘前`;
  return `${Math.floor(minutes / 60)} 小時前`;
}

function renderOrders() {
  orders.sort((a, b) => a.id - b.id);  // 先進先出
  boardEmpty.hidden = orders.length > 0;
  orderCount.textContent = orders.length > 0 ? `${orders.length} 張待處理` : "";

  board.replaceChildren(...orders.map((order) => {
    const card = document.createElement("article");
    card.className = `order-card status-${order.status}`;
    card.dataset.orderId = order.id;

    const head = document.createElement("header");
    const number = document.createElement("span");
    number.className = "order-card-no";
    number.textContent = `#${order.id}`;
    const table = document.createElement("span");
    table.className = "order-card-table";
    table.textContent = order.table_name || "—";
    const time = document.createElement("span");
    time.className = "order-card-time";
    time.textContent = elapsedLabel(order.created_at);
    head.append(number, table, time);

    let delivery = null;
    if (order.is_delivery) {
      delivery = document.createElement("div");
      delivery.className = "delivery-info";
      const rows = [
        ["電話", order.customer_phone],
        ["地址", order.delivery_address],
        ["送達", order.scheduled_at ? formatDateTime(order.scheduled_at) : "越快越好"],
      ];
      for (const [label, value] of rows) {
        if (!value) continue;
        const row = document.createElement("div");
        const key = document.createElement("span");
        key.className = "delivery-key";
        key.textContent = label;
        const val = document.createElement("span");
        val.textContent = value;
        row.append(key, val);
        delivery.append(row);
      }
    }

    const list = document.createElement("ul");
    list.className = "order-card-items";
    for (const item of order.items) {
      const li = document.createElement("li");
      const qty = document.createElement("span");
      qty.className = "item-qty";
      qty.textContent = `${item.quantity}`;
      const name = document.createElement("span");
      name.className = "item-name";
      name.textContent = item.menu_item_name;
      if (item.is_custom) {
        const tag = document.createElement("small");
        tag.className = "custom-tag";
        tag.textContent = "客製";
        name.append(tag);
      }
      li.append(qty, name);
      if (item.note) {
        const note = document.createElement("span");
        note.className = "item-note";
        note.textContent = item.note;
        li.append(note);
      }
      list.append(li);
    }

    const actions = document.createElement("div");
    actions.className = "order-card-actions";
    if (order.status === "pending") {
      actions.append(actionButton("開始製作", "secondary", () => setStatus(order, "in_kitchen")));
    }
    actions.append(actionButton("完成", "primary", () => setStatus(order, "completed")));

    card.append(head, ...(delivery ? [delivery] : []), list, actions);
    return card;
  }));
}

function actionButton(label, variant, onClick) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = variant === "primary" ? "" : "ghost";
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

async function setStatus(order, status) {
  try {
    await api(`/api/kitchen/orders/${order.id}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    // 不在這裡改本地狀態 —— 等 WebSocket 廣播回來統一處理,
    // 這樣多台廚房畫面的行為完全一致
  } catch (err) {
    showToast(err.message);
  }
}

function applyOrder(order) {
  const index = orders.findIndex((o) => o.id === order.id);
  const stillActive = ACTIVE_STATUSES.includes(order.status);

  if (!stillActive) {
    if (index !== -1) orders.splice(index, 1);
  } else if (index === -1) {
    orders.push(order);
  } else {
    orders[index] = order;
  }
  renderOrders();
}

function connect() {
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(`${protocol}//${location.host}/api/kitchen/ws`);

  socket.addEventListener("open", () => {
    setConnectionState("online", "即時連線中");
    reconnectDelay = 1000;
    // 斷線期間可能漏掉推播,重連後重新對一次清單
    loadOrders();
  });

  socket.addEventListener("message", (event) => {
    const message = JSON.parse(event.data);
    if (message.type === "order_created") {
      applyOrder(message.order);
      showToast(`新訂單 #${message.order.id}`);
    } else if (message.type === "order_updated") {
      applyOrder(message.order);
    }
  });

  socket.addEventListener("close", () => {
    setConnectionState("offline", "已斷線,重連中…");
    setTimeout(connect, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 2, 15000);
  });

  socket.addEventListener("error", () => socket.close());
}

async function loadOrders() {
  try {
    orders = await api("/api/kitchen/orders");
    renderOrders();
  } catch (err) {
    showToast(err.message);
  }
}

// 「幾分鐘前」要自己走動,不然畫面掛整天都停在剛開的時間
setInterval(renderOrders, 30000);

loadOrders();
connect();
