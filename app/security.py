"""密碼雜湊與登入狀態判定。

密碼用標準函式庫的 PBKDF2-HMAC-SHA256,不額外引入 bcrypt/passlib。
登入狀態放在簽章過的 session cookie(Starlette SessionMiddleware)。
"""

import hashlib
import hmac
import secrets

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserRole

PBKDF2_ITERATIONS = 240_000
SESSION_USER_KEY = "user_id"


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt), PBKDF2_ITERATIONS
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        )
    except (ValueError, AttributeError):
        return False
    # 比對用 compare_digest,避免以耗時差異推敲密碼
    return hmac.compare_digest(digest.hex(), expected)


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    """取得目前登入者,沒登入回 None。給導覽列這種「有就顯示」的地方用。"""
    user_id = request.session.get(SESSION_USER_KEY)
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None:
        # 帳號被刪掉了,順手把失效的 session 清掉
        request.session.pop(SESSION_USER_KEY, None)
    return user


def require_user(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="請先登入"
        )
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    if user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="需要管理員權限"
        )
    return user


def can_access(user: User | None, required_role: str) -> bool:
    """導覽列用的權限判斷。管理員看得到店員的所有頁面。"""
    if user is None:
        return False
    if required_role == "admin":
        return user.role == UserRole.admin
    return True
