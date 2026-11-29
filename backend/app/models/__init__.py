"""Pulse CRM data model. WooCommerce owns customers/orders (via external_id);
Pulse owns tags, notes, communications and workflows. Money is Decimal/NUMERIC."""
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

from sqlalchemy import JSON, Column, DateTime, Index, Numeric, UniqueConstraint
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ts():
    return Field(default_factory=utcnow, sa_type=DateTime(timezone=True))


def money(default: Decimal = Decimal("0")):
    return Field(default=default, sa_column=Column(Numeric(12, 2), nullable=False))


class CommStatus(str, Enum):
    draft = "draft"
    pending_approval = "pending_approval"
    approved = "approved"
    rejected = "rejected"


class Customer(SQLModel, table=True):
    __tablename__ = "customers"
    id: Optional[int] = Field(default=None, primary_key=True)
    external_id: int = Field(index=True, unique=True)  # WooCommerce customer id
    email: str = Field(index=True)
    first_name: str = ""
    last_name: str = ""
    phone: Optional[str] = None
    woo_updated_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class Order(SQLModel, table=True):
    __tablename__ = "orders"
    __table_args__ = (Index("ix_orders_customer_date", "customer_id", "ordered_at"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    external_id: int = Field(index=True, unique=True)
    customer_id: Optional[int] = Field(default=None, foreign_key="customers.id")
    status: str = Field(index=True)
    payment_status: Optional[str] = None
    total: Decimal = money()
    currency: str = "INR"
    ordered_at: datetime = Field(sa_type=DateTime(timezone=True), index=True)
    woo_updated_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    deleted_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    created_at: datetime = _ts()


class OrderItem(SQLModel, table=True):
    __tablename__ = "order_items"
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="orders.id", index=True)
    product_name: str
    quantity: int = 1
    unit_price: Decimal = money()


class OrderStatusHistory(SQLModel, table=True):
    __tablename__ = "order_status_history"
    id: Optional[int] = Field(default=None, primary_key=True)
    order_id: int = Field(foreign_key="orders.id", index=True)
    status: str
    changed_at: datetime = _ts()


class Tag(SQLModel, table=True):
    __tablename__ = "tags"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(unique=True, index=True)


class CustomerTag(SQLModel, table=True):
    __tablename__ = "customer_tags"
    customer_id: int = Field(foreign_key="customers.id", primary_key=True)
    tag_id: int = Field(foreign_key="tags.id", primary_key=True)


class Note(SQLModel, table=True):
    __tablename__ = "notes"
    id: Optional[int] = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customers.id", index=True)
    body: str
    created_at: datetime = _ts()


class Communication(SQLModel, table=True):
    __tablename__ = "communications"
    id: Optional[int] = Field(default=None, primary_key=True)
    customer_id: int = Field(foreign_key="customers.id", index=True)
    type: str = "email"
    subject: str = ""
    body: str = ""
    status: CommStatus = Field(default=CommStatus.draft, index=True)
    source: str = "manual"  # manual | workflow | ai
    created_at: datetime = _ts()
    updated_at: datetime = _ts()


class Workflow(SQLModel, table=True):
    __tablename__ = "workflows"
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: str = ""
    trigger: str  # customer_created | order_created | order_status_changed | customer_inactive
    conditions: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    actions: list = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    enabled: bool = True
    created_at: datetime = _ts()


class WorkflowRun(SQLModel, table=True):
    __tablename__ = "workflow_runs"
    __table_args__ = (UniqueConstraint("workflow_id", "event_key", name="uq_run_workflow_event"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    workflow_id: int = Field(foreign_key="workflows.id", index=True)
    event_key: str  # dedupes repeat execution for the same event
    status: str  # success | skipped | failed
    result: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    error: Optional[str] = None
    created_at: datetime = _ts()


class WebhookEvent(SQLModel, table=True):
    __tablename__ = "webhook_events"
    id: Optional[int] = Field(default=None, primary_key=True)
    delivery_id: str = Field(index=True, unique=True)  # idempotency key
    topic: str
    signature_valid: bool
    status: str = "received"  # received | processed | failed
    attempts: int = 0
    error: Optional[str] = None
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    received_at: datetime = _ts()


class SyncState(SQLModel, table=True):
    __tablename__ = "sync_state"
    id: Optional[int] = Field(default=None, primary_key=True)
    status: str = "disconnected"  # disconnected | connected | syncing | error
    store_url: Optional[str] = None
    customers_imported: int = 0
    orders_imported: int = 0
    last_success_at: Optional[datetime] = Field(default=None, sa_type=DateTime(timezone=True))
    last_error: Optional[str] = None


def aware(dt):
    """Normalise datetimes read back from SQLite (naive) to UTC-aware."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


class IntegrationCredential(SQLModel, table=True):
    """WooCommerce credentials, encrypted at rest (see app/core/crypto.py)."""
    __tablename__ = "integration_credentials"
    id: Optional[int] = Field(default=None, primary_key=True)
    provider: str = Field(unique=True, index=True)  # "woocommerce"
    store_url: str
    key_enc: str
    secret_enc: str
    webhook_secret_enc: str
    verify_ssl: bool = True
    updated_at: datetime = Field(default_factory=utcnow, sa_type=DateTime(timezone=True))
