# 系統架構 — 餐廳點餐系統

## 使用情境

店員透過手機瀏覽器幫客人點餐;訂單即時送到廚房出單畫面;結帳時計算金額並記錄付款方式;老闆可透過管理後台維護菜單、查看銷售報表。

## 技術選型

| 項目 | 選擇 | 理由 |
|---|---|---|
| 後端框架 | FastAPI | 原生支援 async + WebSocket(廚房畫面即時推播新訂單),自動產生 API 文件 |
| 前端 | Jinja2 樣板 + 原生 JS(fetch/WebSocket) + 響應式 CSS | 不需要額外前端建置工具鏈,店員/廚房/後台都是手機或平板瀏覽器直接開網頁 |
| ORM / 資料庫 | SQLAlchemy + PostgreSQL | Render 提供 managed Postgres,免自行維運 |
| 即時出單 | WebSocket(FastAPI 內建) | 店員送出訂單後,廚房畫面立即顯示新單,不用輪詢 |
| 報表圖表 | 後端 SQL/pandas 聚合 + 前端 Chart.js | 輕量,不需額外 BI 工具 |
| 部署 | Render:1 個 Web Service(FastAPI) + 1 個 Managed PostgreSQL | 連接 GitHub repo,push 到指定分支自動部署 |

## 系統角色與頁面

1. **店員點餐頁**(手機瀏覽器):選桌號/外帶 → 選菜單品項 → 送出訂單
2. **廚房出單畫面**(平板/螢幕):即時顯示新訂單,可標記「已完成」
3. **結帳頁**:計算訂單總金額、記錄付款方式(現金/信用卡)、標記已結帳
4. **菜單管理後台**:登入後可新增/下架品項、改價錢、分類管理
5. **報表頁**:日/月銷量統計、圖表視覺化

## 資料庫結構(初版)

- `users`:店員/管理員帳號,含角色(staff/admin)
- `categories`:菜單分類
- `menu_items`:品項名稱、價格、分類、是否上架
- `tables`:桌號,含「外帶」虛擬桌號
- `orders`:訂單,含桌號、狀態(pending/in_kitchen/completed/paid)、建立時間、建立店員
- `order_items`:訂單明細,含品項、數量、單價、備註
- `payments`:付款紀錄,含訂單、金額、付款方式、時間

## 專案目錄結構

```
restaurant_web/
├── app/
│   ├── main.py            # FastAPI app 進入點
│   ├── database.py        # SQLAlchemy engine/session 設定
│   ├── models.py          # ORM 資料表定義
│   ├── schemas.py          # Pydantic request/response models
│   ├── routers/
│   │   ├── orders.py      # 店員點餐 API
│   │   ├── kitchen.py     # 廚房出單 API + WebSocket
│   │   ├── menu.py        # 菜單管理 API
│   │   ├── reports.py     # 報表統計 API
│   │   └── auth.py        # 店員登入
│   ├── templates/         # Jinja2 HTML 頁面
│   └── static/             # CSS / JS
├── requirements.txt
├── render.yaml             # Render 部署設定
└── README.md
```

## 部署流程(Render)

1. Render 建立一個 Web Service,連接此 GitHub repo,指定分支
2. Render 建立一個 Managed PostgreSQL,取得連線字串設為 `DATABASE_URL` 環境變數
3. 每次 push 到指定分支,Render 自動重新部署

## 後續開發順序建議

1. 資料庫模型與基本 CRUD(菜單管理)
2. 店員點餐頁 + 建立訂單 API
3. 廚房出單畫面 + WebSocket 即時推播
4. 結帳頁與付款紀錄
5. 報表頁與圖表
6. 店員登入與權限
