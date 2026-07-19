import enum

from sqlalchemy import Boolean, Column, DateTime, Enum, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import relationship

from app.database import Base


class UserRole(str, enum.Enum):
    staff = "staff"
    admin = "admin"


class OrderStatus(str, enum.Enum):
    """出餐狀態。付款與否是另一個獨立維度,由有沒有 Payment 紀錄決定,
    不放進這裡 —— 否則先付款的訂單會從廚房看板上消失。"""

    pending = "pending"
    in_kitchen = "in_kitchen"
    completed = "completed"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    username = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.staff)


class Category(Base):
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)

    menu_items = relationship("MenuItem", back_populates="category")


class MenuItem(Base):
    __tablename__ = "menu_items"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    price = Column(Numeric(10, 2), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"))
    is_available = Column(Boolean, default=True)

    category = relationship("Category", back_populates="menu_items")


class Table(Base):
    __tablename__ = "tables"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)  # e.g. "桌 3"、"外帶"、"外送"
    is_takeout = Column(Boolean, default=False)
    is_delivery = Column(Boolean, default=False)


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True)
    table_id = Column(Integer, ForeignKey("tables.id"))
    status = Column(Enum(OrderStatus), nullable=False, default=OrderStatus.pending)
    created_by_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    # 電話外送訂單專用,內用/外帶時為空
    customer_phone = Column(String, nullable=True)
    delivery_address = Column(String, nullable=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=True)  # 期望送達時間

    table = relationship("Table")
    created_by = relationship("User")
    items = relationship("OrderItem", back_populates="order")
    payment = relationship("Payment", back_populates="order", uselist=False)


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    # 客製化餐點沒有對應的菜單品項,改用 custom_name 記名稱
    menu_item_id = Column(Integer, ForeignKey("menu_items.id"), nullable=True)
    custom_name = Column(String, nullable=True)
    quantity = Column(Integer, nullable=False, default=1)
    unit_price = Column(Numeric(10, 2), nullable=False)
    note = Column(String, nullable=True)

    order = relationship("Order", back_populates="items")
    menu_item = relationship("MenuItem")


class PaymentMethod(str, enum.Enum):
    cash = "cash"
    card = "card"


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True)
    order_id = Column(Integer, ForeignKey("orders.id"), unique=True, nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    method = Column(Enum(PaymentMethod), nullable=False)
    paid_at = Column(DateTime(timezone=True), server_default=func.now())

    order = relationship("Order", back_populates="payment")
