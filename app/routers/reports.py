import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Order, OrderItem, Payment
from app.schemas import MethodBreakdown, ReportSummary, SalesPoint, TopItem
from app.security import require_admin

# 營收數字只有老闆看得到
router = APIRouter(
    prefix="/api/reports", tags=["reports"], dependencies=[Depends(require_admin)]
)

# 資料庫存 UTC,但「今天營業額」要照店裡的時區切日。
# 跨時區部署時用 REPORT_TIMEZONE 覆蓋。
REPORT_TZ = ZoneInfo(os.environ.get("REPORT_TIMEZONE", "Asia/Taipei"))


def to_local(value: datetime) -> datetime:
    """把資料庫取出的時間換成店裡的當地時間。"""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(REPORT_TZ)


def period_key(moment: datetime, group_by: str) -> str:
    local = to_local(moment)
    return local.strftime("%Y-%m") if group_by == "month" else local.strftime("%Y-%m-%d")


def iter_periods(start: datetime, end: datetime, group_by: str) -> list[str]:
    """產生連續的區間標籤,沒有營業的日子也要有一個 0,圖表才不會跳過。"""
    keys: list[str] = []
    if group_by == "month":
        cursor = start.replace(day=1)
        while cursor <= end:
            keys.append(cursor.strftime("%Y-%m"))
            cursor = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
    else:
        cursor = start
        while cursor.date() <= end.date():
            keys.append(cursor.strftime("%Y-%m-%d"))
            cursor += timedelta(days=1)
    return keys


@router.get("/summary", response_model=ReportSummary)
def sales_summary(
    days: int = Query(default=7, ge=1, le=366, description="往前統計幾天"),
    group_by: str = Query(default="day", pattern="^(day|month)$"),
    top_limit: int = Query(default=5, ge=1, le=20),
    db: Session = Depends(get_db),
):
    """銷售統計。以「實際收到的款項」為準,只算已結帳的訂單。"""
    now_local = datetime.now(REPORT_TZ)
    start_local = (now_local - timedelta(days=days - 1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start_utc = start_local.astimezone(timezone.utc)

    payments = (
        db.query(Payment)
        .options(joinedload(Payment.order).joinedload(Order.items).joinedload(OrderItem.menu_item))
        .filter(Payment.paid_at >= start_utc.replace(tzinfo=None))
        .all()
    )

    revenue_by_period: dict[str, Decimal] = defaultdict(Decimal)
    count_by_period: dict[str, int] = defaultdict(int)
    revenue_by_method: dict[str, Decimal] = defaultdict(Decimal)
    count_by_method: dict[str, int] = defaultdict(int)
    quantity_by_item: dict[int | str, int] = defaultdict(int)
    revenue_by_item: dict[int | str, Decimal] = defaultdict(Decimal)
    item_names: dict[int | str, str] = {}

    total_revenue = Decimal(0)

    for payment in payments:
        key = period_key(payment.paid_at, group_by)
        revenue_by_period[key] += payment.amount
        count_by_period[key] += 1
        revenue_by_method[payment.method.value] += payment.amount
        count_by_method[payment.method.value] += 1
        total_revenue += payment.amount

        # 熱銷品項要看明細,不是看訂單總額。
        # 客製化餐點沒有 menu_item_id,改用名稱當分組鍵,免得全部併成一筆。
        if payment.order is not None:
            for item in payment.order.items:
                if item.menu_item_id is None:
                    key = f"custom:{item.custom_name or '客製化餐點'}"
                    item_names[key] = item.custom_name or "客製化餐點"
                else:
                    key = item.menu_item_id
                    if item.menu_item is not None:
                        item_names[key] = item.menu_item.name
                quantity_by_item[key] += item.quantity
                revenue_by_item[key] += item.unit_price * item.quantity

    series = [
        SalesPoint(
            period=key,
            order_count=count_by_period.get(key, 0),
            revenue=revenue_by_period.get(key, Decimal(0)),
        )
        for key in iter_periods(start_local, now_local, group_by)
    ]

    top_items = sorted(
        (
            TopItem(
                menu_item_id=item_id if isinstance(item_id, int) else None,
                name=item_names.get(item_id, "(已刪除品項)"),
                quantity=quantity,
                revenue=revenue_by_item[item_id],
            )
            for item_id, quantity in quantity_by_item.items()
        ),
        key=lambda t: (t.quantity, t.revenue),
        reverse=True,
    )[:top_limit]

    order_count = len(payments)
    return ReportSummary(
        range_start=start_local.strftime("%Y-%m-%d"),
        range_end=now_local.strftime("%Y-%m-%d"),
        order_count=order_count,
        revenue=total_revenue,
        average_order=(total_revenue / order_count) if order_count else Decimal(0),
        by_method=[
            MethodBreakdown(
                method=method,
                order_count=count_by_method[method],
                revenue=revenue_by_method[method],
            )
            for method in sorted(revenue_by_method)
        ],
        series=series,
        top_items=top_items,
    )
