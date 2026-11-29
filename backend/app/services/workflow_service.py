"""Event-condition-action engine. Runs are deduplicated by (workflow_id, event_key)."""
import logging
import operator
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlmodel import Session

from app.models import Communication, CommStatus, Customer, Workflow, WorkflowRun
from app.services import crm

log = logging.getLogger("pulse.workflows")
OPS = {"gt": operator.gt, "gte": operator.ge, "lt": operator.lt, "lte": operator.le, "eq": operator.eq}
TRIGGERS = ("customer_created", "order_created", "order_status_changed", "customer_inactive")


class Condition(BaseModel):
    field: Literal["total_spent", "order_count", "days_since_last_order"]
    op: Literal["gt", "gte", "lt", "lte", "eq"]
    value: float


class Action(BaseModel):
    type: Literal["add_tag", "create_draft", "record_followup"]
    tag: str | None = Field(default=None, max_length=40)
    subject: str | None = None
    body: str | None = None
    text: str | None = None


class WorkflowIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    trigger: Literal["customer_created", "order_created", "order_status_changed", "customer_inactive"]
    conditions: list[Condition] = []
    actions: list[Action] = Field(min_length=1)
    enabled: bool = True


def _metrics(s: Session, cid: int) -> dict:
    st = crm.customer_stats(s, cid)
    days = st["days_since_last_order"]
    return {"total_spent": st["total_spent"], "order_count": st["orders"],
            "days_since_last_order": days if days is not None else 10 ** 6}


def conditions_met(s: Session, customer: Customer, conds: list[dict]) -> bool:
    m = _metrics(s, customer.id)
    return all(OPS[c["op"]](m[c["field"]], c["value"]) for c in conds)


def _render(t: str | None, c: Customer) -> str:
    return (t or "").replace("{first_name}", c.first_name or "there").replace("{name}", crm.name_of(c))


def _run_action(s: Session, a: dict, c: Customer) -> dict:
    if a["type"] == "add_tag":
        return crm.add_tag(s, c.id, a.get("tag") or "")
    if a["type"] == "create_draft":
        m = Communication(customer_id=c.id, subject=_render(a.get("subject"), c), body=_render(a.get("body"), c),
                          status=CommStatus.draft, source="workflow")
        s.add(m); s.commit(); s.refresh(m)
        return {"communication_id": m.id}
    return crm.add_note(s, c.id, "Follow-up: " + _render(a.get("text"), c))


def fire(s: Session, trigger: str, customer: Customer, event_key: str) -> list[WorkflowRun]:
    runs = []
    for wf in s.execute(select(Workflow).where(Workflow.trigger == trigger, Workflow.enabled.is_(True))).scalars():
        key = f"{trigger}:{event_key}"
        if s.execute(select(WorkflowRun).where(WorkflowRun.workflow_id == wf.id, WorkflowRun.event_key == key)).first():
            continue  # already handled this event
        try:
            if not conditions_met(s, customer, wf.conditions):
                run = WorkflowRun(workflow_id=wf.id, event_key=key, status="skipped", result={"reason": "conditions not met"})
            else:
                run = WorkflowRun(workflow_id=wf.id, event_key=key, status="success",
                                  result={"actions": [_run_action(s, a, customer) for a in wf.actions]})
        except Exception as e:  # recorded, never swallowed
            s.rollback()
            log.exception("workflow %s failed", wf.id)
            run = WorkflowRun(workflow_id=wf.id, event_key=key, status="failed", result={}, error=str(e))
        s.add(run); s.commit(); runs.append(run)
    return runs


def sweep_inactive(s: Session, days: int = 60) -> int:
    rows = crm.list_customers(s, inactive_days=days, size=1000)["items"]
    n = 0
    for r in rows:
        c = s.get(Customer, r["id"])
        n += len(fire(s, "customer_inactive", c, f"{c.id}:{(r['last_purchase'] or '')[:10]}"))
    return n
