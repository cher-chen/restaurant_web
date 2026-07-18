from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Order, OrderItem, OrderStatus
from app.realtime import manager
from app.routers.orders import serialize_order
from app.schemas import OrderRead, OrderStatusUpdate
from app.security import SESSION_USER_KEY, require_user

# 驗證掛在各個 HTTP 端點上,不放 router 層級 —— router 層級的依賴也會套到
# WebSocket 路由,但 require_user 需要 Request,在 WebSocket 場景解析不出來。
# WebSocket 的驗證在 kitchen_ws() 內自己做。
router = APIRouter(prefix="/api/kitchen", tags=["kitchen"])
login_required = Depends(require_user)

# 廚房畫面上會看到的狀態:還沒做的和製作中的
ACTIVE_STATUSES = (OrderStatus.pending, OrderStatus.in_kitchen)

# 廚房只能在出餐流程內改狀態。paid 一律要走結帳 API,
# 否則會出現「已結帳卻沒有收款紀錄」的訂單,報表跟收銀就對不起來。
KITCHEN_SETTABLE_STATUSES = (
    OrderStatus.pending,
    OrderStatus.in_kitchen,
    OrderStatus.completed,
)


@router.get("/orders", response_model=list[OrderRead], dependencies=[login_required])
def list_kitchen_orders(db: Session = Depends(get_db)):
    """出單清單,先進先出,舊單排前面。"""
    orders = (
        db.query(Order)
        .options(
            joinedload(Order.items).joinedload(OrderItem.menu_item),
            joinedload(Order.table),
        )
        .filter(Order.status.in_(ACTIVE_STATUSES))
        .order_by(Order.id)
        .all()
    )
    return [serialize_order(o) for o in orders]


@router.patch(
    "/orders/{order_id}/status", response_model=OrderRead, dependencies=[login_required]
)
def update_order_status(
    order_id: int, payload: OrderStatusUpdate, db: Session = Depends(get_db)
):
    order = db.get(Order, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="訂單不存在")
    if order.status == OrderStatus.paid:
        raise HTTPException(status_code=409, detail="已結帳的訂單不能改狀態")
    if payload.status not in KITCHEN_SETTABLE_STATUSES:
        raise HTTPException(status_code=400, detail="結帳請走結帳頁,廚房不能直接標記已結帳")

    order.status = payload.status
    db.commit()
    db.refresh(order)

    result = serialize_order(order)
    # 讓其他廚房畫面同步移除/更新這張單
    manager.broadcast_threadsafe({
        "type": "order_updated",
        "order": result.model_dump(mode="json"),
    })
    return result


@router.websocket("/ws")
async def kitchen_ws(websocket: WebSocket):
    # WebSocket 走不到上面 router 的 HTTP 依賴,這裡自己驗一次 session,
    # 否則未登入者仍能連上來收所有訂單內容。
    if websocket.session.get(SESSION_USER_KEY) is None:
        await websocket.close(code=1008)
        return

    await manager.connect(websocket)
    try:
        while True:
            # 廚房端不會主動送訊息,這裡只是把連線掛住等斷線
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
