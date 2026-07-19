import logging
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from app import models  # noqa: F401  # 讓 Base.metadata 認得所有資料表
from app.database import Base, SessionLocal, engine
from app.realtime import manager
from app.routers import auth, kitchen, menu, orders, reports
from app.security import can_access, get_optional_user, hash_password

logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)

BASE_DIR = Path(__file__).resolve().parent

DEFAULT_TABLE_COUNT = 10

# 正式環境務必用環境變數設一組固定的 SECRET_KEY,否則每次重啟都會把所有人登出。
DEV_SECRET_KEY = "dev-only-insecure-key-change-in-production"
SECRET_KEY = os.environ.get("SECRET_KEY", DEV_SECRET_KEY)
if SECRET_KEY == DEV_SECRET_KEY:
    logger.warning("SECRET_KEY 未設定,正在使用開發用金鑰 —— 請勿用於正式環境")


def seed_tables() -> None:
    """第一次啟動時建立預設桌號,讓點餐頁有東西可選。已有資料就不動。"""
    with SessionLocal() as db:
        if db.query(models.Table).count() > 0:
            return
        db.add_all(
            [models.Table(name=f"{n} 桌") for n in range(1, DEFAULT_TABLE_COUNT + 1)]
            + [
                models.Table(name="外帶", is_takeout=True),
                models.Table(name="外送", is_delivery=True),
            ]
        )
        db.commit()


def seed_admin() -> None:
    """沒有任何帳號時建立第一個管理員,否則沒人能登入。

    密碼取自 ADMIN_PASSWORD;沒設就隨機產生一組印在啟動日誌裡。
    刻意不寫死預設密碼 —— 那等於系統上線就帶著一組公開的後門。
    """
    with SessionLocal() as db:
        if db.query(models.User).count() > 0:
            return
        password = os.environ.get("ADMIN_PASSWORD") or secrets.token_urlsafe(12)
        db.add(
            models.User(
                name="店長",
                username="admin",
                password_hash=hash_password(password),
                role=models.UserRole.admin,
            )
        )
        db.commit()
        if os.environ.get("ADMIN_PASSWORD"):
            logger.warning("已建立初始管理員帳號 admin(密碼取自 ADMIN_PASSWORD)")
        else:
            logger.warning(
                "已建立初始管理員帳號 —— 帳號:admin 密碼:%s(請盡快更改)", password
            )


seed_tables()
seed_admin()

# 全站導覽。role 決定哪些角色看得到,實際過濾在 nav_for() 做。
NAV_GROUPS = [
    {
        "label": "外場",
        "items": [
            {"label": "點餐", "path": "/order", "role": "staff", "ready": True},
            {"label": "廚房", "path": "/kitchen", "role": "staff", "ready": True},
            {"label": "結帳", "path": "/checkout", "role": "staff", "ready": True},
            {"label": "訂單", "path": "/orders", "role": "staff", "ready": True},
        ],
    },
    {
        "label": "後台",
        "items": [
            {"label": "菜單管理", "path": "/admin/menu", "role": "admin", "ready": True},
            {"label": "報表", "path": "/admin/reports", "role": "admin", "ready": True},
        ],
    },
]


def nav_for(user) -> list[dict]:
    """只留下這位使用者有權限進入的項目,整組都沒權限就不顯示該分組。"""
    groups = []
    for group in NAV_GROUPS:
        items = [i for i in group["items"] if can_access(user, i["role"])]
        if items:
            groups.append({"label": group["label"], "items": items})
    return groups


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 同步 endpoint 在 threadpool 執行,推播時要靠這個迴圈參照排程回來
    manager.bind_loop()
    yield


app = FastAPI(title="餐廳點餐系統", lifespan=lifespan)

app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    same_site="lax",
    https_only=os.environ.get("SESSION_HTTPS_ONLY", "").lower() == "true",
)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

app.include_router(orders.router)
app.include_router(orders.tables_router)
app.include_router(kitchen.router)
app.include_router(menu.router)
app.include_router(reports.router)
app.include_router(auth.router)


def render(request: Request, template: str, user, **context):
    """所有頁面共用:帶入依角色過濾後的導覽與目前登入者。"""
    return templates.TemplateResponse(
        request,
        template,
        {"nav_groups": nav_for(user), "current_user": user, **context},
    )


def login_redirect(request: Request) -> RedirectResponse:
    return RedirectResponse(url=f"/login?next={request.url.path}", status_code=303)


@app.get("/healthz")
def health_check():
    return {"status": "ok"}


@app.get("/login")
def login_page(request: Request, error: int = 0, next: str = "/", user=Depends(get_optional_user)):
    if user is not None:
        return RedirectResponse(url="/", status_code=303)
    return render(
        request, "login.html", None, error=bool(error), next_path=auth.safe_next(next)
    )


@app.get("/")
def home_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    return render(request, "home.html", user)


@app.get("/order")
def order_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    return render(request, "order.html", user)


@app.get("/kitchen")
def kitchen_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    return render(request, "kitchen.html", user)


@app.get("/checkout")
def checkout_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    return render(request, "checkout.html", user)


@app.get("/orders")
def orders_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    return render(request, "orders.html", user)


@app.get("/admin/menu")
def menu_admin_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    if not can_access(user, "admin"):
        return render(request, "forbidden.html", user)
    return render(request, "menu_admin.html", user)


@app.get("/admin/reports")
def reports_page(request: Request, user=Depends(get_optional_user)):
    if user is None:
        return login_redirect(request)
    if not can_access(user, "admin"):
        return render(request, "forbidden.html", user)
    return render(request, "reports.html", user)
