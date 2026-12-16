from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from crossprice.polite import (
    RUNNER_REFUSED_HALT,
    EdgeGuard,
    PoliteConfig,
    RobotsDisallowed,
    StoreStopped,
    detect_block,
    parse_retry_after,
)
from tests.fakes import ROBOTS_SHOPIFY, Handler, session_for


def run[T](coro: Coroutine[Any, Any, T]) -> T:
    return asyncio.run(coro)


def robots_then(handler: Handler, robots: str = ROBOTS_SHOPIFY) -> Handler:
    def inner(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return handler(request)

    return inner


# -- detect_block ---------------------------------------------------------------
@pytest.mark.parametrize(
    ("status", "url", "body", "expected"),
    [
        (200, "https://s.example/products.json", '{"products": []}', None),
        (403, "https://s.example/products.json", "nope", "http 403"),
        (503, "https://s.example/x", "<title>Just a moment...</title>", "cloudflare challenge"),
        (200, "https://s.example/challenge", "", "shopify bot challenge"),
        (200, "https://s.example/password", "", "storefront password page"),
        (200, "https://s.example/x", "<div id='px-captcha'>", "perimeterx captcha"),
        # Passive bot-management script on a normal page is not a block.
        (200, "https://s.example/x", "/cdn-cgi/challenge-platform/scripts/jsd/main.js", None),
        (200, "https://s.example/challenges-guide", "", None),
    ],
)
def test_detect_block(status: int, url: str, body: str, expected: str | None) -> None:
    assert detect_block(status, url, body) == expected


def test_parse_retry_after() -> None:
    now = datetime(2026, 11, 3, 12, 0, 0, tzinfo=UTC)
    assert parse_retry_after("30") == 30.0
    assert parse_retry_after("Tue, 03 Nov 2026 12:01:00 GMT", now=now) == 60.0
    assert parse_retry_after("garbage") is None
    assert parse_retry_after(None) is None


# -- robots -------------------------------------------------------------------
def test_robots_rules_and_country_param() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": []})

    session, _, seen = session_for(robots_then(handler))
    run(session.load_robots())
    assert session.robots.status == "ok"
    assert session.allowed("/products.json", {"limit": 250, "page": 1})
    assert session.allowed("/products/tee.js")
    assert not session.allowed("/products/tee-remote")
    assert not session.allowed("/collections/all", {"sort_by": "price"})
    run(session.get("/products.json", {"limit": 250}))
    assert seen[-1].url.params["country"] == "US"
    with pytest.raises(RobotsDisallowed):
        run(session.get("/cart"))


def test_robots_404_allows_everything() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="not found")

    session, _, _ = session_for(handler)
    run(session.load_robots())
    assert session.robots.status == "missing-4xx"
    assert session.allowed("/anything")


def test_robots_5xx_disallows_everything() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="boom")

    session, _, _ = session_for(handler, config=PoliteConfig(delay_s=3.0, jitter_s=0))
    run(session.load_robots())
    assert session.robots.status == "unreachable"
    assert not session.allowed("/products.json")


def test_crawl_delay_raises_spacing() -> None:
    robots = "User-agent: *\nCrawl-delay: 10\nDisallow: /cart\n"

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": []})

    session, fake, _ = session_for(robots_then(handler, robots))
    run(session.load_robots())
    run(session.get("/products.json"))
    run(session.get("/products.json"))
    assert session.robots.crawl_delay_s == 10.0
    assert fake.sleeps
    assert min(fake.sleeps) >= 10.0


# -- pacing, retries, stops -----------------------------------------------------
def test_requests_are_spaced_with_jitter() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": []})

    cfg = PoliteConfig(delay_s=3.0, jitter_s=2.0)
    session, fake, _ = session_for(robots_then(handler), config=cfg)
    run(session.load_robots())
    for _ in range(3):
        run(session.get("/products.json"))
    assert len(fake.sleeps) == 3
    assert all(3.0 <= s <= 5.0 for s in fake.sleeps)


def test_retry_after_is_honoured_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "17"})
        return httpx.Response(200, json={"products": []})

    session, fake, _ = session_for(robots_then(handler))
    run(session.load_robots())
    resp = run(session.get("/products.json"))
    assert resp.status_code == 200
    assert session.retries_made == 1
    assert any(s >= 17.0 for s in fake.sleeps)


def test_long_retry_after_stops_store() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "3600"})

    session, _, seen = session_for(robots_then(handler))
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="too long"):
        run(session.get("/products.json"))
    n = len(seen)
    with pytest.raises(StoreStopped):
        run(session.get("/products.json"))
    assert len(seen) == n  # a stopped store makes no further requests


def test_no_retry_on_404() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    session, _, _ = session_for(robots_then(handler))
    run(session.load_robots())
    resp = run(session.get("/products/missing.js"))
    assert resp.status_code == 404
    assert session.retries_made == 0


def test_5xx_retries_are_bounded() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(502)

    cfg = PoliteConfig(delay_s=3.0, jitter_s=0.0, max_attempts=3)
    session, _, seen = session_for(robots_then(handler), config=cfg)
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="retries exhausted: http 502"):
        run(session.get("/products.json"))
    assert len([r for r in seen if r.url.path == "/products.json"]) == 3


def test_network_errors_are_retried() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("reset", request=request)
        return httpx.Response(200, json={"products": []})

    session, _, _ = session_for(robots_then(handler))
    run(session.load_robots())
    assert run(session.get("/products.json")).status_code == 200


def test_challenge_page_stops_store() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text="<script>window._cf_chl_opt={}</script>")

    session, _, _ = session_for(robots_then(handler))
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="cloudflare challenge"):
        run(session.get("/products.json"))
    assert session.stopped_reason


def test_redirect_to_canonical_host() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "shop.example":
            return httpx.Response(301, headers={"Location": "https://www.shop.example/robots.txt"})
        return httpx.Response(200, text=ROBOTS_SHOPIFY)

    session, _, _ = session_for(handler)
    run(session.load_robots())
    assert session.base_url == "https://www.shop.example"


# -- edge guard ---------------------------------------------------------------
def test_edge_guard_paces_all_stores_together() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"products": []})

    a, fake, _ = session_for(robots_then(handler), base_url="https://a.example")
    edge = EdgeGuard(interval_s=2.0, jitter_s=0.0, sleep=fake.sleep, clock=fake.clock)
    b, _, _ = session_for(robots_then(handler), base_url="https://b.example")
    b.clock, b.sleep = fake.clock, fake.sleep
    a.edge = b.edge = edge
    run(a.load_robots())
    run(b.load_robots())  # different store, but must still wait for the edge
    assert fake.sleeps == [2.0]


def test_edge_guard_trips_after_blocks_on_several_stores() -> None:
    def blocked(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, text="<title>Just a moment...</title>")

    fake_edge = EdgeGuard(interval_s=0.0, jitter_s=0.0, trip_after=3)
    sessions = []
    for host in ("a", "b", "c"):
        s, _, _ = session_for(blocked, base_url=f"https://{host}.example")
        s.edge = fake_edge
        run(s.load_robots())
        assert s.stopped_reason is not None
        assert s.stopped_reason.startswith("blocked: cloudflare challenge")
        sessions.append(s)
    assert fake_edge.halted_reason is not None

    def ok(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="User-agent: *\nDisallow: /cart\n")

    fresh, _, seen = session_for(ok, base_url="https://d.example")
    fresh.edge = fake_edge
    run(fresh.load_robots())
    assert seen == []  # halted run sends nothing more
    assert fresh.stopped_reason is not None
    assert fresh.stopped_reason.startswith("run halted")


def test_challenge_with_long_retry_after_counts_as_block() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, headers={"Retry-After": "3600"}, text="<script>window._cf_chl_opt={}</script>"
        )

    session, _, _ = session_for(robots_then(handler))
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="blocked: cloudflare challenge"):
        run(session.get("/products.json"))


def test_retry_details_name_the_request_kind_and_retry_after() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "7"})
        return httpx.Response(200, json={})

    session, _, _ = session_for(robots_then(handler))
    run(session.load_robots())
    run(session.get("/products/tee.js"))
    assert session.retry_causes == ["http 429"]
    assert session.retry_details == ["http 429 on product .js, retry-after 7s"]


def test_a_429_at_one_store_pauses_every_store() -> None:
    calls = {"a": 0}

    def a_handler(request: httpx.Request) -> httpx.Response:
        calls["a"] += 1
        if calls["a"] == 1:
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(200, json={})

    def b_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    a, fake, _ = session_for(robots_then(a_handler), base_url="https://a.example")
    b, _, _ = session_for(robots_then(b_handler), base_url="https://b.example")
    b.clock, b.sleep = fake.clock, fake.sleep
    edge = EdgeGuard(interval_s=2.0, jitter_s=0.0, sleep=fake.sleep, clock=fake.clock)
    a.edge = b.edge = edge
    run(a.load_robots())
    run(b.load_robots())

    async def both() -> None:
        await a.get("/products.json")  # 429, Retry-After 60, then succeeds
        before = fake.now
        await b.get("/products.json")  # must also wait out the cooldown
        assert fake.now >= before

    t0 = fake.now
    run(both())
    assert edge.throttle_events == 1
    assert edge.current_interval_s == 3.0  # 2.0 x 1.5
    assert fake.now - t0 >= 60.0
    assert edge.cooldown_s >= 55.0


def test_edge_interval_eases_back_after_successes() -> None:
    fake_now = {"t": 0.0}
    edge = EdgeGuard(interval_s=2.0, ease_after=3, clock=lambda: fake_now["t"])
    edge.throttled(10.0)
    edge.throttled(10.0)
    assert edge.current_interval_s == 4.5
    for _ in range(3):
        edge.succeeded()
    assert edge.current_interval_s == 3.0
    for _ in range(6):
        edge.succeeded()
    assert edge.current_interval_s == 2.0  # never below the base


def test_time_budget_stops_new_requests() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    session, fake, seen = session_for(robots_then(handler))
    session.edge = EdgeGuard(
        interval_s=0.0, jitter_s=0.0, deadline=fake.now + 5, sleep=fake.sleep, clock=fake.clock
    )
    run(session.load_robots())
    fake.now += 10
    with pytest.raises(StoreStopped, match="time budget"):
        run(session.get("/products.json"))
    assert len(seen) == 1  # only robots.txt


def test_request_log_records_time_kind_and_status() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    session, fake, _ = session_for(robots_then(handler))
    session.edge = EdgeGuard(interval_s=0.0, jitter_s=0.0, sleep=fake.sleep, clock=fake.clock)
    run(session.load_robots())
    run(session.get("/products.json"))
    assert [(k, s) for _, k, s in session.request_log] == [
        ("robots.txt", "200"),
        ("products.json", "200"),
    ]
    assert session.request_log[1][0] >= 3.0  # seconds since run start


def test_persistent_throttling_halts_the_run() -> None:
    edge = EdgeGuard(interval_s=1.0, max_consecutive_429=3, clock=lambda: 0.0)
    edge.throttled(60)
    edge.throttled(60)
    edge.succeeded()  # a success resets the streak
    edge.throttled(60)
    edge.throttled(60)
    assert edge.halted_reason is None
    edge.throttled(60)
    assert edge.halted_reason == "run halted: edge throttling persisted (3 429s in a row)"


def test_per_host_gap_below_three_seconds_is_refused() -> None:
    with pytest.raises(ValueError, match="at least 3"):
        PoliteConfig(delay_s=2.9)


def test_user_agent_names_the_project() -> None:
    from crossprice.polite import ROBOTS_AGENT, USER_AGENT

    assert USER_AGENT.startswith("cross-store-price-comparison/")
    assert "github.com/siddharthkumarx/cross-store-price-comparison" in USER_AGENT
    assert ROBOTS_AGENT == "cross-store-price-comparison"


# INC-007: the hosts of real 429 streaks in the run log (data/runs.jsonl), in order.
# 8 Dec 2026: four large catalogs refused page 5 on their own, the other seven read.
DEC_8 = [
    ("credo-beauty", 429), ("safe-chic", 200), ("cos-bar", 429), ("ohlolly", 200),
    ("ayla-beauty", 200), ("safe-chic", 200), ("ohlolly", 200), ("thirteen-lune", 200),
    ("safe-chic", 429), ("dermsilk", 200), ("thirteen-lune", 200), ("credo-beauty", 429),
    ("dermsilk", 200), ("cos-bar", 429), ("thirteen-lune", 200), ("dermsilk", 200),
    ("safe-chic", 429), ("thirteen-lune", 200), ("dermsilk", 200), ("credo-beauty", 429),
    ("thirteen-lune", 200), ("cos-bar", 429), ("dermsilk", 200), ("safe-chic", 429),
    ("dermsilk", 429), ("credo-beauty", 429), ("cos-bar", 429), ("safe-chic", 429),
    ("dermsilk", 429), ("dermsilk", 429), ("dermsilk", 429),
]  # fmt: skip
# 2 Dec 2026, 08:00 run: five stores in a row refused their product .js.
DEC_2 = [
    ("soko-glam", 429), ("ayla-beauty", 429), ("credo-beauty", 429),
    ("the-choosy-chick", 429), ("petit-vour", 429),
]  # fmt: skip


def _replay(edge: EdgeGuard, log: list[tuple[str, int]]) -> list[bool]:
    paused = []
    for host, status in log:
        if status == 429:
            paused.append(edge.throttled(60, host))
        else:
            edge.succeeded()
    return paused


def test_store_scoped_8_dec_pattern_does_not_halt_the_run() -> None:
    old = EdgeGuard(interval_s=2.0, clock=lambda: 0.0)
    _replay(old, DEC_8)
    assert old.halted_reason == "run halted: edge throttling persisted (8 429s in a row)"

    edge = EdgeGuard(interval_s=2.0, clock=lambda: 0.0, store_scoped=True)
    paused = _replay(edge, DEC_8)
    assert edge.halted_reason is None
    # Up to the final streak, never three stores in a row: the run kept its pace.
    assert not any(paused[:-8])
    assert paused[-8:] == [False, False, True, True, True, True, True, True]
    assert edge.throttle_events == 16


def test_store_scoped_five_stores_in_a_row_halt_the_run() -> None:
    edge = EdgeGuard(interval_s=2.0, clock=lambda: 0.0, store_scoped=True)
    assert _replay(edge, DEC_2) == [False, False, True, True, True]
    assert edge.halted_reason == f"{RUNNER_REFUSED_HALT} (5 stores in a row answered 429)"


def test_store_scoped_one_store_never_pauses_or_halts_the_run() -> None:
    edge = EdgeGuard(interval_s=2.0, clock=lambda: 0.0, store_scoped=True)
    assert not any(_replay(edge, [("dermsilk", 429)] * 20 + [("cos-bar", 429)] * 20))
    assert edge.halted_reason is None
    assert edge.current_interval_s == 2.0
    assert edge.cooldown_s == 0.0


def test_store_scoped_a_429_at_one_store_does_not_pause_another() -> None:
    calls = {"a": 0}

    def a_handler(request: httpx.Request) -> httpx.Response:
        calls["a"] += 1
        if calls["a"] == 1:
            return httpx.Response(429, headers={"Retry-After": "60"})
        return httpx.Response(200, json={})

    def b_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={})

    a, fake, _ = session_for(robots_then(a_handler), base_url="https://a.example")
    b, _, _ = session_for(robots_then(b_handler), base_url="https://b.example")
    b.clock, b.sleep = fake.clock, fake.sleep
    edge = EdgeGuard(
        interval_s=2.0, jitter_s=0.0, sleep=fake.sleep, clock=fake.clock, store_scoped=True
    )
    a.edge = b.edge = edge
    run(a.load_robots())
    run(b.load_robots())
    t0 = fake.now
    run(b.get("/products.json"))  # b is not held up by a's Retry-After ...
    a.config = PoliteConfig(delay_s=3.0, jitter_s=0.0, max_attempts=1)
    with pytest.raises(StoreStopped, match="retries exhausted"):
        run(a.get("/products.json"))
    run(b.get("/products.json"))
    assert fake.now - t0 < 60.0  # ... before or after it
    assert edge.current_interval_s == 2.0
    assert edge.cooldown_s == 0.0


# INC-008: 15 Dec 2026, 12:05 run (data/runs.jsonl): the answers in the order they came.
# Three stores refused catalog page 2 and two page 4; each was retried, and their
# retries held all five read slots, so five refused stores came in a row with no other
# store asked in between. The run halted although no store had refused us outright.
DEC_15 = [
    ("ayla-beauty", 200), ("soko-glam", 200), ("the-choosy-chick", 200),
    ("credo-beauty", 200), ("petit-vour", 200), ("ayla-beauty", 200),
    ("soko-glam", 200), ("the-choosy-chick", 200), ("credo-beauty", 200),
    ("petit-vour", 200), ("ayla-beauty", 429), ("soko-glam", 429),
    ("the-choosy-chick", 200), ("safe-chic", 200), ("credo-beauty", 429),
    ("cos-bar", 200), ("safe-chic", 200), ("cos-bar", 200),
    ("safe-chic", 200), ("cos-bar", 200), ("safe-chic", 200),
    ("cos-bar", 200), ("safe-chic", 429), ("cos-bar", 429),
    ("ayla-beauty", 429), ("soko-glam", 429), ("credo-beauty", 429),
]  # fmt: skip


def test_15_dec_retries_made_five_refused_stores_in_a_row() -> None:
    edge = EdgeGuard(interval_s=2.0, clock=lambda: 0.0, store_scoped=True)
    _replay(edge, DEC_15)
    assert edge.halted_reason == f"{RUNNER_REFUSED_HALT} (5 stores in a row answered 429)"
    # The last three refusals are retries of stores that had already refused.
    first_429 = [h for i, (h, s) in enumerate(DEC_15) if s == 429 and (h, 429) not in DEC_15[:i]]
    assert len(first_429) == 5
    assert DEC_15[-3:] == [(h, 429) for h in first_429[:3]]


def test_15_dec_without_retries_does_not_halt() -> None:
    # What the daily run sends now: a store that answered 429 is not asked again.
    no_retries = [(h, s) for i, (h, s) in enumerate(DEC_15) if (h, 429) not in DEC_15[:i]]
    assert len(no_retries) == len(DEC_15) - 3
    edge = EdgeGuard(interval_s=2.0, clock=lambda: 0.0, store_scoped=True, retry_429=False)
    assert not any(_replay(edge, no_retries))
    assert edge.halted_reason is None


def test_a_429_is_not_retried_when_retry_429_is_off() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(429, headers={"Retry-After": "5"})

    session, fake, _ = session_for(robots_then(handler))
    session.edge = EdgeGuard(
        interval_s=0.0, jitter_s=0.0, sleep=fake.sleep, clock=fake.clock,
        store_scoped=True, retry_429=False,
    )  # fmt: skip
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="not retried"):
        run(session.get("/products.json"))
    with pytest.raises(StoreStopped, match="not retried"):
        run(session.get("/products.json", {"page": 2}))  # the store stays stopped
    assert seen == ["/products.json"]
    assert session.retries_made == 0
    assert session.edge.throttle_events == 1


def test_no_request_after_a_halt_that_came_during_the_wait() -> None:
    # 15 Dec: four requests went out after the halt, from stores already waiting.
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(429, headers={"Retry-After": "60"})

    session, fake, _ = session_for(robots_then(handler))
    edge = EdgeGuard(interval_s=0.0, jitter_s=0.0, clock=fake.clock, store_scoped=True)

    async def sleep_then_halt(seconds: float) -> None:
        await fake.sleep(seconds)
        if seconds >= 60:  # another store's 429 halts the run while this one waits
            edge.halted_reason = f"{RUNNER_REFUSED_HALT} (5 stores in a row answered 429)"

    session.sleep = edge.sleep = sleep_then_halt
    session.edge = edge
    run(session.load_robots())
    with pytest.raises(StoreStopped, match="run halted"):
        run(session.get("/products.json"))
    assert seen == ["/products.json"]  # the retry after the 60 s wait is never sent
