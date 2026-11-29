from datetime import datetime, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

import app.models as m
from app.main import app


def _engine():
    return create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)


@pytest.fixture
def session():
    eng = _engine()
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        yield s


def test_health_reports_db_up(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "engine", _engine())
    r = TestClient(app).get("/api/health")
    assert r.status_code == 200 and r.json()["database"] == "up"


def test_health_returns_503_when_db_down(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "engine", create_engine("sqlite:////nonexistent_dir/x.db"))
    assert TestClient(app).get("/api/health").status_code == 503


def test_all_twelve_tables_exist():
    expected = {"customers", "orders", "order_items", "order_status_history", "tags",
                "customer_tags", "notes", "communications", "workflows", "workflow_runs",
                "webhook_events", "sync_state"}
    assert expected <= set(SQLModel.metadata.tables)


def test_external_id_is_unique(session):
    session.add(m.Customer(external_id=1, email="a@x.com")); session.commit()
    session.add(m.Customer(external_id=1, email="b@x.com"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_money_is_decimal(session):
    session.add(m.Customer(external_id=2, email="c@x.com")); session.commit()
    o = m.Order(external_id=9, customer_id=1, status="completed",
                total=Decimal("10000.10"), ordered_at=datetime.now(timezone.utc))
    session.add(o); session.commit(); session.refresh(o)
    assert isinstance(o.total, Decimal) and o.total == Decimal("10000.10")


def test_duplicate_webhook_delivery_rejected(session):
    for _ in range(2):
        session.add(m.WebhookEvent(delivery_id="d1", topic="order.created", signature_valid=True))
    with pytest.raises(IntegrityError):
        session.commit()
