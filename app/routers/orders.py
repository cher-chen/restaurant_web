from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import MenuItem, Order, OrderItem, OrderStatus, Payment, Table, User
from app.realtime import manager
from app.schemas import (
    OrderCreate,
    OrderItemRead,
    OrderRead,
    PaymentCreate,
    PaymentRead,
    TableRead,
)
from app.security import require_user

router = APIRouter(
    prefix="/api/orders", tags=["orders"], dependencies=[Depends(require_user)]
)
tables_router = APIRouter(
    prefix="/api/tables", tags=["tables"], dependencies=[Depends(require_user)]
)


def as_utc(value: datetime | None) -> datetime | None:
    """SQLite 的 func.now() 存的是 UTC 但不帶時區,序列化出去就成了沒有位移的
    ISO 字串,瀏覽器會誤當本地時間解讀。這裡補上 UTC 標記讓前端能正確換算。
    (Postgres 的 timestamptz 本來就帶時區,會直接跳過。)
    """
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=timezone.utc)


def to_naive_utc(value: datetime | None) -> datetime | None:
    """前端送來的時間帶時區,轉成 naive UTC 存入,與 created_at 的存法一致。"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value
    return value.astimezone(timezone.utc).replace(tzinfo=None)


def display_name(item: OrderItem) -> str:
    """明細顯示名稱:客製化餐點用自訂名稱,菜單品項用品項名稱。"""
    if item.menu_item_id is None:
        return item.custom_name or "客製化餐點"
    return item.menu_item.name if item.menu_item else "(已刪除品項)"


def serialize_order(order: Order) -> OrderRead:
    """把 ORM 物件攤平成回應格式,順便算總金額。"""
    items = [
        OrderItemRead(
            id=item.id,
            menu_item_id=item.menu_item_id,
            menu_item_name=display_name(item),
            is_custom=item.menu_item_id is None,
            quantity=item.quantity,
            unit_price=item.unit_price,
            note=item.note,
        )
        for item in order.items
    ]
    return OrderRead(
        id=order.id,
        table_id=order.table_id,
        table_name=order.table.name if order.table else None,
        is_delivery=bool(order.table and order.table.is_delivery),
        customer_phone=order.customer_phone,
        delivery_address=order.delivery_address,
        scheduled_at=as_utc(order.scheduled_at),
        status=order.status,
        is_paid=order.payment is not None,
        created_at=as_utc(order.created_at),
        created_by_name=order.created_by.name if order.created_by else None,
        payment_method=order.payment.method if order.payment else None,
        paid_at=as_utc(order.payment.paid_at) if order.payment else None,
        items=items,
        total=sum((i.unit_price * i.quantity for i in items), Decimal(0)),
    )


@tables_router.get("", response_model=list[TableRead])
def list_tables(db: Session = Depends(get_db)):
    return db.query(Table).order_by(Table.is_takeout, Table.id).all()


@router.get("", response_model=list[OrderRead])
def list_orders(
    status_filter: OrderStatus | None = None,
    is_paid: bool | None = Query(default=None, description="依付款狀態篩選"),
    limit: int | None = Query(default=None, ge=1, le=200, description="不指定就回傳全部"),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Order).options(
        joinedload(Order.items).joinedload(OrderItem.menu_item),
        joinedload(Order.table),
        joinedload(Order.created_by),
        joinedload(Order.payment),
    )
    if status_filter is not None:
        query = query.filter(Order.status == status_filter)
    if is_paid is not None:
        has_payment = Order.payment.has()
        query = query.filter(has_payment if is_paid else ~has_payment)

    query = query.order_by(Order.id.desc())
    if limit is not None:
        query = query.offset(offset).limit(limit)

    return [serialize_order(o) for o in query.all()]


@router.get("/{order_id}", response_model=OrderRead)
def get_order(order_id: int, db: Session = Depends(get_db)):
    order = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.menu_item),
            joinedload(Order.table),
            joinedload(Order.created_by),
            joinedload(Order.payment),
        )
        .filter(Order.id == order_id)
        .first()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="訂單不存在")
    return serialize_order(order)


@router.post("/{order_id}/payment", response_model=PaymentRead, status_code=status.HTTP_201_CREATED)
def pay_order(order_id: int, payload: PaymentCreate, db: Session = Depends(get_db)):
    """結帳:建立付款紀錄。金額由後端依明細計算,不接受前端傳入。

    付款與出餐是獨立的兩件事,任何出餐狀態都可以結帳 ——
    店裡有時先收款後取餐,有時取餐時才收,外送則是送達才收。
    因此這裡不改動 order.status,廚房該做的菜照樣留在看板上。
    """
    order = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.menu_item),
            joinedload(Order.table),
            joinedload(Order.payment),
        )
        .filter(Order.id == order_id)
        .first()
    )
    if order is None:
        raise HTTPException(status_code=404, detail="訂單不存在")
    if order.payment is not None:
        raise HTTPException(status_code=409, detail="此訂單已經結帳")

    amount = serialize_order(order).total
    payment = Payment(order_id=order.id, amount=amount, method=payload.method)
    db.add(payment)
    db.commit()
    db.refresh(payment)

    manager.broadcast_threadsafe({
        "type": "order_updated",
        "order": serialize_order(order).model_dump(mode="json"),
    })
    return payment


@router.post("", response_model=OrderRead, status_code=status.HTTP_201_CREATED)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_user),
):
    table = db.get(Table, payload.table_id)
    if table is None:
        raise HTTPException(status_code=400, detail="桌號不存在")

    if table.is_delivery:
        if not (payload.customer_phone or "").strip():
            raise HTTPException(status_code=400, detail="外送訂單需要訂購人電話")
        if not (payload.delivery_address or "").strip():
            raise HTTPException(status_code=400, detail="外送訂單需要送達地址")
    elif payload.customer_phone or payload.delivery_address or payload.scheduled_at:
        # 內用/外帶卻帶著外送資料,多半是前端出錯,擋下來免得留下矛盾的紀錄
        raise HTTPException(status_code=400, detail="只有外送訂單能填寫外送資訊")

    menu_item_ids = {i.menu_item_id for i in payload.items if i.menu_item_id is not None}
    menu_items = {
        m.id: m for m in db.query(MenuItem).filter(MenuItem.id.in_(menu_item_ids))
    }

    order = Order(
        table_id=payload.table_id,
        status=OrderStatus.pending,
        created_by_id=current_user.id,
        customer_phone=(payload.customer_phone or "").strip() or None,
        delivery_address=(payload.delivery_address or "").strip() or None,
        scheduled_at=to_naive_utc(payload.scheduled_at),
    )
    for line in payload.items:
        if line.menu_item_id is None:
            # 客製化餐點:名稱與金額都由店員當場輸入,沒有對應的菜單品項
            order.items.append(
                OrderItem(
                    menu_item_id=None,
                    custom_name=line.custom_name.strip(),
                    quantity=line.quantity,
                    unit_price=line.custom_price,
                    note=line.note,
                )
            )
            continue

        menu_item = menu_items.get(line.menu_item_id)
        if menu_item is None:
            raise HTTPException(status_code=400, detail=f"品項 {line.menu_item_id} 不存在")
        if not menu_item.is_available:
            raise HTTPException(status_code=409, detail=f"「{menu_item.name}」已下架")
        order.items.append(
            OrderItem(
                menu_item_id=menu_item.id,
                quantity=line.quantity,
                # 單價當下複製一份,之後改菜單價格不會影響已成立的訂單
                unit_price=menu_item.price,
                note=line.note,
            )
        )

    db.add(order)
    db.commit()
    db.refresh(order)

    result = serialize_order(order)
    # 推播到廚房畫面。廣播失敗不影響訂單成立 —— 訂單已經 commit,
    # 廚房端重新整理仍會從 GET /api/kitchen/orders 拿到這張單。
    manager.broadcast_threadsafe({
        "type": "order_created",
        "order": result.model_dump(mode="json"),
    })
    return result
