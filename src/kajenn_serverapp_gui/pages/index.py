# Copyright 2026 Softwell S.r.l.
# Licensed under the Apache License, Version 2.0.

"""Only the layout lives here. All readings go through the public HTTP contract."""

from base64 import b64encode
from pathlib import Path

from genro_bag import Bag
from gramlot import Page as BasePage
from gramlot.collections.grid import mygramlot as grid


class Page(BasePage):
    title = "Kajenn · Server console"
    gramlots = (grid,)
    js_auto_requires = "{page}_aux"

    def main(self, root):
        panel = root.framePane(height="100dvh", width="100%")
        for key in ("sections", "applications", "databases", "metrics"):
            panel.dataSetter(key, Bag())
        panel.dataSetter("view", "overview")
        panel.dataSetter("pending", False)
        panel.dataSetter("restarting", False)
        panel.dataSetter("restartTarget", "")
        panel.dataController(
            func="refresh", _onStart=True, current="^view", tick="^reload"
        )
        panel.dataController("SET navHidden = window.matchMedia('(max-width: 700px)').matches;", _onStart=True)
        bar = panel.top.menu(presentation="bar", aria_label="Server console", padding="var(--gramlot-space-2)")
        bar.menuline(group=True).button(
            icon="panel-left", variant="quiet", aria_label="Navigation", title="Navigation",
            action="SET navHidden = !GET navHidden;",
        )
        mark = Path(__file__).with_name("kajenn-mark.png").read_bytes()
        bar.menuline(group=True).img(
            src="data:image/png;base64," + b64encode(mark).decode("ascii"),
            alt="", width="28px", height="28px",
        )
        bar.menuline(group=True).strong("Kajenn")
        bar.spacer(flex=1)
        bar.menuline(group=True).span("^identity")
        bar.menuline(group=True).button(
            icon="refresh", variant="quiet", title="Refresh", aria_label="Refresh", disabled="^pending",
            action="this.SET('reload', Date.now())",
        )
        panel.left.set_attr({"width": "11rem", "hidden": "^navHidden"})
        nav = panel.left.menu(presentation="bar", orientation="vertical", aria_label="Sections")
        for key, title, icon in (
            ("overview", "Overview", "home"),
            ("applications", "Applications", "applications"),
            ("databases", "Databases", "database"),
            ("metrics", "Resources", "chart"),
        ):
            nav.menuline(group=True).button(
                title, icon=icon, variant="quiet", aria_pressed=f"^view:={{}} === '{key}'",
                action=f"SET view = '{key}'; if (window.matchMedia('(max-width: 700px)').matches) {{ SET navHidden = true; }}",
            )
        status = panel.bottom.menu(presentation="bar", aria_label="Status")
        status.menuline(group=True).span("^entries")
        status.spacer(flex=1)
        status.menuline(group=True).span("^updated")
        panel.top.div("^warning", role="alert", hidden="^warning:=!{}")
        deck = panel.center.stackContainer(selectedPage="^view", height="100%")
        overview = deck.contentPane(pageName="overview", overflow="auto")
        overview.h2("Server health")
        for field, title in (("healthz", "Health"), ("livez", "Liveness"), ("readyz", "Readiness")):
            line = overview.menu(presentation="bar")
            line.menuline(group=True).strong(title)
            line.menuline(group=True).span(f"^{field}.state")
            line.spacer(flex=1)
            line.menuline(group=True).span(f"^{field}.detail")
        overview.h2("Server API")
        overview.p("^summary")
        self.table(overview, "sections", [("name", "Section", 40), ("path", "Mount", 60)])
        for key, title, columns in (
            (
                "applications",
                "Applications",
                [
                    ("code", "Application", 35),
                    ("mount", "Mount", 25),
                    ("pid", "PID", 15),
                    ("state", "State", 25),
                ],
            ),
            (
                "databases",
                "Databases",
                [
                    ("name", "Name", 25),
                    ("owner", "Owner", 25),
                    ("handler", "Handler", 50),
                ],
            ),
            (
                "metrics",
                "Process resources",
                [("name", "Metric", 55), ("value", "Value", 45)],
            ),
        ):
            pane = deck.contentPane(pageName=key)
            frame = self.table(pane, key, columns)
            bar = frame.top.menu(presentation="bar", aria_label=title)
            bar.spacer(size=8)
            bar.menuline(group=True).strong(title)
            bar.spacer(flex=1)
            if key == "applications":
                bar.menuline(group=True, hidden="^restartTarget:=!{}").button(
                    "Restart", icon="refresh", disabled="^restarting",
                ).dataController(
                    func="restart", code="=restartTarget", pid="=selectedPid",
                    _ask={"title": "Restart {code}?", "msg": "Open connections to {code} will close."},
                )
                frame.bottom.span("^restartStatus", role="status")

    def table(self, pane, key, fields):
        selection = {"selectionMode": "none"}
        if key == "applications":
            selection = {"selectionMode": "single", "selected_restartTarget": "^restartTarget",
                             "selected_pid": "^selectedPid"}
        frame = pane.frameGrid(
            storepath=key, rowMode="values", **selection,
            height="310px" if key == "sections" else "100%",
        )
        columns = frame.grid.struct()
        for field, label, width in fields:
            columns.column(field, name=label, width=f"{width}%", dtype="T")
        return frame
