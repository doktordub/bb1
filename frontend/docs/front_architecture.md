# BB1 Frontend Architecture

## 1. Purpose and Relationship to the Shared Architecture

This document defines the frontend-specific architecture for the BB1 proof-of-concept chat agent.

It refines, but does not replace, the shared BB1 architecture contract. In the current workspace, the active shared source is [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md). All frontend decisions in this document inherit the cross-tier rules defined there:

- The frontend is presentation-only and never becomes the source of truth for conversation state.
- The backend remains the only tier allowed to mutate the active context window.
- REST remains the command and read protocol between frontend and backend.
- SSE remains the streaming protocol for assistant output.
- The MCP tier remains invisible to the browser and is only reached through the backend.

This frontend architecture also incorporates one important implementation refinement from the running backend: although the shared document describes a reusable SSE session stream, the current backend actually exposes request-scoped streaming through `GET /chat/stream?request_id=...` after `POST /chat` returns `202 Accepted`. The frontend must follow the running backend contract at `http://127.0.0.1:8010` until the shared document is updated.

## 2. Frontend Scope

### In Scope

- Browser-rendered chat experience for the BB1 single-user POC
- Flask-hosted UI shell, templates, and static assets inside `frontend/`
- Startup readiness check, conversation bootstrap, chat submission, streaming display, and reset workflow
- Capability visibility based on backend-provided MCP capability snapshots
- Responsive, accessible, and modern UI behavior for desktop and mobile

### Out of Scope

- Backend orchestration logic, context mutation, or tool execution
- Direct browser access to MCP or downstream external APIs
- Persistent browser storage for canonical chat history
- Multi-user identity, authorization, or tenant isolation
- Production hardening, CDN strategy, or enterprise frontend infrastructure

## 3. Design Drivers

The frontend architecture is controlled by five requirements inherited from the shared architecture in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md):

1. The frontend must stay thin and presentation-focused.
2. The backend remains the authority for visible conversation state and recovery.
3. The UI must render streaming output clearly while a turn is in progress.
4. Only one active turn is allowed at a time.
5. The user experience must remain understandable even when the backend or integrations are degraded.

The user-facing quality bar for this frontend is:

- Clean: low visual noise, explicit states, and predictable behavior
- Modern: responsive layout, deliberate typography, design tokens, and streaming-aware interaction patterns
- Intuitive: a single obvious primary action, clear system status, and recovery paths that do not require technical knowledge

## 4. Shared-Contract Cross-Reference

| Shared architecture area | Shared source | Frontend refinement in this document |
| --- | --- | --- |
| Goals and success criteria | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Sections 1-2 | Sections 5 and 7 |
| Tier responsibilities | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 5 | Sections 6 and 8 |
| End-to-end request flow | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 6 | Sections 9 and 10 |
| Context lifecycle | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 7 | Section 9 |
| Clear workflow | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 8 | Section 10.4 |
| REST and SSE interfaces | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 9 | Section 11 |
| Configuration strategy | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 12 | Section 14 |
| Local development workflow | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 18 | Section 15 |
| Testing strategy | [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) Section 19 | Section 16 |

## 5. Experience Goals and UX Principles

The frontend should feel like a focused operator console rather than a demo page. The design goal is a calm, readable chat workspace with enough system feedback to make the agent trustworthy without exposing backend internals.

### UX Principles

| Principle | Frontend consequence |
| --- | --- |
| One obvious primary action | The composer is the visual focal point and send is the dominant CTA |
| Streaming must feel stable | Partial output renders in a dedicated in-progress assistant bubble, not as flashing fragments across the layout |
| State changes must be explicit | Disabled composer, status pills, toasts, and reset confirmations make system state visible |
| Recovery should be quiet | Refresh and reconnect restore committed history through `GET /context` without forcing the user to reason about transport details |
| Secondary diagnostics stay secondary | MCP capability details and health information live in a side panel or drawer, not in the main chat lane |

### Visual Direction

The recommended look is a warm light workspace with strong hierarchy:

- Off-white canvas with subtle gradient wash rather than a flat white page
- Deep ink text and muted slate surfaces for cards, tool status pills, and headers
- A restrained cobalt or teal accent for interactive focus, send, and positive readiness states
- Editorial typography with one expressive heading face and one highly legible body face
- Rounded surfaces, clear spacing rhythm, and limited motion used only for entry, status, and streaming emphasis

This keeps the UI modern without requiring a heavy frontend build chain.

## 6. Technology Baseline

The shared architecture defines a Flask frontend. That remains the correct choice for this POC because the current frontend environment is Python-oriented and already provisioned with `frontend/.venv`.

### Recommended Frontend Stack

| Concern | Recommended technology | Reason |
| --- | --- | --- |
| UI host | Flask | Matches the shared contract and keeps the frontend Python-native |
| HTML rendering | Jinja templates | Simple server-rendered shell with clear progressive enhancement boundary |
| Client behavior | Browser-native ES modules | Enough for fetch, EventSource, and UI state without adding Node tooling |
| Styling | Plain CSS organized with design tokens and component layers | Keeps the stack simple while still allowing a polished design system |
| Icons | Inline SVG sprite or lightweight SVG assets | Crisp visuals without introducing a build dependency |

### Non-Goals for the Baseline

- No SPA framework is required for the initial POC.
- No asset bundler is required unless the frontend grows beyond a small set of static modules.
- No frontend-owned persistence is required beyond ephemeral in-memory browser state.

## 7. High-Level Frontend Architecture

```mermaid
flowchart LR
    Browser[Browser]
    Flask[Flask UI Shell]
    Template[Jinja Template]
    Static[CSS and JS Assets]
    State[Client UI State]
    API[Backend REST API\nhttp://127.0.0.1:8010]
    Stream[SSE Stream\n/chat/stream?request_id=...]

    Browser --> Flask
    Flask --> Template
    Flask --> Static
    Static --> State
    State -->|GET /status| API
    State -->|GET /context| API
    State -->|GET /mcp/capabilities| API
    State -->|POST /chat| API
    State -->|POST /context/reset| API
    State -->|EventSource| Stream
```

### Frontend Runtime Responsibilities

| Responsibility | Description | Must Not Become |
| --- | --- | --- |
| Shell rendering | Serve the chat page, assets, and runtime config | A proxy for backend business logic |
| UI state coordination | Track readiness, request progress, transient stream text, and modal visibility | Canonical conversation storage |
| Backend integration | Call the backend REST endpoints and open request-scoped SSE streams | A second orchestration layer |
| Message rendering | Present committed messages from `GET /context` and transient streaming output during an active turn | A formatter for backend-only tool payloads |
| Diagnostics presentation | Show status and capability summaries to the user | A generic admin console |

## 8. Information Architecture and Screen Composition

The frontend should use a two-zone layout on desktop and a stacked layout on mobile.

### Desktop Layout

1. A compact top bar with product title, backend readiness pill, and a session reset action.
2. A main chat column for conversation history and active streaming output.
3. A secondary right rail for capability visibility, request state, and lightweight help text.
4. A sticky bottom composer with textarea, send action, and turn-progress hints.

### Mobile Layout

1. The top bar stays visible but simplified.
2. The right rail collapses into a drawer or sheet opened by a single icon button.
3. The composer remains sticky and sized for thumb interaction.
4. Streaming and error notices stay inside the main chat lane to avoid split attention.

### Core UI Components

| Component | Purpose | Data source |
| --- | --- | --- |
| `AppShell` | Overall frame, title, status, and navigation affordances | Frontend config and backend status |
| `ChatTimeline` | Renders committed `user` and `assistant` messages | `GET /context` |
| `StreamingBubble` | Displays the active in-progress assistant response | SSE `token` and `complete` events |
| `Composer` | Accepts user input and submits a message | User input plus `POST /chat` |
| `ResetModal` | Confirms destructive reset action | Local UI state |
| `CapabilityPanel` | Lists cached MCP capabilities and refresh state | `GET /mcp/capabilities` |
| `StatusBanner` | Surfaces degraded backend readiness or request failures | `GET /status` and request errors |
| `ToastRegion` | Temporary confirmations and non-blocking notices | Local UI event bus |

## 9. Client-Side State Model

The frontend should hold only view state and transport state. Backend-visible messages remain canonical on the backend.

### Recommended Client State Shape

| State field | Meaning | Lifetime |
| --- | --- | --- |
| `status` | Latest readiness snapshot from `GET /status` | Page session |
| `messages` | Last committed visible messages from `GET /context` | Page session |
| `activeRequestId` | Current request being streamed, if any | Active turn only |
| `streamText` | Partial assistant text being streamed for the active turn | Active turn only |
| `toolActivity` | Optional transient MCP tool status for the active turn | Active turn only |
| `capabilities` | Latest MCP capability snapshot | Page session |
| `composerDraft` | Current textarea text | Page session |
| `uiFlags` | Modal open, drawer open, toast visibility, loading flags | Page session |

### Canonical State Rules

- `messages` is a frontend cache of backend truth, not a source of truth.
- `streamText` is explicitly transient and must not be treated as committed conversation state.
- After `complete`, the frontend should refresh from `GET /context` or reconcile with the returned final text in a way that preserves backend authority.
- After `error`, the frontend should discard the transient stream bubble and keep the last committed message list from `GET /context`.

## 10. Frontend Interaction Flows

### 10.1 Bootstrap Flow

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Frontend as Frontend Browser UI
    participant Backend as Backend API

    User->>Frontend: Open chat page
    Frontend->>Backend: GET /status
    Backend-->>Frontend: Readiness snapshot
    Frontend->>Backend: GET /context
    Backend-->>Frontend: Committed visible messages
    Frontend->>Backend: GET /mcp/capabilities
    Backend-->>Frontend: Capability snapshot
    Frontend-->>User: Render ready or degraded state
```

Bootstrap should be non-blocking. The chat timeline can render after `GET /context` even if capability fetch is still pending.

### 10.2 Send and Stream Flow

```mermaid
sequenceDiagram
    autonumber
    participant User
    participant Frontend as Frontend Browser UI
    participant Backend as Backend API

    User->>Frontend: Submit message
    Frontend->>Backend: POST /chat { message }
    Backend-->>Frontend: 202 Accepted { request_id, status, accepted_at, session_id }
    Frontend->>Backend: GET /chat/stream?request_id=...
    Backend-->>Frontend: connected
    Backend-->>Frontend: token and tool_status events
    Backend-->>Frontend: complete or error
    Frontend->>Backend: GET /context
    Backend-->>Frontend: Updated committed messages
    Frontend-->>User: Render final conversation state
```

### 10.3 Recovery and Refresh Flow

The frontend should assume that a browser refresh or lost SSE connection may discard transient stream state. The recovery path is always:

1. Re-run `GET /status`.
2. Re-run `GET /context`.
3. Clear any orphaned local `streamText`.
4. Re-enable the composer only when there is no active client-side turn in progress.

Because the current backend stream is request-scoped, the frontend should not attempt to maintain one page-wide persistent EventSource. It should open a stream only after a chat request is accepted.

### 10.4 Reset Flow

The reset flow follows the shared behavior from [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md), but the frontend should also handle the current backend `409 Conflict` behavior if a turn is active.

1. User clicks `Clear`.
2. Frontend opens a confirmation modal with explicit irreversible language.
3. If confirmed, frontend calls `POST /context/reset`.
4. On success, frontend clears local `messages`, clears `streamText`, shows a short confirmation toast, and returns focus to the composer.
5. On `409 Conflict`, frontend preserves the conversation and explains that reset is blocked while a turn is active.

## 11. Backend Integration Contract for the Frontend

The frontend should integrate against the running backend at `http://127.0.0.1:8010`.

### REST Endpoints Used by the Frontend

| Method | Endpoint | Current response shape | Frontend use |
| --- | --- | --- | --- |
| `GET` | `/status` | `{ status, detail, agent_name, llm: { state, detail }, mcp: { state, detail } }` | Startup readiness and degraded mode messaging |
| `GET` | `/context` | `{ messages: [{ id, role, content, timestamp }] }` | Restore committed visible chat state |
| `GET` | `/mcp/capabilities` | `{ capabilities: [{ name, description, parameters }], updated_at }` | Populate capability panel |
| `POST` | `/chat` | `{ request_id, status, accepted_at, session_id }` with `202 Accepted` | Start a new turn |
| `POST` | `/context/reset` | `{ cleared_messages, reset_at, session_id }` | Clear committed conversation state |

### SSE Endpoint Used by the Frontend

| Method | Endpoint | Current behavior |
| --- | --- | --- |
| `GET` | `/chat/stream?request_id=...` | Opens a request-scoped stream for the accepted chat turn |

### SSE Event Types

| Event | Payload shape | Frontend behavior |
| --- | --- | --- |
| `connected` | `{ request_id, timestamp }` | Mark the stream as open and keep the composer disabled |
| `token` | `{ request_id, timestamp, text }` | Append text to the transient streaming bubble |
| `tool_status` | `{ request_id, timestamp, tool_name, phase }` | Show subtle tool activity feedback in the streaming bubble or side panel |
| `complete` | `{ request_id, timestamp, message }` | Replace transient stream state with committed data from `GET /context` |
| `error` | `{ request_id, timestamp, detail }` | Remove transient stream state, show an error banner or toast, and reload `GET /context` |

### Contract Note

The shared document in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md) describes an SSE model that implies a reused page-session stream. The current backend implements a stricter request-scoped model. This frontend architecture follows the running implementation because it is more specific and already tested in `backend/tests/test_phase5_routes.py`.

## 12. Error Handling and Resilience

| Failure case | Frontend behavior | User-facing outcome |
| --- | --- | --- |
| Backend unavailable on load | Show a blocked startup state with retry | User sees that chat is unavailable before interacting |
| Backend degraded but responsive | Keep chat usable with a visible status banner | User understands that some capabilities may be limited |
| `POST /chat` returns `409 Conflict` | Preserve draft, re-enable composer after notice | User understands that only one turn can run at a time |
| SSE disconnect mid-turn | Mark stream failed, reload `GET /context`, and explain that only completed messages are restored | User keeps committed history and gets a clear retry path |
| `POST /context/reset` fails | Do not clear local messages | User never sees a false successful reset |
| Capability fetch fails | Hide or degrade the capability panel without blocking chat | Diagnostics are reduced but chat still works |

### Resilience Rules

- The frontend must never synthesize a committed assistant message from partial tokens alone.
- The frontend must preserve the user draft if submission fails before a request is accepted.
- The UI should only disable sending while an accepted turn is active or startup is blocked.

## 13. Visual System and Accessibility

### Design System Rules

| Area | Guidance |
| --- | --- |
| Color | Use neutral surfaces with one strong accent and one caution color; avoid a noisy rainbow palette |
| Typography | Pair one expressive heading font with one highly readable UI font |
| Spacing | Use a consistent spacing scale so the page feels deliberate rather than improvised |
| Motion | Restrict animation to first-load reveal, streaming pulse, and panel transitions |
| Icons | Use clear metaphors and keep icon count low |

### Accessibility Baseline

- All interactive controls must be keyboard reachable.
- The composer must support textarea submission via keyboard with a discoverable shortcut, such as `Ctrl+Enter` or `Cmd+Enter`.
- Status changes that matter to screen reader users should be announced through an `aria-live` region.
- Color must never be the only signal for readiness, failure, or tool activity.
- Contrast should meet WCAG AA for text and critical controls.

### Intuitive Interaction Details

- Focus returns to the composer after successful reset and after a completed turn.
- The current active stream stays visually attached to the pending assistant message.
- The capability panel uses human-readable descriptions rather than raw schema dumps by default.
- Error messaging names the failed action in plain language, such as `Could not send message` or `Could not clear conversation`.

## 14. Suggested Project Structure

```text
frontend/
├── app.py
├── config.yaml
├── requirements.txt
├── docs/
│   └── front_architecture.md
├── templates/
│   ├── base.html
│   └── chat.html
├── static/
│   ├── css/
│   │   ├── tokens.css
│   │   ├── layout.css
│   │   └── chat.css
│   ├── js/
│   │   ├── api.js
│   │   ├── state.js
│   │   ├── stream.js
│   │   ├── ui.js
│   │   └── app.js
│   └── svg/
│       └── icons.svg
└── tests/
    ├── test_frontend_routes.py
    └── test_ui_contracts.py
```

### Module Responsibilities

| Module | Responsibility |
| --- | --- |
| `app.py` | Create the Flask app, load config, and serve the UI shell |
| `templates/chat.html` | Render the chat page skeleton and inject runtime config |
| `static/js/api.js` | Wrap `fetch` calls to backend REST endpoints |
| `static/js/stream.js` | Open and manage request-scoped EventSource connections |
| `static/js/state.js` | Hold transient UI state and pure update helpers |
| `static/js/ui.js` | Map state changes into DOM updates |
| `static/js/app.js` | Compose bootstrap, event handlers, and overall page behavior |

## 15. Configuration Strategy

The frontend should own its own `config.yaml`, following the shared configuration pattern in [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md).

### Recommended Frontend Config Fields

| Key | Purpose | Suggested default |
| --- | --- | --- |
| `ui.title` | Browser-visible product title | `BB1 Chat` |
| `ui.subtitle` | Short explanatory line in the shell | `Single-user agent console` |
| `backend.base_url` | Backend origin for REST and SSE | `http://127.0.0.1:8010` |
| `backend.request_timeout_seconds` | Timeout for REST calls | `15` |
| `stream.connect_timeout_seconds` | Timeout before stream is treated as failed | `10` |
| `stream.show_tool_activity` | Whether tool activity pills are rendered | `true` |
| `ux.enable_capability_panel` | Toggle right rail capability panel | `true` |
| `ux.max_composer_rows` | Limit composer growth before scrolling | `6` |

### Config Rules

- Backend URLs should be injected from config rather than hard-coded in browser modules.
- The frontend may expose safe runtime config to the template, but it must never expose secrets.
- Local development defaults should assume the backend runs at `http://127.0.0.1:8010`.

## 16. Local Development Workflow

1. Start the backend and verify `GET http://127.0.0.1:8010/status` responds.
2. Start the Flask frontend.
3. Open the frontend page in a browser.
4. Verify startup fetches for `/status`, `/context`, and `/mcp/capabilities` succeed.
5. Submit a chat request and confirm the frontend opens `GET /chat/stream?request_id=...` only after `POST /chat` succeeds.
6. Confirm partial token streaming appears in the active assistant bubble.
7. Confirm a completed turn is reconciled against `GET /context`.
8. Confirm reset success and reset-blocked behaviors.

### Development Principle

The frontend should remain build-light and inspectable in the browser. A Flask shell plus static modules is the fastest path to a polished POC while the backend contracts continue to evolve.

## 17. Testing Strategy

| Layer | Primary tests |
| --- | --- |
| Flask shell | Route test for the main page and runtime config injection |
| API integration wrappers | Unit tests for status, context, chat, reset, and capability requests |
| Stream handling | Unit tests for `connected`, `token`, `tool_status`, `complete`, and `error` handling |
| UI behavior | Browser tests for send, streaming render, reset modal, degraded status banner, and responsive layout |
| Contract smoke tests | End-to-end path against the running backend on `http://127.0.0.1:8010` |

### Minimum Frontend Test Scenarios

1. Initial load renders committed history from `GET /context`.
2. Submitting a message disables the composer and opens a request-scoped stream.
3. `token` events append to the transient assistant bubble without creating a duplicate committed message.
4. `complete` triggers a final context refresh and re-enables the composer.
5. `error` clears transient stream state and preserves committed history.
6. Reset success clears the timeline only after backend confirmation.
7. Reset during an active turn shows a refusal message and preserves the existing timeline.
8. Mobile layout keeps the composer usable and moves diagnostics into a drawer.

## 18. Recommended Delivery Phases

1. Build the Flask shell and design tokens.
   Establish the HTML skeleton, top bar, chat lane, right rail, and sticky composer.
2. Add backend integration primitives.
   Implement status, context, capabilities, chat submission, and request-scoped SSE helpers.
3. Add interaction polish.
   Implement streaming bubble behavior, reset modal, toasts, and disabled-state rules.
4. Add responsive and accessibility refinements.
   Validate keyboard flow, aria-live announcements, contrast, and mobile layout.
5. Add smoke tests against the running backend.
   Validate end-to-end send, stream, recover, and reset scenarios.

## Summary Decision Record

- The frontend stays Flask-based to remain aligned with the shared architecture and the current Python-first workspace.
- The browser integrates directly with the backend over REST plus request-scoped SSE.
- The frontend caches backend state for rendering, but never owns canonical conversation truth.
- The UI emphasizes a clean, modern, and intuitive operator experience through strong hierarchy, restrained diagnostics, and explicit turn-state feedback.
- Until the shared contract is revised, the frontend should treat the running backend behavior at `http://127.0.0.1:8010` as the binding integration contract for streaming.