from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.database.session import get_session
from app.main import app
from app.models import Customer, Order, utcnow


@pytest.fixture
def engine():
    eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(eng)
    return eng


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def client(engine):
    def _s():
        with Session(engine) as s:
            yield s
    app.dependency_overrides[get_session] = _s
    yield TestClient(app)
    app.dependency_overrides.clear()


def make_customer(s, ext, first="Asha", email=None):
    c = Customer(external_id=ext, email=email or f"c{ext}@x.com", first_name=first, last_name="Rao")
    s.add(c); s.commit(); s.refresh(c)
    return c


def make_order(s, c, total, days_ago, status="completed", ext=None):
    o = Order(external_id=ext or (10_000 + len(s.execute(__import__("sqlalchemy").select(Order.id)).all())), customer_id=c.id, status=status,
              total=Decimal(str(total)), ordered_at=utcnow() - timedelta(days=days_ago))
    s.add(o); s.commit(); s.refresh(o)
    return o
