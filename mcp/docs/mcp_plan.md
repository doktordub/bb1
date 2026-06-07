# BB1 MCP Implementation Plan

## 1. Planning Inputs

- Primary MCP source: [mcp_architecture.md](./mcp_architecture.md)
- Shared cross-tier source: [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md)
- Live backend integration target: `http://127.0.0.1:8010`
- Current backend MCP client default: [../../backend/config.yaml](../../backend/config.yaml) currently points to `http://127.0.0.1:9000/mcp`; to minimize coordination friction, prefer matching that MCP host and port for the first runnable baseline or update the backend config and restart the backend after the MCP server is available.
- Local environment constraint: Python is already available in `mcp/.venv`, so install, run, and test steps should use that interpreter rather than the system Python.
- Current MCP workspace state: `mcp/` currently contains docs and notes, but not the runtime modules proposed in Section 18 of [mcp_architecture.md](./mcp_architecture.md). Treat this as a greenfield implementation against an already-running backend consumer.

## 2. Delivery Goals

This implementation should preserve the architectural rules defined in [mcp_architecture.md](./mcp_architecture.md):

- Externalize all MCP runtime settings into `mcp/config.yaml`, including server settings, HTTP defaults, built-in search settings, auth profiles, integrations, endpoint paths, and stable tool names.
- Let users add or change outbound REST and API integrations only by editing `mcp/config.yaml`, including endpoint definitions and per-endpoint authentication selection.
- Support JWT, OAuth, and OAuth2 as first-class outbound auth families owned entirely by the MCP layer.
- Provide a built-in `web_search` capability backed by the `ddgs` package.
- Publish stable, meaningful MCP capability metadata to the backend instead of generic transport primitives.
- Normalize success and error payloads so the backend receives predictable, JSON-friendly result envelopes.
- Include `mcp/requirements.txt` and `mcp/README.md` as first-class deliverables so the MCP tier can be recreated and operated independently.

## 3. Planned File Deliverables

| File or area | Purpose | Target phase |
| --- | --- | --- |
| `mcp/app.py` | FastMCP app bootstrap, startup ordering, and dynamic tool registration | Phase 1-4 |
| `mcp/config.yaml` | Source of truth for server, HTTP, search, auth, integrations, and endpoints | Phase 1 |
| `mcp/configuration.py` | YAML loader, environment resolution, and validation orchestration | Phase 1 |
| `mcp/health.py` | Startup diagnostics, degraded-tool tracking, and runtime health snapshot | Phase 4 |
| `mcp/requirements.txt` | Runtime and test dependencies, including `ddgs` | Phase 1 |
| `mcp/README.md` | Setup, configuration, auth examples, run steps, and test instructions | Phase 5 |
| `mcp/auth/__init__.py` | Auth package exports | Phase 2 |
| `mcp/auth/jwt.py` | JWT bearer and signed-assertion support | Phase 2 |
| `mcp/auth/oauth.py` | OAuth 1.0a request signing for legacy APIs | Phase 2 |
| `mcp/auth/oauth2.py` | OAuth2 token acquisition, caching, and refresh behavior | Phase 2 |
| `mcp/clients/__init__.py` | Client package exports | Phase 2 |
| `mcp/clients/rest_client.py` | Shared async outbound HTTP client and response normalization entrypoint | Phase 2 |
| `mcp/models/__init__.py` | Model package exports | Phase 1 |
| `mcp/models/config.py` | Typed config models for YAML parsing and validation | Phase 1 |
| `mcp/models/tool_result.py` | Normalized success and error result envelope models | Phase 2 |
| `mcp/tools/__init__.py` | Tool package exports | Phase 3 |
| `mcp/tools/web_search.py` | Built-in DuckDuckGo-backed search capability | Phase 3 |
| `mcp/tools/rest_endpoints.py` | Config-driven REST tool materialization and invocation | Phase 3 |
| `mcp/tests/test_config.py` | Config shape, uniqueness, and fail-closed behavior | Phase 6 |
| `mcp/tests/test_auth.py` | JWT, OAuth, and OAuth2 adapter tests | Phase 6 |
| `mcp/tests/test_rest_client.py` | Timeout, TLS, retry, redaction, and normalization tests | Phase 6 |
| `mcp/tests/test_tools.py` | `web_search` and configured endpoint tool tests | Phase 6 |
| `mcp/tests/test_integration_flow.py` | Startup and discovery validation against backend expectations | Phase 6 |

## 4. Phase-by-Phase Plan

### [DONE] Phase 1. Foundation, configuration baseline, and packaging

**Objective**

Establish the MCP package layout, dependency baseline, and YAML-driven configuration model so every later capability is built on `mcp/config.yaml` rather than hard-coded values.

**Work**

- [DONE] Create the package layout proposed in Section 18 of [mcp_architecture.md](./mcp_architecture.md).
- [DONE] Add `mcp/app.py` with the minimal FastMCP bootstrap and a startup sequence that can load configuration before registering tools.
- [DONE] Implement `mcp/models/config.py` and `mcp/configuration.py` to parse `mcp/config.yaml` into typed models.
- [DONE] Seed `mcp/config.yaml` with the structural blocks defined in Section 12.2 of [mcp_architecture.md](./mcp_architecture.md): `server`, `http`, `tools.web_search`, `auth_profiles`, and `integrations`.
- [DONE] Make `mcp/config.yaml` the single source of truth for endpoint paths, tool names, HTTP methods, auth references, and timeouts.
- [DONE] Add `mcp/requirements.txt` with the minimum runtime and test dependencies needed for this baseline. The initial dependency set should include `fastmcp`, `httpx`, `PyYAML`, `pydantic`, `ddgs`, `PyJWT`, `authlib`, `uvicorn`, `pytest`, `pytest-asyncio`, and `respx`.

**Deliverables**

- [DONE] `mcp/app.py`
- [DONE] `mcp/config.yaml`
- [DONE] `mcp/configuration.py`
- [DONE] `mcp/models/config.py`
- [DONE] `mcp/models/__init__.py`
- [DONE] `mcp/requirements.txt`
- [DONE] Package directories for `auth/`, `clients/`, `models/`, `tools/`, and `tests/`

**Exit criteria**

- [DONE] The MCP process starts far enough to load `mcp/config.yaml` from `mcp/.venv` without hard-coded integration details.
- [DONE] The config schema can express user-defined endpoints and auth methods without code edits.
- [DONE] Dependency installation is reproducible from `mcp/requirements.txt`.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 6, 7, 8, 12, 18, 19

### [DONE] Phase 2. Authentication adapters and outbound HTTP substrate

**Objective**

Build the shared outbound execution layer before any tools are exposed, so every configured integration uses the same auth, retry, timeout, TLS, and normalization rules.

**Work**

- [DONE] Implement an auth profile registry that resolves integration-level defaults and endpoint-level overrides from `mcp/config.yaml`.
- [DONE] Add `mcp/auth/jwt.py` for both pre-issued bearer JWTs and locally signed JWT assertions, including expiration checks and header injection.
- [DONE] Add `mcp/auth/oauth.py` for OAuth 1.0a request signing for legacy REST APIs.
- [DONE] Add `mcp/auth/oauth2.py` for OAuth2 client-credentials flow and refresh-token-backed renewal, with in-memory token caching only.
- [DONE] Implement `mcp/clients/rest_client.py` around `httpx.AsyncClient` with configurable timeout, retry, TLS verification, and header redaction.
- [DONE] Define normalized result models in `mcp/models/tool_result.py` so both success and failure responses follow the envelope described in Section 9 of [mcp_architecture.md](./mcp_architecture.md).
- [DONE] Add redaction rules for authorization headers, client secrets, refresh tokens, cookies, and raw JWT material in logs and error payloads.

**Deliverables**

- [DONE] `mcp/auth/__init__.py`
- [DONE] `mcp/auth/jwt.py`
- [DONE] `mcp/auth/oauth.py`
- [DONE] `mcp/auth/oauth2.py`
- [DONE] `mcp/clients/__init__.py`
- [DONE] `mcp/clients/rest_client.py`
- [DONE] `mcp/models/tool_result.py`

**Exit criteria**

- [DONE] One request path per auth family can resolve credentials from configuration and attach the correct auth material without leaking secrets.
- [DONE] Timeouts, retries, TLS defaults, and redaction behavior are enforced centrally rather than inside individual tools.
- [DONE] OAuth2 token state stays in memory only for the lifetime of the MCP process.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 10, 11, 14, 15, 19

### [DONE] Phase 3. Config-driven REST tools and built-in DuckDuckGo search

**Objective**

Turn the config model into concrete MCP capabilities, including one built-in search tool and one MCP tool per configured REST endpoint.

**Work**

- [DONE] Implement `mcp/tools/web_search.py` using the `ddgs` package imported as `ddgs`.
- [DONE] Apply search settings from `mcp/config.yaml`, including enablement, safe-search, region, timeouts, and maximum result count.
- [DONE] Implement `mcp/tools/rest_endpoints.py` to materialize one MCP tool per enabled configured endpoint using its declarative `tool_name`, `description`, HTTP method, and path.
- [DONE] Support endpoint-level request metadata such as path params, query params, headers, and JSON body expectations.
- [DONE] Support integration default auth plus per-endpoint auth overrides, including explicit `none` when a tool should not authenticate.
- [DONE] Normalize search and REST responses into stable JSON-friendly envelopes before returning results to the backend.
- [DONE] Enforce fail-closed behavior for invalid endpoint definitions, duplicate `tool_name` values, and unknown auth profile references.

**Deliverables**

- [DONE] `mcp/tools/__init__.py`
- [DONE] `mcp/tools/web_search.py`
- [DONE] `mcp/tools/rest_endpoints.py`
- [DONE] Tool-registration helpers inside `mcp/app.py` or a local registry module

**Exit criteria**

- [DONE] `web_search` is discoverable and configurable from `mcp/config.yaml`.
- [DONE] Editing `mcp/config.yaml` can add, disable, or modify an external API tool without changing backend code.
- [DONE] Configured tools expose stable names and structured result envelopes instead of raw provider payloads.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 8, 9, 10, 12, 13, 14, 19

### [DONE] Phase 4. FastMCP startup flow, health, and backend discovery integration

**Objective**

Wire the server lifecycle so the MCP tier can start cleanly, report degraded state, and publish the final capability catalog to the live backend.

**Work**

- [DONE] Complete the startup order defined in Section 8 of [mcp_architecture.md](./mcp_architecture.md): load config, validate settings, build auth registry, build integrations, register `web_search`, then register configured REST tools.
- [DONE] Implement `mcp/health.py` to capture startup diagnostics, disabled tools, dependency state, and strict-versus-degraded startup results.
- [DONE] Fail startup or disable affected tools based on `server.strict_startup` and config validation severity.
- [DONE] Choose the first runnable MCP bind target to align with backend discovery. The lowest-friction baseline is `127.0.0.1:9000/mcp` because it matches the current default in [../../backend/config.yaml](../../backend/config.yaml); if a different port is chosen in `mcp/config.yaml`, update the backend config and restart the backend before validating discovery.
- [DONE] Add structured startup and request logging with sensitive-value redaction and enough metadata to identify the integration, endpoint, auth mode, and latency.
- [DONE] Restart the backend after the MCP server is available and validate that `GET /mcp/capabilities` on `http://127.0.0.1:8010` reflects the published tool catalog.

**Validation note**

- [DONE] On 2026-06-07, started MCP on `http://127.0.0.1:9000/mcp`, restarted the backend, and confirmed that `GET /mcp/capabilities` returned 5 cached capabilities: `bb1_web_search`, `bb1_get_customer_profile`, `bb1_create_support_ticket`, `bb1_get_usage_summary`, and `bb1_get_partner_order_status`.

**Deliverables**

- [DONE] Finalized `mcp/app.py` startup and shutdown flow
- [DONE] `mcp/health.py`
- [DONE] Startup diagnostics and degraded-mode handling
- [DONE] Backend discovery validation notes tied to the live backend at `http://127.0.0.1:8010`

**Exit criteria**

- [DONE] The MCP server starts cleanly with valid config and can degrade predictably when a tool or auth profile is invalid.
- [DONE] The backend can rediscover the stable MCP capability set after restart.
- [DONE] Startup diagnostics identify invalid integrations and disabled tools explicitly.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 7, 8, 9, 14, 16, 19

### [DONE] Phase 5. Operator documentation, sample configuration, and local workflow

**Objective**

Make the MCP tier operable by documenting how to install dependencies, configure integrations, run the server, and connect it to the existing backend.

**Work**

- [DONE] Write `mcp/README.md` with setup, install, run, and test commands that explicitly use `mcp/.venv`.
- [DONE] Document the expected `mcp/config.yaml` structure with examples for `jwt`, `oauth`, and `oauth2` auth profiles and at least one configured REST integration example.
- [DONE] Document environment variables for secret material so users can wire credentials without placing secrets directly in `mcp/config.yaml`.
- [DONE] Document the built-in `web_search` capability, including the dependency name `ddgs`, the import path `ddgs`, and the configurable safety and result-limit knobs.
- [DONE] Document backend integration steps for the live backend at `http://127.0.0.1:8010`, including when to restart the backend so startup discovery picks up the final MCP tool catalog.
- [DONE] Add a short operator smoke checklist covering startup, discovery, one successful search call, one successful REST call, one auth failure, and one timeout failure.

**Deliverables**

- [DONE] `mcp/README.md`
- [DONE] Finalized `mcp/config.yaml` examples and inline comments
- [DONE] Optional operator notes in `mcp/docs/` if the README becomes too dense

**Exit criteria**

- [DONE] A new operator can install dependencies from `mcp/requirements.txt`, configure integrations through YAML and environment variables, and run the MCP server without reading source files.
- [DONE] The README clearly explains how endpoint definitions and auth methods are externalized into `mcp/config.yaml`.
- [DONE] The backend restart and validation workflow is documented against the live backend target.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 12, 13, 16, 19

### [DONE] Phase 6. Testing, failure injection, and end-to-end validation

**Objective**

Harden the MCP tier with focused tests and a deterministic validation path that includes the already-running backend consumer.

**Work**

- [DONE] Add config parsing tests for required fields, duplicate tool names, missing auth profiles, HTTPS policy, and strict-startup behavior.
- [DONE] Add auth tests for JWT header attachment, OAuth 1.0a request signing, OAuth2 client-credentials acquisition, and refresh-token reuse.
- [DONE] Add REST client tests for timeout handling, retry policy, TLS verification, redaction, and normalized non-2xx failures.
- [DONE] Add tool tests for successful and failed `web_search` calls using mocks around `ddgs`.
- [DONE] Add tool tests for configured REST endpoint materialization, request mapping, and structured success and error envelopes.
- [DONE] Add an integration validation path that starts the MCP server, confirms direct tool discovery, restarts the backend, and verifies backend-side discovery through `GET /mcp/capabilities` on `http://127.0.0.1:8010`.
- [DONE] Add at least one deterministic end-to-end invocation check using either a lightweight MCP client or a controlled backend chat prompt so one built-in tool and one configured REST tool are exercised beyond unit tests.

**Validation note**

- [DONE] On 2026-06-07, `./mcp/.venv/Scripts/python.exe -m pytest mcp/tests` passed 28 tests, including the new config and integration-flow coverage.
- [DONE] On 2026-06-07, started `mcp/app.py` with `mcp/.venv`, restarted the backend with `backend/.venv`, and confirmed live backend discovery at `GET http://127.0.0.1:8010/mcp/capabilities` returned 5 cached capabilities: `bb1_create_support_ticket`, `bb1_get_customer_profile`, `bb1_get_partner_order_status`, `bb1_get_usage_summary`, and `bb1_web_search`.

**Deliverables**

- [DONE] `mcp/tests/test_config.py`
- [DONE] `mcp/tests/test_auth.py`
- [DONE] `mcp/tests/test_rest_client.py`
- [DONE] `mcp/tests/test_tools.py`
- [DONE] `mcp/tests/test_integration_flow.py`

**Exit criteria**

- [DONE] The minimum test scenarios listed in Section 17 of [mcp_architecture.md](./mcp_architecture.md) are covered.
- [DONE] Backend discovery works against the live backend after MCP startup and backend restart.
- [DONE] Auth failures, timeout failures, and search failures all return structured, stable error envelopes.

**Architecture references**

- [mcp_architecture.md](./mcp_architecture.md): Sections 14, 16, 17, 19

## 5. Recommended Build Order Inside the Phases

Within the phases above, the lowest-risk implementation order is:

1. Config models, loader, and `config.yaml` baseline
2. Dependency baseline in `mcp/requirements.txt` and a bootable FastMCP shell
3. Auth adapters and the shared outbound REST client
4. Built-in `web_search` and config-driven REST tool materialization
5. Health, degraded startup behavior, and backend capability discovery validation
6. README, smoke notes, and full test coverage

This ordering keeps the hardest-to-change boundaries, configuration ownership and auth isolation, stable before tool registration and backend integration are finalized.

## 6. Definition of Done for the MCP POC

The MCP POC is complete when all of the following are true:

1. All MCP runtime configuration is externalized into `mcp/config.yaml`, consistent with Section 12 of [mcp_architecture.md](./mcp_architecture.md).
2. Users can add or change outbound API integrations, endpoints, and auth methods by editing `mcp/config.yaml` and environment variables only.
3. JWT, OAuth, and OAuth2 are all supported as first-class outbound auth modes owned by MCP-local adapters.
4. The built-in `web_search` tool is implemented with `ddgs` and returns normalized results.
5. The MCP server publishes a stable capability catalog that the backend at `http://127.0.0.1:8010` can rediscover after restart.
6. `mcp/requirements.txt` and `mcp/README.md` are present and sufficient to recreate and operate the MCP tier.
7. The test suite covers the configuration, auth, REST client, built-in search, configured endpoint, degraded mode, and backend discovery scenarios described in Sections 14, 16, and 17 of [mcp_architecture.md](./mcp_architecture.md).