import json

import httpx, pytest, respx
from sqlalchemy import select

import app.api.routes.api as api_mod
from app.core import crypto
from app.integrations.woocommerce import credentials as credstore
from app.integrations.woocommerce.client import WooClient
from app.models import Customer, IntegrationCredential, Order
from app.services import sync_service

BASE = "https://shop.test"
CUST = {"id": 5, "email": "a@x.com", "first_name": "Asha", "last_name": "Rao", "date_modified_gmt": "2026-10-01T09:00:00"}
GUEST_ORDER = {"id": 90, "status": "completed", "total": "500.00", "customer_id": 0, "date_created_gmt": "2026-10-02T10:00:00",
               "date_modified_gmt": "2026-10-02T10:00:00", "billing": {"email": "Guest@Shop.com", "first_name": "Gita", "last_name": "N"},
               "line_items": [{"name": "Kokum", "quantity": 1, "price": "500"}]}


def test_credentials_are_encrypted_at_rest(session):
    credstore.save(session, credstore.Creds("https://s.test", "ck_key123", "cs_secret456", False))
    row = session.execute(select(IntegrationCredential)).scalars().one()
    assert "ck_key123" not in row.key_enc and "cs_secret456" not in row.secret_enc
    got = credstore.get(session)
    assert (got.key, got.secret, got.verify_ssl) == ("ck_key123", "cs_secret456", False) and got.webhook_secret
    ws = got.webhook_secret
    credstore.save(session, credstore.Creds("https://s.test", "new", "new2"))   # reconnect keeps webhook secret
    assert credstore.get(session).webhook_secret == ws
    credstore.clear(session); assert credstore.get(session) is None
    assert crypto.decrypt(crypto.encrypt("x")) == "x"


@respx.mock
def test_plain_http_store_uses_query_auth_and_rest_route_fallback():
    base = "http://localhost:8080"
    respx.get(f"{base}/wp-json/wc/v3/customers").respond(404)                 # pretty permalinks off
    route = respx.get(f"{base}/index.php").respond(200, json=[])
    WooClient(base, "ck", "cs").paginate("customers").__next__()
    q = route.calls[0].request.url.params
    assert q["rest_route"] == "/wc/v3/customers" and q["consumer_key"] == "ck" and "authorization" not in route.calls[0].request.headers


@respx.mock
def test_https_falls_back_to_query_auth_when_header_stripped():
    route = respx.get(f"{BASE}/wp-json/wc/v3/customers").mock(side_effect=lambda req: httpx.Response(
        200 if req.url.params.get("consumer_key") else 401, json=[]))
    WooClient(BASE, "ck", "cs")._request("GET", "customers")
    assert route.call_count == 2


@respx.mock
def test_guest_orders_become_customers_and_promote_on_registration(session):
    sync_service.upsert_order(session, GUEST_ORDER)
    g = session.execute(select(Customer)).scalars().one()
    assert g.email == "guest@shop.com" and g.external_id < 0
    o = session.execute(select(Order)).scalars().one(); assert o.customer_id == g.id
    sync_service.upsert_order(session, {**GUEST_ORDER, "id": 91, "date_modified_gmt": "2026-10-03T00:00:00"})
    assert len(session.execute(select(Customer)).all()) == 1                  # same guest, not duplicated
    c, created = sync_service.upsert_customer(session, {"id": 77, "email": "GUEST@shop.com", "first_name": "Gita"})
    assert c.id == g.id and c.external_id == 77 and not created               # promoted, history kept


@respx.mock
def test_connect_validates_saves_encrypted_and_syncs(client, session, engine, monkeypatch):
    monkeypatch.setattr(api_mod, "engine", engine)
    for path, rows in (("customers", [CUST]), ("orders", [])):
        respx.get(f"{BASE}/wp-json/wc/v3/{path}").respond(200, json=rows, headers={"X-WP-TotalPages": "1"})
    r = client.post("/api/integrations/woocommerce/connect", json={"store_url": BASE + "/", "consumer_key": "ck_a", "consumer_secret": "cs_b"})
    assert r.status_code == 200
    st = client.get("/api/integrations/woocommerce").json()
    assert st["configured"] and st["status"] == "connected" and st["customers_imported"] == 1 and st["webhook_secret_configured"]
    assert "ck_a" not in json.dumps(st) and "cs_b" not in json.dumps(st)        # keys never returned
    assert client.post("/api/integrations/woocommerce/disconnect").json()["status"] == "disconnected"
    assert client.get("/api/integrations/woocommerce").json()["configured"] is False


@respx.mock
def test_connect_rejects_bad_keys_and_bad_url(client):
    respx.get(f"{BASE}/wp-json/wc/v3/customers").respond(401)
    r = client.post("/api/integrations/woocommerce/connect", json={"store_url": BASE, "consumer_key": "x", "consumer_secret": "y"})
    assert r.status_code == 401 and "API keys" in r.json()["detail"]
    assert client.post("/api/integrations/woocommerce/connect", json={"store_url": "shop.com", "consumer_key": "x", "consumer_secret": "y"}).status_code == 422
    assert client.post("/api/integrations/woocommerce/sync").status_code == 409  # nothing connected


@respx.mock
def test_register_webhooks_skips_localhost_and_duplicates(client, session):
    credstore.save(session, credstore.Creds(BASE, "ck", "cs"))
    assert client.post("/api/integrations/woocommerce/webhooks/register", json={"public_url": "http://localhost:8000"}).status_code == 422
    respx.get(f"{BASE}/wp-json/wc/v3/webhooks").respond(200, json=[{"topic": "order.created", "delivery_url": "https://pulse.example.com/api/webhooks/woocommerce"}])
    post = respx.post(f"{BASE}/wp-json/wc/v3/webhooks").respond(201, json={"id": 1})
    r = client.post("/api/integrations/woocommerce/webhooks/register", json={"public_url": "https://pulse.example.com"}).json()
    assert r["created"] == 4 and r["already_registered"] == 1 and post.call_count == 4
    sent = json.loads(post.calls[0].request.content)
    assert sent["secret"] == credstore.webhook_secret(session) and sent["status"] == "active"
