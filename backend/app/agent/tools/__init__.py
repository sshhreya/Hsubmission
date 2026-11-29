"""Only tools registered here can be called by the agent. Args are validated by pydantic;
every call is logged (name, args, outcome) and never touches WooCommerce or sends email."""
import logging
from dataclasses import dataclass
from typing import Callable

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlmodel import Session

from app.models import Communication, CommStatus, Customer
from app.services import crm

log = logging.getLogger("pulse.agent.tools")


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchCustomers(_Args):
    query: str | None = None
    min_spent: float | None = Field(default=None, ge=0)
    max_spent: float | None = Field(default=None, ge=0)
    min_orders: int | None = Field(default=None, ge=0)
    inactive_days: int | None = Field(default=None, ge=1, description="Bought before, but not in the last N days")
    tag: str | None = None
    limit: int = Field(default=10, ge=1, le=50)


class CustomerId(_Args):
    customer_id: int


class SalesSummary(_Args):
    days: int = Field(default=30, ge=1, le=365)


class AddTag(_Args):
    customer_id: int
    tag: str = Field(min_length=1, max_length=40)


class DraftEmail(_Args):
    customer_id: int
    goal: str = Field(default="win-back", max_length=60)


class SaveForApproval(_Args):
    customer_id: int
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=5000)


def search_customers(s: Session, a: SearchCustomers) -> dict:
    r = crm.list_customers(s, q=a.query, min_spent=a.min_spent, max_spent=a.max_spent, min_orders=a.min_orders,
                           inactive_days=a.inactive_days, tag=a.tag, size=a.limit)
    return {"total_matches": r["total"], "customers": [
        {k: c[k] for k in ("id", "name", "email", "orders", "total_spent", "last_purchase", "tags")} for c in r["items"]]}


def get_customer_history(s: Session, a: CustomerId) -> dict:
    d = crm.customer_detail(s, a.customer_id)
    return {"customer": {k: d[k] for k in ("id", "name", "email", "tags")}, "stats": d["stats"],
            "orders": d["orders"][:20]}


def get_sales_summary(s: Session, a: SalesSummary) -> dict:
    return crm.sales_summary(s, a.days)


def add_tag(s: Session, a: AddTag) -> dict:
    return crm.add_tag(s, a.customer_id, a.tag)


def draft_email(s: Session, a: DraftEmail) -> dict:
    """Builds a personalised draft from real data. It is NOT saved; save_for_approval persists it."""
    d = crm.customer_detail(s, a.customer_id)
    first = d["name"].split()[0]
    st = d["stats"]
    last = f" Your last order was {st['days_since_last_order']} days ago." if st["days_since_last_order"] is not None else ""
    return {"customer_id": a.customer_id, "status": "draft_not_saved", "subject": f"We miss you, {first}",
            "body": f"Hi {first},\n\nThank you for being a valued customer - you've placed {st['orders']} order(s) with us."
                    f"{last} We'd love to welcome you back. Reply to this email if there's anything we can help with.\n\nWarm regards,\nThe Team"}


def save_for_approval(s: Session, a: SaveForApproval) -> dict:
    c = s.get(Customer, a.customer_id)
    if not c:
        raise LookupError("Customer not found")
    m = Communication(customer_id=c.id, subject=a.subject, body=a.body, status=CommStatus.pending_approval, source="ai")
    s.add(m); s.commit(); s.refresh(m)
    return {"communication_id": m.id, "customer_id": c.id, "status": "pending_approval"}


@dataclass
class Tool:
    description: str
    model: type[BaseModel]
    fn: Callable
    consequential: bool = False


TOOLS: dict[str, Tool] = {
    "search_customers": Tool("Search/filter customers by spend, order count, inactivity, tag or text.", SearchCustomers, search_customers),
    "get_customer_history": Tool("Get a customer's profile, stats and order history.", CustomerId, get_customer_history),
    "get_sales_summary": Tool("Sales totals and top products for the last N days.", SalesSummary, get_sales_summary),
    "add_tag": Tool("Add an internal CRM tag to a customer. Requires user confirmation.", AddTag, add_tag, True),
    "draft_email": Tool("Prepare a personalised email draft (not saved, not sent).", DraftEmail, draft_email),
    "save_for_approval": Tool("Save a draft email for human review. Never sends it.", SaveForApproval, save_for_approval),
}


def _simplify(node):
    """Flatten pydantic's `anyOf: [X, null]` and drop titles/null defaults: plain schemas suit smaller models."""
    if isinstance(node, dict):
        if "anyOf" in node:
            real = [x for x in node["anyOf"] if x.get("type") != "null"]
            if len(real) == 1:
                return _simplify({**{k: v for k, v in node.items() if k != "anyOf"}, **real[0]})
        return {k: _simplify(v) for k, v in node.items() if not (k == "title" and isinstance(v, str)) and not (k == "default" and v is None)}
    return [_simplify(x) for x in node] if isinstance(node, list) else node


def schemas() -> list[dict]:
    out = []
    for n, t in TOOLS.items():
        sc = _simplify(t.model.model_json_schema())
        out.append({"type": "function", "function": {"name": n, "description": t.description, "parameters": sc}})
    return out


def execute_tool(s: Session, name: str, args: dict, confirmed: bool = False) -> dict:
    """Never raises: failures come back as {'error': ...} so the agent cannot claim false success."""
    tool = TOOLS.get(name)
    if not tool:
        log.warning("ai_tool unknown name=%s", name)
        return {"error": f"Unknown tool '{name}'"}
    try:
        parsed = tool.model(**args)
    except ValidationError as e:
        log.info("ai_tool name=%s status=invalid_args", name)
        return {"error": "Invalid arguments: " + "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())}
    if tool.consequential and not confirmed:
        log.info("ai_tool name=%s status=needs_confirmation args=%s", name, args)
        return {"status": "requires_confirmation", "message": "Not executed. The user must confirm this change in the UI."}
    try:
        res = tool.fn(s, parsed)
        log.info("ai_tool name=%s status=ok args=%s", name, args)
        return res
    except (LookupError, ValueError) as e:
        s.rollback()
        log.info("ai_tool name=%s status=failed err=%s", name, e)
        return {"error": str(e)}
