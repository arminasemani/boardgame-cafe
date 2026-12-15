import datetime
from typing import List, Dict, Any
from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, Float, Text, UniqueConstraint, Numeric
from sqlalchemy.orm import relationship
from app.core.database import Base

MONEY = Numeric(14, 2, asdecimal=False)


class ProductPrinter(Base):
    __tablename__ = "product_printers"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    printer_id = Column(Integer, ForeignKey("kitchen_printers.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("product_id", "printer_id", name="uq_product_printer"),
    )

    product = relationship("Product", back_populates="printer_links")
    printer = relationship("KitchenPrinter")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    persian_name = Column(String(100), nullable=False, index=True)
    category = Column(String(50), default="Drinks", nullable=False)  # Drinks, Food, Snacks, Other
    price = Column(MONEY, nullable=False, default=0.0)
    is_available = Column(Boolean, default=True, nullable=False)
    has_custom_printers = Column(Boolean, default=False, nullable=False)
    description = Column(String(255), nullable=True)
    image_url = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    order_items = relationship("OrderItem", back_populates="product")
    printer_links = relationship(
        "ProductPrinter",
        back_populates="product",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def printer_ids(self) -> List[int]:
        return [link.printer_id for link in (self.printer_links or []) if link.printer_id is not None]

    @property
    def printers(self) -> List[Dict[str, Any]]:
        result = []
        for link in (self.printer_links or []):
            pr = getattr(link, "printer", None)
            if pr is not None:
                result.append({
                    "id": pr.id,
                    "name": pr.name,
                    "connection_type": pr.connection_type,
                    "is_active": pr.is_active,
                })
        return result


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_id = Column(Integer, ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    table_id = Column(Integer, ForeignKey("cafe_tables.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = Column(Integer, ForeignKey("game_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    staff_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    status = Column(String(30), default="delivered", nullable=False)  # pending, preparing, delivered, cancelled
    payment_status = Column(String(30), default="unpaid", nullable=False)  # unpaid, paid
    total_price = Column(MONEY, default=0.0, nullable=False)
    notes = Column(String(255), nullable=True)
    last_dispatched_kitchen_items = Column(Text, nullable=True)  # JSON snapshot of last kitchen dispatch
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)

    # Relationships
    customer = relationship("Customer", back_populates="orders")
    table = relationship("CafeTable", back_populates="orders")
    session = relationship("GameSession", back_populates="orders")
    staff = relationship("User")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    participant_id = Column(Integer, ForeignKey("session_participants.id", ondelete="SET NULL"), nullable=True, index=True)
    quantity = Column(Integer, default=1, nullable=False)
    unit_price = Column(MONEY, nullable=False)
    price_at_time_of_invoice = Column(MONEY, nullable=True)
    total_price = Column(MONEY, nullable=False)
    is_shared = Column(Boolean, default=False, nullable=False)
    is_paid = Column(Boolean, default=False, nullable=False)
    notes = Column(String(300), nullable=True)
    version = Column(Integer, default=1, nullable=False)

    def __init__(self, **kwargs):
        if "price_at_time_of_invoice" not in kwargs or kwargs["price_at_time_of_invoice"] is None:
            if "unit_price" in kwargs and kwargs["unit_price"] is not None:
                kwargs["price_at_time_of_invoice"] = kwargs["unit_price"]
        super().__init__(**kwargs)

    @property
    def unit_price_at_purchase(self):
        return self.price_at_time_of_invoice if self.price_at_time_of_invoice is not None else self.unit_price

    @unit_price_at_purchase.setter
    def unit_price_at_purchase(self, val):
        self.unit_price = val
        self.price_at_time_of_invoice = val

    @property
    def title(self):
        if self.product and getattr(self.product, "persian_name", None):
            return self.product.persian_name
        return f"آیتم #{self.product_id}"

    order = relationship("Order", back_populates="items")
    product = relationship("Product", back_populates="order_items")
    participant = relationship("SessionParticipant", back_populates="order_items")
