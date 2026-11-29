from app.services import crm
from tests.conftest import make_customer, make_order


def seed(s):
    a = make_customer(s, 1, "Asha"); b = make_customer(s, 2, "Bina"); c = make_customer(s, 3, "Chetan")
    make_order(s, a, 8000, 90); make_order(s, a, 4000.50, 80)           # 12,000.50, inactive
    make_order(s, b, 20000, 5); make_order(s, b, 999, 3, status="cancelled")  # cancelled excluded
    return a, b, c


def test_lifetime_value_excludes_cancelled(session):
    a, b, _ = seed(session)
    st = crm.customer_stats(session, b.id)
    assert st["lifetime_value"] == 20000.0 and st["orders"] == 1
    assert crm.customer_stats(session, a.id)["avg_order_value"] == 6000.25


def test_filters_inactive_and_spend(session):
    seed(session)
    r = crm.list_customers(session, min_spent=10000, inactive_days=60)
    assert [x["name"] for x in r["items"]] == ["Asha Rao"] and r["total"] == 1


def test_min_orders_search_sort_pagination(session):
    seed(session)
    assert crm.list_customers(session, min_orders=2)["total"] == 1
    assert crm.list_customers(session, q="chet")["total"] == 1
    r = crm.list_customers(session, sort="spent", size=1, page=2)
    assert r["total"] == 3 and r["items"][0]["name"] == "Asha Rao"


def test_tags_filter_and_validation(session):
    a, _, _ = seed(session)
    crm.add_tag(session, a.id, "vip"); crm.add_tag(session, a.id, "vip")  # idempotent
    assert crm.list_customers(session, tag="vip")["items"][0]["tags"] == ["vip"]
    import pytest
    with pytest.raises(LookupError):
        crm.add_tag(session, 999, "x")
    with pytest.raises(ValueError):
        crm.add_tag(session, a.id, " ")


def test_dashboard_from_real_records_and_empty(session, client):
    assert client.get("/api/dashboard").json()["empty"] is True
    seed(session)
    d = client.get("/api/dashboard?days=365").json()
    assert d["metrics"]["total_customers"] == 3 and d["metrics"]["total_revenue"] == 32000.5
    assert d["metrics"]["repeat_customers"] == 1 and d["metrics"]["inactive_customers"] == 1


def test_orders_api_and_404(session, client):
    a, _, _ = seed(session)
    r = client.get("/api/orders?status=completed&q=asha").json()
    assert r["total"] == 2
    assert client.get("/api/orders/9999").status_code == 404
    assert client.get(f"/api/customers/{a.id}").json()["stats"]["orders"] == 2
