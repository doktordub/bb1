# Prompt: Generate BB1 POC Chat Agent Architecture Document

## Role

You are a senior Python engineer with expertise in:

- Microsoft Agent Framework for Python
- FastMCP
- Agentic AI architecture
- REST, SSE, and MCP-based integrations
- Secure API integration patterns using OAuth and JWT

## Objective

Generate a clear overarching architecture document for the **BB1 Proof-of-Concept chat agent**.

The system has three independently built tiers:

1. **Frontend** — user-facing chat UI
2. **Backend** — AI agent and orchestration layer
3. **MCP Integrations** — MCP server layer that exposes downstream API capabilities

The architecture document must act as the grounding document that unifies the three tiers and explains how they work together.

## Success Criteria

The architecture must support the following outcomes:

- A user can interact with the backend through a frontend chat interface.
- A user can send requests from the frontend to the backend.
- The backend can process user requests using an agentic orchestration loop.
- When needed, the backend can call downstream APIs through MCP.
- The frontend has a **Clear** button that resets the backend context window.
- When the user clicks **Clear**, the frontend shows a confirmation popup before resetting context.
- Chat responses can stream from the backend to the frontend.
- The frontend can restore visible conversation history by loading the backend context window when connecting.

## Tech Stack

### Frontend

- Python
- Flask
- HTML
- CSS
- JavaScript

### Backend

- Python
- Microsoft Agent Framework for Python
- OpenAI-compatible LLM endpoint

Reference:

```text
https://github.com/microsoft/agent-framework/tree/python-1.8.0
```

### MCP Layer

- Python
- FastMCP
- MCP protocol
- OAuth support
- JWT support

## Scope

This is a basic Proof-of-Concept project.

The architecture must include:

- Three-tier architecture
- In-memory context window
- Streaming chat responses
- REST API between frontend and backend
- SSE stream from backend to frontend
- MCP protocol between backend and MCP layer
- External REST API calls from the MCP layer
- Configuration externalized to `config.yaml`
- A separate `config.yaml` for each tier

## Out of Scope

Do **not** include the following:

- TLS between user, frontend, backend, and MCP
- Long-term memory
- Multi-user support
- Persistent storage
- Database design
- Production deployment hardening
- Enterprise authentication between frontend and backend
- Kubernetes, service mesh, or advanced infrastructure patterns

TLS is required only for:

- MCP layer to external API connections

## Required Project Structure

Use the following top-level structure:

```text
bb1-poc-chat-agent/
├── frontend/
│   ├── app.py
│   ├── config.yaml
│   ├── templates/
│   ├── static/
│   └── ...
├── backend/
│   ├── app.py
│   ├── config.yaml
│   ├── agent/
│   ├── routes/
│   └── ...
└── mcp/
    ├── app.py
    ├── config.yaml
    ├── tools/
    ├── auth/
    └── ...
```

## Tier Requirements

### 1. Frontend Tier

Describe a simple Flask-based chat UI that provides:

- Chat input box
- Chat response display area
- Streaming response display using SSE
- **Clear** button
- Confirmation popup before clearing context
- REST call to send chat messages
- REST call to reset backend context
- REST call to load existing context window when the frontend connects
- Configuration through `frontend/config.yaml`

The frontend communicates only with the backend.

### 2. Backend Tier

Describe a Python backend that uses Microsoft Agent Framework and provides:

- REST endpoints for frontend communication
- SSE endpoint for streaming responses
- In-memory context window
- Context reset capability
- Agentic orchestration loop that can reason and act
- MCP client integration
- Ability to discover MCP capabilities
- Ability to call MCP tools when user requests require downstream data
- OpenAI-compatible LLM model and endpoint configuration through `backend/config.yaml`

The backend communicates with:

- Frontend using REST and SSE
- MCP layer using the MCP protocol

### 3. MCP Tier

Describe a FastMCP-based MCP server that provides:

- Tool and capability metadata to the backend
- MCP tools that wrap downstream REST APIs
- OAuth support for external APIs
- JWT support for external APIs
- TLS only for MCP-to-external-API calls
- Configuration through `mcp/config.yaml`

The MCP tier does not communicate directly with the frontend.

## Required Interfaces

### Frontend to Backend

Use REST and SSE.

#### REST Endpoints

Document these backend REST endpoints:

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/chat` | Send a user chat message to the backend |
| `GET` | `/context` | Return the current in-memory context window |
| `POST` | `/context/reset` | Reset the current context window |
| `GET` | `/status` | Return backend health and readiness |
| `GET` | `/mcp/capabilities` | Return available MCP capabilities known to the backend |

#### SSE Endpoint

Document this backend SSE endpoint:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/chat/stream` | Stream agent responses back to the frontend |

### Backend to MCP

Use the MCP protocol.

The backend acts as the:

- MCP client

The MCP layer acts as the:

- MCP server

The backend must be able to:

- Connect to the MCP server
- Discover available MCP tools and resources
- Invoke MCP tools
- Receive tool results
- Use tool results in the agent response

### MCP to External APIs

Use REST over TLS.

The MCP layer must support:

- External REST API calls
- OAuth-based authentication
- JWT-based authentication
- Tool-level configuration for external endpoints

## Architecture Document Requirements

Generate a complete architecture document with the following sections:

1. Executive summary
2. Goals and success criteria
3. Scope and out-of-scope items
4. High-level architecture
5. Tier-by-tier responsibilities
6. End-to-end request flow
7. Context window lifecycle
8. Clear context workflow
9. REST and SSE interface design
10. MCP integration design
11. External API authentication model
12. Configuration strategy
13. Suggested project structure
14. Runtime sequence diagrams in Mermaid
15. Component diagram in Mermaid
16. Error handling strategy
17. Security assumptions and limitations
18. Local development workflow
19. Testing strategy for the POC
20. Implementation milestones

## Required Diagrams

Include Mermaid diagrams for:

### Component Architecture

Show:

- User browser
- Frontend Flask app
- Backend REST/SSE API
- Agent orchestration loop
- Microsoft Agent Framework
- MCP client
- FastMCP server
- External REST APIs

### Chat Request Flow

Show:

1. User sends a message
2. Frontend posts message to backend
3. Backend appends message to in-memory context
4. Agent evaluates request
5. Agent optionally calls MCP
6. MCP optionally calls external REST API
7. Backend streams response tokens/events over SSE
8. Frontend renders streamed response

### Clear Context Flow

Show:

1. User clicks Clear
2. Frontend shows confirmation popup
3. User confirms
4. Frontend calls backend reset endpoint
5. Backend clears in-memory context
6. Frontend clears visible chat window

## Token Efficiency Requirements

Write the document clearly and concisely.

Use:

- Direct language
- Tables where useful
- Mermaid diagrams instead of long prose
- Short bullet points
- Implementation-focused explanations

Avoid:

- Repeating the same concept in multiple sections
- Production architecture beyond the stated POC scope
- Long theoretical explanations of Agentic AI, MCP, or LLMs
- Unnecessary cloud or enterprise deployment assumptions

## Output Format

Return the final architecture document in Markdown.

The Markdown must be ready to save as:

```text
bb1-poc-architecture.md
```
