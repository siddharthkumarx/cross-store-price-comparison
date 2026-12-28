"""Reading a chain's page and file over HTTP (crossprice.reading), without the network."""

from __future__ import annotations

import asyncio

import httpx

from crossprice.chains import Chain
from crossprice.polite import EdgeGuard, PoliteConfig
from crossprice.reading import ChainRead, read_chain
from tests.fakes import FakeTime, Handler
from tests.lists import GOODS, T0, A, price_file

CHAIN = Chain(A, "Drugstore A", "drugstore", "https://shop.example/lists", "Zagreb")
PAGE = (
    '<a href="https://files.example/x_Zagreb_1_20261228_0601.csv?sig=1">today</a>'
    '<a href="https://files.example/x_Zagreb_2_20261229_0601.csv?sig=2">tomorrow</a>'
)


def get(handler: Handler) -> tuple[ChainRead, list[str]]:
    seen: list[str] = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return handler(request)

    async def go() -> ChainRead:
        fake = FakeTime()
        edge = EdgeGuard(sleep=fake.sleep, clock=fake.clock, store_scoped=True, retry_429=False)
        async with httpx.AsyncClient(transport=httpx.MockTransport(record)) as client:
            return await read_chain(client, CHAIN, T0, PoliteConfig(delay_s=3.0), edge)

    return asyncio.run(go()), seen


def shop(request: httpx.Request) -> httpx.Response:
    if request.url.path == "/robots.txt":
        return httpx.Response(200, text="User-agent: *\nDisallow: /cart\n")
    if request.url.host == "shop.example":
        return httpx.Response(200, html=PAGE)
    return httpx.Response(200, content=price_file(A, GOODS))


def test_one_page_and_one_file_with_robots_first() -> None:
    got, seen = get(shop)
    assert got.problem == ""
    assert got.stats.with_barcode == len(got.rows) == 7
    assert seen == [
        "https://shop.example/robots.txt",
        "https://shop.example/lists",
        "https://files.example/robots.txt",
        "https://files.example/x_Zagreb_1_20261228_0601.csv?sig=1",
    ]
    assert got.report()["file_date"] == "2026-12-28T06:01+01:00"


def test_a_refusal_is_a_problem_not_a_crash() -> None:
    def refuses(request: httpx.Request) -> httpx.Response:
        return shop(request) if request.url.path == "/robots.txt" else httpx.Response(403)

    got, seen = get(refuses)
    assert "http 403" in got.problem
    assert len(seen) == 2  # asked once
    assert got.report()["status"] == "failed"


def test_robots_and_a_missing_branch() -> None:
    def closed(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /\n")
        raise AssertionError("asked against robots.txt")

    assert "robots.txt disallows" in get(closed)[0].problem

    def other_branch(request: httpx.Request) -> httpx.Response:
        answer = shop(request)
        return (
            httpx.Response(200, html=PAGE.replace("Zagreb", "Split"))
            if (request.url.path == "/lists")
            else answer
        )

    assert get(other_branch)[0].problem == "no price file of our branch among 2 on the page"


def test_a_file_without_barcodes_is_a_problem() -> None:
    def empty(request: httpx.Request) -> httpx.Response:
        if request.url.host == "files.example" and request.url.path != "/robots.txt":
            return httpx.Response(200, text="naziv;MPC;barkod\nKrema;1,00;\n")
        return shop(request)

    assert get(empty)[0].problem == "the file has no row with a usable barcode"
