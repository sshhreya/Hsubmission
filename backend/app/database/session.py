from collections.abc import Iterator
from sqlmodel import Session, create_engine
from app.core.config import settings

_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, pool_pre_ping=True, connect_args=_args)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
