# Backend Operator Notes

## Startup

1. Activate the backend virtual environment from the repository root:
   `backend/.venv/Scripts/Activate.ps1`
2. Install backend dependencies when the environment is new:
   `python -m pip install -r backend/requirements.txt`
3. Start the FastAPI service:
   `python -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`

## Automated Validation

Run the backend regression suite with:

`python -m unittest discover backend/tests`

## Manual Smoke Checklist

- Verify `GET /status` reports the current LLM and MCP readiness states.
- Verify `POST /chat` returns `202 Accepted` with a non-empty `request_id` and `session_id`.
- Open `GET /chat/stream?request_id=...` and confirm `connected`, `token`, and terminal `complete` or `error` SSE events arrive.
- Start one chat turn and confirm a second `POST /chat` returns `409 Conflict` until the first turn finishes.
- Confirm `GET /context` shows only visible user and assistant turns, not tool metadata or failure internals.
- Confirm `POST /context/reset` returns `409 Conflict` during an active turn and clears conversation state when idle.
- Stop or disconnect the MCP server, restart the backend, and confirm `GET /status` reports degraded MCP readiness while the backend still serves chat routes.

## Logging Expectations

Operational logs include structured JSON context with `request_id`, `session_id`, route name, configured LLM provider and model, and tool name when a tool status update is emitted.