# BB1 Backend

The BB1 backend is a FastAPI service that hosts a single shared agent runtime, exposes REST endpoints for chat and context management, streams assistant output over Server-Sent Events (SSE), and publishes cached MCP capability metadata.

It is designed to:

- enforce one active chat turn at a time
- keep visible conversation history separate from backend-only trace state
- discover MCP capabilities during startup instead of on demand
- keep serving in degraded mode when the LLM runtime or MCP endpoint is unavailable

Related docs:

- [Architecture](./docs/back_architecture.md)
- [Implementation plan](./docs/back_plan.md)
- [Operator smoke checklist](./docs/operator_smoke_checklist.md)

## Project Layout

Important backend entrypoints:

- `app.py`: FastAPI application entrypoint
- `config.yaml`: backend configuration source of truth
- `routes/`: REST and SSE route handlers
- `agent/`: runtime, LLM, MCP, context, and session logic
- `stream/`: request-scoped SSE fan-out broker
- `tests/`: regression test suite

## Requirements

- Python 3
- Access to the configured LLM endpoint in `backend/config.yaml`
- Optional: access to the configured MCP endpoint in `backend/config.yaml`

The service can start even when the LLM or MCP dependency is unavailable, but `GET /status` will report `degraded` until the missing dependency is reachable.

## Configuration

The backend loads configuration from `backend/config.yaml` at startup.

Default values currently include:

- HTTP bind target: `127.0.0.1:8010`
- LLM base URL: `http://192.168.1.80:8081/v1`
- MCP URL: `http://127.0.0.1:9000/mcp`

Update `backend/config.yaml` before starting the service if you need to change:

- server host or port
- model name or LLM base URL
- request timeout or token settings
- MCP endpoint or tool policy
- stream heartbeat and observability settings

### LLM API Key

The LLM client reads the API key from the environment variable named in `llm.api_key_env`, which currently defaults to `BB1_LLM_API_KEY`.

PowerShell example:

```powershell
$env:BB1_LLM_API_KEY = "your-api-key"
```

If your local OpenAI-compatible endpoint does not require authentication, the current config also includes a local development fallback value.

## Install

Run these commands from the repository root.

### Option 1: Use the existing repo-local virtual environment

```powershell
cd E:\KODE\bb1
backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
```

### Option 2: Create a fresh virtual environment

```powershell
cd E:\KODE\bb1
python -m venv backend\.venv
backend\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
```

## Run

Start the backend with Uvicorn from the repository root.

If you already activated `backend/.venv`, use:

```powershell
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8010 --reload
```

If you want to invoke the virtual environment interpreter directly:

```powershell
backend\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8010 --reload
```

Important: keep the `--host` and `--port` values aligned with the `server` block in `backend/config.yaml`. The application reads `config.yaml` during startup, but the Uvicorn bind address is still controlled by the command-line flags.

Once the server is running, the interactive API docs are available at:

- `http://127.0.0.1:8010/docs`
- `http://127.0.0.1:8010/redoc`

## Quick Start

### Check backend status

```powershell
Invoke-RestMethod http://127.0.0.1:8010/status
```

Example response:

```json
{
  "status": "ready",
  "detail": "LLM runtime and MCP capability discovery are ready.",
  "agent_name": "bb1-backend-agent",
  "llm": {
    "state": "ready",
    "detail": "OpenAI chat completion runtime initialized for model '...'."
  },
  "mcp": {
    "state": "ready",
    "detail": "..."
  }
}
```

### Start a chat turn

```powershell
$chat = Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:8010/chat `
  -ContentType "application/json" `
  -Body '{"message":"Summarize the current backend status."}'

$chat
```

Example response:

```json
{
  "request_id": "req_000001",
  "status": "accepted",
  "accepted_at": "2026-06-06T12:00:00Z",
  "session_id": "..."
}
```

### Stream the assistant response

Open the SSE stream in another terminal after `POST /chat` returns a `request_id`:

```powershell
curl.exe -N "http://127.0.0.1:8010/chat/stream?request_id=req_000001"
```

The stream emits these event types:

- `connected`
- `token`
- `tool_status`
- `complete`
- `error`

### Inspect visible conversation history

```powershell
Invoke-RestMethod http://127.0.0.1:8010/context
```

### Reset the conversation

```powershell
Invoke-RestMethod -Method Post http://127.0.0.1:8010/context/reset
```

If a turn is still active, `POST /context/reset` returns `409 Conflict`.

### Inspect cached MCP capabilities

```powershell
Invoke-RestMethod http://127.0.0.1:8010/mcp/capabilities
```

## API Surface

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/status` | Return overall backend health plus LLM and MCP readiness |
| `POST` | `/chat` | Accept a user message and start a background turn |
| `GET` | `/chat/stream?request_id=...` | Stream SSE updates for a specific accepted request |
| `GET` | `/context` | Return visible user and assistant messages only |
| `POST` | `/context/reset` | Clear conversation state when no turn is active |
| `GET` | `/mcp/capabilities` | Return cached safe MCP tool metadata discovered at startup |

## Test and Validation

Run the regression suite from the repository root.

Using the virtual environment interpreter directly:

```powershell
backend\.venv\Scripts\python.exe -m unittest discover backend/tests
```

Or, if the environment is already activated:

```powershell
python -m unittest discover backend/tests
```

## Troubleshooting

- If startup succeeds but `GET /status` reports `degraded`, inspect the `llm` and `mcp` sections in the status response to see which dependency failed.
- If `POST /chat` returns `409 Conflict`, another turn is still running. Wait for the current request to finish or inspect the SSE stream for the active request.
- If `GET /chat/stream` returns `404`, the `request_id` is unknown or has not been registered by a successful `POST /chat`.
- If you change the server bind address in `backend/config.yaml`, update the Uvicorn `--host` and `--port` arguments to match.