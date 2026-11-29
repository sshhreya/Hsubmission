import logging
import time
from collections.abc import Callable, Iterator

import httpx

# httpx logs full URLs at INFO, which would include keys when query-string auth is used
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


class WooError(Exception): ...
class WooAuthError(WooError): ...


class WooClient:
    """WooCommerce REST client. Reads customers/orders only; the single write we ever make is
    registering Pulse's own webhooks (configuration, not customer or order data)."""

    def __init__(self, base_url: str, key: str, secret: str, verify_ssl: bool = True, retries: int = 3,
                 sleep: Callable[[float], None] = time.sleep):
        self.base, self.key, self.secret = base_url.rstrip("/"), key, secret
        self.verify, self.retries, self.sleep = verify_ssl, retries, sleep
        self.qs_auth = self.base.startswith("http://")  # no TLS: WooCommerce accepts keys as query params
        self.rest_route = False                          # plain permalinks: /index.php?rest_route=/wc/v3/...

    def _target(self, path: str, params: dict | None) -> tuple[str, dict]:
        p = dict(params or {})
        if self.qs_auth:
            p.update(consumer_key=self.key, consumer_secret=self.secret)
        if self.rest_route:
            p["rest_route"] = f"/wc/v3/{path}"
            return f"{self.base}/index.php", p
        return f"{self.base}/wp-json/wc/v3/{path}", p

    def _request(self, method: str, path: str, params: dict | None = None, body: dict | None = None) -> httpx.Response:
        last: Exception | None = None
        attempt, switched = 0, False
        while attempt < self.retries:
            url, p = self._target(path, params)
            try:
                with httpx.Client(auth=None if self.qs_auth else (self.key, self.secret), timeout=20,
                                  verify=self.verify, follow_redirects=True) as c:
                    r = c.request(method, url, params=p, json=body)
                if r.status_code == 404 and not self.rest_route and not switched:
                    self.rest_route = switched = True
                    continue
                if r.status_code in (401, 403):
                    if not self.qs_auth:  # some hosts strip the Authorization header
                        self.qs_auth = True
                        continue
                    raise WooAuthError("WooCommerce rejected the API keys. Check they are correct and have the permission needed (Read for sync, Read/Write to register webhooks).")
                if r.status_code == 404:
                    raise WooError("WooCommerce REST API not found at this URL. Check the store URL and that WooCommerce is active.")
                if r.status_code == 429 or r.status_code >= 500:
                    last = WooError(f"WooCommerce returned {r.status_code}")
                else:
                    r.raise_for_status()
                    return r
            except WooError:
                raise
            except httpx.TransportError as e:
                last = WooError(f"Could not reach the store ({type(e).__name__}). Check the URL, and for self-signed local HTTPS untick 'Verify the store’s HTTPS certificate' on the Integrations page.")
            except httpx.HTTPStatusError as e:
                raise WooError(f"WooCommerce returned {e.response.status_code}") from e
            attempt += 1
            self.sleep(0.5 * 2 ** (attempt - 1))  # exponential backoff
        raise last or WooError("Request failed")

    def validate(self) -> None:
        self._request("GET", "customers", {"per_page": 1})
        self._request("GET", "orders", {"per_page": 1})

    def paginate(self, path: str, params: dict | None = None) -> Iterator[list[dict]]:
        """Yield one page at a time so large stores never sit fully in memory."""
        page, total_pages = 1, 1
        while page <= total_pages:
            r = self._request("GET", path, {**(params or {}), "per_page": 100, "page": page})
            total_pages = int(r.headers.get("X-WP-TotalPages", 1))
            yield r.json()
            page += 1

    def get_json(self, path: str, params: dict | None = None):
        return self._request("GET", path, params).json()

    def post_json(self, path: str, body: dict):
        return self._request("POST", path, None, body).json()
