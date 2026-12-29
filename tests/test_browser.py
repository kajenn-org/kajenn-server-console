# Copyright 2026 Softwell S.r.l.
# Licensed under the Apache License, Version 2.0.

"""Exercise the installed UI through ASGI with simulated or server-managed workers."""

import asyncio
import os

import httpx
import pytest
from asgi_lifespan import LifespanManager
from kajenn import AsgiServer
from kajenn.session import Avatar
from test_console import Site

playwright = pytest.importorskip("playwright.async_api")


async def test_restart_confirmation(tmp_path, monkeypatch):
    monkeypatch.setenv("KAJENN_HOME", str(tmp_path))

    live = os.getenv("CHECK_WORKERS") == "1"

    class Local(Site):
        workers = ("billing", "orders") if live else ()
        site_home = tmp_path

    server = AsgiServer(Local)
    tags = ["SERVER_ADMIN"]
    store = server.applications["_auth"].store
    store.save_user({"identity": "test", "status": "confirmed", "tags": tags})
    async with LifespanManager(server, startup_timeout=30, shutdown_timeout=30):
        async with asyncio.timeout(10):
            while not all(
                server.is_enabled(code) for code in ("_auth", *Local.workers)
            ):
                await asyncio.sleep(0.01)
        session = server.session_store.create()
        session.attach_avatar(Avatar("test", tags))
        async with (
            playwright.async_playwright() as pw,
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server), base_url="https://test.local"
            ) as client,
        ):
            browser = await pw.chromium.launch()
            page = await browser.new_page(color_scheme="light")
            page.set_default_timeout(8000)
            posts = []
            allowed = True

            async def handle(route):
                request = route.request
                assert request.url.startswith("https://test.local/")
                if not live and request.url.endswith("/applications/list"):
                    return await route.fulfill(
                        json=[
                            {
                                "code": "billing",
                                "mount": "billing",
                                "state": "enabled",
                                "remote": True,
                                "pid": 502 if posts else 501,
                                "can_restart": allowed,
                            },
                            {
                                "code": "orders",
                                "mount": "orders",
                                "state": "enabled",
                                "remote": True,
                                "pid": 603,
                            },
                        ]
                    )
                if request.url.endswith("/applications/restart"):
                    posts.append(request.post_data_json)
                    if not live:
                        return await route.fulfill(
                            json={"code": "billing", "state": "restarting"}
                        )
                headers = {
                    k: v
                    for k, v in request.headers.items()
                    if k in ("content-type", "origin", "accept")
                }
                response = await client.request(
                    request.method,
                    request.url,
                    headers=headers,
                    content=request.post_data_buffer,
                )
                await route.fulfill(
                    status=response.status_code,
                    body=response.content,
                    content_type=response.headers.get("content-type", "text/plain"),
                )

            client.cookies.set(
                "session_id", session.token, domain="test.local", path="/"
            )
            await page.route("**/*", handle)
            await page.goto("https://test.local/_server/ui/")

            async def select(name):
                await page.get_by_text(name, exact=True).first.click()

            await select("Applications")
            if live:
                before = dict(server.kbus_pids)
                await select("_server")
                assert not await page.get_by_text("Restart", exact=True).is_visible()
                await select("billing")
                await select("Restart")
                await select("Confirm")
                await page.get_by_text("Back online · PID").wait_for(timeout=20000)
                assert posts == [{"code": "billing"}]
                assert server.kbus_pids["billing"] != before["billing"]
                assert server.kbus_pids["orders"] == before["orders"]
                await browser.close()
                return
            await select("orders")
            restart = page.get_by_text("Restart", exact=True)
            assert not await restart.is_visible()
            await select("billing")
            await restart.click()
            await page.get_by_text("Restart billing?", exact=True).wait_for()
            await select("Cancel")
            await page.get_by_text("Confirm", exact=True).wait_for(state="hidden")
            assert not posts
            # Start a new browser interaction for the revoked grant.
            await page.reload()
            await select("Applications")
            await select("billing")
            await restart.click()
            allowed = False
            await select("Confirm")
            await page.get_by_text("No request sent.").wait_for()
            assert not posts
            allowed = True
            await page.emulate_media(color_scheme="dark")
            await page.reload()
            await select("Applications")
            await select("billing")
            await restart.click()
            await select("Confirm")
            await page.get_by_text("Back online · PID 502").wait_for()
            assert posts == [{"code": "billing"}]
            await browser.close()
