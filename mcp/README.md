# BB1 MCP Tier

This package hosts the BB1 FastMCP server. It publishes one built-in search capability and one MCP tool per enabled REST endpoint defined in `mcp/config.yaml`.

The MCP tier owns outbound authentication and downstream HTTP execution. The backend remains the only MCP client and discovers the tool catalog from the running MCP server.

## What this server exposes

- `web_search`, backed by the `ddgs` package
- One MCP tool per enabled configured endpoint in `mcp/config.yaml`
- Structured tool result envelopes with stable `ok`, `data`, `error`, `integration`, `endpoint`, and `meta` fields

## Workspace note

This repository contains multiple virtual environments. Use `mcp/.venv/Scripts/python.exe` explicitly for MCP install, run, and test commands.

## Prerequisites

- Python is already installed in `mcp/.venv`
- The sample integrations in `mcp/config.yaml` use placeholder hosts and placeholder credential variable names
- Replace placeholder base URLs and set the required environment variables before expecting successful downstream REST calls

## Install dependencies

Run this from the repository root:

```powershell
./mcp/.venv/Scripts/python.exe -m pip install -r mcp/requirements.txt
```

## Run the MCP server

Default config:

```powershell
./mcp/.venv/Scripts/python.exe mcp/app.py
```

Use an alternate config file:

```powershell
$env:BB1_MCP_CONFIG = "E:/KODE/bb1/mcp/config.local.yaml"
./mcp/.venv/Scripts/python.exe mcp/app.py
```

Override individual config keys from the environment:

```powershell
$env:BB1_MCP__SERVER__PORT = "9100"
$env:BB1_MCP__TOOLS__WEB_SEARCH__SAFE_SEARCH = "strict"
./mcp/.venv/Scripts/python.exe mcp/app.py
```

Notes:

- `BB1_MCP_CONFIG` changes the file path used by the loader
- `BB1_MCP__...` overrides are merged into the YAML document before validation
- Override segments map to nested YAML keys. For example, `BB1_MCP__SERVER__PORT` becomes `server.port`

## Configuration model

`mcp/config.yaml` is the single source of truth for:

- server bind settings and startup strictness
- shared HTTP timeout, retry, and TLS defaults
- `tools.web_search` settings
- outbound auth profiles
- integrations, endpoints, tool names, methods, path templates, allowed request fields, and per-endpoint auth overrides

The file is intentionally non-secret. Secret-bearing fields use `*_env` names so credentials can come from environment variables.

### Main sections

| Section | Purpose |
| --- | --- |
| `server` | Host, port, path, log level, and `strict_startup` |
| `http` | Default timeout, TLS verification, and retry count |
| `tools.web_search` | Built-in DuckDuckGo tool settings |
| `auth_profiles` | Named `jwt`, `oauth`, and `oauth2` auth definitions |
| `integrations` | Per-system base URL, headers, default auth, and endpoint registry |

### Auth profile examples

JWT bearer token profile:

```yaml
auth_profiles:
  reporting_jwt:
    type: jwt
    mode: bearer
    token_env: REPORTING_API_JWT
    header_name: Authorization
    scheme: Bearer
```

JWT assertion profile:

```yaml
auth_profiles:
  reporting_assertion:
    type: jwt
    mode: assertion
    issuer: bb1-mcp
    subject: bb1-mcp
    audience: https://reports.example.com/oauth/token
    algorithm: HS256
    key_env: REPORTING_ASSERTION_KEY
```

OAuth 1.0a profile:

```yaml
auth_profiles:
  partner_oauth:
    type: oauth
    consumer_key_env: PARTNER_CONSUMER_KEY
    consumer_secret_env: PARTNER_CONSUMER_SECRET
    access_token_env: PARTNER_ACCESS_TOKEN
    token_secret_env: PARTNER_TOKEN_SECRET
    signature_method: HMAC-SHA1
```

OAuth2 client-credentials profile:

```yaml
auth_profiles:
  crm_oauth2:
    type: oauth2
    grant_type: client_credentials
    token_url: https://login.example.com/oauth2/token
    client_id_env: CRM_CLIENT_ID
    client_secret_env: CRM_CLIENT_SECRET
    scopes:
      - customers.read
      - tickets.write
```

OAuth2 refresh-token profile:

```yaml
auth_profiles:
  crm_refresh:
    type: oauth2
    grant_type: refresh_token
    token_url: https://login.example.com/oauth2/token
    client_id_env: CRM_CLIENT_ID
    client_secret_env: CRM_CLIENT_SECRET
    refresh_token_env: CRM_REFRESH_TOKEN
```

### REST integration example

```yaml
integrations:
  crm:
    enabled: true
    base_url: https://sandbox.example.com/v1
    timeout_seconds: 15
    verify_tls: true
    default_auth_profile: crm_oauth2
    default_headers:
      Accept: application/json
    endpoints:
      customer_lookup:
        enabled: true
        tool_name: get_customer_profile
        description: Get a customer profile by customer id.
        method: GET
        path: /customers/{customer_id}
        request:
          path_params:
            - customer_id
          query_params:
            - include_orders

      public_catalog:
        enabled: true
        tool_name: get_public_catalog
        description: Read public catalog data without auth.
        method: GET
        path: /catalog
        auth_profile: none
```

Notes:

- `tool_name` must be unique across all enabled tools, including `web_search`
- `path` placeholders must also appear in `request.path_params`
- `auth_profile: none` overrides an integration default and sends no auth material
- Endpoint request metadata is allow-list based. Only declared path params, query params, headers, and JSON body fields are accepted by the generated handler

## Environment variables and secrets

Do not place tokens, client secrets, private signing keys, or cookie values directly in `mcp/config.yaml`. Reference them through `*_env` fields and set them in the shell or the process environment.

PowerShell examples:

```powershell
$env:CRM_CLIENT_ID = "client-id"
$env:CRM_CLIENT_SECRET = "client-secret"
$env:PARTNER_CONSUMER_KEY = "consumer-key"
$env:PARTNER_CONSUMER_SECRET = "consumer-secret"
$env:PARTNER_ACCESS_TOKEN = "access-token"
$env:PARTNER_TOKEN_SECRET = "token-secret"
$env:REPORTING_API_JWT = "eyJhbGciOi..."
```

The sample config currently references these environment variable names:

| Variable | Used by |
| --- | --- |
| `CRM_CLIENT_ID` | OAuth2 client id for `crm_oauth2` |
| `CRM_CLIENT_SECRET` | OAuth2 client secret for `crm_oauth2` |
| `PARTNER_CONSUMER_KEY` | OAuth 1.0a consumer key for `partner_oauth` |
| `PARTNER_CONSUMER_SECRET` | OAuth 1.0a consumer secret or RSA key source for `partner_oauth` |
| `PARTNER_ACCESS_TOKEN` | OAuth 1.0a access token for `partner_oauth` |
| `PARTNER_TOKEN_SECRET` | OAuth 1.0a token secret for `partner_oauth` |
| `REPORTING_API_JWT` | Bearer JWT for `reporting_jwt` |

## Built-in `web_search`

The built-in search tool is controlled from `tools.web_search` in `mcp/config.yaml`.

- Package dependency: `ddgs`
- Import path in code: `ddgs`
- Provider value: `duckduckgo`
- Supported safety values: `off`, `moderate`, `strict`
- Main tuning knobs: `enabled`, `tool_name`, `region`, `safe_search`, `max_results`, and `timeout_seconds`

If `ddgs` is missing from `mcp/.venv`, startup health marks the tool as disabled and logs the missing dependency explicitly.

## Test commands

Fast config and startup validation:

```powershell
./mcp/.venv/Scripts/python.exe -m pytest mcp/tests/test_app.py mcp/tests/test_tools.py
```

Full current MCP test set:

```powershell
./mcp/.venv/Scripts/python.exe -m pytest mcp/tests/test_app.py mcp/tests/test_auth.py mcp/tests/test_rest_client.py mcp/tests/test_tools.py
```

## Backend integration workflow

The live backend runs at `http://127.0.0.1:8010`. Its current MCP client config in `backend/config.yaml` expects this MCP endpoint:

```text
http://127.0.0.1:9000/mcp
```

Recommended local sequence:

1. Start MCP first with `./mcp/.venv/Scripts/python.exe mcp/app.py`
2. If you changed the MCP host, port, or path, update `backend/config.yaml` before restarting the backend
3. Restart the backend so startup discovery refreshes the capability cache:

```powershell
./backend/.venv/Scripts/python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8010
```

4. Validate backend discovery:

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8010/mcp/capabilities" -UseBasicParsing | Select-Object -ExpandProperty Content
```

The backend prefixes discovered tool names with `bb1_`, so the current baseline discovery result should include:

- `bb1_web_search`
- `bb1_get_customer_profile`
- `bb1_create_support_ticket`
- `bb1_get_usage_summary`
- `bb1_get_partner_order_status`

## Backend-assisted invocation path

The backend chat flow is the easiest local client path if you want to exercise MCP through the current BB1 stack.

Submit a chat turn:

```powershell
$response = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8010/chat" -ContentType "application/json" -Body '{"message":"Use the bb1_web_search tool to search the web for GitHub Copilot VS Code and summarize the top two results."}'
$response.request_id
```

Read the request-scoped SSE stream:

```powershell
Invoke-WebRequest -Uri "http://127.0.0.1:8010/chat/stream?request_id=<REQUEST_ID>" -UseBasicParsing -TimeoutSec 20 | Select-Object -ExpandProperty Content
```

For REST tool validation, replace the prompt with one that clearly calls for a configured tool and ensure the integration points at a real reachable API, not the placeholder `example.com` hostnames shipped in the sample config.

## Operator smoke checklist

See `mcp/docs/operator_smoke_checklist.md` for a short startup and failure-path checklist.