# BB1 Frontend

The frontend is a Flask-hosted operator console for the BB1 single-user chat POC. It keeps committed conversation state on the backend, uses same-origin `/api/*` proxy routes for browser calls, and opens request-scoped SSE only after `POST /api/chat` returns `202 Accepted`.

## Runtime Assumptions

- Backend base URL: `http://127.0.0.1:8010`
- Frontend URL: `http://127.0.0.1:8011`
- Preferred interpreter in this multi-venv workspace: `frontend/.venv/Scripts/python.exe`

## Install

1. From the repo root, run `Set-Location E:/KODE/bb1/frontend`.
2. Install or refresh dependencies with `./.venv/Scripts/python.exe -m pip install -r requirements.txt`.

## Run

1. Start the backend and confirm `http://127.0.0.1:8010/status` responds.
2. Start the frontend with `Set-Location E:/KODE/bb1/frontend` and `./.venv/Scripts/python.exe app.py`.
3. Open `http://127.0.0.1:8011` in a browser.

## Test

Run the frontend test suite from the repo root:

```powershell
Set-Location E:/KODE/bb1
frontend/.venv/Scripts/python.exe -m pytest frontend/tests -q
```

Phase 6 automated coverage includes the Flask shell route, runtime config injection, startup proxy routes, chat acceptance forwarding, reset conflict forwarding, and request-scoped SSE proxy behavior.

## Operator Workflow

1. On page load the shell fetches `/api/status`, `/api/context`, and `/api/mcp/capabilities`.
2. Sending a message calls `POST /api/chat`. The UI opens `/api/chat/stream?request_id=...` only after the backend accepts the turn.
3. Streaming tokens stay transient in one assistant bubble until the stream ends.
4. On `complete` or `error`, the frontend reloads `/api/context` so committed conversation state stays backend-owned.
5. Reset calls `POST /api/context/reset` and preserves the visible timeline when the backend returns `409 Conflict` during an active turn.

## Degraded-State Expectations

- `degraded` backend status should show a warning banner while keeping the composer usable.
- Empty or unavailable capability data should reduce diagnostics visibility only; it should not block chat.
- `not_ready` backend status should disable send until readiness returns.
- Stream failures should discard transient output, keep the last committed history, and surface a recovery message.

## Architecture References

- `frontend/docs/front_architecture.md`
- `docs/bb1-poc-architecture.md`
- `frontend/docs/operator_smoke_checklist.md`