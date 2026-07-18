from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.security import SESSION_USER_KEY, get_optional_user, verify_password

router = APIRouter(tags=["auth"])


def safe_next(path: str) -> str:
    """只允許站內的相對路徑,擋掉被導去外部網站的開放轉址。"""
    if not path.startswith("/") or path.startswith("//"):
        return "/"
    return path


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    next_path: str = Form(default="/"),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == username).first()
    if user is None or not verify_password(password, user.password_hash):
        # 不分別提示「帳號不存在」與「密碼錯誤」,免得被拿來探測有哪些帳號
        return RedirectResponse(
            url=f"/login?error=1&next={safe_next(next_path)}", status_code=303
        )

    # 登入後換一組 session,避免 session fixation
    request.session.clear()
    request.session[SESSION_USER_KEY] = user.id
    return RedirectResponse(url=safe_next(next_path), status_code=303)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/login", status_code=303)


@router.get("/api/me")
def read_me(user: User | None = Depends(get_optional_user)):
    if user is None:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "id": user.id,
        "name": user.name,
        "username": user.username,
        "role": user.role.value,
    }
