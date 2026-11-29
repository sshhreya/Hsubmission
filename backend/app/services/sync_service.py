import hashlib
import logging
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlmodel import Session

from app.integrations.woocommerce.client import WooClient
from app.models import (Customer, Order, OrderItem, OrderStatusHistory, SyncState, WebhookEvent, aware, utcnow)
from app.services import workflow_service as wf

log = logging.getLogger("pulse.sync")


def _dt(v) -> datetime | None:
    if not v:
        return None
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def upsert_customer(s: Session, p: dict) -> tuple[Customer, bool]:
    """Returns (customer, created). Stale (older) payloads never overwrite newer data."""
    c = s.execute(select(Customer).where(Customer.external_id == p["id"])).scalar_one_or_none()
    if not c and p.get("email"):  # a guest who later registered: keep their history
        c = s.execute(select(Customer).where(func.lower(Customer.email) == p["email"].lower(), Customer.external_id < 0)).scalars().first()
        if c:
            c.external_id = p["id"]
    upd = _dt(p.get("date_modified_gmt") or p.get("date_modified"))
    if c and upd and c.woo_updated_at and aware(c.woo_updated_at) >= upd:
        return c, False
    created = c is None
    c = c or Customer(external_id=p["id"], email="")
    c.email = p.get("email") or c.email
    c.first_name, c.last_name = p.get("first_name", ""), p.get("last_name", "")
    c.phone = (p.get("billing") or {}).get("phone") or c.phone
    c.woo_updated_at = upd
    s.add(c); s.commit(); s.refresh(c)
    return c, created


def guest_customer(s: Session, b: dict) -> Customer | None:
    """Guest checkouts have no WooCommerce customer id; identify them by billing email."""
    email = (b.get("email") or "").strip().lower()
    if not email:
        return None
    c = s.execute(select(Customer).where(func.lower(Customer.email) == email)).scalars().first()
    if c:
        return c
    ext = -(int(hashlib.sha1(email.encode()).hexdigest()[:7], 16) + 1)
    while s.execute(select(Customer).where(Customer.external_id == ext)).first():
        ext -= 1
    c = Customer(external_id=ext, email=email, first_name=b.get("first_name", ""), last_name=b.get("last_name", ""), phone=b.get("phone"))
    s.add(c); s.commit(); s.refresh(c)
    return c


def upsert_order(s: Session, p: dict) -> tuple[Order, bool, bool]:
    """Returns (order, created, status_changed)."""
    o = s.execute(select(Order).where(Order.external_id == p["id"])).scalar_one_or_none()
    upd = _dt(p.get("date_modified_gmt") or p.get("date_modified"))
    if o and upd and o.woo_updated_at and aware(o.woo_updated_at) >= upd:
        return o, False, False
    cust_id = None
    if p.get("customer_id"):
        c = s.execute(select(Customer).where(Customer.external_id == p["customer_id"])).scalar_one_or_none()
        if not c:  # order arrived before its customer: create a stub, filled in later
            b = p.get("billing") or {}
            c, _ = upsert_customer(s, {"id": p["customer_id"], "email": b.get("email", ""),
                                       "first_name": b.get("first_name", ""), "last_name": b.get("last_name", "")})
        cust_id = c.id
    else:
        g = guest_customer(s, p.get("billing") or {})
        cust_id = g.id if g else None
    created = o is None
    changed = created or o.status != p["status"]
    o = o or Order(external_id=p["id"], status=p["status"], ordered_at=utcnow())
    o.customer_id, o.status = cust_id, p["status"]
    o.total = Decimal(str(p.get("total", "0")))
    o.currency = p.get("currency", "INR")
    o.payment_status = p.get("payment_method_title") or ("paid" if p.get("date_paid_gmt") else None)
    o.ordered_at = _dt(p.get("date_created_gmt") or p.get("date_created")) or o.ordered_at
    o.woo_updated_at, o.deleted_at = upd, None
    s.add(o); s.flush()
    for it in s.execute(select(OrderItem).where(OrderItem.order_id == o.id)).scalars():
        s.delete(it)
    for li in p.get("line_items", []):
        qty = int(li.get("quantity", 1))
        s.add(OrderItem(order_id=o.id, product_name=li.get("name", "Item"), quantity=qty,
                        unit_price=Decimal(str(li.get("price", 0)))))
    if changed:
        s.add(OrderStatusHistory(order_id=o.id, status=o.status, changed_at=upd or utcnow()))
    s.commit(); s.refresh(o)
    return o, created, changed


def _state(s: Session) -> SyncState:
    st = s.execute(select(SyncState)).scalars().first()
    if not st:
        st = SyncState(); s.add(st); s.commit(); s.refresh(st)
    return st


def run_sync(s: Session, client: WooClient, store_url: str, since: datetime | None = None) -> SyncState:
    """Full import (since=None) or incremental reconcile. Commits per page so progress is visible."""
    st = _state(s)
    st.status, st.store_url, st.last_error = "syncing", store_url, None
    if since is None:
        st.customers_imported = st.orders_imported = 0
    s.add(st); s.commit()
    params = {"modified_after": since.isoformat()} if since else {}
    try:
        for page in client.paginate("customers", params):
            for p in page:
                upsert_customer(s, p); st.customers_imported += 1
            s.add(st); s.commit()
        for page in client.paginate("orders", params):
            for p in page:
                upsert_order(s, p); st.orders_imported += 1
            s.add(st); s.commit()
    except Exception as e:
        s.rollback(); st = _state(s)
        st.status, st.last_error = "error", str(e)[:300]
        s.add(st); s.commit()
        log.error("sync failed: %s", type(e).__name__)
        return st
    st.status, st.last_success_at = "connected", utcnow()
    s.add(st); s.commit(); s.refresh(st)
    return st


def reconcile(s: Session, client: WooClient, store_url: str) -> SyncState:
    st = _state(s)
    since = (aware(st.last_success_at) - timedelta(minutes=5)) if st.last_success_at else None
    return run_sync(s, client, store_url, since)


def process_webhook(s: Session, topic: str, p: dict) -> None:
    if topic in ("customer.created", "customer.updated"):
        c, created = upsert_customer(s, p)
        if created:
            wf.fire(s, "customer_created", c, str(c.id))
    elif topic in ("order.created", "order.updated"):
        o, created, changed = upsert_order(s, p)
        c = s.get(Customer, o.customer_id) if o.customer_id else None
        if c and created:
            wf.fire(s, "order_created", c, str(o.id))
        if c and changed:
            wf.fire(s, "order_status_changed", c, f"{o.id}:{o.status}")
    elif topic == "order.deleted":
        o = s.execute(select(Order).where(Order.external_id == p["id"])).scalar_one_or_none()
        if o:
            o.deleted_at = utcnow(); s.add(o); s.commit()
    else:
        raise ValueError(f"Unsupported topic {topic}")


def record_event(s: Session, delivery_id: str, topic: str, valid: bool, payload: dict) -> WebhookEvent | None:
    """Returns None if this delivery id was already seen (duplicate)."""
    if s.execute(select(WebhookEvent).where(WebhookEvent.delivery_id == delivery_id)).first():
        return None
    ev = WebhookEvent(delivery_id=delivery_id, topic=topic, signature_valid=valid, payload=payload)
    s.add(ev); s.commit(); s.refresh(ev)
    return ev
