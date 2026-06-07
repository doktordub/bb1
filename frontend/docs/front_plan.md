# BB1 Frontend Implementation Plan

## 1. Planning Inputs

- Primary frontend source: [front_architecture.md](./front_architecture.md)
- Shared cross-tier source: [../../docs/bb1-poc-architecture.md](../../docs/bb1-poc-architecture.md)
- Live backend integration target: `http://127.0.0.1:8010`
- Current observed backend state: backend is reachable, LLM is ready, and MCP is degraded. The frontend should therefore treat degraded capability visibility and non-blocking recovery as first-class UX requirements, consistent with Sections 10-12 of [front_architecture.md](./front_architecture.md).
- Local environment constraint: Python is already available in `frontend/.venv`, so the implementation should stay aligned with the build-light Flask baseline in Sections 6, 14, and 16 of [front_architecture.md](./front_architecture.md).

## 2. Delivery Goals

This implementation should preserve the architectural rules defined in [front_architecture.md](./front_architecture.md):

- Keep the frontend presentation-focused and treat the backend as the only source of truth for committed conversation state.
- Use Flask, Jinja templates, browser-native ES modules, and plain CSS instead of introducing a SPA framework or Node build chain.
- Integrate with the running request-scoped streaming contract: `POST /chat` followed by `GET /chat/stream?request_id=...`.
- Deliver a clean, modern, and intuitive operator console with calm visual hierarchy, explicit system state, and reliable recovery behavior.
- Make responsive behavior, keyboard accessibility, and readable degraded-state UX part of the main implementation rather than late cleanup.

## 3. Planned File Deliverables

The plan assumes the frontend will be built around the structure recommended in Section 14 of [front_architecture.md](./front_architecture.md).

| File or area | Purpose | Target phase |
| --- | --- | --- |
| `frontend/app.py` | Flask app factory, route registration, runtime config injection | Phase 1 |
| `frontend/config.yaml` | Frontend title, backend base URL, timeouts, UX toggles | Phase 1 |
| `frontend/requirements.txt` | Python dependencies for runtime and tests | Phase 1 |
| `frontend/README.md` | Setup, run, test, and backend integration instructions | Phase 6 |
| `frontend/templates/base.html` | Shared shell, metadata, font loading, app mount points | Phase 2 |
| `frontend/templates/chat.html` | Chat workspace layout and component skeleton | Phase 2 |
| `frontend/static/css/tokens.css` | Design tokens for color, type, spacing, radius, motion | Phase 2 |
| `frontend/static/css/layout.css` | Overall app shell, rails, responsive layout rules | Phase 2 |
| `frontend/static/css/chat.css` | Chat-specific visuals, bubbles, banners, composer styling | Phase 2 |
| `frontend/static/js/api.js` | REST client wrappers for `/status`, `/context`, `/mcp/capabilities`, `/chat`, `/context/reset` | Phase 3 |
| `frontend/static/js/state.js` | View-state model and pure state transitions | Phase 3 |
| `frontend/static/js/stream.js` | Request-scoped `EventSource` lifecycle and SSE handling | Phase 4 |
| `frontend/static/js/ui.js` | DOM rendering for timeline, status, diagnostics, toasts, modal | Phase 3-5 |
| `frontend/static/js/app.js` | Bootstrap flow, event wiring, request lifecycle orchestration | Phase 3-5 |
| `frontend/static/svg/icons.svg` | Lightweight icon sprite for status, clear, diagnostics, send | Phase 2 |
| `frontend/tests/test_frontend_routes.py` | Flask shell and config injection tests | Phase 6 |
| `frontend/tests/test_ui_contracts.py` | Frontend integration and state-contract tests | Phase 6 |

## 4. Phase-by-Phase Plan

### [DONE] Phase 1. Foundation and Runtime Skeleton

**Objective**

Establish the Python-native frontend shell, configuration, dependency baseline, and folder layout so the UI can be built without revisiting stack choices.

**Work**

- [DONE] Create the `frontend/` application scaffold described in Section 14 of [front_architecture.md](./front_architecture.md).
- [DONE] Implement `app.py` with a simple Flask app factory and a single route that serves the chat shell.
- [DONE] Add `config.yaml` using the configuration guidance from Section 15 of [front_architecture.md](./front_architecture.md), with `backend.base_url` defaulting to `http://127.0.0.1:8010`.
- [DONE] Add `requirements.txt` with the minimum Python packages needed for runtime and planned tests.
- [DONE] Keep dependencies narrow: Flask, configuration parsing, and Python-native test tooling. Do not add SPA or Node build tooling.

**Deliverables**

- [DONE] `frontend/app.py`
- [DONE] `frontend/config.yaml`
- [DONE] `frontend/requirements.txt`
- [DONE] Initial folders for `templates/`, `static/`, and `tests/`

**Exit criteria**

- [DONE] The frontend starts from `frontend/.venv` with a single command.
- [DONE] Runtime configuration is loaded from `config.yaml`, not hard-coded in browser modules.
- [DONE] The project structure matches the baseline expected by Sections 6, 14, and 15 of [front_architecture.md](./front_architecture.md).

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 6, 14, 15, 16, 18

### [DONE] Phase 2. Visual System and Shell Composition

**Objective**

Build the clean, modern, and intuitive shell before wiring behavior, so the interface hierarchy and responsive structure are stable early.

**Work**

- [DONE] Implement `base.html` and `chat.html` with the two-zone desktop layout and stacked mobile layout defined in Section 8 of [front_architecture.md](./front_architecture.md).
- [DONE] Create a warm light visual system using design tokens for color, typography, spacing, elevation, radius, and motion, aligned with Sections 5 and 13 of [front_architecture.md](./front_architecture.md).
- [DONE] Build the top bar, main chat lane, right rail, sticky composer shell, status pill placeholders, toast region container, and reset modal container.
- [DONE] Keep diagnostics secondary in layout weight so the chat lane stays visually dominant.

**Deliverables**

- [DONE] `frontend/templates/base.html`
- [DONE] `frontend/templates/chat.html`
- [DONE] `frontend/static/css/tokens.css`
- [DONE] `frontend/static/css/layout.css`
- [DONE] `frontend/static/css/chat.css`
- [DONE] `frontend/static/svg/icons.svg`

**Exit criteria**

- [DONE] Desktop layout clearly separates conversation and diagnostics.
- [DONE] Mobile layout keeps the composer sticky and usable without horizontal overflow.
- [DONE] The interface already reflects the desired quality bar: low visual noise, deliberate hierarchy, and one obvious primary action.

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 5, 8, 13, 14, 18

### [DONE] Phase 3. Bootstrap and REST Integration

**Objective**

Make the shell operational by loading backend state on startup and rendering the non-streaming system surface reliably.

**Work**

- [DONE] Implement `api.js` wrappers for `GET /status`, `GET /context`, `GET /mcp/capabilities`, `POST /chat`, and `POST /context/reset`.
- [DONE] Inject safe runtime config from Flask into the template instead of hard-coding URLs in JavaScript.
- [DONE] Implement `state.js` using the client-side state model from Section 9 of [front_architecture.md](./front_architecture.md).
- [DONE] Implement bootstrap behavior in `app.js`: load status, context, and capabilities in a non-blocking sequence, then hydrate the UI.
- [DONE] Implement degraded-state rendering in `ui.js` so current backend conditions like MCP degradation are visible but do not block chat.

**Deliverables**

- [DONE] `frontend/static/js/api.js`
- [DONE] `frontend/static/js/state.js`
- [DONE] First operational version of `frontend/static/js/ui.js`
- [DONE] First operational version of `frontend/static/js/app.js`
- [DONE] Working startup fetch flow against `http://127.0.0.1:8010`

**Exit criteria**

- [DONE] Initial page load renders committed messages from `GET /context`.
- [DONE] The backend readiness banner reflects `GET /status` accurately.
- [DONE] Capability fetch failure or degraded MCP readiness does not break the main chat lane.

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 7, 9, 10.1, 11, 12, 15, 16

### [DONE] Phase 4. Active Turn Lifecycle and Request-Scoped Streaming

**Objective**

Implement the core send-and-stream behavior around the current backend contract without letting the frontend become a second source of truth.

**Work**

- [DONE] Implement the composer submission flow: submit through `POST /chat`, store `request_id`, then open `GET /chat/stream?request_id=...` only after acceptance.
- [DONE] Build `stream.js` around request-scoped `EventSource` handling for `connected`, `token`, `tool_status`, `complete`, and `error`.
- [DONE] Add the transient streaming bubble and active request affordances described in Sections 5, 9, 10, and 11 of [front_architecture.md](./front_architecture.md).
- [DONE] Disable the composer only while an accepted turn is active.
- [DONE] On `complete` or `error`, reconcile the visible conversation by reloading `GET /context` and clearing transient stream state.
- [DONE] Preserve the user draft if submission fails before the backend accepts the turn.

**Deliverables**

- [DONE] `frontend/static/js/stream.js`
- [DONE] Streaming-aware updates in `frontend/static/js/ui.js`
- [DONE] Turn lifecycle orchestration in `frontend/static/js/app.js`
- [DONE] Working in-progress assistant bubble tied to request-scoped SSE

**Exit criteria**

- [DONE] Only one active turn can run at a time from the UI.
- [DONE] Partial tokens render inside a single stable streaming bubble rather than fragmenting across the page.
- [DONE] The frontend never commits assistant messages locally from partial tokens alone.

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 5, 9, 10.2, 10.3, 11, 12, 18

### [DONE] Phase 5. Recovery, Reset, Diagnostics, and Interaction Polish

**Objective**

Complete the flows that make the application understandable under normal, degraded, and blocked conditions.

**Work**

- [DONE] Implement the reset confirmation modal and `POST /context/reset` workflow, including `409 Conflict` handling while a turn is active.
- [DONE] Add toast notifications, inline error banners, and human-readable empty, loading, degraded, and failure states.
- [DONE] Surface capability data in the right rail on desktop and a drawer or sheet on mobile.
- [DONE] Show optional `tool_status` feedback without overwhelming the main chat lane.
- [DONE] Add keyboard submission behavior, focus return rules, and `aria-live` announcements for meaningful status changes.
- [DONE] Refine spacing, transitions, hover states, and responsiveness so the UI feels intentional rather than only functional.

**Deliverables**

- [DONE] Finalized reset modal behavior
- [DONE] Toast and banner system
- [DONE] Capability panel and mobile diagnostics drawer
- [DONE] Accessibility and focus-management updates across templates and JS modules
- [DONE] Final responsive CSS refinements

**Exit criteria**

- [DONE] Reset succeeds only after backend confirmation and shows a blocked message on `409 Conflict`.
- [DONE] Users can understand whether the system is ready, degraded, streaming, or blocked without reading technical details.
- [DONE] Keyboard and screen reader interaction flows are complete for the core chat path.

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 8, 10.4, 12, 13, 17, 18

### [DONE] Phase 6. Testing, Documentation, and Operator Readiness

**Objective**

Lock in the behavior with tests and document how to run the frontend against the already-running backend.

**Work**

- [DONE] Add Flask route tests for the main page and config injection.
- [DONE] Add frontend integration tests for the state and transport contract, including startup, send, stream, complete, error, and reset flows.
- [DONE] Run smoke checks against the live backend at `http://127.0.0.1:8010`, especially around degraded readiness and request-scoped SSE.
- [DONE] Write `README.md` with setup, run, test, architecture references, and a short operator workflow.
- [DONE] Finalize `requirements.txt` so the environment can be recreated consistently from `frontend/.venv`.

**Deliverables**

- [DONE] `frontend/tests/test_frontend_routes.py`
- [DONE] `frontend/tests/test_ui_contracts.py`
- [DONE] `frontend/README.md`
- [DONE] Final reviewed `frontend/requirements.txt`
- [DONE] `frontend/docs/operator_smoke_checklist.md`

**Exit criteria**

- [DONE] The frontend can be started, tested, and manually validated from documented steps alone.
- [DONE] Test coverage exists for the minimum scenarios listed in Section 17 of [front_architecture.md](./front_architecture.md).
- [DONE] `README.md` explains the backend dependency, expected URL, and how degraded MCP state should appear in the UI.

**Architecture references**

- [front_architecture.md](./front_architecture.md): Sections 16, 17, 18

## 5. Delivery Order and Phase Gates

| Gate | Required result before moving on |
| --- | --- |
| Gate 1 | Flask shell runs from `frontend/.venv` and serves the base page |
| Gate 2 | Layout is responsive and visually stable before backend wiring expands |
| Gate 3 | Startup reads from `/status`, `/context`, and `/mcp/capabilities` are working |
| Gate 4 | `POST /chat` plus request-scoped SSE works end to end |
| Gate 5 | Reset, degraded-state UX, accessibility, and mobile diagnostics are complete |
| Gate 6 | Tests, `README.md`, and final `requirements.txt` are in place |

## 6. Definition of Done

The frontend implementation is complete when all of the following are true:

- The experience clearly reflects the quality bar defined in Section 3 and Section 5 of [front_architecture.md](./front_architecture.md): clean, modern, and intuitive.
- The UI remains thin and presentation-only, with backend-owned conversation truth and request-scoped streaming.
- The main chat flow works against the running backend at `http://127.0.0.1:8010`.
- Degraded status, capability fetch issues, stream errors, and reset conflicts are all visible and understandable.
- `README.md` and `requirements.txt` are part of the finished frontend deliverable, not afterthoughts.
- The minimum scenarios from Section 17 of [front_architecture.md](./front_architecture.md) have been covered by automated tests or explicit smoke checks.