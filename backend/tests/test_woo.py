import base64, hashlib, hmac, json

import httpx, pytest, respx
from sqlalchemy import select

from app.core.config import settings
from app.integrations.woocommerce.client import WooAuthError, WooClient, WooError
from app.models import Customer, Order, WebhookEvent
from app.services import sync_service

BASE = "https://shop.test"
ORDER = {"id": 77, "status": "completed", "total": "1500.00", "customer_id": 5, "date_created_gmt": "2026-10-01T10:00:00",
         "date_modified_gmt": "2026-10-01T11:00:00", "line_items": [{"name": "Mango", "quantity": 2, "price": "750"}]}
CUST = {"id": 5, "email": "a@x.com", "first_name": "Asha", "last_name": "Rao", "date_modified_gmt": "2026-10-01T09:00:00"}


def sign(body: bytes, secret="topsecret"):
    return base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()


@respx.mock
def test_pagination_and_import_no_duplicates(session):
    for path, rows in (("customers", [CUST]), ("orders", [ORDER])):
        respx.get(f"{BASE}/wp-json/wc/v3/{path}", params={"page": "1"}).respond(200, json=rows, headers={"X-WP-TotalPages": "2"})
        respx.get(f"{BASE}/wp-json/wc/v3/{path}", params={"page": "2"}).respond(200, json=rows, headers={"X-WP-TotalPages": "2"})
    st = sync_service.run_sync(session, WooClient(BASE, "k", "s"), BASE)
    assert st.status == "connected" and st.customers_imported == 2 and st.last_success_at
    assert len(session.execute(select(Customer)).all()) == 1 and len(session.execute(select(Order)).all()) == 1


@respx.mock
def test_retry_with_backoff_then_success():
    sleeps = []
    route = respx.get(f"{BASE}/wp-json/wc/v3/customers").mock(side_effect=[httpx.Response(503), httpx.Response(200, json=[])])
    respx.get(f"{BASE}/wp-json/wc/v3/orders").respond(200, json=[])
    WooClient(BASE, "k", "s", sleep=sleeps.append).validate()
    assert route.call_count == 2 and sleeps == [0.5]


@respx.mock
def test_auth_error_and_exhausted_retries():
    respx.get(f"{BASE}/wp-json/wc/v3/customers").respond(401)
    with pytest.raises(WooAuthError):
        WooClient(BASE, "k", "bad").validate()
    respx.get(f"{BASE}/wp-json/wc/v3/customers").respond(500)
    with pytest.raises(WooError):
        WooClient(BASE, "k", "s", sleep=lambda _: None).validate()


@respx.mock
def test_sync_failure_is_reported_not_faked(session):
    respx.get(f"{BASE}/wp-json/wc/v3/customers").respond(500)
    st = sync_service.run_sync(session, WooClient(BASE, "k", "s", sleep=lambda _: None), BASE)
    assert st.status == "error" and st.last_error and st.last_success_at is None


def post(client, payload, secret="topsecret", delivery="d-1", topic="order.created", sig=None):
    body = json.dumps(payload).encode()
    return client.post("/api/webhooks/woocommerce", content=body, headers={
        "X-WC-Webhook-Signature": sig or sign(body, secret), "X-WC-Webhook-Topic": topic,
        "X-WC-Webhook-Delivery-ID": delivery})


def test_webhook_invalid_signature_rejected(client, session, monkeypatch):
    monkeypatch.setattr(settings, "woocommerce_webhook_secret", "topsecret")
    assert post(client, ORDER, secret="wrong").status_code == 401
    assert session.execute(select(Order)).first() is None
    assert session.execute(select(WebhookEvent)).scalars().first().signature_valid is False


def test_webhook_duplicate_and_out_of_order(client, session, monkeypatch):
    monkeypatch.setattr(settings, "woocommerce_webhook_secret", "topsecret")
    assert post(client, ORDER).json()["status"] == "processed"
    assert post(client, ORDER).json()["status"] == "duplicate"           # same delivery id
    stale = {**ORDER, "status": "pending", "date_modified_gmt": "2026-10-01T10:30:00"}
    post(client, stale, delivery="d-2", topic="order.updated")             # older event arrives late
    assert session.execute(select(Order)).scalars().one().status == "completed"
    post(client, {"id": 77}, delivery="d-3", topic="order.deleted")
    session.expire_all()
    assert session.execute(select(Order)).scalars().one().deleted_at is not None


def test_webhook_failure_logged_for_retry(client, session, monkeypatch):
    monkeypatch.setattr(settings, "woocommerce_webhook_secret", "topsecret")
    r = post(client, {"id": 1}, topic="bogus.topic", delivery="d-9")
    assert r.status_code == 500
    ev = session.execute(select(WebhookEvent).where(WebhookEvent.delivery_id == "d-9")).scalars().one()
    assert ev.status == "failed" and ev.attempts == 1
