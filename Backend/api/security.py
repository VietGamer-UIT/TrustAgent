"""HTTP hardening in one ASGI middleware: request ids, security headers, generic 500s,
API-key auth per tenant, a limit on wrong keys per client address, per-tenant rate limit and request body size limit.

Kept as a single middleware so the order of these checks is fixed and visible here.
"""

from __future__ import annotations

import hmac
import json
import logging
import re
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Mapping

from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

API_KEY_HEADER = "x-api-key"
INSECURE_DEV_TENANT = "dev"
_TENANT_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
MIN_KEY_LENGTH = 16

SECURITY_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    # JSON only: nothing may be cached by a shared proxy, framed or run as a page.
    ("Cache-Control", "no-store"),
    ("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'"),
)
GENERIC_500 = "Lỗi hệ thống. Vui lòng thử lại sau và gửi kèm mã request_id nếu cần hỗ trợ."


def parse_api_keys(raw: str) -> dict[str, str]:
    """Parse `tenant:key,tenant:key` into {key: tenant}. A tenant may hold several keys (rotation)."""
    keys: dict[str, str] = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        tenant, sep, key = item.partition(":")
        tenant, key = tenant.strip(), key.strip()
        if not sep or not _TENANT_RE.match(tenant):
            raise ValueError(
                "TRUSTAGENT_API_KEYS: each entry must look like tenant:key (tenant = letters, digits, _.-)"
            )
        if len(key) < MIN_KEY_LENGTH:
            raise ValueError(f"TRUSTAGENT_API_KEYS: key for tenant '{tenant}' is shorter than {MIN_KEY_LENGTH} chars")
        if key in keys:
            raise ValueError("TRUSTAGENT_API_KEYS: the same key is listed twice")
        keys[key] = tenant
    return keys


class RateLimiter:
    """Sliding one-minute window per tenant, in process memory.

    Each worker process counts on its own, so with N uvicorn workers a tenant can make up to
    N x limit requests per minute. Good enough for a single-instance pilot.
    """

    def __init__(self, per_minute: int) -> None:
        self.per_minute = per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._swept = float("-inf")

    def retry_after(self, tenant: str, now: float | None = None) -> int:
        """Record a hit; return 0 if allowed, else seconds until the oldest hit leaves the window."""
        wait = self.blocked_for(tenant, now)
        if not wait and self.per_minute > 0:
            self._hits[tenant].append(time.monotonic() if now is None else now)
        return wait

    def blocked_for(self, key: str, now: float | None = None) -> int:
        """Seconds until `key` may try again (0 = now), without recording a hit."""
        if self.per_minute <= 0:
            return 0
        now = time.monotonic() if now is None else now
        hits = self._hits.get(key)
        if not hits:
            return 0
        while hits and now - hits[0] >= 60:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return 0
        return max(1, int(60 - (now - hits[0])) + 1) if len(hits) >= self.per_minute else 0

    def record(self, key: str, now: float | None = None) -> None:
        if self.per_minute <= 0:
            return
        now = time.monotonic() if now is None else now
        if now - self._swept >= 60:
            # Once a minute, forget keys with no hit in the last minute: memory stays bounded by the keys active
            # in about the last two minutes, however many distinct addresses send a wrong key.
            self._swept = now
            for stale in [k for k, hits in self._hits.items() if not hits or now - hits[-1] >= 60]:
                del self._hits[stale]
        self._hits[key].append(now)

    def __len__(self) -> int:
        return len(self._hits)


class SecurityMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        *,
        api_keys: Mapping[str, str],
        allow_insecure_dev: bool,
        public_paths: frozenset[str],
        csp_exempt_paths: frozenset[str] = frozenset(),
        max_body_bytes: int,
        body_limits: Mapping[str, int],
        rate_limit_per_minute: int,
        failed_key_limit_per_minute: int = 10,
        trusted_proxy_hops: int = 0,
    ) -> None:
        self.app = app
        self.api_keys = dict(api_keys)
        self.insecure = allow_insecure_dev and not self.api_keys
        self.public_paths = public_paths
        self.csp_exempt_paths = csp_exempt_paths
        self.max_body_bytes = max_body_bytes
        self.body_limits = dict(body_limits)
        self.limiter = RateLimiter(rate_limit_per_minute)
        self.failures = RateLimiter(failed_key_limit_per_minute)
        self.proxy_hops = trusted_proxy_hops

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS:
                    if name != "Content-Security-Policy" or scope["path"] not in self.csp_exempt_paths:
                        headers.setdefault(name, value)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self._handle(scope, receive, send_with_headers)
        except Exception:
            # Details (traceback, exception text) go to the server log only.
            logger.exception("Unhandled error request_id=%s %s %s", request_id, scope["method"], scope["path"])
            if started:
                raise
            await _send_json(send_with_headers, 500, {"detail": GENERIC_500, "request_id": request_id})

    async def _handle(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope["path"]
        headers = Headers(scope=scope)

        if path not in self.public_paths:
            client = self._client_address(scope, headers)
            locked = self.failures.blocked_for(client)
            if locked:
                await _send_json(
                    send,
                    429,
                    {"detail": "Quá nhiều lần gửi API key sai. Vui lòng thử lại sau."},
                    [("Retry-After", str(locked))],
                )
                return
            tenant = self._tenant_for(headers.get(API_KEY_HEADER, ""))
            if tenant is None:
                self.failures.record(client)
                await _send_json(
                    send,
                    401,
                    {"detail": "Thiếu hoặc sai API key (header X-API-Key)."},
                    [("WWW-Authenticate", "ApiKey")],
                )
                return
            scope["state"]["tenant"] = tenant
            wait = self.limiter.retry_after(tenant)
            if wait:
                await _send_json(
                    send, 429, {"detail": "Quá nhiều yêu cầu. Vui lòng thử lại sau."}, [("Retry-After", str(wait))]
                )
                return

        limit = self.body_limits.get(path, self.max_body_bytes)
        declared = headers.get("content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > limit):
            await _send_json(send, 413, {"detail": f"Dữ liệu gửi lên vượt giới hạn {limit} byte."})
            return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    # FastAPI re-raises HTTPException from body reading, so this becomes a 413 response.
                    raise HTTPException(413, f"Dữ liệu gửi lên vượt giới hạn {limit} byte.")
            return message

        await self.app(scope, limited_receive, send)

    def _client_address(self, scope: Scope, headers: Headers) -> str:
        """The caller's address. Behind N trusted proxies it is the N-th X-Forwarded-For entry from the right: each
        proxy appends the address it saw, so entries further left are whatever the client chose to send."""
        if self.proxy_hops:
            hops = [h.strip() for h in headers.get("x-forwarded-for", "").split(",") if h.strip()]
            if len(hops) >= self.proxy_hops:
                return hops[-self.proxy_hops]
        client = scope.get("client")
        return client[0] if client else "unknown"

    def _tenant_for(self, provided: str) -> str | None:
        if self.insecure:
            return INSECURE_DEV_TENANT
        if not provided:
            return None
        match = None
        for key, tenant in self.api_keys.items():
            # Compare against every key so timing does not reveal which tenant matched.
            if hmac.compare_digest(provided.encode(), key.encode()):
                match = tenant
        return match


async def _send_json(send: Send, status: int, body: dict, extra_headers: list[tuple[str, str]] = ()) -> None:
    payload = json.dumps(body, ensure_ascii=False).encode()
    headers = [(b"content-type", b"application/json; charset=utf-8"), (b"content-length", str(len(payload)).encode())]
    headers += [(k.lower().encode(), v.encode()) for k, v in extra_headers]
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": payload})
