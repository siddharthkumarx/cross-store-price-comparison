"""Polite HTTP access to a single store.

Reused from the store monitor F1 (github.com/siddharthkumarx/ecommerce-price-monitor),
where every rule below was proven on live runs (its INC-001, INC-004, INC-005).
Rules enforced here (docs/decisions.md D-004):

* robots.txt is fetched first and every request is checked against it
  (RFC 9309 semantics via Protego, including ``*`` and ``$`` wildcards).
* Requests to one store are spaced by a base delay plus random jitter; a larger
  ``Crawl-delay`` from robots.txt wins.
* Retries happen only for HTTP 429, HTTP 5xx and network errors, with
  exponential backoff. ``Retry-After`` is honoured; if it asks for longer than
  ``max_retry_after_s`` the store is stopped instead of waiting.
* A block or challenge page stops the store for the rest of the run: every
  later call raises :class:`StoreStopped` without touching the network.
"""

from __future__ import annotations

import asyncio
import email.utils
import random
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlencode, urlsplit

import httpx
from protego import Protego

USER_AGENT = (
    "cross-store-price-comparison/0.1 "
    "(+https://github.com/siddharthkumarx/cross-store-price-comparison)"
)
ROBOTS_AGENT = "cross-store-price-comparison"
# Owner rule: at least 3 s between two requests to the same host.
MIN_HOST_GAP_S = 3.0

Expect = Literal["json", "html", "text"]

# Markers that only appear on challenge / interstitial pages, never on a normal
# storefront page. Checked against the first 32 KiB of the body, lower-cased.
# Deliberately excludes passive bot-management scripts that ship on normal pages
# (for example Cloudflare's /cdn-cgi/challenge-platform/scripts/jsd/main.js).
_CHALLENGE_MARKERS: tuple[tuple[str, str], ...] = (
    ("window._cf_chl_opt", "cloudflare challenge"),
    ("<title>just a moment...</title>", "cloudflare challenge"),
    ("<title>attention required! | cloudflare</title>", "cloudflare block"),
    ("px-captcha", "perimeterx captcha"),
    ("captcha-delivery.com", "datadome captcha"),
    ("_incapsula_resource", "imperva challenge"),
    ("sgcaptcha", "siteground captcha"),
)
_BLOCK_PATHS: tuple[tuple[str, str], ...] = (
    ("/challenge", "shopify bot challenge"),
    ("/password", "storefront password page"),
)


class StoreStopped(Exception):
    """The store is stopped for this run (block, challenge or exhausted retries)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class RobotsDisallowed(Exception):
    """robots.txt disallows the requested URL for our user agent."""


def detect_block(status: int, final_url: str, body_head: str) -> str | None:
    """Return a reason if the response is a block or challenge page, else ``None``."""
    path = urlsplit(final_url).path.rstrip("/")
    for prefix, reason in _BLOCK_PATHS:
        if path == prefix or path.startswith(prefix + "/"):
            return reason
    lowered = body_head[:32_768].lower()
    for marker, reason in _CHALLENGE_MARKERS:
        if marker in lowered:
            return reason
    if status in (401, 403):
        return f"http {status}"
    return None


def request_kind(url: str) -> str:
    """A coarse, content-free label for a request path, for retry diagnostics."""
    path = urlsplit(url).path
    if path == "/robots.txt":
        return "robots.txt"
    if path == "/products.json":
        return "products.json"
    if path.startswith("/products/") and path.endswith(".js"):
        return "product .js"
    if path.startswith("/products/"):
        return "product page"
    return path.split("/")[1] if "/" in path[1:] else path


def parse_retry_after(value: str | None, now: datetime | None = None) -> float | None:
    """Parse a ``Retry-After`` header (delta-seconds or HTTP-date) into seconds."""
    if value is None:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    now = now or datetime.now(UTC)
    return max(0.0, (when - now).total_seconds())


@dataclass(frozen=True)
class PoliteConfig:
    delay_s: float = 3.0
    jitter_s: float = 2.0
    max_attempts: int = 4
    backoff_base_s: float = 2.0
    max_retry_after_s: float = 120.0
    country: str = "US"

    def __post_init__(self) -> None:
        if self.delay_s < MIN_HOST_GAP_S:
            raise ValueError(f"delay_s must be at least {MIN_HOST_GAP_S} s per host")


@dataclass
class RobotsInfo:
    status: str = "not-fetched"  # ok | missing-4xx | unreachable | not-fetched
    http_status: int | None = None
    crawl_delay_s: float | None = None
    parser: Protego | None = None

    def allows(self, url: str) -> bool:
        if self.status == "missing-4xx":
            return True
        if self.status != "ok" or self.parser is None:
            return False
        return bool(self.parser.can_fetch(url, ROBOTS_AGENT))


Sleep = Callable[[float], Awaitable[None]]

# Store-scoped 429s (INC-007). A 429 is one store's answer unless this many different
# stores answer 429 in a row, with no success in between: then the whole run pauses.
RUN_WIDE_HOSTS = 3
# This many different stores in a row: the runner's IP is refused, the run halts.
RUNNER_REFUSED_HOSTS = 5
RUNNER_REFUSED_HALT = "run halted: the runner was refused"
# The daily run does not retry a 429 (INC-008, D-021): the store stops for this run.
THROTTLED_STOP = "throttled: http 429, not retried this run"


@dataclass
class EdgeGuard:
    """Run-wide pacing and circuit breaker shared by every store session.

    Shopify throttles per client IP across all shops on its edge, so per-store
    delays alone let the run as a whole go too fast (F1 INC-001), and a 429 from
    any store is a signal for the whole run (F1 INC-004):

    * ``throttled(retry_after)`` pauses **every** store until Retry-After has passed
      and multiplies the run-wide interval by ``backoff_factor`` (up to
      ``max_interval_s``);
    * ``succeeded()`` eases the interval back towards ``interval_s`` after
      ``ease_after`` successes in a row;
    * ``deadline`` (monotonic seconds) is the run's time budget: once passed, no
      new request starts and sessions stop with ``run halted: time budget``;
    * ``max_consecutive_429`` 429s in a row with no success in between mean the
      edge refuses this IP for now: the run halts instead of knocking (F1 INC-005).

    ``store_scoped=True`` (the daily run, INC-007): a 429 is first one store's
    answer. Only that store waits (its own session backs off and gives up after
    ``max_attempts``); the run goes on at its normal pace. Only when
    ``RUN_WIDE_HOSTS`` different stores answer 429 in a row, with no success in
    between, is the whole run paused and slowed as above; when
    ``RUNNER_REFUSED_HOSTS`` different stores do, the runner's IP is refused and the
    run halts. Recon and checks keep the run-wide rules above.

    ``retry_429=False`` (the daily run, INC-008, D-021): a 429 means slow down, so the
    store is not asked again in this run. It stops at once with ``THROTTLED_STOP``
    and frees its read slot; the 429 still counts for the pause and halt rules.
    """

    interval_s: float = 2.0
    jitter_s: float = 1.0
    trip_after: int = 4
    window_s: float = 120.0
    backoff_factor: float = 1.5
    max_interval_s: float = 12.0
    ease_after: int = 10
    max_consecutive_429: int = 8
    store_scoped: bool = False
    retry_429: bool = True
    deadline: float | None = None
    sleep: Sleep = asyncio.sleep
    clock: Callable[[], float] = time.monotonic
    rng: random.Random = field(default_factory=random.Random)

    halted_reason: str | None = None
    t0: float = 0.0
    current_interval_s: float = 0.0
    throttle_events: int = 0
    cooldown_s: float = 0.0
    _next_at: float = 0.0
    _streak: int = 0
    _consecutive_429: int = 0
    _streak_hosts: set[str] = field(default_factory=set)
    _blocks: list[tuple[float, str]] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self.current_interval_s = self.current_interval_s or self.interval_s
        self.t0 = self.t0 or self.clock()

    def check_deadline(self) -> None:
        if self.deadline is not None and self.clock() >= self.deadline and not self.halted_reason:
            self.halted_reason = "run halted: time budget reached"

    async def wait_turn(self) -> None:
        async with self._lock:
            wait = self._next_at - self.clock()
            if wait > 0:
                await self.sleep(wait)
            self._next_at = (
                self.clock() + self.current_interval_s + self.rng.uniform(0.0, self.jitter_s)
            )

    def throttled(self, retry_after_s: float, host: str = "") -> bool:
        """Record a 429. Returns whether the whole run was paused for it.

        Outside ``store_scoped`` mode every 429 pauses the run and slows the
        run-wide pace. In it, only a 429 streak across ``RUN_WIDE_HOSTS`` stores does
        (INC-007)."""
        self.throttle_events += 1
        self._streak = 0
        self._consecutive_429 += 1
        self._streak_hosts.add(host)
        if self.store_scoped:
            hosts = len(self._streak_hosts)
            if hosts >= RUNNER_REFUSED_HOSTS and self.halted_reason is None:
                # Several stores in a row refuse: the runner's IP is refused (F1 INC-005).
                self.halted_reason = f"{RUNNER_REFUSED_HALT} ({hosts} stores in a row answered 429)"
            if hosts < RUN_WIDE_HOSTS:
                return False  # one store's own limit: only that store waits (INC-007)
        elif self._consecutive_429 >= self.max_consecutive_429 and self.halted_reason is None:
            # The edge keeps refusing this IP: stop knocking (F1 INC-005).
            self.halted_reason = (
                f"run halted: edge throttling persisted ({self._consecutive_429} 429s in a row)"
            )
        self._pause_run(retry_after_s)
        return True

    def _pause_run(self, retry_after_s: float) -> None:
        until = self.clock() + retry_after_s
        if until > self._next_at:
            self.cooldown_s += until - max(self._next_at, self.clock())
            self._next_at = until
        self.current_interval_s = min(
            self.max_interval_s, self.current_interval_s * self.backoff_factor
        )

    def succeeded(self) -> None:
        self._consecutive_429 = 0
        self._streak_hosts.clear()
        self._streak += 1
        if self._streak >= self.ease_after and self.current_interval_s > self.interval_s:
            self.current_interval_s = max(
                self.interval_s, self.current_interval_s / self.backoff_factor
            )
            self._streak = 0

    def record_block(self, host: str) -> None:
        now = self.clock()
        self._blocks = [(t, h) for t, h in self._blocks if now - t <= self.window_s]
        self._blocks.append((now, host))
        hosts = {h for _, h in self._blocks}
        if len(hosts) >= self.trip_after and self.halted_reason is None:
            self.halted_reason = (
                f"run halted: {len(hosts)} stores blocked within {self.window_s:.0f}s "
                "(edge throttling)"
            )


@dataclass
class StoreSession:
    """Sequential, rate-limited access to one store."""

    client: httpx.AsyncClient
    base_url: str
    config: PoliteConfig = field(default_factory=PoliteConfig)
    sleep: Sleep = asyncio.sleep
    clock: Callable[[], float] = time.monotonic
    rng: random.Random = field(default_factory=random.Random)
    edge: EdgeGuard | None = None

    robots: RobotsInfo = field(default_factory=RobotsInfo)
    stopped_reason: str | None = None
    requests_made: int = 0
    retries_made: int = 0
    retry_causes: list[str] = field(default_factory=list)
    retry_details: list[str] = field(default_factory=list)
    request_log: list[tuple[float, str, str]] = field(default_factory=list)
    _next_at: float = 0.0

    def __post_init__(self) -> None:
        self.base_url = self.base_url.rstrip("/")

    @property
    def host(self) -> str:
        return urlsplit(self.base_url).netloc

    # -- pacing -----------------------------------------------------------
    def _gap(self) -> float:
        base = max(self.config.delay_s, self.robots.crawl_delay_s or 0.0)
        return base + self.rng.uniform(0.0, self.config.jitter_s)

    async def _wait_turn(self) -> None:
        wait = self._next_at - self.clock()
        if wait > 0:
            await self.sleep(wait)

    def _stop(self, reason: str) -> StoreStopped:
        self.stopped_reason = reason
        if self.edge is not None and reason.startswith("blocked"):
            self.edge.record_block(self.host)
        return StoreStopped(reason)

    # -- low level ----------------------------------------------------------
    async def _send(self, url: str, accept: str) -> httpx.Response:
        """Send one GET with retry rules applied. Raises StoreStopped."""
        last_problem = "no attempt"
        kind = request_kind(url)
        retry_after: float | None = None
        for attempt in range(1, self.config.max_attempts + 1):
            if self.edge is not None:
                self.edge.check_deadline()
                if self.edge.halted_reason:
                    raise self._stop(self.edge.halted_reason)
            await self._wait_turn()
            if self.edge is not None:
                await self.edge.wait_turn()
                # A halt or the deadline may have come while this store waited: never
                # send a request after it (INC-008).
                self.edge.check_deadline()
                if self.edge.halted_reason:
                    raise self._stop(self.edge.halted_reason)
            self.requests_made += 1
            t = round(self.clock() - (self.edge.t0 if self.edge is not None else 0.0), 1)
            try:
                resp = await self.client.get(url, headers={"Accept": accept})
            except httpx.TransportError as exc:
                last_problem = f"network error: {type(exc).__name__}"
                self.request_log.append((t, kind, last_problem))
                wait = self.config.backoff_base_s * 2 ** (attempt - 1)
            else:
                self.request_log.append((t, kind, str(resp.status_code)))
                if resp.status_code != 429 and resp.status_code < 500:
                    self._next_at = self.clock() + self._gap()
                    if self.edge is not None:
                        self.edge.succeeded()
                    return resp
                last_problem = f"http {resp.status_code}"
                # A challenge served with 429/503 is a block, not a rate limit: never retry it.
                body_reason = detect_block(resp.status_code, str(resp.url), resp.text)
                if body_reason and body_reason != f"http {resp.status_code}":
                    raise self._stop(f"blocked: {body_reason} ({last_problem})")
                retry_after = parse_retry_after(resp.headers.get("Retry-After"))
                if retry_after is not None and retry_after > self.config.max_retry_after_s:
                    raise self._stop(f"{last_problem}, Retry-After {retry_after:.0f}s too long")
                backoff = self.config.backoff_base_s * 2 ** (attempt - 1)
                wait = max(backoff, retry_after or 0.0)
                if resp.status_code == 429 and self.edge is not None:
                    self.edge.throttled(wait, self.host)
                    if not self.edge.retry_429:
                        raise self._stop(THROTTLED_STOP)
            if attempt < self.config.max_attempts:
                self.retries_made += 1
                self.retry_causes.append(last_problem)
                ra = "-" if retry_after is None else f"{retry_after:g}s"
                self.retry_details.append(f"{last_problem} on {kind}, retry-after {ra}")
                self._next_at = self.clock() + wait + self.rng.uniform(0.0, self.config.jitter_s)
        raise self._stop(f"retries exhausted: {last_problem}")

    # -- public API ---------------------------------------------------------
    async def load_robots(self) -> RobotsInfo:
        """Fetch robots.txt (following redirects to the canonical host)."""
        url = f"{self.base_url}/robots.txt"
        try:
            resp = await self._send(url, "text/plain")
        except StoreStopped as exc:
            # RFC 9309 section 2.3.1.4: unreachable robots.txt means full disallow.
            self.robots = RobotsInfo(status="unreachable")
            if exc.reason.startswith(("blocked", "run halted")):
                self.stopped_reason = f"{exc.reason} (robots.txt)"
            else:
                self.stopped_reason = f"robots.txt unreachable: {exc.reason}"
            return self.robots
        final = urlsplit(str(resp.url))
        self.base_url = f"{final.scheme}://{final.netloc}"
        reason = detect_block(resp.status_code, str(resp.url), resp.text)
        if reason and reason not in ("http 401", "http 403"):
            self.robots = RobotsInfo(status="unreachable", http_status=resp.status_code)
            self._stop(f"blocked: {reason} (robots.txt)")
            return self.robots
        if 400 <= resp.status_code < 500:
            # RFC 9309 section 2.3.1.3: 4xx means no restrictions.
            self.robots = RobotsInfo(status="missing-4xx", http_status=resp.status_code)
            return self.robots
        parser = Protego.parse(resp.text)
        delay = parser.crawl_delay(ROBOTS_AGENT)
        self.robots = RobotsInfo(
            status="ok",
            http_status=resp.status_code,
            crawl_delay_s=float(delay) if delay is not None else None,
            parser=parser,
        )
        # The gap after this request must respect a Crawl-delay we only just learnt.
        self._next_at = self.clock() + self._gap()
        return self.robots

    def url_for(self, path: str, params: Mapping[str, str | int] | None = None) -> str:
        query: dict[str, str | int] = dict(params or {})
        query["country"] = self.config.country
        return f"{self.base_url}{path}?{urlencode(query)}"

    def allowed(self, path: str, params: Mapping[str, str | int] | None = None) -> bool:
        return self.robots.allows(self.url_for(path, params))

    async def get(
        self,
        path: str,
        params: Mapping[str, str | int] | None = None,
        expect: Expect = "json",
    ) -> httpx.Response:
        """GET ``path`` with ``country`` added. Raises RobotsDisallowed / StoreStopped."""
        if self.stopped_reason:
            raise StoreStopped(self.stopped_reason)
        url = self.url_for(path, params)
        if not self.robots.allows(url):
            raise RobotsDisallowed(url)
        accept = {
            "json": "application/json",
            "html": "text/html,application/xhtml+xml",
            "text": "text/plain",
        }[expect]
        resp = await self._send(url, accept)
        reason = detect_block(resp.status_code, str(resp.url), resp.text)
        if reason:
            raise self._stop(f"blocked: {reason}")
        return resp


def make_client(timeout_s: float = 30.0) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8"},
        timeout=httpx.Timeout(timeout_s),
        follow_redirects=True,
        max_redirects=5,
        limits=httpx.Limits(max_connections=32, max_keepalive_connections=16),
    )
