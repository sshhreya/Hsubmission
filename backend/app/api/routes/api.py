import asyncio
import json
import logging
import secrets
import uuid
from urllib.parse import urlparse
from datetime import date, datetime, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlmodel import Session

from app.agent import orchestrator
from app.agent.tools import execute_tool
from app.core.config import settings
from app.core.security import verify_woo_signature
from app.database.session import engine, get_session
from app.integrations.woocommerce.client import WooAuthError, WooClient, WooError
from app.integrations.woocommerce import credentials as credstore
from app.models import Communication, CommStatus, Customer, SyncState, Workflow, WorkflowRun, WebhookEvent
from app.services import crm, sync_service
from app.services import workflow_service as wfs

log = logging.getLogger("pulse.api")
router = APIRouter(prefix="/api")
S = Depends(get_session)


def _guard(fn, *a, **k):
    try:
        return fn(*a, **k)
    except LookupError as e:
        raise HTTPException(404, str(e))
    except ValueError as e:
        raise HTTPException(422, str(e))


# ---- dashboard / customers / orders
@router.get("/dashboard")
def dashboard(days: int = Query(30, ge=1, le=365), s: Session = S):
    return crm.dashboard(s, days)


@router.get("/customers")
def customers(q: str | None = None, min_spent: float | None = None, max_spent: float | None = None,
              min_orders: int | None = None, inactive_days: int | None = None, tag: str | None = None,
              sort: str = "spent", desc: bool = True, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
              s: Session = S):
    return crm.list_customers(s, q, min_spent, max_spent, min_orders, inactive_days, tag, sort, desc, page, size)


@router.get("/customers/{cid}")
def customer(cid: int, s: Session = S):
    return _guard(crm.customer_detail, s, cid)


class TagIn(BaseModel):
    name: str


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=5000)


@router.post("/customers/{cid}/tags", status_code=201)
def add_tag(cid: int, b: TagIn, s: Session = S):
    return _guard(crm.add_tag, s, cid, b.name)


@router.delete("/customers/{cid}/tags/{name}", status_code=204)
def remove_tag(cid: int, name: str, s: Session = S):
    _guard(crm.remove_tag, s, cid, name)


@router.post("/customers/{cid}/notes", status_code=201)
def add_note(cid: int, b: NoteIn, s: Session = S):
    return _guard(crm.add_note, s, cid, b.body)


@router.get("/orders")
def orders(q: str | None = None, status: str | None = None, customer_id: int | None = None,
           date_from: date | None = None, date_to: date | None = None, sort: str = "date", desc: bool = True,
           page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), s: Session = S):
    f = datetime.combine(date_from, datetime.min.time(), timezone.utc) if date_from else None
    t = datetime.combine(date_to, datetime.min.time(), timezone.utc) if date_to else None
    return crm.list_orders(s, q, status, customer_id, f, t, sort, desc, page, size)


@router.get("/orders/{oid}")
def order(oid: int, s: Session = S):
    return _guard(crm.order_detail, s, oid)


# ---- communications
class CommIn(BaseModel):
    customer_id: int
    subject: str = Field(max_length=200)
    body: str = Field(max_length=5000)


class CommPatch(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    body: str | None = Field(default=None, max_length=5000)
    status: CommStatus | None = None


@router.get("/communications")
def communications(q: str | None = None, status: CommStatus | None = None, customer_id: int | None = None,
                   page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100), s: Session = S):
    stmt = select(Communication, Customer).join(Customer, Customer.id == Communication.customer_id)
    if status:
        stmt = stmt.where(Communication.status == status)
    if customer_id:
        stmt = stmt.where(Communication.customer_id == customer_id)
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(func.lower(Communication.subject).like(like) | func.lower(Customer.email).like(like)
                          | func.lower(Customer.first_name).like(like))
    total = s.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = s.execute(stmt.order_by(Communication.created_at.desc()).limit(size).offset((page - 1) * size)).all()
    return {"total": total, "items": [crm.comm_dict(m, c) for m, c in rows]}


@router.post("/communications", status_code=201)
def create_comm(b: CommIn, s: Session = S):
    c = s.get(Customer, b.customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    m = Communication(customer_id=c.id, subject=b.subject, body=b.body)
    s.add(m); s.commit(); s.refresh(m)
    return crm.comm_dict(m, c)


@router.get("/communications/{mid}")
def get_comm(mid: int, s: Session = S):
    m = s.get(Communication, mid)
    if not m:
        raise HTTPException(404, "Communication not found")
    return crm.comm_dict(m, s.get(Customer, m.customer_id))


@router.patch("/communications/{mid}")
def patch_comm(mid: int, b: CommPatch, s: Session = S):
    m = s.get(Communication, mid)
    if not m:
        raise HTTPException(404, "Communication not found")
    if m.status in (CommStatus.approved, CommStatus.rejected) and (b.subject is not None or b.body is not None):
        raise HTTPException(409, "Approved or rejected communications cannot be edited; set status back to draft first")
    for k, v in b.model_dump(exclude_none=True).items():
        setattr(m, k, v)
    m.updated_at = datetime.now(timezone.utc)
    s.add(m); s.commit(); s.refresh(m)
    return crm.comm_dict(m, s.get(Customer, m.customer_id))


# ---- workflows
def _wf(w: Workflow, s: Session) -> dict:
    last = s.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == w.id).order_by(WorkflowRun.created_at.desc())).scalars().first()
    ok = s.execute(select(func.count()).select_from(WorkflowRun).where(WorkflowRun.workflow_id == w.id, WorkflowRun.status == "success")).scalar_one()
    return {"id": w.id, "name": w.name, "description": w.description, "trigger": w.trigger, "conditions": w.conditions,
            "actions": w.actions, "enabled": w.enabled, "successful_runs": ok,
            "last_run_at": crm._iso(last.created_at) if last else None}


@router.get("/workflows")
def workflows(s: Session = S):
    return [_wf(w, s) for w in s.execute(select(Workflow).order_by(Workflow.id)).scalars()]


@router.post("/workflows", status_code=201)
def create_wf(b: wfs.WorkflowIn, s: Session = S):
    w = Workflow(**{**b.model_dump(), "conditions": [c.model_dump() for c in b.conditions],
                    "actions": [a.model_dump(exclude_none=True) for a in b.actions]})
    s.add(w); s.commit(); s.refresh(w)
    return _wf(w, s)


@router.put("/workflows/{wid}")
def update_wf(wid: int, b: wfs.WorkflowIn, s: Session = S):
    w = s.get(Workflow, wid)
    if not w:
        raise HTTPException(404, "Workflow not found")
    for k, v in {**b.model_dump(), "conditions": [c.model_dump() for c in b.conditions],
                 "actions": [a.model_dump(exclude_none=True) for a in b.actions]}.items():
        setattr(w, k, v)
    s.add(w); s.commit(); s.refresh(w)
    return _wf(w, s)


@router.patch("/workflows/{wid}/enabled")
def toggle_wf(wid: int, enabled: bool, s: Session = S):
    w = s.get(Workflow, wid)
    if not w:
        raise HTTPException(404, "Workflow not found")
    w.enabled = enabled; s.add(w); s.commit()
    return _wf(w, s)


@router.delete("/workflows/{wid}", status_code=204)
def delete_wf(wid: int, s: Session = S):
    w = s.get(Workflow, wid)
    if not w:
        raise HTTPException(404, "Workflow not found")
    for r in s.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == wid)).scalars():
        s.delete(r)
    s.delete(w); s.commit()


@router.get("/workflows/{wid}/runs")
def wf_runs(wid: int, s: Session = S):
    return [{"id": r.id, "status": r.status, "event_key": r.event_key, "result": r.result, "error": r.error,
             "at": crm._iso(r.created_at)} for r in s.execute(
        select(WorkflowRun).where(WorkflowRun.workflow_id == wid).order_by(WorkflowRun.created_at.desc()).limit(50)).scalars()]


@router.post("/workflows/sweep-inactive")
def sweep(s: Session = S):
    return {"runs": wfs.sweep_inactive(s)}


# ---- WooCommerce integration
TOPICS = ["customer.created", "customer.updated", "order.created", "order.updated", "order.deleted"]


class ConnectIn(BaseModel):
    store_url: str
    consumer_key: str = Field(min_length=1)
    consumer_secret: str = Field(min_length=1)
    verify_ssl: bool = True


class WebhookIn(BaseModel):
    public_url: str  # public address of THIS backend, e.g. https://abc.ngrok.app


def _wc(c: credstore.Creds) -> WooClient:
    return WooClient(c.url, c.key, c.secret, verify_ssl=c.verify_ssl)


def _client(s: Session) -> WooClient:
    c = credstore.get(s)
    if not c:
        raise HTTPException(409, "WooCommerce is not connected")
    return _wc(c)


def _bg_sync():
    with Session(engine) as s:
        c = credstore.get(s)
        if c:
            sync_service.run_sync(s, _wc(c), c.url)


def _woo(fn, *a, **k):
    try:
        return fn(*a, **k)
    except WooAuthError as e:
        raise HTTPException(401, str(e))
    except WooError as e:
        raise HTTPException(502, str(e))


@router.get("/integrations/woocommerce")
def woo_status(s: Session = S):
    st = s.execute(select(SyncState)).scalars().first()
    c = credstore.get(s)
    return {**crm.sync_dict(st), "configured": bool(c), "store_url": c.url if c else (st.store_url if st else None),
            "webhook_secret_configured": bool(credstore.webhook_secret(s)), "auto_sync_minutes": 15}


@router.post("/integrations/woocommerce/connect")
def woo_connect(b: ConnectIn, bg: BackgroundTasks, s: Session = S):
    url = b.store_url.strip().rstrip("/")
    u = urlparse(url)
    if u.scheme not in ("http", "https") or not u.netloc:
        raise HTTPException(422, "Store URL must start with http:// or https://")
    c = credstore.Creds(url, b.consumer_key.strip(), b.consumer_secret.strip(), b.verify_ssl)
    _woo(_wc(c).validate)  # proves URL + keys + customer/order read access before anything is saved
    credstore.save(s, c)
    st = sync_service._state(s)
    st.status, st.store_url, st.last_error = "syncing", url, None
    s.add(st); s.commit()
    bg.add_task(_bg_sync)
    return {"status": "syncing"}


@router.post("/integrations/woocommerce/sync", status_code=202)
def woo_sync(bg: BackgroundTasks, s: Session = S):
    _client(s)
    bg.add_task(_bg_sync)
    return {"status": "syncing"}


@router.post("/integrations/woocommerce/disconnect")
def woo_disconnect(s: Session = S):
    credstore.clear(s)
    st = sync_service._state(s); st.status = "disconnected"; s.add(st); s.commit()
    return {"status": "disconnected"}


@router.post("/integrations/woocommerce/webhooks/register")
def woo_register_webhooks(b: WebhookIn, s: Session = S):
    """Creates Pulse's webhooks inside WooCommerce (needs a Read/Write key and a public URL)."""
    u = urlparse(b.public_url.strip())
    if u.scheme not in ("http", "https") or not u.netloc:
        raise HTTPException(422, "Enter the public URL of this backend, e.g. https://abc.ngrok.app")
    if u.hostname in ("localhost", "127.0.0.1", "::1"):
        raise HTTPException(422, "WooCommerce cannot reach localhost. Use a public tunnel URL (ngrok / Cloudflare Tunnel), or rely on the 15-minute auto-sync.")
    c = credstore.get(s)
    if not c:
        raise HTTPException(409, "WooCommerce is not connected")
    delivery, client, secret = f"{u.scheme}://{u.netloc}/api/webhooks/woocommerce", _wc(c), credstore.webhook_secret(s)
    existing = {(w.get("topic"), w.get("delivery_url")) for w in _woo(client.get_json, "webhooks", {"per_page": 100})}
    created = 0
    for t in TOPICS:
        if (t, delivery) not in existing:
            _woo(client.post_json, "webhooks", {"name": f"Pulse CRM {t}", "topic": t, "delivery_url": delivery, "secret": secret, "status": "active"})
            created += 1
    return {"created": created, "already_registered": len(TOPICS) - created, "delivery_url": delivery}


@router.post("/webhooks/woocommerce")
async def woo_webhook(request: Request, s: Session = S):
    body = await request.body()
    secret = credstore.webhook_secret(s)
    if not secret:
        raise HTTPException(503, "Webhook secret is not configured")
    topic = request.headers.get("X-WC-Webhook-Topic", "")
    delivery = request.headers.get("X-WC-Webhook-Delivery-ID", "")
    if not verify_woo_signature(secret, body, request.headers.get("X-WC-Webhook-Signature")):
        sync_service.record_event(s, f"invalid-{uuid.uuid4()}", topic, False, {})
        raise HTTPException(401, "Invalid signature")
    try:
        payload = json.loads(body or b"{}")
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    if not delivery:
        raise HTTPException(400, "Missing delivery id")
    ev = sync_service.record_event(s, delivery, topic, True, payload)
    if ev is None:
        existing = s.execute(select(WebhookEvent).where(WebhookEvent.delivery_id == delivery)).scalar_one()
        if existing.status == "processed":
            return {"status": "duplicate"}
        ev = existing  # earlier attempt failed: let Woo's retry reprocess it
    ev.attempts += 1
    s.add(ev); s.commit()  # persist the attempt before processing so a rollback cannot lose it
    try:
        sync_service.process_webhook(s, topic, payload)
        ev.status, ev.error = "processed", None
    except Exception as e:
        s.rollback(); ev = s.get(WebhookEvent, ev.id)
        ev.status, ev.error = "failed", str(e)[:300]
        s.add(ev); s.commit()
        log.error("webhook failed topic=%s", topic)
        raise HTTPException(500, "Processing failed; will be retried")
    s.add(ev); s.commit()
    return {"status": "processed"}


# ---- AI assistant (Groq)
class ChatIn(BaseModel):
    messages: list[dict] = Field(min_length=1, max_length=40)


class ConfirmIn(BaseModel):
    tool: str
    args: dict


@router.get("/assistant/status")
def ai_status():
    return {"provider": "Groq", "configured": bool(settings.groq_api_key), "model": settings.groq_model}


@router.post("/assistant/chat")
def chat(b: ChatIn, s: Session = S):
    try:
        return orchestrator.run_agent(s, b.messages)
    except orchestrator.AgentUnavailable as e:
        raise HTTPException(503, str(e))
    except orchestrator.AgentError as e:
        raise HTTPException(502, str(e))
    except Exception as e:
        log.error("agent error: %s", type(e).__name__)
        raise HTTPException(502, "The AI service failed. Nothing was changed unless shown in tool activity.")


@router.post("/assistant/confirm")
def confirm(b: ConfirmIn, s: Session = S):
    out = execute_tool(s, b.tool, b.args, confirmed=True)
    if "error" in out:
        raise HTTPException(422, out["error"])
    return out
