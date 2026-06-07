# Frontend Operator Smoke Checklist

## Automated Validation

- Command: `frontend/.venv/Scripts/python.exe -m pytest frontend/tests -q`
- Result on 2026-06-06: `7 passed in 0.15s`
- Covered contract areas: Flask shell render, runtime config injection, startup proxy routes, chat acceptance forwarding, reset conflict forwarding, request-scoped SSE proxy success, and request-scoped SSE proxy error forwarding.

## Live Backend Smoke Notes

- Date: 2026-06-06
- Read-only startup check against `http://127.0.0.1:8010` returned `status: degraded` with detail `Backend started in degraded mode because MCP capability discovery is not ready.`
- The same startup check returned `0` committed messages from `/context`.
- The same startup check returned `0` capabilities and `updated_at: null` from `/mcp/capabilities`.
- Contained send-stream-reset smoke cycle succeeded with request id `b62b30c2-40d6-4e62-9ace-0681218971bf`.
- The SSE response for that request contained `event: connected` and `event: complete`, and it did not contain `event: error`.
- `/context` contained `2` committed messages after the turn completed.
- `/context/reset` cleared `2` committed messages.
- A final `/context` check returned `0` committed messages, leaving the backend session clean.

## Manual Browser Checks

1. Open `http://127.0.0.1:8011` and confirm the startup banner reflects backend readiness.
2. With backend status `degraded`, confirm chat remains usable and capability diagnostics can be empty without blocking send.
3. Submit a message and confirm the composer locks only after `POST /api/chat` is accepted.
4. Confirm token updates stay inside one transient assistant bubble until the final `/api/context` refresh lands.
5. Attempt reset during an active turn and confirm the refusal copy is understandable and preserves the existing timeline.
6. Narrow the viewport and confirm diagnostics move behind the drawer while the composer remains sticky and usable.