import base64
import hashlib
import hmac


def verify_woo_signature(secret: str, body: bytes, signature: str | None) -> bool:
    """WooCommerce signs the raw body: base64(HMAC-SHA256(secret, body))."""
    if not secret or not signature:
        return False
    digest = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
    return hmac.compare_digest(digest, signature)
