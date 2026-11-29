import json

import httpx
import respx
from sqlalchemy import select

from app.agent import orchestrator
from app.core.config import settings
from app.agent.tools import execute_tool, schemas
from app.models import Communication, CommStatus, Note
from app.services import workflow_service as wf
from tests.conftest import make_customer, make_order

WF = {"name": "VIP", "trigger": "order_created", "conditions": [{"field": "total_spent", "op": "gt", "value": 10000}],
      "actions": [{"type": "add_tag", "tag": "vip"}, {"type": "create_draft", "subject": "Thanks {first_name}", "body": "Hi {first_name}"},
                  {"type": "record_followup", "text": "call them"}]}


def test_workflow_conditions_execution_and_dedupe(client, session):
    c = make_customer(session, 1)
    make_order(session, c, 12000, 5)
    assert client.post("/api/workflows", json=WF).status_code == 201
    assert len(wf.fire(session, "order_created", c, "e1")) == 1
    assert wf.fire(session, "order_created", c, "e1") == []              # same event: no duplicate
    assert session.execute(select(Communication)).scalars().one().subject == "Thanks Asha"
    assert session.execute(select(Note)).scalars().one().body.startswith("Follow-up")
    low = make_customer(session, 2); make_order(session, low, 100, 1)
    assert wf.fire(session, "order_created", low, "e2")[0].status == "skipped"
    runs = client.get("/api/workflows/1/runs").json()
    assert {r["status"] for r in runs} == {"success", "skipped"}


def test_workflow_validation_and_toggle_delete(client):
    assert client.post("/api/workflows", json={**WF, "actions": []}).status_code == 422
    assert client.post("/api/workflows", json={**WF, "trigger": "nope"}).status_code == 422
    wid = client.post("/api/workflows", json=WF).json()["id"]
    assert client.patch(f"/api/workflows/{wid}/enabled?enabled=false").json()["enabled"] is False
    assert client.delete(f"/api/workflows/{wid}").status_code == 204


def test_tool_validation_and_confirmation(session):
    c = make_customer(session, 1)
    assert "Invalid arguments" in execute_tool(session, "search_customers", {"min_spent": -5})["error"]
    assert "Invalid arguments" in execute_tool(session, "search_customers", {"hack": 1})["error"]
    assert "Unknown tool" in execute_tool(session, "send_email", {})["error"]
    assert execute_tool(session, "add_tag", {"customer_id": c.id, "tag": "vip"})["status"] == "requires_confirmation"
    assert execute_tool(session, "add_tag", {"customer_id": 99, "tag": "vip"}, confirmed=True)["error"] == "Customer not found"
    assert execute_tool(session, "add_tag", {"customer_id": c.id, "tag": "vip"}, confirmed=True)["tag"] == "vip"
    assert {t["function"]["name"] for t in schemas()} == {"search_customers", "get_customer_history", "get_sales_summary",
                                               "add_tag", "draft_email", "save_for_approval"}


def test_save_for_approval_creates_pending_draft(session):
    c = make_customer(session, 1)
    r = execute_tool(session, "save_for_approval", {"customer_id": c.id, "subject": "Hi", "body": "Body"})
    m = session.get(Communication, r["communication_id"])
    assert m.status == CommStatus.pending_approval and m.source == "ai"


def call(name, args, i=1):
    return {"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def scripted(steps):
    """Fake Groq model: scripted tool-call turns, then a final text answer."""
    steps = list(steps)

    def chat_fn(messages, tools):
        step = steps.pop(0)
        return {"content": step} if isinstance(step, str) else {"content": None, "tool_calls": step}
    return chat_fn


def test_agent_winback_flow_and_pending_confirmation(session):
    c = make_customer(session, 1); make_order(session, c, 15000, 90)
    steps = [[call("search_customers", {"min_spent": 10000, "inactive_days": 60})],
             [call("draft_email", {"customer_id": c.id})],
             [call("save_for_approval", {"customer_id": c.id, "subject": "We miss you", "body": "Come back"}, 1),
              call("add_tag", {"customer_id": c.id, "tag": "win-back"}, 2)],
             "Saved 1 draft for approval; the tag awaits your confirmation."]
    out = orchestrator.run_agent(session, [{"role": "user", "content": "win-back"}], chat_fn=scripted(steps))
    assert [e["tool"] for e in out["tool_events"]] == ["search_customers", "draft_email", "save_for_approval", "add_tag"]
    assert out["tool_events"][0]["data"]["total_matches"] == 1
    assert out["pending_actions"] == [{"tool": "add_tag", "args": {"customer_id": c.id, "tag": "win-back"}}]
    assert session.execute(select(Communication)).scalars().one().status == CommStatus.pending_approval


def test_agent_survives_bad_tool_arguments(session):
    bad = {"id": "x", "type": "function", "function": {"name": "search_customers", "arguments": "{not json"}}
    out = orchestrator.run_agent(session, [{"role": "user", "content": "hi"}], chat_fn=scripted([[bad], "Sorry, that failed."]))
    assert out["tool_events"][0]["status"] == "error" and out["reply"] == "Sorry, that failed."


def test_chat_without_api_key_returns_503(client, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 503 and "GROQ_API_KEY" in r.json()["detail"]
    assert client.get("/api/assistant/status").json() == {"provider": "Groq", "configured": False, "model": settings.groq_model}


@respx.mock
def test_groq_http_layer_tool_loop(client, session, monkeypatch):
    """Real HTTP path to Groq (mocked): auth header, tools payload, tool result round trip."""
    monkeypatch.setattr(settings, "groq_api_key", "gsk-test")
    make_customer(session, 1)
    route = respx.post("https://api.groq.com/openai/v1/chat/completions").mock(side_effect=[
        httpx.Response(200, json={"choices": [{"message": {"content": None, "tool_calls": [call("search_customers", {"limit": 5})]}}]}),
        httpx.Response(200, json={"choices": [{"message": {"content": "You have 1 customer."}}]})])
    r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "who are my customers?"}]})
    assert r.status_code == 200 and r.json()["reply"] == "You have 1 customer."
    first = route.calls[0].request
    assert first.headers["authorization"] == "Bearer gsk-test"
    body = json.loads(first.content)
    assert body["model"] == settings.groq_model and body["tools"][0]["type"] == "function"
    second = json.loads(route.calls[1].request.content)
    assert second["messages"][-1]["role"] == "tool" and second["messages"][-1]["tool_call_id"] == "c1"


@respx.mock
def test_groq_error_mapping(client, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "bad")
    respx.post("https://api.groq.com/openai/v1/chat/completions").respond(401, json={"error": "Incorrect API key"})
    r = client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    assert r.status_code == 502 and "rejected the API key" in r.json()["detail"] and "bad" not in r.json()["detail"]
    respx.post("https://api.groq.com/openai/v1/chat/completions").respond(404, json={"error": {"message": "The model fake-model does not exist"}})
    assert "GROQ_MODEL" in client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]}).json()["detail"]


def test_schemas_are_plain_and_null_args_are_ignored(session):
    import json as _j
    assert "anyOf" not in _j.dumps(schemas()) and '"title"' not in _j.dumps(schemas())
    make_customer(session, 1)
    steps = [[call("search_customers", {"min_spent": None, "limit": None, "tag": None})], "ok"]   # explicit nulls from the model
    out = orchestrator.run_agent(session, [{"role": "user", "content": "x"}], chat_fn=scripted(steps))
    assert out["tool_events"][0]["status"] == "ok" and out["tool_events"][0]["data"]["total_matches"] == 1


@respx.mock
def test_groq_rate_limit_and_bad_tool_call_messages(client, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "gsk-x")
    url = "https://api.groq.com/openai/v1/chat/completions"
    msg = lambda: client.post("/api/assistant/chat", json={"messages": [{"role": "user", "content": "hi"}]}).json()["detail"]
    respx.post(url).respond(429, json={"error": {"message": "Rate limit reached"}})
    assert "free-tier rate limit" in msg()
    respx.post(url).respond(400, json={"error": {"message": "Failed to call a function", "code": "tool_use_failed"}})
    assert "invalid tool call" in msg()
