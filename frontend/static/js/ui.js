function queryRequired(root, selector) {
  const element = root.querySelector(selector);
  if (!element) {
    throw new Error(`Missing required UI element: ${selector}`);
  }
  return element;
}

function titleForRole(role) {
  if (role === "user") {
    return "You";
  }
  if (role === "assistant") {
    return "Assistant";
  }
  return "System";
}

function classForRole(role) {
  if (role === "user") {
    return "message--user";
  }
  if (role === "assistant") {
    return "message--assistant";
  }
  return "message--system";
}

function formatTimestamp(value) {
  if (!value) {
    return "Pending";
  }

  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) {
    return "Pending";
  }

  return new Intl.DateTimeFormat(undefined, {
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

function formatUpdatedAt(value) {
  if (!value) {
    return "No cached snapshot";
  }

  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) {
    return "No cached snapshot";
  }

  return `Updated ${new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date)}`;
}

function truncateRequestId(value) {
  if (!value) {
    return "No active request";
  }

  if (value.length <= 16) {
    return value;
  }

  return `${value.slice(0, 8)}...${value.slice(-4)}`;
}

function describeToolPhase(phase) {
  if (!phase) {
    return "is running";
  }

  const normalized = String(phase).replace(/[_-]+/g, " ").trim();
  if (!normalized) {
    return "is running";
  }

  return normalized;
}

function buildStatusPresentation(state) {
  if (state.uiFlags.isStatusLoading && !state.status && !state.diagnostics.statusError) {
    return {
      tone: "ready",
      title: "Sync pending",
      detail: "Loading backend state.",
      note: "Committed history loads here. Live output appears after a request is accepted.",
      meta: "Loading /status",
    };
  }

  if (state.diagnostics.statusError) {
    return {
      tone: "offline",
      title: "Status unavailable",
      detail: "Could not read backend health.",
      note: "Session state may be stale until the backend becomes reachable again.",
      meta: "Status unavailable",
    };
  }

  if (!state.status) {
    return {
      tone: "ready",
      title: "Sync pending",
      detail: "Waiting for backend state.",
      note: "Committed history loads here. Live output appears after a request is accepted.",
      meta: "Loading /status",
    };
  }

  if (state.status.status === "ready") {
    return {
      tone: "ready",
      title: "Ready",
      detail: `${state.status.agent_name} online`,
      note: "Committed messages stay here. Live output is transient until the backend commits the turn.",
      meta: state.status.detail,
    };
  }

  if (state.status.status === "degraded") {
    return {
      tone: "degraded",
      title: "Degraded",
      detail: "Chat available, diagnostics limited.",
      note: "Committed messages stay here. Live output is transient until the backend commits the turn.",
      meta: state.status.detail,
    };
  }

  return {
    tone: "blocked",
    title: "Not ready",
    detail: "Turn submission disabled.",
    note: "Committed messages remain visible while sending is disabled.",
    meta: state.status.detail,
  };
}

function buildRequestPresentation(state) {
  const latestToolActivity =
    state.runtimeConfig.stream.show_tool_activity && state.toolActivity.length > 0
      ? state.toolActivity[state.toolActivity.length - 1]
      : null;

  if (state.activeRequestId) {
    if (state.turnPhase === "connecting") {
      return {
        chipClass: "rail-chip rail-chip--active",
        chipText: "Connecting",
        requestMeta: `${truncateRequestId(state.activeRequestId)} accepted ${formatTimestamp(state.activeRequestAcceptedAt)}`,
        streamMeta: "Opening live stream.",
      };
    }

    if (state.turnPhase === "refreshing") {
      return {
        chipClass: "rail-chip rail-chip--soft",
        chipText: "Reconciling",
        requestMeta: `${truncateRequestId(state.activeRequestId)} reconciling`,
        streamMeta: "Live stream ended. Refreshing committed history.",
      };
    }

    if (latestToolActivity) {
      return {
        chipClass: "rail-chip rail-chip--active",
        chipText: "Live",
        requestMeta: `${truncateRequestId(state.activeRequestId)} accepted ${formatTimestamp(state.activeRequestAcceptedAt)}`,
        streamMeta: `${latestToolActivity.toolName} ${describeToolPhase(latestToolActivity.phase)}.`,
      };
    }

    return {
      chipClass: "rail-chip rail-chip--active",
      chipText: "Live",
      requestMeta: `${truncateRequestId(state.activeRequestId)} accepted ${formatTimestamp(state.activeRequestAcceptedAt)}`,
      streamMeta: state.streamText ? "Streaming response." : "Stream connected. Waiting for output.",
    };
  }

  if (state.uiFlags.isSubmittingChat) {
    return {
      chipClass: "rail-chip rail-chip--soft",
      chipText: "Submitting",
      requestMeta: "Waiting for backend acceptance",
      streamMeta: "Submitting current message.",
    };
  }

  if (state.uiFlags.isBootstrapping) {
    return {
      chipClass: "rail-chip rail-chip--soft",
      chipText: "Syncing",
      requestMeta: "Startup sync in progress",
      streamMeta: "Loading initial state.",
    };
  }

  if (state.uiFlags.isBlocked) {
    return {
      chipClass: "rail-chip rail-chip--blocked",
      chipText: "Blocked",
      requestMeta: "Backend is not ready",
      streamMeta: "Turn submission disabled until readiness returns.",
    };
  }

  return {
    chipClass: "rail-chip rail-chip--ready",
    chipText: "Idle",
    requestMeta: "No active request",
    streamMeta: "Ready for the next turn.",
  };
}

function buildResetPresentation(state) {
  if (state.activeRequestId) {
    return {
      title: "Try to clear the conversation now?",
      copy: "A live turn is still running. The backend may refuse the reset until that turn finishes.",
      status: state.diagnostics.resetError || "Reset requires backend confirmation. An active turn may return a conflict.",
      tone: state.diagnostics.resetError ? "error" : "warning",
      confirmLabel: state.uiFlags.isResetting ? "Clearing..." : "Try clear",
    };
  }

  if (state.messages.length === 0) {
    return {
      title: "Clear the current session state?",
      copy: "No committed messages are visible, but the frontend can still ask the backend to clear any remaining session state.",
      status: state.diagnostics.resetError || "Reset only succeeds after backend confirmation.",
      tone: state.diagnostics.resetError ? "error" : state.uiFlags.isResetting ? "info" : "neutral",
      confirmLabel: state.uiFlags.isResetting ? "Clearing..." : "Clear session",
    };
  }

  return {
    title: "Clear the committed conversation?",
    copy: "This removes committed conversation history for this browser session.",
    status: state.diagnostics.resetError || "Reset only succeeds after backend confirmation.",
    tone: state.diagnostics.resetError ? "error" : state.uiFlags.isResetting ? "info" : "neutral",
    confirmLabel: state.uiFlags.isResetting ? "Clearing..." : "Clear history",
  };
}

function collectBanners(state) {
  const banners = [];

  if (state.diagnostics.statusError) {
    banners.push({
      title: "Backend status unavailable",
      detail: state.diagnostics.statusError,
      tone: "error",
    });
  } else if (state.status?.status === "degraded") {
    banners.push({
      title: "Reduced backend visibility",
      detail: `${state.status.detail} Chat remains available, but capability details or tool calls may be limited.`,
      tone: "warning",
    });
  } else if (state.status?.status === "not_ready") {
    banners.push({
      title: "Backend not ready",
      detail: `${state.status.detail} Sending stays disabled until readiness returns.`,
      tone: "error",
    });
  }

  if (state.diagnostics.contextError && state.messages.length === 0 && !state.uiFlags.isContextLoading) {
    banners.push({
      title: "Conversation history unavailable",
      detail: state.diagnostics.contextError,
      tone: "warning",
    });
  }

  if (state.diagnostics.chatError) {
    banners.push({
      title: "Could not send message",
      detail: state.diagnostics.chatError,
      tone: "error",
    });
  }

  if (state.diagnostics.streamError) {
    banners.push({
      title: "Stream recovery notice",
      detail: state.diagnostics.streamError,
      tone: "warning",
    });
  }

  if (state.diagnostics.resetError) {
    banners.push({
      title: "Could not clear conversation",
      detail: state.diagnostics.resetError,
      tone: state.diagnostics.resetErrorCode === 409 ? "warning" : "error",
    });
  }

  return banners;
}

function createMessageElement(documentRef, message, options = {}) {
  const article = documentRef.createElement("article");
  article.className = `message ${options.extraClass ?? classForRole(message.role)}`;

  const meta = documentRef.createElement("div");
  meta.className = "message__meta";

  const role = documentRef.createElement("span");
  role.className = "message__role";
  role.textContent = options.roleLabel ?? titleForRole(message.role);

  const time = documentRef.createElement("span");
  time.className = "message__time";
  time.textContent = options.timeLabel ?? formatTimestamp(message.timestamp);

  meta.append(role, time);

  const body = documentRef.createElement("div");
  body.className = "message__body";

  const paragraph = documentRef.createElement("p");
  paragraph.textContent = message.content;
  body.append(paragraph);

  article.append(meta, body);
  return article;
}

function createSystemMessage(documentRef, title, detail) {
  return createMessageElement(
    documentRef,
    {
      role: "system",
      content: detail,
      timestamp: null,
    },
    {
      extraClass: "message--system message--empty",
      roleLabel: "System",
      timeLabel: title,
    },
  );
}

function createStreamingMessage(documentRef, state) {
  const placeholderCopy =
    state.turnPhase === "connecting"
      ? "Waiting for the request-scoped stream to connect."
      : state.turnPhase === "refreshing"
        ? "Refreshing committed conversation from the backend."
        : "Assistant response is starting.";

  const article = createMessageElement(
    documentRef,
    {
      role: "assistant",
      content: state.streamText || placeholderCopy,
      timestamp: state.activeRequestAcceptedAt,
    },
    {
      extraClass: "message--assistant message--streaming",
      roleLabel: state.turnPhase === "refreshing" ? "Assistant sync" : "Assistant live",
      timeLabel:
        state.turnPhase === "connecting"
          ? "Connecting"
          : state.turnPhase === "refreshing"
            ? "Finalizing"
            : "Streaming",
    },
  );

  const body = article.querySelector(".message__body");

  const note = documentRef.createElement("p");
  note.className = "message__stream-note";
  note.textContent =
    state.turnPhase === "refreshing"
      ? "The backend stream ended. The frontend is reconciling against committed context before unlocking the composer again."
      : `Request ${truncateRequestId(state.activeRequestId)} is the only active turn in the UI until the backend finishes.`;
  body.append(note);

  if (state.runtimeConfig.stream.show_tool_activity && state.toolActivity.length > 0) {
    const toolHeading = documentRef.createElement("p");
    toolHeading.className = "message__tool-heading";
    toolHeading.textContent = "Tool activity";
    body.append(toolHeading);

    const toolList = documentRef.createElement("ul");
    toolList.className = "message__tool-list";

    for (const entry of state.toolActivity) {
      const item = documentRef.createElement("li");
      item.className = "message__tool-chip";
      item.textContent = `${entry.toolName} ${describeToolPhase(entry.phase)}`;
      toolList.append(item);
    }

    body.append(toolList);
  }

  return article;
}

function createIcon(documentRef, spriteHref, iconId) {
  const svgNamespace = "http://www.w3.org/2000/svg";
  const svg = documentRef.createElementNS(svgNamespace, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("focusable", "false");
  svg.setAttribute("aria-hidden", "true");

  const use = documentRef.createElementNS(svgNamespace, "use");
  use.setAttribute("href", `${spriteHref}#${iconId}`);
  svg.appendChild(use);
  return svg;
}

function createCapabilityItem(documentRef, spriteHref, title, description, iconId = "icon-capability") {
  const item = documentRef.createElement("li");
  item.appendChild(createIcon(documentRef, spriteHref, iconId));

  const content = documentRef.createElement("div");
  const strong = documentRef.createElement("strong");
  strong.textContent = title;

  const paragraph = documentRef.createElement("p");
  paragraph.textContent = description;

  content.append(strong, paragraph);
  item.appendChild(content);
  return item;
}

function createBanner(documentRef, banner) {
  const article = documentRef.createElement("article");
  article.className = `banner banner--${banner.tone}`;

  const strong = documentRef.createElement("strong");
  strong.textContent = banner.title;

  const paragraph = documentRef.createElement("p");
  paragraph.textContent = banner.detail;

  article.append(strong, paragraph);
  return article;
}

function createToast(documentRef, toast) {
  const article = documentRef.createElement("article");
  article.className = `toast toast--${toast.tone}`;
  article.dataset.toastId = String(toast.id);

  const content = documentRef.createElement("p");
  content.textContent = toast.message;

  const button = documentRef.createElement("button");
  button.className = "toast__dismiss";
  button.type = "button";
  button.dataset.dismissToast = String(toast.id);
  button.setAttribute("aria-label", "Dismiss notification");
  button.textContent = "Dismiss";

  article.append(content, button);
  return article;
}

export function bindUi(root = document) {
  const spriteUse = queryRequired(root, "use[href*='icons.svg']");
  const spriteHref = (spriteUse.getAttribute("href") || "").split("#")[0];

  return {
    document: root,
    spriteHref,
    body: queryRequired(root, "body"),
    statusPill: queryRequired(root, "[data-status-pill]"),
    statusTitle: queryRequired(root, "[data-status-title]"),
    statusDetail: queryRequired(root, "[data-status-detail]"),
    statusBanner: queryRequired(root, "[data-status-banner]"),
    bannerRegion: queryRequired(root, "[data-banner-region]"),
    timeline: queryRequired(root, "[data-chat-timeline]"),
    capabilityPanel: queryRequired(root, "[data-capability-panel]"),
    capabilityChip: queryRequired(root, "[data-capability-chip]"),
    capabilityList: queryRequired(root, "[data-capability-list]"),
    bootstrapChip: queryRequired(root, "[data-bootstrap-chip]"),
    metaBackend: queryRequired(root, "[data-meta-backend]"),
    metaStatus: queryRequired(root, "[data-meta-status]"),
    metaRequest: queryRequired(root, "[data-meta-request]"),
    metaStream: queryRequired(root, "[data-meta-stream]"),
    metaMessages: queryRequired(root, "[data-meta-messages]"),
    metaCapabilities: queryRequired(root, "[data-meta-capabilities]"),
    composer: queryRequired(root, "[data-composer]"),
    composerInput: queryRequired(root, "[data-composer-input]"),
    composerHint: queryRequired(root, "[data-composer-hint]"),
    sendButton: queryRequired(root, "[data-send-button]"),
    openResetButton: queryRequired(root, "[data-open-reset-modal]"),
    resetModal: queryRequired(root, "[data-reset-modal]"),
    resetModalTitle: queryRequired(root, "[data-reset-modal-title]"),
    resetModalCopy: queryRequired(root, "[data-reset-modal-copy]"),
    resetModalStatus: queryRequired(root, "[data-reset-modal-status]"),
    closeResetButtons: root.querySelectorAll("[data-close-reset-modal]"),
    resetConfirmButton: queryRequired(root, "[data-confirm-reset]"),
    openDiagnosticsButton: queryRequired(root, "[data-open-diagnostics]"),
    closeDiagnosticsButton: queryRequired(root, "[data-close-diagnostics]"),
    diagnosticsBackdrop: queryRequired(root, "[data-diagnostics-backdrop]"),
    sideRail: queryRequired(root, "[data-diagnostics-drawer]"),
    toastRegion: queryRequired(root, "[data-toast-region]"),
    liveRegion: queryRequired(root, "[data-live-region]"),
  };
}

function renderStatus(state, ui) {
  const presentation = buildStatusPresentation(state);
  ui.statusPill.className = `status-pill status-pill--${presentation.tone}`;
  ui.statusTitle.textContent = presentation.title;
  ui.statusDetail.textContent = presentation.detail;
  ui.statusBanner.textContent = presentation.note;
  ui.metaStatus.textContent = presentation.meta;
}

function renderBanners(state, ui) {
  const fragment = ui.document.createDocumentFragment();

  for (const banner of collectBanners(state)) {
    fragment.appendChild(createBanner(ui.document, banner));
  }

  ui.bannerRegion.replaceChildren(fragment);
}

function renderRequestState(state, ui) {
  const presentation = buildRequestPresentation(state);
  ui.bootstrapChip.className = presentation.chipClass;
  ui.bootstrapChip.textContent = presentation.chipText;
  ui.metaRequest.textContent = presentation.requestMeta;
  ui.metaStream.textContent = presentation.streamMeta;
}

function renderTimeline(state, ui) {
  ui.timeline.setAttribute("aria-busy", String(state.uiFlags.isContextLoading));
  ui.timeline.setAttribute("aria-live", state.activeRequestId ? "off" : "polite");
  const fragment = ui.document.createDocumentFragment();

  if (state.messages.length > 0) {
    for (const message of state.messages) {
      fragment.appendChild(createMessageElement(ui.document, message));
    }
  } else if (state.uiFlags.isContextLoading) {
    fragment.appendChild(
      createSystemMessage(
        ui.document,
        "Conversation",
        "Loading committed conversation history.",
      ),
    );
  } else if (state.diagnostics.contextError && !state.pendingUserMessage && !state.activeRequestId) {
    fragment.appendChild(
      createSystemMessage(
        ui.document,
        "Conversation unavailable",
        state.diagnostics.contextError,
      ),
    );
  } else if (!state.pendingUserMessage && !state.activeRequestId) {
    fragment.appendChild(
      createSystemMessage(
        ui.document,
        "Conversation empty",
        "No committed messages yet. Send a message to start a turn.",
      ),
    );
  }

  if (state.pendingUserMessage) {
    fragment.appendChild(
      createMessageElement(
        ui.document,
        {
          role: "user",
          content: state.pendingUserMessage,
          timestamp: state.activeRequestAcceptedAt,
        },
        {
          extraClass: "message--user message--pending",
          roleLabel: "You",
        },
      ),
    );
  }

  if (state.activeRequestId) {
    fragment.appendChild(createStreamingMessage(ui.document, state));
  }

  ui.timeline.replaceChildren(fragment);
  ui.timeline.scrollTop = ui.timeline.scrollHeight;
  ui.metaMessages.textContent = state.messages.length
    ? `${state.messages.length} committed ${state.messages.length === 1 ? "message" : "messages"}`
    : state.diagnostics.contextError
      ? "Context unavailable"
      : "No committed messages";
}

function renderCapabilities(state, ui) {
  ui.capabilityPanel.hidden = !state.uiFlags.isCapabilityPanelEnabled;
  if (!state.uiFlags.isCapabilityPanelEnabled) {
    ui.metaCapabilities.textContent = "Capability panel disabled";
    return;
  }

  const fragment = ui.document.createDocumentFragment();

  if (state.uiFlags.isCapabilitiesLoading) {
    ui.capabilityChip.textContent = "Loading";
    fragment.appendChild(
      createCapabilityItem(
        ui.document,
        ui.spriteHref,
        "Capability snapshot pending",
        "Waiting for the latest capability cache snapshot.",
      ),
    );
    ui.metaCapabilities.textContent = "Loading capabilities";
  } else if (state.diagnostics.capabilitiesError) {
    ui.capabilityChip.textContent = "Limited";
    fragment.appendChild(
      createCapabilityItem(
        ui.document,
        ui.spriteHref,
        "Capability snapshot unavailable",
        state.diagnostics.capabilitiesError,
        "icon-activity",
      ),
    );
    ui.metaCapabilities.textContent = "Capability snapshot unavailable";
  } else if (state.capabilities.length === 0) {
    ui.capabilityChip.textContent = "Empty";
    fragment.appendChild(
      createCapabilityItem(
        ui.document,
        ui.spriteHref,
        "No cached capabilities",
        formatUpdatedAt(state.diagnostics.capabilitiesUpdatedAt),
      ),
    );
    ui.metaCapabilities.textContent = "No cached capabilities";
  } else {
    ui.capabilityChip.textContent = `${state.capabilities.length}`;
    for (const capability of state.capabilities) {
      const parameterCount = Object.keys(capability.parameters || {}).length;
      const description = parameterCount
        ? `${capability.description} ${parameterCount} parameter ${parameterCount === 1 ? "field" : "fields"} described.`
        : capability.description;
      fragment.appendChild(
        createCapabilityItem(
          ui.document,
          ui.spriteHref,
          capability.name,
          description,
        ),
      );
    }
    ui.metaCapabilities.textContent = formatUpdatedAt(state.diagnostics.capabilitiesUpdatedAt);
  }

  ui.capabilityList.replaceChildren(fragment);
}

function renderComposer(state, ui) {
  const hasDraft = state.composerDraft.trim().length > 0;
  const hasActiveTurn = Boolean(state.activeRequestId);
  const isSendDisabled =
    state.uiFlags.isBootstrapping ||
    state.uiFlags.isBlocked ||
    state.uiFlags.isSubmittingChat ||
    hasActiveTurn ||
    !hasDraft;

  ui.composerInput.value = state.composerDraft;
  ui.composerInput.disabled = hasActiveTurn;
  ui.composerInput.setAttribute("aria-disabled", String(hasActiveTurn));
  ui.sendButton.disabled = isSendDisabled;
  ui.sendButton.setAttribute("aria-disabled", String(isSendDisabled));

  if (state.uiFlags.isBootstrapping) {
    ui.composerHint.textContent = "Startup sync is still running. Sending unlocks when initial state is ready.";
    ui.sendButton.title = "Startup sync is still loading.";
    return;
  }

  if (state.uiFlags.isBlocked) {
    ui.composerHint.textContent = "Backend not ready. Sending is disabled until readiness returns.";
    ui.sendButton.title = "Backend is not ready.";
    return;
  }

  if (state.uiFlags.isSubmittingChat) {
    ui.composerHint.textContent = "Submitting current message.";
    ui.sendButton.title = "Submitting message.";
    return;
  }

  if (hasActiveTurn) {
    ui.composerHint.textContent =
      state.turnPhase === "refreshing"
        ? "Finishing current turn. The composer unlocks after committed history refreshes."
        : "One live turn is active. Wait for it to finish before sending again.";
    ui.sendButton.title = "Only one accepted turn can run at a time.";
    return;
  }

  if (state.diagnostics.chatError) {
    ui.composerHint.textContent = `${state.diagnostics.chatError} Retry with Ctrl+Enter or Cmd+Enter when ready.`;
    ui.sendButton.title = "Previous submission failed.";
    return;
  }

  if (state.diagnostics.streamError) {
    ui.composerHint.textContent = `${state.diagnostics.streamError} Submit again when ready.`;
    ui.sendButton.title = "Previous stream ended with an error.";
    return;
  }

  if (!hasDraft) {
    ui.composerHint.textContent = "Write a message. Ctrl+Enter or Cmd+Enter sends.";
    ui.sendButton.title = "Enter a message to send.";
    return;
  }

  ui.composerHint.textContent = "Send starts the next backend-owned turn. Ctrl+Enter or Cmd+Enter also sends.";
  ui.sendButton.title = "Send message.";
}

function renderResetControls(state, ui) {
  const isResetDisabled = state.uiFlags.isBootstrapping || state.uiFlags.isResetting;
  const presentation = buildResetPresentation(state);

  ui.openResetButton.disabled = isResetDisabled;
  ui.openResetButton.setAttribute("aria-disabled", String(isResetDisabled));
  ui.openResetButton.setAttribute("aria-expanded", String(state.uiFlags.isResetModalOpen));
  ui.openResetButton.title = state.uiFlags.isBootstrapping
    ? "Startup sync is still loading."
    : state.uiFlags.isResetting
      ? "Waiting for backend confirmation."
      : state.activeRequestId
        ? "Try reset. The backend may refuse while a turn is active."
        : "Clear the committed conversation after confirmation.";

  ui.resetModal.hidden = !state.uiFlags.isResetModalOpen;
  ui.resetModal.setAttribute("aria-hidden", String(!state.uiFlags.isResetModalOpen));
  ui.resetModalTitle.textContent = presentation.title;
  ui.resetModalCopy.textContent = presentation.copy;
  ui.resetModalStatus.textContent = presentation.status;
  ui.resetModalStatus.dataset.tone = presentation.tone;
  ui.resetConfirmButton.disabled = state.uiFlags.isResetting;
  ui.resetConfirmButton.textContent = presentation.confirmLabel;
}

function renderDiagnosticsDrawer(state, ui) {
  const isCompactLayout = window.matchMedia("(max-width: 1080px)").matches;
  const isDrawerModal = isCompactLayout && state.uiFlags.isDiagnosticsDrawerOpen;
  ui.openDiagnosticsButton.setAttribute("aria-expanded", String(state.uiFlags.isDiagnosticsDrawerOpen));
  ui.sideRail.dataset.drawerOpen = String(state.uiFlags.isDiagnosticsDrawerOpen);
  ui.sideRail.setAttribute("role", isCompactLayout ? "dialog" : "complementary");
  ui.sideRail.toggleAttribute("inert", isCompactLayout && !state.uiFlags.isDiagnosticsDrawerOpen);
  ui.sideRail.setAttribute("tabindex", "-1");
  if (isCompactLayout) {
    ui.sideRail.setAttribute("aria-modal", String(state.uiFlags.isDiagnosticsDrawerOpen));
  } else {
    ui.sideRail.removeAttribute("aria-modal");
  }
  ui.sideRail.setAttribute(
    "aria-hidden",
    String(isCompactLayout && !state.uiFlags.isDiagnosticsDrawerOpen),
  );
  ui.diagnosticsBackdrop.hidden = !isDrawerModal;
  ui.diagnosticsBackdrop.setAttribute("aria-hidden", String(!isDrawerModal));
  ui.body.classList.toggle(
    "has-overlay",
    state.uiFlags.isResetModalOpen || (isCompactLayout && state.uiFlags.isDiagnosticsDrawerOpen),
  );
}

function renderToasts(state, ui) {
  const fragment = ui.document.createDocumentFragment();

  for (const toast of state.toasts) {
    fragment.appendChild(createToast(ui.document, toast));
  }

  ui.toastRegion.replaceChildren(fragment);
}

export function renderApp(state, ui) {
  ui.metaBackend.textContent = state.runtimeConfig.backend.base_url;
  renderStatus(state, ui);
  renderBanners(state, ui);
  renderRequestState(state, ui);
  renderTimeline(state, ui);
  renderCapabilities(state, ui);
  renderComposer(state, ui);
  renderResetControls(state, ui);
  renderDiagnosticsDrawer(state, ui);
  renderToasts(state, ui);
}

export function announce(ui, message) {
  ui.liveRegion.textContent = "";
  window.requestAnimationFrame(() => {
    ui.liveRegion.textContent = message;
  });
}