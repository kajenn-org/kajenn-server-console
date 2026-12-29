# Copyright 2026 Softwell S.r.l.
# Licensed under the Apache License, Version 2.0.

"""Authenticated browser console for the Kajenn management API."""

from pathlib import Path

from gramlot_py_server.uvicorn import Application
from kajenn.auth_app.interactive_login import cross_origin_refusal
from kajenn.exceptions import HTTPForbidden, HTTPNotFound, HTTPUnauthorized
from kajenn.server_app.server_app import ServerApplication


class ServerGui:
    """Serve the page and its runtime. The browser reads the site's own HTTP API."""

    def __init__(self, application):
        self.application = application
        self.prefix = f"/{application.mount}/ui"
        self.pages = Application(
            Path(__file__).with_name("pages"),
            mount_path=self.prefix,
            library_source="local",
        )

    async def __call__(self, scope, receive, send):
        session = scope.get("session")
        owner = self.application
        if any(k.lower() == b"authorization" for k, _ in scope.get("headers", [])):
            raise HTTPForbidden("The console uses the browser session")
        await owner.authenticate_scope(scope)
        if session is None or session.avatar() is None or scope.get("auth") is None:
            raise HTTPUnauthorized("Sign in to the site to open the server console")
        if cross_origin_refusal(scope, owner.server.external_url, owner.http_channel):
            raise HTTPForbidden("Cross-origin request refused")
        path = scope["path"].removeprefix("/ui")
        if ".." in path or "\\" in path:
            raise HTTPNotFound()
        if scope["method"] == "GET":
            if path not in (
                "",
                "/",
                "/index_aux.js",
            ) and not path.startswith(
                ("/assets/", "/themes/", "/gramlot/collections/")
            ):
                raise HTTPNotFound()
        elif scope["method"] != "POST" or path not in (
            "/gramlot/rpc",
            "/gramlot/close",
        ):
            raise HTTPNotFound()

        await self.pages({**scope, "path": self.prefix + path}, receive, send)

    def on_shutdown(self):
        self.pages.shutdown()


class ConsoleServerApplication(ServerApplication):
    """Opt in to the browser console through Kajenn's application registry."""

    gui = None

    def on_startup(self):
        super().on_startup()
        self.gui = ServerGui(self)

    def on_shutdown(self):
        try:
            if self.gui is not None:
                self.gui.on_shutdown()
        finally:
            self.gui = None
            super().on_shutdown()

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "")
        if (
            self.gui is not None
            and scope["type"] == "http"
            and not scope.get("kajenn.kbus")
            and scope.get("kajenn.channel", self.http_channel) == self.http_channel
            and (path == "/ui" or path.startswith("/ui/"))
        ):
            await self.gui(scope, receive, send)
            return
        await super().__call__(scope, receive, send)
