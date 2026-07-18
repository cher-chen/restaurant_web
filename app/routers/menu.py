from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Category, MenuItem, OrderItem
from app.schemas import (
    CategoryCreate,
    CategoryRead,
    MenuItemCreate,
    MenuItemRead,
    MenuItemUpdate,
)
from app.security import require_admin, require_user

# 讀取菜單店員也要用(點餐頁),但異動只有管理員可以
router = APIRouter(
    prefix="/api/menu", tags=["menu"], dependencies=[Depends(require_user)]
)
admin_only = Depends(require_admin)


# --- 分類 ---


@router.get("/categories", response_model=list[CategoryRead])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).order_by(Category.id).all()


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[admin_only],
)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db)):
    category = Category(name=payload.name)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category


@router.delete(
    "/categories/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[admin_only],
)
def delete_category(category_id: int, db: Session = Depends(get_db)):
    category = db.get(Category, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="分類不存在")
    if db.query(MenuItem).filter(MenuItem.category_id == category_id).count() > 0:
        raise HTTPException(status_code=409, detail="此分類底下還有品項,無法刪除")
    db.delete(category)
    db.commit()


# --- 品項 ---


@router.get("/items", response_model=list[MenuItemRead])
def list_menu_items(
    category_id: int | None = None,
    available_only: bool = False,
    db: Session = Depends(get_db),
):
    query = db.query(MenuItem)
    if category_id is not None:
        query = query.filter(MenuItem.category_id == category_id)
    if available_only:
        query = query.filter(MenuItem.is_available.is_(True))
    return query.order_by(MenuItem.id).all()


@router.post(
    "/items",
    response_model=MenuItemRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[admin_only],
)
def create_menu_item(payload: MenuItemCreate, db: Session = Depends(get_db)):
    if db.get(Category, payload.category_id) is None:
        raise HTTPException(status_code=400, detail="分類不存在")
    item = MenuItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/items/{item_id}", response_model=MenuItemRead, dependencies=[admin_only])
def update_menu_item(item_id: int, payload: MenuItemUpdate, db: Session = Depends(get_db)):
    item = db.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="品項不存在")

    changes = payload.model_dump(exclude_unset=True)
    if "category_id" in changes and db.get(Category, changes["category_id"]) is None:
        raise HTTPException(status_code=400, detail="分類不存在")

    for field, value in changes.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete(
    "/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[admin_only],
)
def delete_menu_item(item_id: int, db: Session = Depends(get_db)):
    """實際刪除品項。已被訂單引用者不可刪,請改用「下架」以保留歷史訂單。"""
    item = db.get(MenuItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="品項不存在")
    if db.query(OrderItem).filter(OrderItem.menu_item_id == item_id).count() > 0:
        raise HTTPException(status_code=409, detail="此品項已有訂單紀錄,請改用「下架」")
    db.delete(item)
    db.commit()
