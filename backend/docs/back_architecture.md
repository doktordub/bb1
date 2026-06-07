# BB1 Backend Architecture

## 1. Purpose and Relationship to the Shared Architecture

This document defines the backend-specific architecture for the BB1 proof-of-concept chat agent.

It refines, but does not replace, the shared BB1 architecture contract intended to live at `docs/bb1-architecture.md`. In the current workspace, the active source for that shared contract is [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md). All references in this document to the shared BB1 architecture should be read against that current source until the canonical shared document is renamed or added.

This backend architecture keeps the cross-tier boundaries fixed by the shared document:

- The frontend remains presentation-only.
- The backend remains the system of record for active conversation state.
- The MCP tier remains the only tier that authenticates to downstream external APIs.
- REST and SSE remain the backend-facing protocols for the frontend.
- MCP remains the backend-facing protocol for tool discovery and tool invocation.

## 2. Backend Scope

### In Scope

- The backend HTTP API for `POST /chat`, `GET /context`, `POST /context/reset`, `GET /status`, `GET /mcp/capabilities`, and `GET /chat/stream`
- The in-memory conversation model for the single-user POC runtime
- The agent orchestration loop built on the installed Microsoft Agent Framework
- MCP capability discovery, tool invocation, and capability caching
- SSE translation from framework streaming updates to frontend events
- Backend-side readiness, degraded mode, and error handling

### Out of Scope

- Frontend rendering behavior beyond the contract already defined in the shared architecture
- Direct outbound calls from the backend to protected downstream APIs
- Persistent storage, long-term memory, or multi-user tenancy
- Production-grade scaling, failover, or distributed coordination
- Enterprise authentication between frontend and backend

## 3. Design Drivers

The backend design is controlled by the following requirements inherited from the shared architecture:

1. One active chat turn at a time for deterministic in-memory context behavior.
2. Backend-owned canonical conversation state, with the frontend consuming a projection of that state.
3. Streaming assistant output over SSE while the turn is still running.
4. Tool discovery and tool execution through MCP, not through backend-owned API clients.
5. No persistence; all state is scoped to the running backend process.
6. A clean distinction between visible conversation history and backend-only execution metadata.

## 4. Shared-Contract Cross-Reference

| Shared architecture area | Shared source | Backend refinement in this document |
| --- | --- | --- |
| Tier responsibilities | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 5 | Sections 5, 7, and 8 |
| End-to-end request flow | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 6 | Sections 9 and 11 |
| Context lifecycle | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 7 | Section 10 |
| Clear workflow | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 8 | Sections 10 and 11 |
| REST and SSE interfaces | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 9 | Section 12 |
| MCP integration model | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 10 | Section 13 |
| Configuration strategy | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 12 | Section 14 |
| Error handling | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 16 | Section 15 |
| Testing strategy | `docs/bb1-architecture.md` / current source [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 19 | Section 18 |

## 5. Backend Responsibilities

The backend owns five responsibilities and should keep them separate in code:

| Responsibility | Description | Must Not Become |
| --- | --- | --- |
| HTTP API layer | Receives REST calls, manages SSE clients, validates payloads, and maps exceptions to HTTP or SSE error contracts | Agent logic or tool-specific business code |
| Conversation authority | Maintains the active in-memory conversation state and the visible message projection returned by `GET /context` | Frontend cache or database abstraction |
| Agent orchestration | Runs the model turn, wires tools into the model, handles streaming updates, and commits the final assistant turn | UI formatting logic |
| MCP integration | Connects to FastMCP, discovers tool metadata, caches capabilities, and exposes tool availability to the API layer | Direct external API client layer |
| Readiness and diagnostics | Reports LLM/MCP readiness, active turn state, and degraded behavior through `GET /status` and logs | Hidden internal-only state |

## 6. Technology Baseline

The backend architecture is grounded in the installed Agent Framework packages already present under `backend/.venv/Lib/site-packages`. The current core package available in this workspace is `agent_framework 1.8.0`.

### Agent Framework Baseline Used by This Design

| Concern | Installed framework primitive | Architectural use in BB1 backend |
| --- | --- | --- |
| Agent execution | `agent_framework.Agent` | Primary single-agent orchestration runtime |
| Session state | `agent_framework.AgentSession` | Process-resident active session with mutable in-memory state |
| Local history | `agent_framework.InMemoryHistoryProvider` | Internal conversation and tool-aware history storage |
| Context trimming | `agent_framework.ContextWindowCompactionStrategy` | Enforces prompt-size limits without persistence |
| MCP connectivity | `agent_framework.MCPStreamableHTTPTool` | Connects backend to the FastMCP server over HTTP/SSE |
| Streaming results | `agent_framework.AgentResponseUpdate` and `ResponseStream` | Mapped into backend SSE events for the frontend |
| Provider abstraction | `SupportsChatGetResponse` / `BaseChatClient` | Keeps the orchestration code independent of a specific model vendor |
| Future orchestration expansion | `WorkflowAgent`, `SequentialBuilder`, `GroupChatBuilder` | Explicitly out of scope for this POC baseline |

### Architectural Consequences

- The backend should be implemented as an async API service so it can consume async LLM calls, async MCP transport, and SSE streaming without thread-bridging glue.
- FastAPI on Uvicorn is the recommended HTTP host for the backend POC because the backend is API-only and the installed environment already includes `fastapi`, `uvicorn`, and `sse_starlette`.
- The baseline orchestration should use a single `Agent` rather than the installed multi-agent orchestration primitives. The shared architecture describes one orchestration authority, not a group-chat topology.

## 7. High-Level Backend Architecture

```mermaid
flowchart LR
    Frontend[Frontend Flask UI]
    API[Backend API Layer]
    Stream[SSE Stream Broker]
    TurnManager[Turn Manager]
    VisibleStore[Visible Conversation Store]
    AgentRuntime[Agent Runtime]
    Session[AgentSession + InMemoryHistoryProvider]
    Compaction[ContextWindowCompactionStrategy]
    MCPGateway[MCP Gateway]
    CapCache[Capability Cache]
    MCP[MCP FastMCP Server]
    LLM[LLM Chat Client]

    Frontend -->|REST| API
    API --> Stream
    API --> TurnManager
    TurnManager --> VisibleStore
    TurnManager --> AgentRuntime
    AgentRuntime --> Session
    AgentRuntime --> Compaction
    AgentRuntime --> MCPGateway
    AgentRuntime --> LLM
    MCPGateway --> CapCache
    MCPGateway --> MCP
    Stream -->|SSE| Frontend
```

## 8. Backend Runtime Components

| Component | Responsibility | Key Data Owned |
| --- | --- | --- |
| `app.py` / service host | App startup, shutdown, route registration, dependency wiring | Application lifespan state |
| `routes/chat.py` | Accept chat requests and reject overlapping turns | Request ID, validation result |
| `routes/context.py` | Return visible messages and reset active state | Visible conversation projection |
| `routes/status.py` | Report LLM and MCP readiness | Component health snapshot |
| `routes/capabilities.py` | Return cached MCP tool metadata | Capability cache projection |
| `stream/broker.py` | Manage SSE subscribers and event fan-out | Connected stream clients, active request IDs |
| `agent/runtime.py` | Own the single active `Agent`, run turns, consume updates | Agent instance, compaction policy |
| `agent/session_registry.py` | Hold the process-scoped `AgentSession` and reset behavior | `AgentSession`, lock state |
| `agent/context_store.py` | Store visible user/assistant messages and internal turn metadata separately | `visible_messages`, turn traces |
| `agent/mcp_gateway.py` | Manage `MCPStreamableHTTPTool`, discovery, and capability cache | MCP tool instance, cached capability list |
| `agent/update_mapper.py` | Convert Agent Framework streaming updates into SSE events | Partial assistant text, tool status events |

## 9. Agent Runtime Design

### 9.1 Baseline Runtime Model

The backend should construct one process-scoped agent runtime during application startup and reuse it for all turns during the life of the process.

The runtime should contain:

- One provider-specific chat client implementing the Agent Framework chat client contract
- One `Agent`
- One process-scoped `AgentSession`
- One explicit `InMemoryHistoryProvider`
- One `ContextWindowCompactionStrategy`
- One connected `MCPStreamableHTTPTool`

### 9.2 Why a Process-Scoped Session Is Correct for This POC

The shared architecture defines a single-user, in-memory-only POC. That maps cleanly to one long-lived `AgentSession` for the process runtime.

The framework's `AgentSession` is a lightweight container with:

- `session_id` for local identity
- `service_session_id` when an underlying model service uses a service-managed conversation identifier
- `state`, a mutable dictionary shared across history providers and other runtime helpers

For the BB1 backend POC, `session.state` is the internal execution store, not the API shape exposed to the frontend.

### 9.3 History Provider Configuration

The backend should configure `InMemoryHistoryProvider` explicitly rather than relying on implicit defaults so the intended behavior is obvious in code.

Recommended behavior:

- `load_messages=True`
- `store_inputs=True`
- `store_outputs=True`
- `store_context_messages=False`
- `skip_excluded=True`

That configuration preserves the internal conversation history needed by the agent while preventing the backend from treating raw provider-injected context as frontend-visible history.

### 9.4 Context Compaction

The backend should use `ContextWindowCompactionStrategy` with model-specific limits from configuration.

The framework implementation computes an input budget from:

- `max_context_window_tokens`
- `max_output_tokens`

It then applies two stages:

1. Tool-result compaction when the conversation reaches the configured tool-eviction threshold.
2. Oldest-message truncation when the conversation reaches the configured truncation threshold.

For the POC, the default thresholds exposed by the framework are acceptable unless testing shows otherwise:

- Tool eviction threshold: `0.5`
- Truncation threshold: `0.8`

## 10. Conversation and State Model

The backend must keep two in-memory projections of the active conversation.

| State bucket | Purpose | Visibility |
| --- | --- | --- |
| Visible conversation store | User and assistant messages returned by `GET /context` and rendered by the frontend | Exposed to frontend |
| Agent session history | Full model-facing history persisted by `InMemoryHistoryProvider` inside `AgentSession.state` | Backend-only |
| Turn trace metadata | Request ID, timing, tool activity, partial output, failure details | Backend-only |
| Capability cache | MCP-discovered tool names, descriptions, and selected schema metadata | Exposed through `GET /mcp/capabilities` |

### 10.1 Visible Message Rules

The visible conversation store should contain only records with this logical shape:

- `id`
- `role` in `user` or `assistant`
- `content`
- `timestamp`

It must not contain:

- Raw tool call payloads
- Raw MCP result payloads
- Framework response IDs
- Provider-specific transport metadata

### 10.2 Internal Agent History Rules

The internal session history may include tool-related content because that history exists for model reasoning, not for the frontend contract.

This separation is mandatory because the shared architecture explicitly distinguishes visible messages from backend-only execution metadata.

### 10.3 Reset Behavior

`POST /context/reset` should clear all of the following in one operation:

- Visible conversation store
- Process-scoped `AgentSession`
- Turn trace metadata
- Any partial streamed assistant output still buffered for SSE

The capability cache should not be cleared by a context reset because capability discovery is not conversation state.

## 11. Request and Streaming Lifecycle

### 11.1 Turn Admission Rules

The backend should protect the runtime with a single active-turn guard, implemented as an async lock or equivalent single-flight primitive.

Behavior:

- If no turn is active, `POST /chat` accepts the request, allocates a `request_id`, and begins orchestration.
- If a turn is active, `POST /chat` returns `409 Conflict`.
- While a turn is active, `POST /context/reset` should return a blocking error or a clear refusal response rather than mutating state mid-turn.

### 11.2 Turn Execution Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Frontend
    participant API as Backend API
    participant Store as Context Store
    participant Runtime as Agent Runtime
    participant Session as AgentSession
    participant MCP as MCP Gateway
    participant Agent as Agent Framework Agent

    Frontend->>API: POST /chat
    API->>Runtime: acquire single-turn lock
    API->>Store: append visible user message
    Runtime->>Agent: run(..., stream=True, session=active_session)
    Agent->>Session: load and update internal history
    alt tool needed
        Agent->>MCP: invoke MCP function via MCPStreamableHTTPTool
        MCP-->>Agent: structured tool result
    end
    Agent-->>Runtime: AgentResponseUpdate stream
    Runtime-->>API: mapped token/tool_status events
    API-->>Frontend: SSE events
    Agent-->>Runtime: final AgentResponse
    Runtime->>Store: append visible assistant message
    Runtime->>API: release single-turn lock
```

### 11.3 Commit Rules

- The visible user message is appended before orchestration starts.
- The visible assistant message is appended only after a final successful `AgentResponse` is available.
- If the turn fails after partial streaming, the backend may emit an SSE `error` event, but it must not commit a completed assistant message.

## 12. REST and SSE Interface Refinement

This document does not change the endpoints or event names defined by the shared architecture. It refines their backend behavior.

### 12.1 REST Endpoint Behavior

| Endpoint | Backend behavior |
| --- | --- |
| `POST /chat` | Validate message, reject overlap, create `request_id`, append visible user turn, start agent turn |
| `GET /context` | Return the visible conversation projection only |
| `POST /context/reset` | Refuse reset during active turn, otherwise clear visible and internal conversation state |
| `GET /status` | Return service health plus LLM and MCP readiness state |
| `GET /mcp/capabilities` | Return the backend's cached MCP discovery snapshot |
| `GET /chat/stream` | Register or resume a long-lived SSE stream for assistant updates |

### 12.2 SSE Event Mapping

The backend should map Agent Framework streaming updates to the shared SSE event contract as follows.

| SSE event | Source inside backend |
| --- | --- |
| `connected` | Emitted when the SSE client is registered successfully |
| `token` | Emitted when an `AgentResponseUpdate` contains assistant text content |
| `tool_status` | Emitted when an update contains MCP tool-call or MCP tool-result content such as `mcp_server_tool_call` or `mcp_server_tool_result` |
| `complete` | Emitted when the `ResponseStream` finalizer yields a successful final `AgentResponse` |
| `error` | Emitted when the turn terminates unsuccessfully |

### 12.3 SSE Payload Guidance

Every streamed event should include at least:

- `request_id`
- `timestamp`
- Event-specific payload

`tool_status` should include a sanitized tool name and status phase, but not raw secrets or unfiltered downstream payloads.

## 13. MCP Integration Architecture

### 13.1 Transport Choice

The backend should use `MCPStreamableHTTPTool` as the standard MCP transport for this POC because:

- The shared architecture places the MCP tier out-of-process.
- The installed framework explicitly supports streamable HTTP MCP servers.
- FastMCP is a good fit for HTTP/SSE transport in local development.

`MCPStdioTool` and `MCPWebsocketTool` remain valid framework options but are not the recommended baseline for this three-tier layout.

### 13.2 MCP Tool Configuration

The MCP gateway should configure the framework transport with:

- A stable backend-owned MCP connection name
- The configured MCP URL
- A tool-name prefix to avoid collisions with future local tools
- An allowlist of tool names when the POC narrows tool scope
- `approval_mode="never_require"` unless a user-approval UX is deliberately added later

The backend should not rely on ad hoc string names for capabilities. Instead, it should read the normalized function metadata exposed by the connected MCP tool and cache only the fields needed by `/mcp/capabilities`.

### 13.3 Capability Discovery and Cache Policy

On startup:

1. Create the `MCPStreamableHTTPTool`.
2. Enter its async lifecycle so it discovers tools from the MCP server.
3. Read the discovered function list.
4. Cache the normalized tool names and descriptions for API exposure.

At runtime:

- `GET /mcp/capabilities` should read from the cache, not perform discovery on demand.
- The backend may expose an empty or stale cache while reporting degraded MCP readiness if discovery fails.

### 13.4 Boundary Rule

The backend must not acquire OAuth tokens, sign JWTs, or directly invoke protected downstream APIs. Those responsibilities stay inside the MCP tier exactly as the shared architecture requires.

## 14. Configuration Strategy

The backend owns `backend/config.yaml` and should keep configuration values aligned with the shared contract.

### 14.1 Recommended Configuration Areas

```yaml
server:
  host: 127.0.0.1
  port: 8000

llm:
  provider: openai
  model: gpt-4.1
  request_timeout_seconds: 30
  max_context_window_tokens: 128000
  max_output_tokens: 4000

agent:
  name: bb1-backend-agent
  instruction_file: backend/docs/agent_system_prompt.md

context:
  max_visible_messages: 100
  reject_overlapping_requests: true

stream:
  heartbeat_seconds: 15

mcp:
  url: http://127.0.0.1:9000/mcp
  request_timeout_seconds: 30
  tool_name_prefix: bb1
  allowed_tools: []

observability:
  log_level: info
  enable_otel: false
```

### 14.2 Configuration Rules

- Secrets should come from environment variables or secret references, not literal values in `config.yaml`.
- The model provider should be selected behind a chat-client factory so the rest of the backend depends only on Agent Framework abstractions.
- Context compaction values must be set from the same model limits used by the selected chat client.

## 15. Error Handling and Degraded Behavior

| Failure case | Backend behavior | User-facing effect |
| --- | --- | --- |
| LLM client cannot initialize | Start in degraded mode or fail fast, depending on config | `GET /status` reports degraded or unavailable |
| MCP discovery fails at startup | Mark MCP as degraded, log failure, keep capability cache empty or stale | Frontend can still diagnose via `GET /status` and `GET /mcp/capabilities` |
| MCP tool call fails mid-turn | Emit `tool_status` and then a structured turn error or fallback answer | User sees that external data could not be retrieved |
| Overlapping `POST /chat` | Return `409 Conflict` immediately | Frontend disables input and can show a deterministic busy state |
| SSE client disconnects | Keep backend turn running, allow frontend to reconnect and restore from `GET /context` | Visible history remains recoverable |
| Reset requested during active turn | Reject reset while lock is held | No mid-turn context corruption |

### Error Rules

- The backend should always preserve the currently valid visible conversation history when a turn fails.
- Only the final successful assistant response should be committed as a visible assistant turn.
- Structured error objects over REST and structured `error` events over SSE should be used instead of raw exceptions.

## 16. Security and Trust Model

The backend inherits the security assumptions from the shared architecture and adds these backend-specific rules:

- No secrets are stored in the visible conversation projection.
- No raw downstream credentials are emitted over SSE or REST.
- MCP tool calls should be allowlisted where practical.
- The backend should log tool names and outcome states, not sensitive payload bodies.
- If future per-request metadata must be forwarded to MCP, the framework's MCP transport header injection features should be treated as internal backend infrastructure and never exposed directly to the frontend.

## 17. Observability and Diagnostics

The backend should emit correlated logs keyed by:

- `request_id`
- `session_id`
- Route name
- LLM provider and model
- MCP tool name when applicable

Agent Framework already contains observability hooks and MCP trace-context propagation support. If OpenTelemetry is later enabled, the backend should use that path to preserve request correlation across REST, agent execution, and MCP calls.

Minimum backend metrics for the POC:

- Chat request count
- Active turn duration
- Stream duration
- Tool call count and failures
- Compaction activations
- Reset count

## 18. Suggested Backend Project Structure

```text
backend/
├── app.py
├── config.yaml
├── docs/
│   └── back_architecture.md
├── routes/
│   ├── chat.py
│   ├── context.py
│   ├── status.py
│   ├── capabilities.py
│   └── stream.py
├── agent/
│   ├── runtime.py
│   ├── session_registry.py
│   ├── context_store.py
│   ├── mcp_gateway.py
│   ├── capability_cache.py
│   ├── update_mapper.py
│   └── health.py
├── models/
│   ├── api.py
│   └── domain.py
└── tests/
    ├── test_chat_routes.py
    ├── test_context_routes.py
    ├── test_stream_mapping.py
    ├── test_mcp_gateway.py
    └── test_agent_runtime.py
```

## 19. Testing Strategy

The backend test strategy should prove the contract from the shared architecture and the framework-specific orchestration behavior.

### Minimum Backend Test Scenarios

1. `POST /chat` accepts a request, appends the visible user message, and emits streamed assistant output.
2. Overlapping `POST /chat` returns `409 Conflict` while the first turn is active.
3. `GET /context` returns only visible user and assistant turns, not tool-call metadata.
4. `POST /context/reset` clears both visible conversation state and internal session state.
5. MCP capability discovery populates `/mcp/capabilities` from cached discovery results.
6. MCP failure produces degraded status and a structured turn failure path.
7. Compaction engages correctly when message history exceeds configured thresholds.
8. SSE reconnect followed by `GET /context` restores the visible conversation view.

### Test Isolation Guidance

- Mock the provider-specific chat client behind the Agent Framework interface.
- Mock the MCP transport or run a local FastMCP test server.
- Do not make live outbound downstream API calls from backend tests.

## 20. Future Evolution Path

The installed framework already includes workflow and orchestration packages, but the BB1 POC should not adopt them yet.

Future evolution can add them in this order:

1. Durable conversation persistence after the in-memory POC is accepted.
2. Richer middleware for audit, policy, or request decoration.
3. Workflow-based or multi-agent orchestration only when a single-agent loop is no longer sufficient.

Until then, the correct backend architecture is a single-agent, process-scoped, in-memory runtime that strictly follows the shared three-tier contract.