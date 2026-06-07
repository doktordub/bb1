# MCP Operator Smoke Checklist

Use this checklist after changing `mcp/config.yaml`, rotating credentials, or restarting the local BB1 stack.

## Preconditions

- MCP dependencies are installed into `mcp/.venv`
- Required environment variables for the enabled auth profiles are set
- Any integration you expect to succeed points to a real reachable API, not the sample `example.com` placeholders

## 1. Startup

Run:

```powershell
./mcp/.venv/Scripts/python.exe mcp/app.py
```

Pass criteria:

- The process binds on the configured host, port, and path
- Logs include an `mcp_startup_summary` entry
- Status is `ready` or an intentionally reviewed `degraded`, not an unexpected startup failure

## 2. Backend discovery

Restart the backend after MCP is available:

```powershell
./backend/.venv/Scripts/python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8010
```

Check discovery:

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8010/mcp/capabilities" -UseBasicParsing | Select-Object -ExpandProperty Content
```

Pass criteria:

- The capability list includes the expected `bb1_`-prefixed tools
- `bb1_web_search` is present when `tools.web_search.enabled` is `true`
- Each enabled configured endpoint appears with its prefixed MCP tool name

## 3. Successful search call

Submit a backend chat turn that clearly requires web search:

```powershell
$response = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8010/chat" -ContentType "application/json" -Body '{"message":"Use the bb1_web_search tool to search the web for GitHub Copilot VS Code and summarize the top two results."}'
Invoke-WebRequest -Uri ("http://127.0.0.1:8010/chat/stream?request_id=" + $response.request_id) -UseBasicParsing -TimeoutSec 20 | Select-Object -ExpandProperty Content
```

Pass criteria:

- SSE output includes `tool_status` activity for the search tool
- The final assistant response completes normally
- MCP logs show a successful `duckduckgo` tool execution

## 4. Successful REST call

Point one configured integration at a real sandbox API and submit a backend prompt that clearly requests that tool, for example a customer lookup.

Pass criteria:

- The SSE stream shows tool activity for the expected `bb1_` tool
- The returned tool envelope is successful: `ok: true`
- The envelope includes the expected `tool`, `integration`, `endpoint`, and `status_code` fields

## 5. Auth failure path

Temporarily clear one required secret variable for a protected endpoint, restart MCP, and invoke the protected tool again.

Example:

```powershell
Remove-Item Env:CRM_CLIENT_SECRET
```

Pass criteria:

- The protected tool call fails without exposing the missing secret value
- The error envelope remains structured and reports an auth failure, typically `error.type: auth_error`
- Logs redact headers, tokens, cookies, and other secret material

## 6. Timeout failure path

Temporarily point one configured endpoint at a deliberately slow or non-responsive sandbox route and set a low timeout in `mcp/config.yaml`, then invoke that tool.

Pass criteria:

- The tool returns a structured failure envelope instead of hanging indefinitely
- The failure reports `error.type: timeout_error`
- The result metadata still includes `auth_mode`, `duration_ms`, and `attempt_count`

## Reset after smoke testing

- Restore the original environment variables
- Restore normal timeout settings and endpoint URLs
- Restart MCP and backend one final time so discovery reflects the steady-state configuration