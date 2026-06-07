# BB1 Frontend UI Refactor Plan

## 1. Objective

This plan refactors the current frontend from an editorial chat-demo aesthetic into a tighter operator console for developers and technology leaders. The refactor should improve signal density, reduce decorative styling, and keep the interface credible in technical and executive review contexts without changing the existing backend-driven interaction model.

The following architecture constraints stay in place:

- The backend remains the source of truth for committed conversation state.
- The frontend continues to use same-origin `/api/*` routes.
- The turn lifecycle remains `POST /api/chat` followed by request-scoped SSE on `/api/chat/stream?request_id=...`.
- The diagnostics rail stays secondary to the main conversation lane.

## 2. Current-State Review

The current UI has a solid interaction model, but the visual system is too soft and promotional for the target audience.

- `frontend/static/css/tokens.css` defines a warm beige palette, `Fraunces` display typography, large radii up to `2rem`, and deep card shadows. This creates a consumer/editorial tone rather than a technical work surface.
- `frontend/static/css/layout.css` adds floating background orbs, large shell padding, sticky glass-like cards, and generous spacing. The first screen spends too much real estate on visual atmosphere.
- `frontend/static/css/chat.css` uses pill buttons, oversized headings, large rounded message cards, and an `8.5rem` minimum composer height. This lowers information density and increases scroll pressure.
- The same backend state is surfaced in the top status area, lane note, banner, and diagnostics rail. Visibility is good, but the hierarchy is noisy and repetitive.
- The strongest parts of the current experience should be preserved: sticky composer, side rail on desktop, drawer on mobile, degraded-state handling, explicit reset flow, and backend-owned reconciliation after streaming.

## 3. Refactor Direction

The north-star direction is a calm operator workspace rather than a branded landing page.

- Prefer a sans-led UI system with a mono companion for metadata, request IDs, and backend details.
- Replace decorative softness with compact structure, stronger alignment, and clearer label-value relationships.
- Keep the conversation lane primary, but make the diagnostics rail denser and more scannable.
- Reduce motion to functional feedback only: drawer transitions, modal transitions, and streaming activity.
- Preserve readability, but remove unnecessary display scale and large “bubbly” affordances.

Recommended visual direction:

- Primary UI face: `IBM Plex Sans` or similar technical sans.
- Metadata face: `IBM Plex Mono` or similar mono companion.
- Base palette: neutral canvas, graphite text, subdued borders, restrained accent color.
- Shape language: small-to-medium radii, compact controls, pill treatment reserved for small status chips only.

## 4. Non-Goals

- No backend API changes.
- No change to request-scoped streaming behavior.
- No SPA framework or Node-based asset pipeline.
- No new product features before the visual cleanup and hierarchy work are finished.
- No refactor that weakens keyboard access, mobile support, or degraded-state clarity.

## 5. Phased Refactor Plan

### [DONE] Phase 1. Reset Tokens and Remove Decorative Chrome

**Focus**

Establish a technical, executive-ready design system before adjusting component structure.

**Primary files**

- `frontend/static/css/tokens.css`
- `frontend/static/css/layout.css`
- `frontend/templates/base.html`

**Planned changes**

- [DONE] Replace the `Fraunces`-led visual system with a sans-led system and a mono companion.
- [DONE] Shift from warm beige gradients to a cleaner neutral canvas with restrained accent use.
- [DONE] Reduce radii across cards, inputs, and buttons.
- [DONE] Remove floating background orbs, heavy blur, and oversized shadows.
- [DONE] Normalize heading scale so titles support the work instead of dominating it.

**Exit criteria**

- [DONE] The first viewport reads like an operator console before any copy is read.
- [DONE] Decorative background elements and glassmorphism effects are removed.
- [DONE] Buttons and cards no longer establish a soft, rounded-first tone.

### [DONE] Phase 2. Tighten Shell Hierarchy and Layout Density

**Focus**

Expose more useful context in the first viewport without making the UI feel cramped.

**Primary files**

- `frontend/static/css/layout.css`
- `frontend/static/css/chat.css`
- `frontend/templates/chat.html`

**Planned changes**

- [DONE] Reduce top-bar height and spacing so title, status, and reset action fit more naturally at common desktop widths.
- [DONE] Compress introductory copy and empty-state surfaces.
- [DONE] Rebalance the desktop grid so conversation remains primary while diagnostics become more efficient.
- [DONE] Reduce composer padding and lower the minimum textarea height.
- [DONE] Convert oversized stacked cards into tighter operational panels.

**Exit criteria**

- [DONE] A 1440x900 desktop viewport shows more working context than the current UI.
- [DONE] The layout feels denser, but not crowded.
- [DONE] The composer remains the dominant action surface.

### [DONE] Phase 3. Refactor Buttons, Cards, and Message Surfaces

**Focus**

Remove the current “bubbly” feel from the main components.

**Primary files**

- `frontend/static/css/chat.css`
- `frontend/static/css/tokens.css`
- `frontend/templates/chat.html`
- `frontend/static/js/ui.js`

**Planned changes**

- [DONE] Replace oversized pill buttons with compact rectangular or lightly rounded controls.
- [DONE] Rework the top status treatment from a hero-style pill into a concise health summary.
- [DONE] Flatten message cards so they read like structured conversation entries instead of consumer chat bubbles.
- [DONE] Differentiate user, assistant, and system messages with alignment, accent borders, and typography rather than large color fields.
- [DONE] Convert capability and request-state chips into smaller, denser status labels.

**Exit criteria**

- [DONE] Controls feel decisive and professional.
- [DONE] The timeline reads like a technical work artifact.
- [DONE] Status labels remain clear without dominating the page.

### [DONE] Phase 4. Simplify Copy and Consolidate State Surfaces

**Focus**

Improve trust by making the UI more direct and less repetitive.

**Primary files**

- `frontend/templates/chat.html`
- `frontend/static/js/ui.js`
- `frontend/static/js/app.js`

**Planned changes**

- [DONE] Replace marketing-style or editorial headings with direct operational labels.
- [DONE] Collapse repeated status language so the same backend condition is not explained in multiple equal-weight surfaces.
- [DONE] Keep banners for actual risk, recovery, or blocked actions.
- [DONE] Present diagnostics as scannable facts: backend, status, active request, stream state, message count, and capability freshness.
- [DONE] Move explanatory copy into lower-contrast helper text or secondary locations.

**Exit criteria**

- [DONE] Every status surface has a distinct job.
- [DONE] A technical user can understand current state within a few seconds.
- [DONE] Supporting copy explains behavior without sounding promotional.

### [DONE] Phase 5. Accessibility, Responsive Polish, and Validation

**Focus**

Lock in the visual refactor without regressing behavior or usability.

**Primary files**

- `frontend/static/css/layout.css`
- `frontend/static/css/chat.css`
- `frontend/static/js/ui.js`
- `frontend/tests/test_ui_contracts.py`

**Planned changes**

- [DONE] Recheck focus visibility, keyboard order, drawer behavior, and modal focus trapping after compaction.
- [DONE] Validate contrast and readability after typography and color changes.
- [DONE] Ensure the mobile drawer and sticky composer remain usable after reducing spacing.
- [DONE] Update UI tests only where labels, class names, or structural hooks intentionally change.
- [DONE] Run visual smoke checks across ready, degraded, not-ready, active-stream, and reset-conflict states.

**Exit criteria**

- [DONE] The compact UI remains accessible on desktop and mobile.
- [DONE] No regression is introduced in streaming, reset conflict handling, or backend-owned context refresh.
- [DONE] Long backend URLs, degraded-state text, and empty-state text still fit cleanly.

## 6. Recommended Execution Order

1. [DONE] Update tokens and remove decorative shell elements first.
2. [DONE] Tighten layout and composer sizing second.
3. [DONE] Refactor component shapes and message presentation third.
4. [DONE] Simplify copy and consolidate status surfaces fourth.
5. [DONE] Finish with accessibility review, UI test updates, and state-based smoke checks.

## 7. Acceptance Checks

- No floating background shapes, oversized gradients, or glass-card blur remain.
- Headings, controls, and chips are visibly smaller and more compact than the current UI.
- The first viewport exposes more operational context with less scrolling.
- Diagnostics read like structured system information rather than feature marketing.
- The interface still clearly supports bootstrap, degraded backend, not-ready backend, active streaming, and reset conflict states.
- The frontend remains a thin presentation layer over backend-owned conversation state.