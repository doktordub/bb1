# BB1 MCP Architecture

## 1. Purpose and Relationship to the Shared Architecture

This document defines the MCP-specific architecture for the BB1 proof-of-concept chat agent.

It refines, but does not replace, the shared BB1 architecture contract intended to live at `docs/bb1-architecture.md`. In the current workspace, the active shared source is [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md). All MCP decisions in this document inherit the cross-tier rules defined there:

- The backend remains the only orchestration authority and the only MCP client.
- The MCP tier remains the only tier allowed to authenticate to downstream external APIs.
- The MCP tier owns tool metadata, tool execution, and outbound REST connectivity.
- TLS remains mandatory for outbound MCP-to-external-API traffic, as established in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md).

The shared architecture names OAuth and JWT support in the MCP tier. This document makes that refinement explicit for the implementation baseline: the MCP layer must support config-driven outbound integrations using JWT, OAuth, and OAuth2 without moving authentication concerns into the backend.

The current local backend consumer is already running at `http://127.0.0.1:8010`. That backend remains a consumer of MCP capabilities only; the MCP layer does not call the backend directly during normal tool execution.

## 2. MCP Scope

### In Scope

- FastMCP server runtime hosted from `mcp/`
- Config-driven MCP tool registration through `mcp/config.yaml`
- Outbound REST and API integrations defined by users in `mcp/config.yaml`
- Per-integration and per-endpoint authentication using JWT, OAuth, or OAuth2
- A built-in web search capability implemented with the `ddgs` Python package
- HTTP client, auth adapter, and response normalization layers
- MCP capability discovery, health reporting, and degraded-mode behavior
- Local development and POC-level testing guidance for the MCP tier

### Out of Scope

- Chat orchestration, model prompting, or conversation-state ownership
- Frontend rendering or browser-facing routes
- Persistent storage of tokens, tool results, or search history
- Interactive browser login UX inside the MCP process
- Enterprise secret management, production key rotation, or distributed token stores
- Non-HTTP downstream protocols such as database drivers, queues, or gRPC

## 3. Design Drivers

The MCP design is controlled by the following requirements inherited from the shared architecture in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) and refined by the current implementation request:

1. All MCP runtime configuration must be externalized into `mcp/config.yaml` rather than hard-coded in tools.
2. Users must be able to add or change outbound API integrations by editing configuration, including endpoint paths and authentication modes.
3. The MCP layer must support outgoing REST connections that use JWT, OAuth, or OAuth2.
4. The MCP layer must provide one built-in search capability using `ddgs` for lightweight web lookups.
5. The backend must continue to discover tools through MCP capability metadata rather than embedding downstream API knowledge.
6. Tool responses must be normalized so the backend receives stable, JSON-friendly structures regardless of the underlying external API.
7. Invalid integration configuration should fail closed, either by refusing startup or by disabling the affected tool explicitly.

## 4. Shared-Contract Cross-Reference

| Shared architecture area | Shared source | MCP refinement in this document |
| --- | --- | --- |
| Tier responsibilities | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 5 | Sections 5 and 8 |
| End-to-end request flow | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 6 | Sections 9 and 10 |
| MCP integration design | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 10 | Sections 6, 9, 10, and 11 |
| External API authentication model | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 11 | Section 11 |
| Configuration strategy | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 12 | Section 12 |
| Suggested project structure | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 13 | Section 18 |
| Error handling strategy | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 16 | Section 14 |
| Local development workflow | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 18 | Section 16 |
| Testing strategy | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 19 | Section 17 |

## 5. MCP Responsibilities and Boundaries

The MCP tier owns six responsibilities and should keep them separate in code:

| Responsibility | Description | Must Not Become |
| --- | --- | --- |
| Capability publication | Publish discoverable tool metadata to the backend over MCP | Backend orchestration logic |
| Config governance | Load, validate, and materialize tools from `mcp/config.yaml` | A second global app config for other tiers |
| Auth isolation | Resolve credentials and attach auth for downstream APIs | A place where the backend learns token details |
| Outbound REST execution | Execute HTTP requests to configured external APIs | API-specific business logic spread across ad hoc scripts |
| Built-in search | Provide lightweight web search through `ddgs` | A browser scraper with unstable output contracts |
| Response normalization | Return stable tool payloads regardless of external API differences | A pass-through transport dump of arbitrary provider responses |

### Boundary Rules

- The backend chooses when to call a tool; the MCP layer chooses how the tool reaches the downstream system.
- External API URLs, auth methods, and endpoint definitions belong in `mcp/config.yaml`, not in backend code and not in tool call sites.
- The MCP tier may keep short-lived token state in memory, but it does not persist tokens or tool results.
- The MCP tier must not expose raw secrets, access tokens, or private headers in tool responses.

## 6. Technology Baseline

The shared architecture establishes FastMCP as the MCP server baseline. That remains the correct architectural choice here.

### Recommended MCP Stack

| Concern | Recommended technology | Architectural use |
| --- | --- | --- |
| MCP server host | FastMCP in `mcp/app.py` | Publish tools to the backend over MCP |
| Config loading | YAML-backed loader in `mcp/configuration.py` | Load and validate `mcp/config.yaml` |
| Outbound REST client | `httpx.AsyncClient` | Async HTTPS requests with timeouts and retries |
| Search integration | `ddgs` package, imported as `ddgs` | Built-in basic web search tool |
| Auth adapters | MCP-local adapter classes for JWT, OAuth, and OAuth2 | Attach auth without leaking details to backend |
| Runtime models | Typed config and response models in `mcp/models/` | Keep tool contracts and config parsing explicit |

### Architectural Consequences

- The MCP runtime should be async so outbound HTTP, token refresh work, and capability serving can share a single event loop.
- The `ddgs` dependency is mandatory for the baseline MCP feature set because web search is a first-class MCP capability in this design.
- Outbound clients should normalize all responses into predictable JSON-friendly payloads before returning them to the backend.
- The running backend at `http://127.0.0.1:8010` is the current integration peer for end-to-end validation, but it is not a runtime dependency of the outbound REST client.

## 7. High-Level MCP Architecture

```mermaid
flowchart LR
    Backend[Backend MCP Client\nhttp://127.0.0.1:8010]
    MCP[FastMCP Server]
    Config[Config Loader\nmcp/config.yaml]
    Registry[Tool Registry]
    Auth[Auth Profile Registry]
    Rest[REST Client Layer]
    Search[DuckDuckGo Search Tool]
    APIs[External REST APIs]

    Backend -->|MCP discovery and invocation| MCP
    MCP --> Config
    Config --> Registry
    Config --> Auth
    Registry --> Rest
    Registry --> Search
    Rest --> Auth
    Rest -->|HTTPS| APIs
```

### Runtime Responsibilities

| Component | Responsibility | Key Data Owned |
| --- | --- | --- |
| `app.py` | FastMCP server startup, shutdown, and tool registration | Process-scoped runtime services |
| `configuration.py` | Load and validate `mcp/config.yaml` | Parsed config objects and defaults |
| `health.py` | Report startup status, degraded tools, and dependency state | Health snapshot |
| `auth/` | Resolve JWT, OAuth, and OAuth2 credentials | Auth profiles and token cache |
| `clients/rest_client.py` | Execute normalized outbound HTTP requests | Shared async HTTP client |
| `tools/web_search.py` | Provide built-in DuckDuckGo-backed search | Search settings and result mapping |
| `tools/rest_endpoints.py` | Materialize one or more MCP tools from configured endpoints | Tool definitions and endpoint bindings |
| `models/` | Define config, request, and response shapes | Typed schema models |

## 8. Runtime Component Model

The MCP layer should separate static server plumbing from dynamic integration materialization.

### Static Components

- A configuration loader that reads `mcp/config.yaml`
- A validator that ensures tool names, auth profile references, and endpoint definitions are coherent
- A shared outbound REST client abstraction
- Auth adapters for JWT, OAuth, and OAuth2
- A built-in `web_search` tool backed by DuckDuckGo

### Dynamic Components Built from Configuration

- One integration registry entry per configured external system
- One or more endpoint descriptors per integration
- One MCP tool per enabled configured endpoint, using a stable tool name from configuration
- Optional per-endpoint auth overrides when an integration contains multiple auth patterns

### Startup Rule

On startup, the MCP server should:

1. Load `mcp/config.yaml`.
2. Validate global server settings.
3. Build the auth profile registry.
4. Build the integration registry from configured endpoints.
5. Register the built-in `web_search` capability.
6. Register configured REST tools.
7. Mark invalid tools as disabled or fail startup if the invalid tool is required.

## 9. Capability Publication and Tool Model

The backend should discover MCP tools as stable business capabilities, not as generic transport primitives.

### Tool Publication Strategy

The MCP layer should publish two categories of tools:

| Tool category | Source | Purpose |
| --- | --- | --- |
| Built-in tools | Code-defined | Baseline capabilities that every MCP instance provides, starting with `web_search` |
| Configured REST tools | `mcp/config.yaml` | User-defined integrations with external APIs |

### Tool Naming Rule

Each configured endpoint should define a stable MCP `tool_name` in `mcp/config.yaml`. The backend then discovers a concrete capability such as `get_customer_profile` or `create_support_ticket` instead of a generic `call_rest_api` tool.

This is important for two reasons:

- It keeps capability discovery meaningful for the backend and the diagnostics UI.
- It allows users to add integrations without changing backend code, while still preserving clear tool intent.

### Recommended Tool Result Shape

All tools should return a normalized object with a predictable envelope:

```json
{
  "ok": true,
  "tool": "get_customer_profile",
  "integration": "crm",
  "endpoint": "customer_lookup",
  "status_code": 200,
  "data": {
    "customer_id": "123",
    "name": "Ada Lovelace"
  },
  "error": null,
  "meta": {
    "auth_mode": "oauth2",
    "duration_ms": 142
  }
}
```

### Error Result Rule

When a tool fails, it should still return a structured object:

```json
{
  "ok": false,
  "tool": "get_customer_profile",
  "integration": "crm",
  "endpoint": "customer_lookup",
  "status_code": 401,
  "data": null,
  "error": {
    "type": "auth_error",
    "message": "OAuth2 token acquisition failed"
  },
  "meta": {
    "auth_mode": "oauth2"
  }
}
```

The backend can then explain failure without needing to parse provider-specific payloads.

## 10. Outbound REST Integration Model

The MCP layer should model outbound integrations in two levels: integrations and endpoints.

### 10.1 Integration Abstraction

An integration represents a target system and owns:

- `base_url`
- default timeout
- TLS verification settings
- default headers
- default auth profile
- one or more endpoints

### 10.2 Endpoint Abstraction

An endpoint represents one concrete MCP capability and owns:

- `tool_name`
- `description`
- HTTP method
- path template
- request schema expectations
- optional endpoint-specific auth override
- optional default query parameters or headers

### 10.3 Request Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Backend as Backend MCP Client
    participant MCP as FastMCP Server
    participant Registry as Tool Registry
    participant Auth as Auth Adapter
    participant API as External REST API

    Backend->>MCP: Invoke configured MCP tool
    MCP->>Registry: Resolve endpoint config
    Registry->>Auth: Resolve auth profile
    Auth-->>Registry: Auth headers or signed request data
    Registry->>API: HTTPS request with configured method/path/auth
    API-->>Registry: HTTP response
    Registry-->>MCP: Normalized result envelope
    MCP-->>Backend: Structured tool result
```

### 10.4 Execution Rules

- All external calls should use HTTPS unless the target is explicitly local development infrastructure.
- Timeouts, retry policy, and TLS verification should be configurable per integration.
- Request and response logging must redact authorization headers, tokens, and signed JWT bodies.
- Response normalization should happen before the result leaves the MCP tier.

## 11. Authentication Architecture

Authentication to downstream APIs is isolated to the MCP tier, as established in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 11. This document refines that into three required auth families.

### 11.1 Supported Auth Modes

| Auth mode | Use case | MCP behavior |
| --- | --- | --- |
| `jwt` | APIs expecting a bearer JWT or a signed JWT assertion | Load or mint JWT material, then attach `Authorization: Bearer ...` or the configured header |
| `oauth` | Legacy APIs that still require OAuth 1.0a signed requests | Sign the outbound request with configured consumer and token credentials |
| `oauth2` | Modern APIs using OAuth 2.0 | Acquire, cache, and refresh access tokens according to the configured grant |

### 11.2 JWT Support

JWT support should cover both common MCP use cases:

- A pre-issued bearer JWT referenced by configuration or environment variable
- A locally signed JWT assertion produced from configured issuer, audience, algorithm, and key material

The JWT adapter should own:

- token source resolution
- expiration checks
- header injection
- redaction in logs and error payloads

### 11.3 OAuth Support

For this architecture, `oauth` means OAuth 1.0a style request signing for legacy REST APIs. The MCP layer should provide an adapter that signs requests using configured consumer credentials and token secrets when an integration declares `type: oauth`.

### 11.4 OAuth2 Support

The MCP layer should support OAuth2 as a first-class auth family. The POC baseline should prioritize the flows most compatible with server-side MCP execution:

- Client credentials grant
- Refresh-token-backed token renewal when a refresh token is already provisioned

If an external system requires an interactive authorization-code flow, the MCP layer should treat token bootstrap as an external provisioning concern and then operate using the resulting refresh token or access token. The MCP server itself should not host an end-user browser login flow in this POC.

### 11.5 Auth Profile Resolution Rules

- Integrations may declare a default auth profile.
- Endpoints may override the integration default.
- Every enabled endpoint must resolve to either a valid auth profile or an explicit `none` mode.
- Missing or invalid auth profiles should disable the affected endpoint or fail startup, depending on environment strictness.

## 12. Configuration Strategy

The shared architecture already requires a separate `config.yaml` per tier. For the MCP layer, that requirement is stricter: all integration topology, auth selection, endpoint exposure, and built-in tool tuning must live in `mcp/config.yaml`.

### 12.1 Configuration Principles

- No external API endpoint should be hard-coded in a tool handler.
- No auth mode should be selected implicitly in code.
- Tool names exposed to the backend should be declarative.
- Secrets should be supplied through environment variables referenced by config, not embedded directly in source files.
- A simple precedence model should apply: code defaults, then `mcp/config.yaml`, then environment overrides when needed.

### 12.2 Recommended `mcp/config.yaml` Shape

```yaml
server:
  host: 127.0.0.1
  port: 8011
  log_level: info
  strict_startup: true

http:
  default_timeout_seconds: 20
  verify_tls: true
  max_retries: 2

tools:
  web_search:
    enabled: true
    tool_name: web_search
    provider: duckduckgo
    region: wt-wt
    safe_search: moderate
    max_results: 5
    timeout_seconds: 10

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

  partner_oauth:
    type: oauth
    consumer_key_env: PARTNER_CONSUMER_KEY
    consumer_secret_env: PARTNER_CONSUMER_SECRET
    access_token_env: PARTNER_ACCESS_TOKEN
    token_secret_env: PARTNER_TOKEN_SECRET
    signature_method: HMAC-SHA1

  reporting_jwt:
    type: jwt
    mode: bearer
    token_env: REPORTING_API_JWT
    header_name: Authorization
    scheme: Bearer

integrations:
  crm:
    enabled: true
    base_url: https://api.example.com/v1
    timeout_seconds: 15
    verify_tls: true
    default_auth_profile: crm_oauth2
    default_headers:
      Accept: application/json
    endpoints:
      customer_lookup:
        tool_name: get_customer_profile
        description: Get a customer profile by customer id.
        method: GET
        path: /customers/{customer_id}
        request:
          path_params:
            - customer_id
          query_params:
            - include_orders

      create_ticket:
        tool_name: create_support_ticket
        description: Create a support ticket in the CRM system.
        method: POST
        path: /tickets
        request:
          json_body: true

  reporting:
    enabled: true
    base_url: https://reports.example.com/api
    timeout_seconds: 20
    verify_tls: true
    default_auth_profile: reporting_jwt
    endpoints:
      usage_summary:
        tool_name: get_usage_summary
        description: Fetch aggregated usage metrics.
        method: GET
        path: /usage/summary

  partner:
    enabled: true
    base_url: https://partner.example.net
    timeout_seconds: 20
    verify_tls: true
    default_auth_profile: partner_oauth
    endpoints:
      order_status:
        tool_name: get_partner_order_status
        description: Retrieve the latest partner order status.
        method: GET
        path: /orders/{order_id}
        request:
          path_params:
            - order_id
```

### 12.3 Configuration Validation Rules

- Every `tool_name` must be unique across built-in and configured tools.
- Every enabled integration must define a valid `base_url`.
- Every enabled endpoint must define `method`, `path`, and `description`.
- Every referenced auth profile must exist and match one of the supported auth families.
- HTTPS should be required unless the endpoint is explicitly a local development target.
- Invalid config should produce actionable startup errors that identify the integration and endpoint.

### 12.4 Why This Config Shape Is Correct

This structure satisfies the user-level requirements directly:

- Users can configure external API integrations through `mcp/config.yaml`.
- Users can specify endpoints and auth methods through `mcp/config.yaml`.
- The MCP runtime can register capabilities without code changes for each new endpoint.
- The backend still sees a stable, meaningful tool catalog during capability discovery.

## 13. DuckDuckGo Search Capability

The MCP layer must include a built-in basic web search tool implemented with the `ddgs` Python package.

### Search Tool Contract

The built-in `web_search` tool should:

- accept a natural-language query
- accept an optional result-count override within configured limits
- return a normalized list of title, URL, and summary fields
- enforce a timeout and safe-search setting from `mcp/config.yaml`

### Recommended Result Shape

```json
{
  "ok": true,
  "tool": "web_search",
  "provider": "duckduckgo",
  "query": "latest Azure OpenAI pricing",
  "results": [
    {
      "title": "Azure OpenAI Service pricing",
      "url": "https://example.com/pricing",
      "snippet": "Pricing information for Azure OpenAI Service."
    }
  ],
  "error": null
}
```

### Search-Specific Rules

- The dependency name in packaging is `ddgs`; the import path is `ddgs`.
- Search results should be normalized before returning to the backend.
- Search failures should return structured errors instead of raw library exceptions.
- The search tool should be configurable but enabled by default for the MCP baseline.

## 14. Error Handling and Degraded Mode

| Failure case | Handling strategy | Backend-visible outcome |
| --- | --- | --- |
| `mcp/config.yaml` missing or invalid | Fail startup in strict mode or start degraded with affected tools disabled | Backend sees missing or reduced capability set |
| Unknown auth profile reference | Disable the affected tool and emit startup diagnostics | Backend cannot call the invalid tool |
| OAuth or OAuth2 token acquisition fails | Return structured auth error | Backend can explain that downstream data could not be retrieved |
| JWT expired or malformed | Return structured auth error without leaking token data | Backend receives a stable failure envelope |
| Downstream API timeout | Return structured timeout error with integration metadata | Backend can retry or explain transient failure |
| DuckDuckGo search failure | Return structured search error | Backend can explain search unavailability |
| Non-2xx API response | Return normalized result with status code and provider-safe error details | Backend can reason over the failure state |

### Error Design Rules

- Errors must be JSON-friendly and stable across all tools.
- Logs must redact `Authorization`, cookies, client secrets, refresh tokens, and raw JWT payloads.
- The MCP layer should prefer explicit tool disablement over silently publishing broken capabilities.

## 15. Security Assumptions and Constraints

- Outbound calls should use HTTPS and TLS verification by default.
- Secrets should be referenced from environment variables, not embedded directly in `mcp/config.yaml` when avoidable.
- Token caches should remain in memory only for the life of the MCP process.
- OAuth2 scopes and JWT audiences should be least-privilege and integration-specific.
- Tool responses must never echo secrets, raw signed JWTs, refresh tokens, or full auth headers.
- Request logs should capture endpoint identity and latency, but not raw sensitive payloads.

## 16. Local Development and Integration Workflow

The shared architecture in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) recommends starting MCP before the backend. In the current workspace, the backend is already available at `http://127.0.0.1:8010`, which is useful for end-to-end validation once the MCP tier is implemented.

### Recommended Local Workflow

1. Create or update `mcp/config.yaml` with server settings, auth profiles, and integrations.
2. Install MCP dependencies into `mcp/.venv`, including `ddgs`.
3. Start the MCP server on its configured host and port, such as `127.0.0.1:8011`.
4. Point the backend MCP client configuration at the MCP server.
5. Verify backend capability discovery through the running backend at `http://127.0.0.1:8010`.
6. Execute one built-in search call and one configured REST integration call.
7. Validate an auth-failure path and a timeout path.

### Startup Order Rule

For clean capability discovery, the preferred local startup order remains:

1. MCP
2. Backend
3. Frontend

If the backend is already running, restart it after the MCP server becomes available so startup discovery sees the final tool catalog.

## 17. Testing Strategy

| Layer | Primary tests |
| --- | --- |
| Config parsing | Validate `mcp/config.yaml` shape, required fields, and auth profile references |
| Auth adapters | JWT header attachment, OAuth signing, OAuth2 token acquisition and refresh |
| REST client | Timeout handling, TLS policy, retry behavior, response normalization |
| Built-in tools | `web_search` success and failure paths using `ddgs` mocks |
| Configured tools | Endpoint materialization and request execution against mocked APIs |
| End-to-end | Backend capability discovery and one tool invocation through MCP |

### Minimum MCP Test Scenarios

1. Startup with valid config and `web_search` enabled.
2. Startup failure or degraded startup with an invalid auth profile reference.
3. Successful configured endpoint call using JWT auth.
4. Successful configured endpoint call using OAuth auth.
5. Successful configured endpoint call using OAuth2 client credentials.
6. Structured timeout failure from a downstream API.
7. Structured search failure from DuckDuckGo.

## 18. Suggested Project Structure

```text
mcp/
├── app.py
├── config.yaml
├── configuration.py
├── health.py
├── auth/
│   ├── __init__.py
│   ├── jwt.py
│   ├── oauth.py
│   └── oauth2.py
├── clients/
│   ├── __init__.py
│   └── rest_client.py
├── models/
│   ├── __init__.py
│   ├── config.py
│   └── tool_result.py
├── tools/
│   ├── __init__.py
│   ├── rest_endpoints.py
│   └── web_search.py
├── docs/
│   └── mcp_architecture.md
└── tests/
    ├── test_config.py
    ├── test_auth.py
    ├── test_rest_client.py
    └── test_tools.py
```

## 19. Summary Decision Record

- The MCP layer remains the only BB1 tier that authenticates to downstream external APIs, as defined in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md).
- All MCP integrations, endpoints, and auth selections are externalized into `mcp/config.yaml`.
- The MCP layer publishes one built-in web-search capability using `ddgs` and additional config-defined REST tools.
- JWT, OAuth, and OAuth2 are first-class auth modes owned by MCP-local adapter layers.
- The backend continues to discover stable, meaningful capabilities over MCP without embedding downstream API knowledge.