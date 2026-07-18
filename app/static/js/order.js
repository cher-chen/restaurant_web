const tableList = document.getElementById("table-list");
const categoryTabs = document.getElementById("category-tabs");
const menuGrid = document.getElementById("menu-grid");
const menuEmpty = document.getElementById("menu-empty");
const cartList = document.getElementById("cart-list");
const cartEmpty = document.getElementById("cart-empty");
const cartTotal = document.getElementById("cart-total");
const submitButton = document.getElementById("submit-order");
const toast = document.getElementById("toast");
const orderingView = document.getElementById("ordering");
const confirmation = document.getElementById("confirmation");
const confirmOrderId = document.getElementById("confirm-order-id");
const confirmTable = document.getElementById("confirm-table");
const confirmTime = document.getElementById("confirm-time");
const confirmItems = document.getElementById("confirm-items");
const confirmTotal = document.getElementById("confirm-total");
const confirmDelivery = document.getElementById("confirm-delivery");
const newOrderButton = document.getElementById("new-order");
const deliveryPanel = document.getElementById("delivery-panel");
const customerPhone = document.getElementById("customer-phone");
const deliveryAddress = document.getElementById("delivery-address");
const scheduledAt = document.getElementById("scheduled-at");
const customForm = document.getElementById("custom-form");
const customName = document.getElementById("custom-name");
const customPrice = document.getElementById("custom-price");

let tables = [];
let categories = [];
let items = [];
let selectedTableId = null;
let selectedCategoryId = null;  // null = 全部
let cart = [];  // { menu_item_id, name, price, quantity, note }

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

function chip(label, { selected, onClick }) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = selected ? "chip selected" : "chip";
  button.textContent = label;
  button.setAttribute("aria-pressed", String(selected));
  button.addEventListener("click", onClick);
  return button;
}

function selectedTable() {
  return tables.find((t) => t.id === selectedTableId) || null;
}

function isDeliverySelected() {
  const table = selectedTable();
  return !!(table && table.is_delivery);
}

function renderTables() {
  tableList.replaceChildren(...tables.map((t) =>
    chip(t.name, {
      selected: t.id === selectedTableId,
      onClick: () => {
        selectedTableId = t.id;
        renderTables();
        renderDeliveryPanel();
        renderCart();
      },
    })
  ));
}

function renderDeliveryPanel() {
  deliveryPanel.hidden = !isDeliverySelected();
}

function clearDeliveryFields() {
  customerPhone.value = "";
  deliveryAddress.value = "";
  scheduledAt.value = "";
}

function renderCategoryTabs() {
  categoryTabs.replaceChildren(
    chip("全部", {
      selected: selectedCategoryId === null,
      onClick: () => { selectedCategoryId = null; renderCategoryTabs(); renderMenu(); },
    }),
    ...categories.map((c) =>
      chip(c.name, {
        selected: c.id === selectedCategoryId,
        onClick: () => { selectedCategoryId = c.id; renderCategoryTabs(); renderMenu(); },
      })
    ),
  );
}

function visibleItems() {
  return selectedCategoryId === null
    ? items
    : items.filter((i) => i.category_id === selectedCategoryId);
}

function renderMenu() {
  const shown = visibleItems();
  menuEmpty.hidden = shown.length > 0;

  menuGrid.replaceChildren(...shown.map((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "menu-card";

    const name = document.createElement("span");
    name.className = "menu-card-name";
    name.textContent = item.name;

    const price = document.createElement("span");
    price.className = "menu-card-price";
    price.textContent = money(item.price);

    const inCart = cart.find((l) => l.menu_item_id === item.id);
    if (inCart) {
      const badge = document.createElement("span");
      badge.className = "menu-card-badge";
      badge.textContent = inCart.quantity;
      button.append(badge);
    }

    button.append(name, price);
    button.addEventListener("click", () => addToCart(item));
    return button;
  }));
}

function addToCart(item) {
  const line = cart.find((l) => l.menu_item_id === item.id);
  if (line) {
    line.quantity += 1;
  } else {
    cart.push({ menu_item_id: item.id, name: item.name, price: item.price, quantity: 1, note: "" });
  }
  renderMenu();
  renderCart();
}

function addCustomToCart(name, price) {
  // 客製化餐點各自成一行,不與同名的併行 —— 同名但金額不同是常見情況
  cart.push({ menu_item_id: null, isCustom: true, name, price, quantity: 1, note: "" });
  renderCart();
}

const DEFAULT_CUSTOM_NAME = "客製餐點";

customForm.addEventListener("submit", (e) => {
  e.preventDefault();
  // 名稱留白就用預設值 —— 忙起來時店員常常只想輸入金額
  const name = customName.value.trim() || DEFAULT_CUSTOM_NAME;
  const price = customPrice.value;

  if (price === "" || Number(price) < 0) {
    showToast("請輸入正確金額");
    return;
  }

  addCustomToCart(name, price);
  customName.value = DEFAULT_CUSTOM_NAME;
  customPrice.value = "";
  customPrice.focus();
  showToast(`已加入「${name}」`);
});

function changeQuantity(line, delta) {
  line.quantity += delta;
  if (line.quantity <= 0) {
    cart = cart.filter((l) => l !== line);
  }
  renderMenu();
  renderCart();
}

function cartTotalAmount() {
  return cart.reduce((sum, l) => sum + Number(l.price) * l.quantity, 0);
}

function renderCart() {
  cartEmpty.hidden = cart.length > 0;

  cartList.replaceChildren(...cart.map((line) => {
    const li = document.createElement("li");

    const name = document.createElement("span");
    name.className = "cart-name";
    name.textContent = line.name;
    if (line.isCustom) {
      const tag = document.createElement("small");
      tag.className = "custom-tag";
      tag.textContent = "客製";
      name.append(tag);
    }

    const stepper = document.createElement("span");
    stepper.className = "stepper";
    const minus = document.createElement("button");
    minus.type = "button";
    minus.textContent = "−";
    minus.setAttribute("aria-label", `減少${line.name}數量`);
    minus.addEventListener("click", () => changeQuantity(line, -1));
    const qty = document.createElement("span");
    qty.className = "qty";
    qty.textContent = line.quantity;
    const plus = document.createElement("button");
    plus.type = "button";
    plus.textContent = "+";
    plus.setAttribute("aria-label", `增加${line.name}數量`);
    plus.addEventListener("click", () => changeQuantity(line, 1));
    stepper.append(minus, qty, plus);

    const subtotal = document.createElement("span");
    subtotal.className = "cart-subtotal";
    subtotal.textContent = money(Number(line.price) * line.quantity);

    const note = document.createElement("input");
    note.type = "text";
    note.className = "cart-note";
    note.placeholder = "備註(例:不要香菜)";
    note.value = line.note;
    note.maxLength = 200;
    note.addEventListener("input", () => { line.note = note.value; });

    li.append(name, stepper, subtotal, note);
    return li;
  }));

  cartTotal.textContent = money(cartTotalAmount());
  submitButton.disabled = cart.length === 0 || selectedTableId === null;
}

function formatTime(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  return d.toLocaleString("zh-TW", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function renderDeliveryInfo(container, order) {
  container.replaceChildren();
  container.hidden = !order.is_delivery;
  if (!order.is_delivery) return;

  const rows = [
    ["電話", order.customer_phone],
    ["地址", order.delivery_address],
    ["送達", order.scheduled_at ? formatTime(order.scheduled_at) : "越快越好"],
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
    container.append(row);
  }
}

function showConfirmation(order) {
  confirmOrderId.textContent = `#${order.id}`;
  confirmTable.textContent = order.table_name || "—";
  confirmTime.textContent = formatTime(order.created_at);
  confirmTotal.textContent = money(order.total);
  renderDeliveryInfo(confirmDelivery, order);

  confirmItems.replaceChildren(...order.items.map((item) => {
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

  orderingView.hidden = true;
  confirmation.hidden = false;
  window.scrollTo({ top: 0 });
}

newOrderButton.addEventListener("click", () => {
  confirmation.hidden = true;
  orderingView.hidden = false;
  // 桌號不保留 — 下一單通常是別桌,沿用舊桌號比重選一次更容易出錯
  selectedTableId = null;
  clearDeliveryFields();
  renderTables();
  renderDeliveryPanel();
  renderCart();
  window.scrollTo({ top: 0 });
});

submitButton.addEventListener("click", async () => {
  if (selectedTableId === null) {
    showToast("請先選桌號");
    return;
  }
  const delivery = isDeliverySelected();
  if (delivery) {
    if (!customerPhone.value.trim()) {
      showToast("外送訂單請填訂購人電話");
      customerPhone.focus();
      return;
    }
    if (!deliveryAddress.value.trim()) {
      showToast("外送訂單請填送達地址");
      deliveryAddress.focus();
      return;
    }
  }

  submitButton.disabled = true;
  try {
    const order = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        table_id: selectedTableId,
        ...(delivery
          ? {
              customer_phone: customerPhone.value.trim(),
              delivery_address: deliveryAddress.value.trim(),
              // datetime-local 是本地時間,轉成帶時區的 ISO 讓後端正確換算
              scheduled_at: scheduledAt.value
                ? new Date(scheduledAt.value).toISOString()
                : null,
            }
          : {}),
        items: cart.map((l) => ({
          ...(l.isCustom
            ? { custom_name: l.name, custom_price: l.price }
            : { menu_item_id: l.menu_item_id }),
          quantity: l.quantity,
          note: l.note.trim() || null,
        })),
      }),
    });
    cart = [];
    clearDeliveryFields();
    renderMenu();
    renderCart();
    showConfirmation(order);
  } catch (err) {
    showToast(err.message);
    renderCart();  // 失敗時把按鈕狀態放回來
  }
});

async function load() {
  try {
    [tables, categories, items] = await Promise.all([
      api("/api/tables"),
      api("/api/menu/categories"),
      api("/api/menu/items?available_only=true"),
    ]);
    renderTables();
    renderCategoryTabs();
    renderMenu();
    renderCart();
  } catch (err) {
    showToast(err.message);
  }
}

load();
