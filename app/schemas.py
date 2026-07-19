from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models import OrderStatus, PaymentMethod


class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=50)


class CategoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class MenuItemCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    category_id: int
    is_available: bool = True


class MenuItemUpdate(BaseModel):
    """所有欄位皆可選,只更新有給的欄位。"""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    price: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    category_id: int | None = None
    is_available: bool | None = None


class MenuItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    price: Decimal
    category_id: int | None
    is_available: bool


class TableRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    is_takeout: bool
    is_delivery: bool = False


class OrderItemCreate(BaseModel):
    """菜單品項傳 menu_item_id;客製化餐點傳 custom_name + custom_price。"""

    menu_item_id: int | None = None
    custom_name: str | None = Field(default=None, min_length=1, max_length=100)
    custom_price: Decimal | None = Field(
        default=None, ge=0, max_digits=10, decimal_places=2
    )
    quantity: int = Field(ge=1, le=99)
    note: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def check_exactly_one_source(self):
        is_menu_item = self.menu_item_id is not None
        is_custom = self.custom_name is not None and self.custom_price is not None

        if is_menu_item and (self.custom_name is not None or self.custom_price is not None):
            raise ValueError("菜單品項與客製化餐點只能擇一")
        if not is_menu_item and not is_custom:
            raise ValueError("請提供 menu_item_id,或 custom_name 與 custom_price")
        return self


class OrderCreate(BaseModel):
    table_id: int
    items: list[OrderItemCreate] = Field(min_length=1)

    # 外送訂單專用。是否必填由後端依桌號是否為「外送」判定,
    # 因為前端可能被繞過,不能只靠瀏覽器的 required。
    customer_phone: str | None = Field(default=None, max_length=30)
    delivery_address: str | None = Field(default=None, max_length=200)
    scheduled_at: datetime | None = None


class OrderItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    menu_item_id: int | None
    menu_item_name: str
    is_custom: bool = False
    quantity: int
    unit_price: Decimal
    note: str | None


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class PaymentCreate(BaseModel):
    method: PaymentMethod


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    amount: Decimal
    method: PaymentMethod
    paid_at: datetime | None


# --- 報表 ---


class SalesPoint(BaseModel):
    """一個時間區間(日或月)的銷售數字。"""

    period: str          # "2026-07-18" 或 "2026-07"
    order_count: int
    revenue: Decimal


class TopItem(BaseModel):
    menu_item_id: int | None  # 客製化餐點沒有對應的菜單品項
    name: str
    quantity: int
    revenue: Decimal


class MethodBreakdown(BaseModel):
    method: PaymentMethod
    order_count: int
    revenue: Decimal


class ReportSummary(BaseModel):
    range_start: str
    range_end: str
    order_count: int
    revenue: Decimal
    average_order: Decimal
    by_method: list[MethodBreakdown]
    series: list[SalesPoint]
    top_items: list[TopItem]


class OrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_id: int | None
    table_name: str | None
    is_delivery: bool = False
    customer_phone: str | None = None
    delivery_address: str | None = None
    scheduled_at: datetime | None = None
    status: OrderStatus          # 出餐狀態
    is_paid: bool = False        # 付款狀態(獨立於出餐狀態)
    created_at: datetime | None
    created_by_name: str | None = None
    payment_method: PaymentMethod | None = None
    paid_at: datetime | None = None
    items: list[OrderItemRead]
    total: Decimal
