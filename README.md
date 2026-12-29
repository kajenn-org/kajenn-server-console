# Kajenn Server Console

A Gramlot console for Kajenn 0.12 or later. Install the `kajenn-serverapp-gui` wheel from GitHub Releases. Register the management application once in the existing recipe alongside the authentication application. Use browser sessions.

```python
from kajenn_serverapp_gui import ConsoleServerApplication

apps.application(code="_server", app_class=ConsoleServerApplication)
```

Sign in on the site and open `/_server/ui/`. The page uses local assets and
reads same-origin HTTP endpoints on demand. The host checks authorization on every API call.

| View | Sources | Permission |
| --- | --- | --- |
| Overview | `/_server/`, `k8s/healthz`, `k8s/livez`, `k8s/readyz` | Signed-in session |
| Applications | `applications/list` | SERVER_ADMIN |
| Databases | `databases/list` | SERVER_ADMIN |
| Resources | selected process metrics from `metrics` | SERVER_METRICS |

Paths in the table are relative to `/_server/`. The header reads the current
identity from `/_auth/session_state`. Probe times include the browser round trip.
A registered mount or database does not guarantee service health.

The wheel contains the console package, metadata and license notices.

Install the dev extra, run `python -m playwright install chromium`, then run `python -m pytest`. Set `CHECK_WORKERS=1` for two real child processes on a server with selective restart.

## Console layout

The header starts with the left navigation toggle, the Kajenn mark and the
application name. Tools align to the end. When a right pane exists, its toggle
comes last. Use the native Gramlot frame, toolbars and theme for both the
navigation and the content.
The navigation starts closed on narrow screens and closes after a selection.

## Selective restart (optional)

Kajenn 0.12.0 alone does not offer restart. The Applications toolbar shows
Restart only for a selected enabled remote row with a positive PID and
explicit `can_restart: true` from the server. The server must enforce
SERVER_ADMIN, origin and eligibility on every POST, including after a
permission change. Inventory access alone must never return that flag as true.

Confirm the application name before proceeding. Connections to that worker
will close. The console rechecks the selection and PID, sends a single
`POST /_server/applications/restart` with the code and checks the list for
a different ready PID. The server accepts a code, not a PID precondition.
An accepted request is not a completed restart. For uncertain results,
refresh and inspect the worker before retrying.

Run the transport checks with `node --test tests/restart.mjs`.
