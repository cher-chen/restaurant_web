const API = "/api/menu";

const categoryForm = document.getElementById("category-form");
const categoryName = document.getElementById("category-name");
const categoryList = document.getElementById("category-list");
const itemForm = document.getElementById("item-form");
const itemName = document.getElementById("item-name");
const itemPrice = document.getElementById("item-price");
const itemCategory = document.getElementById("item-category");
const itemTableBody = document.querySelector("#item-table tbody");
const itemTable = document.getElementById("item-table");
const itemEmpty = document.getElementById("item-empty");
const toast = document.getElementById("toast");

let categories = [];
let items = [];
let editingId = null;  // 目前展開成編輯狀態的品項 id

async function api(path, options = {}) {
  const res = await fetch(API + path, {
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

function renderCategories() {
  categoryList.replaceChildren(...categories.map((c) => {
    const li = document.createElement("li");
    li.append(c.name);
    const del = document.createElement("button");
    del.type = "button";
    del.className = "link danger";
    del.textContent = "×";
    del.title = `刪除分類「${c.name}」`;
    del.addEventListener("click", () => deleteCategory(c));
    li.append(del);
    return li;
  }));

  itemCategory.replaceChildren(...categories.map((c) => {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.name;
    return opt;
  }));
}

function actionButton(label, { danger = false, onClick }) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = danger ? "link danger" : "link";
  button.textContent = label;
  button.addEventListener("click", onClick);
  return button;
}

function cell(text) {
  const td = document.createElement("td");
  td.textContent = text;
  return td;
}

function readonlyRow(item) {
  const tr = document.createElement("tr");
  if (!item.is_available) tr.className = "unavailable";

  const category = categories.find((c) => c.id === item.category_id);
  tr.append(
    cell(item.name),
    cell(`$${Number(item.price).toFixed(0)}`),
    cell(category ? category.name : "—"),
    cell(item.is_available ? "上架中" : "已下架"),
  );

  const actions = document.createElement("td");
  actions.className = "actions";
  actions.append(
    actionButton("編輯", { onClick: () => { editingId = item.id; renderItems(); } }),
    actionButton(item.is_available ? "下架" : "上架", { onClick: () => toggleItem(item) }),
    actionButton("刪除", { danger: true, onClick: () => deleteItem(item) }),
  );
  tr.append(actions);

  return tr;
}

function editRow(item) {
  const tr = document.createElement("tr");
  tr.className = "editing";

  const nameInput = document.createElement("input");
  nameInput.type = "text";
  nameInput.value = item.name;
  nameInput.required = true;

  const priceInput = document.createElement("input");
  priceInput.type = "number";
  priceInput.min = "0";
  priceInput.step = "1";
  priceInput.value = Number(item.price).toFixed(0);

  const categorySelect = document.createElement("select");
  categorySelect.replaceChildren(...categories.map((c) => {
    const opt = document.createElement("option");
    opt.value = c.id;
    opt.textContent = c.name;
    opt.selected = c.id === item.category_id;
    return opt;
  }));

  for (const control of [nameInput, priceInput, categorySelect]) {
    const td = document.createElement("td");
    td.append(control);
    tr.append(td);
  }
  tr.append(cell(item.is_available ? "上架中" : "已下架"));

  const save = async () => {
    const name = nameInput.value.trim();
    if (!name) {
      showToast("品項名稱不可空白");
      return;
    }
    await saveItem(item, {
      name,
      price: priceInput.value,
      category_id: Number(categorySelect.value),
    });
  };

  const cancel = () => { editingId = null; renderItems(); };

  // 手機上沒有明顯的送出鍵,補上 Enter 儲存 / Esc 取消
  for (const control of [nameInput, priceInput]) {
    control.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); save(); }
      if (e.key === "Escape") { e.preventDefault(); cancel(); }
    });
  }

  const actions = document.createElement("td");
  actions.className = "actions";
  actions.append(
    actionButton("儲存", { onClick: save }),
    actionButton("取消", { onClick: cancel }),
  );
  tr.append(actions);

  return tr;
}

function renderItems() {
  itemTable.hidden = items.length === 0;
  itemEmpty.hidden = items.length > 0;

  itemTableBody.replaceChildren(
    ...items.map((item) => (item.id === editingId ? editRow(item) : readonlyRow(item))),
  );
}

async function load() {
  try {
    [categories, items] = await Promise.all([api("/categories"), api("/items")]);
    renderCategories();
    renderItems();
  } catch (err) {
    showToast(err.message);
  }
}

categoryForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/categories", { method: "POST", body: JSON.stringify({ name: categoryName.value.trim() }) });
    categoryName.value = "";
    await load();
    showToast("已新增分類");
  } catch (err) {
    showToast(err.message);
  }
});

async function deleteCategory(category) {
  if (!confirm(`確定要刪除分類「${category.name}」?`)) return;
  try {
    await api(`/categories/${category.id}`, { method: "DELETE" });
    await load();
    showToast("已刪除分類");
  } catch (err) {
    showToast(err.message);
  }
}

itemForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!itemCategory.value) {
    showToast("請先新增一個分類");
    return;
  }
  try {
    await api("/items", {
      method: "POST",
      body: JSON.stringify({
        name: itemName.value.trim(),
        price: itemPrice.value,
        category_id: Number(itemCategory.value),
      }),
    });
    itemName.value = "";
    itemPrice.value = "";
    await load();
    showToast("已新增品項");
  } catch (err) {
    showToast(err.message);
  }
});

async function saveItem(item, changes) {
  try {
    await api(`/items/${item.id}`, { method: "PATCH", body: JSON.stringify(changes) });
    editingId = null;
    await load();
    showToast("已儲存");
  } catch (err) {
    showToast(err.message);
  }
}

async function deleteItem(item) {
  if (!confirm(`確定要刪除「${item.name}」?若只是暫時不供應,請改用「下架」。`)) return;
  try {
    await api(`/items/${item.id}`, { method: "DELETE" });
    await load();
    showToast("已刪除品項");
  } catch (err) {
    showToast(err.message);
  }
}

async function toggleItem(item) {
  try {
    await api(`/items/${item.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_available: !item.is_available }),
    });
    await load();
    showToast(item.is_available ? "已下架" : "已上架");
  } catch (err) {
    showToast(err.message);
  }
}

load();
