# Copyright 2026 Softwell S.r.l.
# Licensed under the Apache License, Version 2.0.

"""Integration with the registered management application, without a running network server."""

import asyncio

import httpx
import pytest
from cryptography.fernet import Fernet
from genro_storage import StorageManager
from kajenn import AsgiConfigBuilder, AsgiServer, AuthApplicationBase, RoutedApplication
from kajenn.session import Avatar

from kajenn_serverapp_gui import ConsoleServerApplication


class Site(AsgiConfigBuilder):
    workers = ()

    def main(self, root):
        cfg = root.configuration()
        cfg.server(external_url="https://test.local")
        storage = cfg.storage(
            app=StorageManager, storage_key=Fernet.generate_key().decode()
        )
        storage.local(name="site", base_path=str(self.site_home))
        apps = cfg.applications()
        apps.application(code="_server", app_class=ConsoleServerApplication)
        apps.application(code="_auth", app_class=AuthApplicationBase)
        for code in self.workers:
            apps.application(
                code=code, app_class=RoutedApplication, spawner="subprocess"
            )


@pytest.mark.parametrize("admin", [False, True])
async def test_console(admin, tmp_path, monkeypatch):
    monkeypatch.setenv("KAJENN_HOME", str(tmp_path))

    class TestSite(Site):
        site_home = tmp_path

    server = AsgiServer(TestSite)
    tags = ["SERVER_ADMIN", "SERVER_METRICS"] if admin else []
    store = server.applications["_auth"].store
    store.save_user({"identity": "test", "status": "confirmed", "tags": tags})
    await server.lifespan.startup()
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server), base_url="https://test.local"
        ) as client:
            prefix = "/_server/ui/"
            assert (await client.get(prefix)).status_code == 401
            session = server.session_store.create()
            async with asyncio.timeout(5):
                while not server.is_enabled("_auth"):
                    await asyncio.sleep(0.01)
            session.attach_avatar(Avatar("test", tags))
            client.cookies.clear()
            client.cookies.set("session_id", session.token)
            assert (await client.get("/_server/")).json()["sections"]
            assert (await client.get("/_server/ui-other/")).status_code == 404
            assert (
                await client.get(prefix, headers={"Authorization": "Bearer invalid"})
            ).status_code == 403
            page = await client.get(prefix)
            assert page.status_code == 200 and "pageId" in page.text
            assert (await client.get(prefix + "index_aux.js")).status_code == 200
            assert (await client.post(prefix + "gramlot/upload")).status_code == 404
            assert (await client.get("/_server/k8s/readyz")).text == "ok"
            for name in ("applications/list", "databases/list", "metrics"):
                answer = await client.get("/_server/" + name)
                if admin:
                    assert answer.status_code == 200
                    if name == "applications/list":
                        assert any(row["code"] == "_server" for row in answer.json())
                    if name == "metrics":
                        assert "kajenn_process_pid" in answer.text
                else:
                    assert answer.status_code in (401, 403)
    finally:
        await server.lifespan.shutdown()
