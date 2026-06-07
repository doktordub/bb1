# BB1 Backend Implementation Plan

## 1. Purpose

This plan turns the backend design in [back_architecture.md](./back_architecture.md) into a phased implementation sequence with concrete deliverables.

It is grounded in the installed runtime already present under `backend/.venv/Lib/site-packages`:

- `agent_framework 1.8.0`
- `agent_framework_openai 1.8.0`
- `fastapi`, `uvicorn`, and `sse_starlette`

The plan assumes the backend is still greenfield code. At the time of writing, the repo contains the backend architecture document and the virtual environment, but not the application modules proposed in Section 18 of [back_architecture.md](./back_architecture.md).

## 2. Verified Framework Baseline

The implementation should directly use the installed Agent Framework primitives called out in Section 6 of [back_architecture.md](./back_architecture.md):

- `agent_framework.Agent`
- `agent_framework.AgentSession`
- `agent_framework.InMemoryHistoryProvider`
- `agent_framework.ContextWindowCompactionStrategy`
- `agent_framework.MCPStreamableHTTPTool`
- `agent_framework.AgentResponseUpdate`

For the LLM integration, the installed OpenAI-compatible adapter should be used as the first path because `agent_framework_openai` is already available in the environment. The concrete client to target is `agent_framework.openai.OpenAIChatCompletionClient`, which matches the local `/v1/chat/completions` endpoint style shown in the project request.

## 3. Configuration Baseline

The backend configuration file is [../config.yaml](../config.yaml). It should be treated as the single source of truth for:

- backend host and port
- local LLM endpoint base URL
- LLM model name
- request timeout, temperature, and token limits
- MCP endpoint and tool policy
- stream heartbeat and observability settings

This matches the configuration ownership described in Section 14 of [back_architecture.md](./back_architecture.md). The implementation should load endpoint and model values from `config.yaml` rather than hard-coding them in the runtime.

## 4. Phased Delivery Plan

### [DONE] Phase 1. Bootstrap the service skeleton

Architecture anchors:

- Section 5: backend responsibility separation
- Section 6: async FastAPI host and single-agent baseline
- Section 8: runtime component boundaries
- Section 18: target project structure

Scope:

- [DONE] Create the package layout proposed in Section 18 of [back_architecture.md](./back_architecture.md).
- [DONE] Add `backend/app.py` as the FastAPI entrypoint with lifespan startup and shutdown hooks.
- [DONE] Add typed configuration loading for [../config.yaml](../config.yaml).
- [DONE] Define API and domain models in `backend/models/api.py` and `backend/models/domain.py`.
- [DONE] Add a dependency container or simple service registry for runtime state shared across routes.

Deliverables:

- [DONE] `backend/app.py`
- [DONE] `backend/models/api.py`
- [DONE] `backend/models/domain.py`
- [DONE] configuration loader module
- [DONE] package directories under `backend/routes`, `backend/agent`, and `backend/stream`

Exit criteria:

- [DONE] The backend process starts cleanly with FastAPI and loads `config.yaml`.
- [DONE] The app can return a minimal `GET /status` response even before the agent runtime is fully wired.

### [DONE] Phase 2. Build the conversation authority and single-turn guard

Architecture anchors:

- Section 3: one active turn at a time
- Section 5: conversation authority responsibility
- Section 10: visible versus internal state separation
- Section 11.1: turn admission rules

Scope:

- [DONE] Implement `backend/agent/context_store.py` for visible messages and backend-only turn trace metadata.
- [DONE] Implement `backend/agent/session_registry.py` for the process-scoped `AgentSession` and active-turn lock.
- [DONE] Add reset semantics that clear visible state, internal session state, trace buffers, and partial streamed output, but preserve MCP capability cache.
- [DONE] Add request ID allocation and canonical timestamp handling.

Deliverables:

- [DONE] `backend/agent/context_store.py`
- [DONE] `backend/agent/session_registry.py`
- [DONE] reset and lock domain logic
- [DONE] visible message schema aligned to Section 10.1 of [back_architecture.md](./back_architecture.md)

Exit criteria:

- [DONE] The backend can append a visible user turn, reject overlap with `409 Conflict`, and refuse resets during an active turn.
- [DONE] `GET /context` can return frontend-safe history without tool metadata.

### [DONE] Phase 3. Wire the LLM client and agent runtime

Architecture anchors:

- Section 6: framework baseline
- Section 9: process-scoped runtime model
- Section 14: provider selection and token settings
- Section 15: degraded startup behavior

Scope:

- [DONE] Add an LLM client factory that reads provider, base URL, model, token limits, timeout, and temperature from [../config.yaml](../config.yaml).
- [DONE] Instantiate `agent_framework.openai.OpenAIChatCompletionClient` against the local OpenAI-compatible endpoint.
- [DONE] Create the process-scoped `Agent`, `AgentSession`, explicit `InMemoryHistoryProvider`, and `ContextWindowCompactionStrategy` described in Section 9 of [back_architecture.md](./back_architecture.md).
- [DONE] Load system instructions from `backend/docs/agent_system_prompt.md`.
- [DONE] Surface LLM readiness separately from overall process readiness.

Deliverables:

- [DONE] `backend/agent/runtime.py`
- [DONE] `backend/agent/llm_client.py`
- [DONE] system prompt file at `backend/docs/agent_system_prompt.md`
- [DONE] `backend/agent/health.py`

Exit criteria:

- [DONE] The runtime can execute a basic chat turn against the configured local endpoint.
- [DONE] History provider settings match Section 9.3 of [back_architecture.md](./back_architecture.md).
- [DONE] Compaction settings are sourced from configuration, not embedded in code.

### [DONE] Phase 4. Add MCP connectivity and capability discovery

Architecture anchors:

- Section 5: MCP integration responsibility
- Section 8: `mcp_gateway.py` and capability cache components
- Section 13: MCP transport and discovery policy
- Section 15: degraded MCP startup behavior

Scope:

- [DONE] Implement `backend/agent/mcp_gateway.py` around `agent_framework.MCPStreamableHTTPTool`.
- [DONE] Implement `backend/agent/capability_cache.py` to hold normalized tool metadata for API exposure.
- [DONE] Discover capabilities during app startup, cache only safe metadata, and avoid on-demand discovery in routes.
- [DONE] Enforce the no-direct-downstream-call boundary from Section 13.4 of [back_architecture.md](./back_architecture.md).

Deliverables:

- [DONE] `backend/agent/mcp_gateway.py`
- [DONE] `backend/agent/capability_cache.py`
- [DONE] startup discovery flow and shutdown cleanup
- [DONE] capability response mapping for `GET /mcp/capabilities`

Exit criteria:

- [DONE] Startup populates capability cache when MCP is reachable.
- [DONE] MCP discovery failure produces degraded status without corrupting conversation state.
- [DONE] The backend does not implement direct downstream API clients outside MCP.

### [DONE] Phase 5. Implement REST endpoints and SSE streaming

Architecture anchors:

- Section 11: request and streaming lifecycle
- Section 12: REST and SSE behavior
- Section 15: structured errors and failure rules
- Section 17: request correlation

Scope:

- [DONE] Implement `backend/routes/chat.py`, `backend/routes/context.py`, `backend/routes/status.py`, `backend/routes/capabilities.py`, and `backend/routes/stream.py`.
- [DONE] Implement `backend/stream/broker.py` for subscriber management, heartbeat, and per-request fan-out.
- [DONE] Implement `backend/agent/update_mapper.py` to translate `AgentResponseUpdate` events into `connected`, `token`, `tool_status`, `complete`, and `error` SSE events.
- [DONE] Ensure visible assistant turns are committed only after a successful final response, consistent with Section 11.3 of [back_architecture.md](./back_architecture.md).

Deliverables:

- [DONE] route modules under `backend/routes/`
- [DONE] `backend/stream/broker.py`
- [DONE] `backend/agent/update_mapper.py`
- [DONE] structured REST error payloads and SSE event payloads

Exit criteria:

- [DONE] `POST /chat` starts a turn and streams assistant updates over `GET /chat/stream`.
- [DONE] `GET /context` remains a visible-only projection.
- [DONE] `POST /context/reset` obeys the active-turn refusal rule.
- [DONE] `GET /status` and `GET /mcp/capabilities` reflect runtime state accurately.

### [DONE] Phase 6. Test, harden, and document operational behavior

Architecture anchors:

- Section 15: error handling and degraded behavior
- Section 17: observability and diagnostics
- Section 18: suggested test layout
- Section 19: minimum backend test scenarios

Scope:

- [DONE] Add route, runtime, stream-mapping, and MCP gateway tests under `backend/tests/`.
- [DONE] Mock the provider-specific chat client behind the Agent Framework abstraction and mock or locally host the MCP server.
- [DONE] Add structured logging keyed by `request_id`, `session_id`, route name, model, and tool name.
- [DONE] Add a manual smoke-test checklist for startup, streaming, overlap rejection, reset behavior, and degraded MCP mode.

Deliverables:

- [DONE] `backend/tests/test_chat_routes.py`
- [DONE] `backend/tests/test_context_routes.py`
- [DONE] `backend/tests/test_stream_mapping.py`
- [DONE] `backend/tests/test_mcp_gateway.py`
- [DONE] `backend/tests/test_agent_runtime.py`
- [DONE] operator notes for local startup and smoke validation

Exit criteria:

- [DONE] All minimum test scenarios from Section 19 of [back_architecture.md](./back_architecture.md) are covered.
- [DONE] Logs and status responses make LLM and MCP failures diagnosable without exposing secrets.

## 5. Recommended Build Order Inside the Phases

Within the phases above, the lowest-risk implementation order is:

1. [DONE] Configuration loader and app bootstrap
2. [DONE] Context store and active-turn lock
3. [DONE] LLM client factory and single-agent runtime
4. [DONE] MCP gateway and capability cache
5. [DONE] Route handlers and SSE broker
6. [DONE] Tests, failure injection, and documentation

This ordering keeps the most volatile integrations, LLM and MCP, behind stable internal interfaces before the HTTP layer is finalized.

## 6. Definition of Done for the Backend POC

The backend POC is complete when all of the following are true:

1. The service implements the endpoint set defined in Section 2 and Section 12 of [back_architecture.md](./back_architecture.md).
2. One active chat turn at a time is enforced exactly as described in Section 11.1 of [back_architecture.md](./back_architecture.md).
3. Visible conversation state remains separate from backend-only tool and trace metadata as required by Section 10 of [back_architecture.md](./back_architecture.md).
4. The local LLM endpoint and model can be changed only by editing [../config.yaml](../config.yaml).
5. MCP capability discovery is startup-driven, cached, and exposed through `GET /mcp/capabilities`.
6. The test suite covers the minimum scenarios listed in Section 19 of [back_architecture.md](./back_architecture.md).