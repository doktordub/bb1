# BB1 POC Chat Agent Architecture

## 1. Executive Summary

This document defines the shared architecture for the BB1 proof-of-concept chat agent. It is the grounding document for the three tier-specific architecture documents:

- Frontend architecture
- Backend architecture
- MCP integration architecture

Its purpose is to fix the cross-tier boundaries, interfaces, responsibilities, and assumptions before each tier is designed in detail.

The system is a three-tier Python solution:

1. A Flask frontend provides the chat UI.
2. A Python backend hosts the agent orchestration loop and in-memory context window.
3. A FastMCP server exposes downstream API capabilities to the backend through MCP.

The architectural baseline is intentionally narrow:

- Single-user POC
- In-memory context only
- No persistence
- REST plus SSE between frontend and backend
- MCP between backend and integration layer
- HTTPS/TLS only for MCP calls to external APIs

## 2. Goals and Success Criteria

| Goal | Architectural Response |
| --- | --- |
| User can chat through a browser UI | Frontend provides a simple Flask-rendered chat page |
| Frontend can send prompts to backend | Backend exposes `POST /chat` |
| Backend can reason and act | Backend hosts an agent loop using Microsoft Agent Framework |
| Backend can call downstream systems when needed | Backend connects to MCP and invokes tools |
| Responses stream back to the browser | Backend exposes `GET /chat/stream` using SSE |
| Frontend can restore prior visible conversation state | Frontend calls `GET /context` on connect |
| User can clear the active context | Frontend calls `POST /context/reset` after confirmation |
| MCP capabilities are visible to the UI layer | Backend exposes `GET /mcp/capabilities` from cached MCP discovery data |

## 3. Scope and Out-of-Scope Items

### In Scope

- Three-tier architecture across `frontend/`, `backend/`, and `mcp/`
- In-memory backend context window
- Streaming assistant responses over SSE
- REST interface from frontend to backend
- MCP interface from backend to MCP server
- External REST API calls from the MCP tier
- OAuth and JWT support in the MCP tier
- Separate `config.yaml` per tier
- Local development and POC-level testing guidance

### Out of Scope

- TLS between browser, frontend, backend, and MCP tiers
- Long-term memory
- Multi-user session management
- Persistent storage or database design
- Production deployment hardening
- Enterprise authentication between frontend and backend
- Kubernetes, service mesh, or other advanced infrastructure patterns

### Security Boundary Exception

TLS is required only on outbound MCP calls to external APIs.

## 4. High-Level Architecture

The system is split into three independently buildable tiers with a single orchestration authority:

- The frontend owns presentation and user interaction.
- The backend owns request handling, context state, agent execution, and streaming.
- The MCP tier owns tool exposure, external API access, and authentication to those APIs.

The backend is the system of record for the active conversation window. The frontend never stores canonical chat state; it renders backend state and can repopulate its visible history from `GET /context`.

The integration model is intentionally simple:

- REST is used for commands and state reads.
- SSE is used for one-way streamed response events.
- MCP is used for tool discovery and invocation.

## 5. Tier-by-Tier Responsibilities

| Tier | Owns | Exposes | Depends On | Must Not Own |
| --- | --- | --- | --- | --- |
| Frontend | Chat UI, input handling, clear confirmation modal, SSE rendering, conversation bootstrap | Browser routes and static assets | Backend REST and SSE | Agent logic, context truth, external API access |
| Backend | REST API, SSE API, in-memory context, orchestration loop, MCP client adapter, capability cache | `/chat`, `/context`, `/context/reset`, `/status`, `/mcp/capabilities`, `/chat/stream` | LLM endpoint, MCP server | UI rendering, direct external API integration |
| MCP | Tool metadata, tool handlers, auth adapters, outbound API clients | MCP capabilities and tool calls | External REST APIs over HTTPS | Frontend interaction, chat orchestration, conversation state |

### Cross-Tier Contract Rules

- Tier-specific architecture documents may refine internals, but they should not change the interfaces defined here.
- The backend remains the only tier allowed to mutate the context window.
- The MCP tier remains the only tier allowed to authenticate to downstream external APIs.

## 6. End-to-End Request Flow

1. The browser loads the frontend chat page.
2. The frontend checks backend readiness through `GET /status`.
3. The frontend loads the current visible conversation through `GET /context`.
4. The frontend opens `GET /chat/stream` and keeps the SSE connection open.
5. The user submits a message.
6. The frontend sends the message to `POST /chat`.
7. The backend appends the user turn to the in-memory context window.
8. The backend starts an agent turn using the current context and known MCP capabilities.
9. If the request requires external data, the backend invokes an MCP tool.
10. The MCP server optionally calls an external REST API over HTTPS with OAuth or JWT.
11. The MCP server returns structured tool results to the backend.
12. The backend uses the tool result in the agent turn.
13. The backend streams response events over SSE.
14. The frontend renders the streamed output in the chat window.
15. The backend commits the final assistant turn to the in-memory context.

### Concurrency Rule for the POC

To keep the context model deterministic, the baseline POC should process one active chat turn at a time. While a turn is active:

- The frontend disables new message submission.
- The backend may reject overlapping `POST /chat` requests with `409 Conflict`.

## 7. Context Window Lifecycle

The context window is a backend-resident, in-memory sliding conversation state for the current POC runtime.

### Lifecycle Stages

| Stage | Behavior | Owner |
| --- | --- | --- |
| Initialize | Start with an empty context when the backend process starts | Backend |
| Load for UI | Return current visible messages through `GET /context` | Backend |
| Append user turn | Add user message before orchestration begins | Backend |
| Add tool evidence | Keep tool call inputs and outputs as backend-only execution metadata | Backend |
| Stream assistant turn | Emit partial response events while the turn is running | Backend |
| Commit assistant turn | Append final assistant message after generation completes | Backend |
| Trim window | Drop oldest turns when configured size limits are reached | Backend |
| Reset | Clear all active conversation entries through `POST /context/reset` | Backend |

### Context Model

The canonical context should distinguish between:

- Visible conversation messages returned to the frontend
- Internal tool execution metadata retained only for backend orchestration

This keeps the UI simple while still allowing the agent to reason over tool results inside the current turn.

### Context Limits

The backend should enforce configurable limits, such as:

- Maximum number of retained turns
- Maximum approximate prompt size sent to the model

Because long-term memory is out of scope, older context is discarded rather than persisted.

## 8. Clear Context Workflow

The clear action is a user-triggered reset of the backend context window and the frontend chat display.

### Workflow

1. The user clicks the `Clear` button.
2. The frontend shows a confirmation popup.
3. If the user cancels, no backend call is made.
4. If the user confirms, the frontend calls `POST /context/reset`.
5. The backend clears the in-memory context window.
6. The backend returns a success response.
7. The frontend clears the visible chat area and resets local UI state.

### Behavioral Rules

- The clear action changes backend truth first, then frontend display.
- The frontend should only clear its visible chat after a successful backend reset response.
- The simplest POC behavior is to block clear while a chat turn is actively streaming to avoid mid-turn race conditions.

## 9. REST and SSE Interface Design

### Backend REST API

| Method | Endpoint | Purpose | Expected Use |
| --- | --- | --- | --- |
| `POST` | `/chat` | Send a user chat message to the backend | Frontend submits a new prompt and receives an acknowledgement |
| `GET` | `/context` | Return the current in-memory context window | Frontend restores visible conversation on load or reconnect |
| `POST` | `/context/reset` | Reset the current context window | Frontend clears backend state after user confirmation |
| `GET` | `/status` | Return backend health and readiness | Frontend checks availability during startup and diagnostics |
| `GET` | `/mcp/capabilities` | Return available MCP capabilities known to the backend | Frontend or diagnostics UI can show available tools |

### REST Payload Guidance

| Endpoint | Minimum Request Shape | Minimum Response Shape |
| --- | --- | --- |
| `POST /chat` | `{ "message": "..." }` | `{ "accepted": true, "request_id": "..." }` |
| `GET /context` | none | `{ "messages": [{ "id": "...", "role": "user|assistant", "content": "...", "timestamp": "..." }] }` |
| `POST /context/reset` | none | `{ "status": "cleared" }` |
| `GET /status` | none | `{ "status": "ok", "llm": "ready|degraded", "mcp": "ready|degraded" }` |
| `GET /mcp/capabilities` | none | `{ "tools": [{ "name": "...", "description": "..." }] }` |

### SSE Endpoint

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/chat/stream` | Stream agent responses back to the frontend |

### SSE Event Model

| Event | Purpose |
| --- | --- |
| `connected` | Confirms the stream is open |
| `token` | Streams incremental assistant text |
| `tool_status` | Indicates optional MCP tool activity |
| `complete` | Marks the assistant turn as finished |
| `error` | Signals a terminal failure for the active turn |

### Interface Notes

- The frontend should open the SSE stream once per page session and reuse it for subsequent chat turns.
- `POST /chat` starts work; `GET /chat/stream` carries the streamed output.
- `GET /context` is the recovery path when the UI reconnects or refreshes.

## 10. MCP Integration Design

### MCP Roles

- Backend: MCP client
- MCP tier: MCP server

### MCP Design Goals

- Discover tool and capability metadata
- Invoke tools through a stable adapter layer
- Normalize external API results into model-usable structures
- Keep external auth logic out of the backend

### Backend-Side MCP Flow

1. On startup, the backend connects to the FastMCP server.
2. The backend discovers available capabilities and caches them in memory.
3. The backend exposes the cached capability view through `GET /mcp/capabilities`.
4. During a turn, the agent decides whether a tool is required.
5. The backend invokes the selected MCP tool through its MCP client adapter.
6. The tool result is returned to the orchestration loop and used in the response.

### MCP Server-Side Design

The MCP tier should be structured around three internal layers:

- Tool definitions that describe what the backend can call
- Auth helpers that acquire or attach OAuth and JWT credentials
- HTTP client wrappers that call external REST APIs and normalize responses

### Tool Response Rules

Each MCP tool should return structured JSON-friendly output with:

- Request outcome
- Normalized payload
- Error details when the call fails
- Minimal metadata needed by the agent to explain or cite the result

## 11. External API Authentication Model

Authentication to downstream APIs is isolated to the MCP tier.

| Pattern | Where It Lives | How It Is Used |
| --- | --- | --- |
| OAuth | `mcp/auth/` and `mcp/config.yaml` | Acquire and refresh access tokens before outbound API calls |
| JWT | `mcp/auth/` and `mcp/config.yaml` | Attach JWT bearer tokens or signed JWTs for APIs that require them |

### Authentication Principles

- Authentication strategy is chosen per tool or per external API definition.
- The backend should not know token acquisition details.
- External API base URLs, scopes, audiences, and auth modes are configured in `mcp/config.yaml`.
- Outbound MCP-to-external-API traffic must use HTTPS/TLS.

## 12. Configuration Strategy

Each tier owns its own `config.yaml` and loads only the settings relevant to that tier.

### Configuration Ownership

| Tier | Example Settings |
| --- | --- |
| `frontend/config.yaml` | Backend base URL, SSE URL, UI title, request timeout, reconnect policy |
| `backend/config.yaml` | Host, port, LLM endpoint, model name, MCP server location, stream settings, context limits |
| `mcp/config.yaml` | FastMCP host and port, tool registry, external API endpoints, auth mode, OAuth settings, JWT settings, TLS verification |

### Configuration Rules

- Configuration is externalized from code.
- Shared values are duplicated deliberately rather than using a single global config file.
- A simple precedence model should be used: code defaults, then `config.yaml`, then environment overrides when needed.

## 13. Suggested Project Structure

```text
bb1-poc-chat-agent/
├── frontend/
│   ├── app.py
│   ├── config.yaml
│   ├── templates/
│   │   └── chat.html
│   ├── static/
│   │   ├── css/
│   │   │   └── chat.css
│   │   └── js/
│   │       └── chat.js
│   └── ...
├── backend/
│   ├── app.py
│   ├── config.yaml
│   ├── agent/
│   │   ├── orchestrator.py
│   │   ├── context_store.py
│   │   └── mcp_adapter.py
│   ├── routes/
│   │   ├── chat.py
│   │   ├── context.py
│   │   ├── status.py
│   │   └── capabilities.py
│   └── ...
└── mcp/
    ├── app.py
    ├── config.yaml
    ├── tools/
    │   └── ...
    ├── auth/
    │   ├── oauth.py
    │   └── jwt.py
    ├── clients/
    │   └── http_client.py
    └── ...
```

## 14. Runtime Sequence Diagrams in Mermaid

### Chat Request Flow

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Frontend as Frontend Flask UI
    participant Backend as Backend REST API
    participant Context as In-Memory Context
    participant Agent as Agent Orchestration Loop
    participant MCPClient as MCP Client
    participant MCP as FastMCP Server
    participant API as External REST API

    User->>Frontend: Enter message and submit
    Frontend->>Backend: POST /chat
    Backend->>Context: Append user turn
    Backend->>Agent: Start turn with current context
    alt MCP tool needed
        Agent->>MCPClient: Invoke tool
        MCPClient->>MCP: MCP request
        alt External API needed
            MCP->>API: HTTPS REST call with OAuth or JWT
            API-->>MCP: Response payload
        end
        MCP-->>MCPClient: Tool result
        MCPClient-->>Agent: Structured result
    end
    Agent-->>Backend: Response chunks and final message
    Backend-->>Frontend: SSE token/tool_status/complete events
    Frontend-->>User: Render streamed response
    Backend->>Context: Commit assistant turn
```

### Context Restore Flow

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Frontend as Frontend Flask UI
    participant Backend as Backend REST API

    User->>Frontend: Open chat page
    Frontend->>Backend: GET /status
    Backend-->>Frontend: Readiness state
    Frontend->>Backend: GET /context
    Backend-->>Frontend: Current visible conversation
    Frontend->>Backend: GET /chat/stream
    Backend-->>Frontend: SSE connected event
    Frontend-->>User: Render restored history and ready state
```

### Clear Context Flow

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Frontend as Frontend Flask UI
    participant Backend as Backend REST API
    participant Context as In-Memory Context

    User->>Frontend: Click Clear
    Frontend-->>User: Show confirmation popup
    User->>Frontend: Confirm clear
    Frontend->>Backend: POST /context/reset
    Backend->>Context: Remove all entries
    Backend-->>Frontend: { status: cleared }
    Frontend-->>User: Clear visible chat window
```

## 15. Component Diagram in Mermaid

```mermaid
flowchart LR
    User[User Browser]
    Frontend[Frontend Flask App]
    BackendAPI[Backend REST and SSE API]
    Context[(In-Memory Context Window)]
    Orchestrator[Agent Orchestration Loop]
    MAF[Microsoft Agent Framework]
    MCPClient[MCP Client Adapter]
    FastMCP[FastMCP Server]
    Tools[MCP Tools]
    ExternalAPIs[External REST APIs]

    User --> Frontend
    Frontend -->|REST| BackendAPI
    BackendAPI -->|SSE| Frontend
    BackendAPI --> Context
    BackendAPI --> Orchestrator
    Orchestrator --> MAF
    Orchestrator --> MCPClient
    MCPClient -->|MCP Protocol| FastMCP
    FastMCP --> Tools
    Tools -->|HTTPS REST| ExternalAPIs
```

## 16. Error Handling Strategy

| Failure Case | Handling Strategy | User-Facing Outcome |
| --- | --- | --- |
| Backend unavailable | Frontend fails startup checks and shows unavailable state | User sees backend not ready |
| LLM endpoint degraded | `GET /status` reports degraded state; backend returns structured chat error | User sees request failure without losing prior context |
| MCP server unavailable | Backend reports degraded MCP state and avoids tool calls | User gets fallback or explicit integration error |
| External API auth failure | MCP tool returns structured auth error | Backend can explain that external data could not be retrieved |
| SSE disconnect | Frontend reconnects stream and reloads `GET /context` | User regains visible conversation state |
| Reset failure | Frontend keeps existing visible chat and shows error | No false local clear occurs |

### Error Design Rules

- Errors should be surfaced as structured JSON over REST and structured events over SSE.
- Backend context should only commit the final assistant message when a turn completes successfully.
- Partial streaming output may be shown in the UI, but an interrupted turn should not be treated as a completed assistant response.

## 17. Security Assumptions and Limitations

- The POC assumes a trusted local or controlled internal network between browser, frontend, backend, and MCP.
- No enterprise authentication is implemented between frontend and backend.
- No per-user isolation exists because multi-user support is out of scope.
- No persistent storage exists for chat history, tokens, or tool results.
- Secrets should not be hard-coded in source files; configuration files may reference environment-provided secrets where practical.
- TLS is mandatory only for outbound MCP calls to external APIs.

## 18. Local Development Workflow

1. Prepare `config.yaml` for each tier.
2. Start the MCP server first so tool discovery is available.
3. Start the backend second and verify it can reach both the LLM endpoint and the MCP server.
4. Start the frontend last.
5. Open the chat UI in a browser.
6. On page load, verify `GET /status`, `GET /context`, and `GET /chat/stream` succeed.
7. Run a direct-answer chat request and a tool-backed chat request.
8. Verify the clear workflow resets both backend context and visible UI state.

### Development Order Recommendation

- Build MCP capability discovery and one external API tool first.
- Build backend orchestration and streaming second.
- Build frontend chat interactions after backend contracts are stable.

## 19. Testing Strategy for the POC

| Layer | Primary Tests |
| --- | --- |
| Frontend | UI behavior for send, stream rendering, restore on load, clear confirmation, clear success and failure states |
| Backend | Route tests, context lifecycle tests, orchestration tests with mocked LLM and mocked MCP responses |
| MCP | Tool contract tests, auth adapter tests, outbound REST client tests with mocked APIs |
| End-to-end | Browser-to-frontend-to-backend-to-MCP happy path and degraded path smoke tests |

### Minimum POC Test Scenarios

1. Direct chat request that does not need MCP.
2. Chat request that triggers an MCP tool and returns external data.
3. Page refresh that restores visible conversation from backend context.
4. Clear confirmation cancel path.
5. Clear confirmation success path.
6. MCP unavailable path.
7. SSE reconnect and context reload path.

## 20. Implementation Milestones

1. Define shared contracts.
   Finalize backend endpoints, SSE event names, context message shape, and MCP capability schema.
2. Build the MCP tier baseline.
   Implement FastMCP server, one sample tool, OAuth and JWT auth helpers, and outbound HTTPS client support.
3. Build the backend baseline.
   Implement context store, REST routes, SSE streaming, Microsoft Agent Framework integration, and MCP client adapter.
4. Build the frontend baseline.
   Implement chat page, SSE consumption, context restore, and clear confirmation workflow.
5. Integrate and test.
   Verify direct-answer and tool-backed chat flows, reset behavior, degraded-mode handling, and local developer startup sequence.

## Summary Decision Record

- Frontend is presentation-only and never becomes the source of truth for conversation state.
- Backend is the single authority for context, orchestration, and streamed chat output.
- MCP isolates downstream API capabilities and authentication concerns from the backend.
- The document above is the contract baseline that the three tier-specific architecture documents should extend, not replace.