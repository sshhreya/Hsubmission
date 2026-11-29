"""Where the store credentials live: encrypted in the DB (preferred) or env vars. Never returned by any API."""
import secrets
from dataclasses import dataclass

from sqlalchemy import select
from sqlmodel import Session

from app.core import crypto
from app.core.config import settings
from app.models import IntegrationCredential, utcnow


@dataclass
class Creds:
    url: str
    key: str
    secret: str
    verify_ssl: bool = True
    webhook_secret: str = ""


def _row(s: Session):
    return s.execute(select(IntegrationCredential).where(IntegrationCredential.provider == "woocommerce")).scalar_one_or_none()


def get(s: Session) -> Creds | None:
    r = _row(s)
    if r:
        return Creds(r.store_url, crypto.decrypt(r.key_enc), crypto.decrypt(r.secret_enc), r.verify_ssl, crypto.decrypt(r.webhook_secret_enc))
    if settings.woocommerce_url and settings.woocommerce_key and settings.woocommerce_secret:
        return Creds(settings.woocommerce_url.rstrip("/"), settings.woocommerce_key, settings.woocommerce_secret, True, settings.woocommerce_webhook_secret)
    return None


def save(s: Session, c: Creds) -> Creds:
    r = _row(s)
    if r:  # reconnecting keeps the webhook secret so already-registered webhooks keep working
        c.webhook_secret = crypto.decrypt(r.webhook_secret_enc)
    c.webhook_secret = c.webhook_secret or settings.woocommerce_webhook_secret or secrets.token_urlsafe(32)
    r = r or IntegrationCredential(provider="woocommerce", store_url="", key_enc="", secret_enc="", webhook_secret_enc="")
    r.store_url, r.verify_ssl, r.updated_at = c.url, c.verify_ssl, utcnow()
    r.key_enc, r.secret_enc, r.webhook_secret_enc = crypto.encrypt(c.key), crypto.encrypt(c.secret), crypto.encrypt(c.webhook_secret)
    s.add(r); s.commit()
    return c


def clear(s: Session) -> None:
    r = _row(s)
    if r:
        s.delete(r); s.commit()


def webhook_secret(s: Session) -> str:
    c = get(s)
    return (c.webhook_secret if c else "") or settings.woocommerce_webhook_secret
