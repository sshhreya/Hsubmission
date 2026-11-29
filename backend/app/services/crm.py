"""Customer / order / dashboard queries. Lifetime value (LTV) = sum of totals of the
customer's non-deleted orders in status completed, processing or on-hold."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, case, desc as sa_desc, func, or_, select
from sqlmodel import Session

from app.models import (Communication, Customer, CustomerTag, Note, Order, OrderItem,
                        OrderStatusHistory, Tag, WorkflowRun, SyncState, aware)

COUNTED = ("completed", "processing", "on-hold")


def now() -> datetime:
    return datetime.now(timezone.utc)


def money(x) -> float:
    return float(Decimal(str(x or 0)).quantize(Decimal("0.01")))


def name_of(c: Customer) -> str:
    return f"{c.first_name} {c.last_name}".strip() or c.email


def _join():
    return and_(Order.customer_id == Customer.id, Order.status.in_(COUNTED), Order.deleted_at.is_(None))


def _iso(dt):
    dt = aware(dt)
    return dt.isoformat() if dt else None


def _tags(s: Session, ids: list[int]) -> dict[int, list[str]]:
    out: dict[int, list[str]] = {i: [] for i in ids}
    rows = s.execute(select(CustomerTag.customer_id, Tag.name).join(Tag, Tag.id == CustomerTag.tag_id)
                     .where(CustomerTag.customer_id.in_(ids))).all() if ids else []
    for cid, n in rows:
        out[cid].append(n)
    return out


def _row(r, tags) -> dict:
    c, n, spent, last, first = r
    return {"id": c.id, "name": name_of(c), "email": c.email, "phone": c.phone, "orders": n,
            "total_spent": money(spent), "lifetime_value": money(spent),
            "first_purchase": _iso(first), "last_purchase": _iso(last), "tags": tags.get(c.id, [])}


def list_customers(s: Session, q=None, min_spent=None, max_spent=None, min_orders=None,
                   inactive_days=None, tag=None, sort="spent", desc=True, page=1, size=20) -> dict:
    cnt, spent = func.count(Order.id), func.coalesce(func.sum(Order.total), 0)
    last, first = func.max(Order.ordered_at), func.min(Order.ordered_at)
    stmt = select(Customer, cnt, spent, last, first).outerjoin(Order, _join()).group_by(Customer.id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Customer.email).like(like), func.lower(Customer.first_name).like(like),
                              func.lower(Customer.last_name).like(like)))
    if tag:
        stmt = stmt.where(Customer.id.in_(select(CustomerTag.customer_id).join(Tag, Tag.id == CustomerTag.tag_id)
                                          .where(Tag.name == tag)))
    if min_spent is not None:
        stmt = stmt.having(spent >= min_spent)
    if max_spent is not None:
        stmt = stmt.having(spent <= max_spent)
    if min_orders is not None:
        stmt = stmt.having(cnt >= min_orders)
    if inactive_days is not None:  # bought before, but not within the window
        stmt = stmt.having(cnt > 0).having(last < now() - timedelta(days=inactive_days))
    total = s.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    col = {"name": Customer.first_name, "email": Customer.email, "orders": cnt, "spent": spent,
           "ltv": spent, "last": last}.get(sort, spent)
    stmt = stmt.order_by(sa_desc(col) if desc else col, Customer.id).limit(size).offset((page - 1) * size)
    rows = s.execute(stmt).all()
    tags = _tags(s, [r[0].id for r in rows])
    return {"items": [_row(r, tags) for r in rows], "total": total, "page": page, "size": size}


def customer_stats(s: Session, cid: int) -> dict:
    r = s.execute(select(func.count(Order.id), func.coalesce(func.sum(Order.total), 0),
                         func.max(Order.ordered_at), func.min(Order.ordered_at))
                  .where(Order.customer_id == cid, Order.status.in_(COUNTED), Order.deleted_at.is_(None))).one()
    n, spent, last, first = r
    spent = Decimal(str(spent))
    return {"orders": n, "total_spent": money(spent), "lifetime_value": money(spent),
            "avg_order_value": money(spent / n) if n else 0.0,
            "first_purchase": _iso(first), "last_purchase": _iso(last),
            "days_since_last_order": (now() - aware(last)).days if last else None}


def customer_detail(s: Session, cid: int) -> dict:
    c = s.get(Customer, cid)
    if not c:
        raise LookupError("Customer not found")
    orders = s.execute(select(Order).where(Order.customer_id == cid, Order.deleted_at.is_(None))
                       .order_by(Order.ordered_at.desc())).scalars().all()
    notes = s.execute(select(Note).where(Note.customer_id == cid).order_by(Note.created_at.desc())).scalars().all()
    comms = s.execute(select(Communication).where(Communication.customer_id == cid)
                      .order_by(Communication.created_at.desc())).scalars().all()
    o = [{"id": x.id, "external_id": x.external_id, "status": x.status, "total": money(x.total),
          "ordered_at": _iso(x.ordered_at)} for x in orders]
    activity = sorted(
        [{"type": "order", "text": f"Order #{x['external_id']} · {x['status']}", "at": x["ordered_at"]} for x in o]
        + [{"type": "note", "text": n.body[:80], "at": _iso(n.created_at)} for n in notes]
        + [{"type": "communication", "text": f"{m.subject or m.type} · {m.status.value}", "at": _iso(m.created_at)}
           for m in comms], key=lambda a: a["at"] or "", reverse=True)[:25]
    return {"id": c.id, "external_id": c.external_id, "name": name_of(c), "email": c.email, "phone": c.phone,
            "stats": customer_stats(s, cid), "tags": _tags(s, [cid])[cid], "orders": o, "activity": activity,
            "notes": [{"id": n.id, "body": n.body, "created_at": _iso(n.created_at)} for n in notes],
            "communications": [comm_dict(m, c) for m in comms]}


def add_tag(s: Session, cid: int, name: str) -> dict:
    name = (name or "").strip()
    if not 1 <= len(name) <= 40:
        raise ValueError("Tag must be 1-40 characters")
    if not s.get(Customer, cid):
        raise LookupError("Customer not found")
    tag = s.execute(select(Tag).where(Tag.name == name)).scalar_one_or_none()
    if not tag:
        tag = Tag(name=name); s.add(tag); s.flush()
    if not s.get(CustomerTag, (cid, tag.id)):
        s.add(CustomerTag(customer_id=cid, tag_id=tag.id))
    s.commit()
    return {"customer_id": cid, "tag": name}


def remove_tag(s: Session, cid: int, name: str) -> None:
    tag = s.execute(select(Tag).where(Tag.name == name)).scalar_one_or_none()
    link = s.get(CustomerTag, (cid, tag.id)) if tag else None
    if not link:
        raise LookupError("Tag not found on customer")
    s.delete(link); s.commit()


def add_note(s: Session, cid: int, body: str) -> dict:
    if not s.get(Customer, cid):
        raise LookupError("Customer not found")
    if not body.strip():
        raise ValueError("Note cannot be empty")
    n = Note(customer_id=cid, body=body.strip()); s.add(n); s.commit(); s.refresh(n)
    return {"id": n.id, "body": n.body, "created_at": _iso(n.created_at)}


def comm_dict(m: Communication, c: Customer | None = None) -> dict:
    return {"id": m.id, "customer_id": m.customer_id, "customer_name": name_of(c) if c else None,
            "type": m.type, "subject": m.subject, "body": m.body, "status": m.status.value,
            "source": m.source, "created_at": _iso(m.created_at)}


def list_orders(s: Session, q=None, status=None, customer_id=None, date_from=None, date_to=None,
                sort="date", desc=True, page=1, size=20) -> dict:
    qty = select(OrderItem.order_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("qty")) \
        .group_by(OrderItem.order_id).subquery()
    stmt = (select(Order, Customer, qty.c.qty).outerjoin(Customer, Customer.id == Order.customer_id)
            .outerjoin(qty, qty.c.order_id == Order.id).where(Order.deleted_at.is_(None)))
    if q:
        like = f"%{q.lower()}%"
        conds = [func.lower(Customer.email).like(like), func.lower(Customer.first_name).like(like),
                 func.lower(Customer.last_name).like(like)]
        if q.lstrip("#").isdigit():
            conds.append(Order.external_id == int(q.lstrip("#")))
        stmt = stmt.where(or_(*conds))
    if status:
        stmt = stmt.where(Order.status == status)
    if customer_id:
        stmt = stmt.where(Order.customer_id == customer_id)
    if date_from:
        stmt = stmt.where(Order.ordered_at >= date_from)
    if date_to:
        stmt = stmt.where(Order.ordered_at < date_to + timedelta(days=1))
    total = s.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    col = {"total": Order.total, "status": Order.status, "id": Order.external_id}.get(sort, Order.ordered_at)
    rows = s.execute(stmt.order_by(sa_desc(col) if desc else col).limit(size).offset((page - 1) * size)).all()
    return {"total": total, "page": page, "size": size, "items": [
        {"id": o.id, "external_id": o.external_id, "customer_id": o.customer_id,
         "customer_name": name_of(c) if c else "Guest", "ordered_at": _iso(o.ordered_at), "total": money(o.total),
         "payment_status": o.payment_status, "status": o.status, "items": int(q_ or 0)} for o, c, q_ in rows]}


def order_detail(s: Session, oid: int) -> dict:
    o = s.get(Order, oid)
    if not o or o.deleted_at:
        raise LookupError("Order not found")
    c = s.get(Customer, o.customer_id) if o.customer_id else None
    items = s.execute(select(OrderItem).where(OrderItem.order_id == oid)).scalars().all()
    hist = s.execute(select(OrderStatusHistory).where(OrderStatusHistory.order_id == oid)
                     .order_by(OrderStatusHistory.changed_at)).scalars().all()
    return {"id": o.id, "external_id": o.external_id, "status": o.status, "payment_status": o.payment_status,
            "total": money(o.total), "currency": o.currency, "ordered_at": _iso(o.ordered_at),
            "customer": {"id": c.id, "name": name_of(c), "email": c.email, "phone": c.phone} if c else None,
            "items": [{"name": i.product_name, "quantity": i.quantity, "unit_price": money(i.unit_price),
                       "line_total": money(i.unit_price * i.quantity)} for i in items],
            "timeline": [{"status": h.status, "at": _iso(h.changed_at)} for h in hist]}


def sales_summary(s: Session, days: int = 30) -> dict:
    since = now() - timedelta(days=days)
    n, rev = s.execute(select(func.count(Order.id), func.coalesce(func.sum(Order.total), 0))
                       .where(Order.status.in_(COUNTED), Order.deleted_at.is_(None), Order.ordered_at >= since)).one()
    top = s.execute(select(OrderItem.product_name, func.sum(OrderItem.quantity).label("q"))
                    .join(Order, Order.id == OrderItem.order_id)
                    .where(Order.status.in_(COUNTED), Order.deleted_at.is_(None), Order.ordered_at >= since)
                    .group_by(OrderItem.product_name).order_by(sa_desc("q")).limit(5)).all()
    return {"days": days, "orders": n, "revenue": money(rev),
            "average_order_value": money(Decimal(str(rev)) / n) if n else 0.0,
            "top_products": [{"name": p, "units": int(q)} for p, q in top]}


def dashboard(s: Session, days: int = 30) -> dict:
    since = now() - timedelta(days=days)
    total_customers = s.execute(select(func.count(Customer.id))).scalar_one()
    base = [Order.status.in_(COUNTED), Order.deleted_at.is_(None), Order.ordered_at >= since]
    orders_n = s.execute(select(func.count(Order.id)).where(Order.deleted_at.is_(None), Order.ordered_at >= since)).scalar_one()
    rev = s.execute(select(func.coalesce(func.sum(Order.total), 0)).where(*base)).scalar_one()
    counted_n = s.execute(select(func.count(Order.id)).where(*base)).scalar_one()
    sub = (select(Customer.id.label("id"), func.count(Order.id).label("n"), func.max(Order.ordered_at).label("last"))
           .outerjoin(Order, _join()).group_by(Customer.id).subquery())
    cut = now() - timedelta(days=60)
    seg = s.execute(select(
        func.coalesce(func.sum(case((sub.c.n == 0, 1), else_=0)), 0),
        func.coalesce(func.sum(case((sub.c.n == 1, 1), else_=0)), 0),
        func.coalesce(func.sum(case((and_(sub.c.n >= 2, sub.c.n <= 3), 1), else_=0)), 0),
        func.coalesce(func.sum(case((sub.c.n >= 4, 1), else_=0)), 0),
        func.coalesce(func.sum(case((and_(sub.c.n > 0, sub.c.last < cut), 1), else_=0)), 0),
        func.coalesce(func.sum(case((sub.c.n >= 2, 1), else_=0)), 0))).one()
    day = func.date(Order.ordered_at)
    series = s.execute(select(day.label("d"), func.sum(Order.total), func.count(Order.id)).where(*base)
                       .group_by(day).order_by(day)).all()
    recent = list_orders(s, size=6)["items"]
    top = list_customers(s, size=5)["items"]
    sync = s.execute(select(SyncState)).scalars().first()
    runs = s.execute(select(WorkflowRun).order_by(WorkflowRun.created_at.desc()).limit(5)).scalars().all()
    act = [{"type": "note", "text": n.body[:80], "at": _iso(n.created_at), "customer_id": n.customer_id}
           for n in s.execute(select(Note).order_by(Note.created_at.desc()).limit(5)).scalars()]
    act += [{"type": "communication", "text": f"{m.subject or m.type} · {m.status.value}", "at": _iso(m.created_at),
             "customer_id": m.customer_id}
            for m in s.execute(select(Communication).order_by(Communication.created_at.desc()).limit(5)).scalars()]
    return {
        "days": days, "empty": total_customers == 0 and orders_n == 0,
        "metrics": {"total_customers": total_customers, "total_orders": orders_n, "total_revenue": money(rev),
                    "average_order_value": money(Decimal(str(rev)) / counted_n) if counted_n else 0.0,
                    "repeat_customers": int(seg[5]), "inactive_customers": int(seg[4])},
        "revenue_series": [{"date": str(d), "revenue": money(r), "orders": n} for d, r, n in series],
        "recent_orders": recent, "top_customers": top,
        "segments": [{"name": "Prospects", "value": int(seg[0])}, {"name": "New", "value": int(seg[1])},
                     {"name": "Repeat", "value": int(seg[2])}, {"name": "Loyal", "value": int(seg[3])}],
        "workflow_activity": [{"workflow_id": r.workflow_id, "status": r.status, "at": _iso(r.created_at)} for r in runs],
        "activity": sorted(act, key=lambda a: a["at"] or "", reverse=True)[:8],
        "sync": sync_dict(sync)}


def sync_dict(st: SyncState | None) -> dict:
    st = st or SyncState()
    return {"status": st.status, "store_url": st.store_url, "customers_imported": st.customers_imported,
            "orders_imported": st.orders_imported, "last_success_at": _iso(st.last_success_at),
            "last_error": st.last_error}
