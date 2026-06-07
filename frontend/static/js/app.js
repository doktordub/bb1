import { createApiClient } from "./api.js";
import {
  applyCapabilities,
  applyCapabilitiesError,
  applyContext,
  applyContextError,
  applyStatus,
  applyStatusError,
  appendStreamToken,
  acceptChatSubmission,
  beginChatSubmission,
  beginBootstrap,
  beginResetContext,
  beginTurnReconciliation,
  closeDiagnosticsDrawer,
  closeResetModal,
  completeActiveTurn,
  completeBootstrap,
  completeResetContext,
  createInitialState,
  dismissToast,
  enqueueToast,
  failResetContext,
  failActiveTurn,
  failChatSubmission,
  markStreamConnected,
  openDiagnosticsDrawer,
  openResetModal,
  recordToolStatus,
  updateComposerDraft,
} from "./state.js";
import { openRequestStream } from "./stream.js";
import { announce, bindUi, renderApp } from "./ui.js";

function parseRuntimeConfig() {
  const configElement = document.getElementById("runtime-config");
  if (!configElement?.textContent) {
    throw new Error("Missing runtime configuration payload.");
  }

  return JSON.parse(configElement.textContent);
}

function sizeComposer(textarea, maxRows) {
  textarea.style.height = "auto";

  const computedStyle = window.getComputedStyle(textarea);
  const lineHeight = Number.parseFloat(computedStyle.lineHeight) || 24;
  const paddingHeight =
    Number.parseFloat(computedStyle.paddingTop) +
    Number.parseFloat(computedStyle.paddingBottom);
  const borderHeight =
    Number.parseFloat(computedStyle.borderTopWidth) +
    Number.parseFloat(computedStyle.borderBottomWidth);

  const minimumRows = Math.max(Number.parseInt(textarea.getAttribute("rows") || "3", 10), 3);
  const minHeight = minimumRows * lineHeight + paddingHeight + borderHeight;
  const maxHeight = Math.max(maxRows, minimumRows) * lineHeight + paddingHeight + borderHeight;
  const nextHeight = Math.min(Math.max(textarea.scrollHeight, minHeight), maxHeight);

  textarea.style.height = `${nextHeight}px`;
  textarea.style.overflowY = textarea.scrollHeight > maxHeight ? "auto" : "hidden";
}

function startupAnnouncement(state) {
  if (state.diagnostics.statusError) {
    return "Startup sync completed with backend status unavailable.";
  }

  if (state.status?.status === "degraded") {
    return "Startup sync completed. Backend is degraded.";
  }

  if (state.status?.status === "not_ready") {
    return "Startup sync completed. Backend is not ready.";
  }

  return "Startup sync completed.";
}

function focusElement(element) {
  window.requestAnimationFrame(() => {
    element?.focus();
  });
}

function findFocusableElements(container) {
  return Array.from(
    container.querySelectorAll(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    ),
  ).filter((element) => !element.disabled && !element.hidden && element.getAttribute("aria-hidden") !== "true");
}

function trapFocus(event, container) {
  const focusableElements = findFocusableElements(container);
  if (focusableElements.length === 0) {
    return;
  }

  const firstElement = focusableElements[0];
  const lastElement = focusableElements[focusableElements.length - 1];

  if (event.shiftKey && (document.activeElement === firstElement || document.activeElement === container)) {
    event.preventDefault();
    lastElement.focus();
    return;
  }

  if (!event.shiftKey && document.activeElement === lastElement) {
    event.preventDefault();
    firstElement.focus();
  }
}

function isCompactLayout() {
  return window.matchMedia("(max-width: 1080px)").matches;
}

async function runBootstrap(api, getState, setState) {
  setState((state) => beginBootstrap(state));

  try {
    const status = await api.getStatus();
    setState((state) => applyStatus(state, status));
  } catch (error) {
    console.error("Failed to load backend status.", error);
    setState((state) => applyStatusError(state, error));
  }

  const followUpTasks = [
    api
      .getContext()
      .then((payload) => {
        setState((state) => applyContext(state, payload));
      })
      .catch((error) => {
        console.error("Failed to load committed conversation context.", error);
        setState((state) => applyContextError(state, error));
      }),
  ];

  if (getState().uiFlags.isCapabilityPanelEnabled) {
    followUpTasks.push(
      api
        .getCapabilities()
        .then((payload) => {
          setState((state) => applyCapabilities(state, payload));
        })
        .catch((error) => {
          console.error("Failed to load MCP capabilities.", error);
          setState((state) => applyCapabilitiesError(state, error));
        }),
    );
  }

  await Promise.allSettled(followUpTasks);
  setState((state) => completeBootstrap(state));
}

async function reconcileAfterTurn(api, ui, runtimeConfig, setState, options = {}) {
  let errorMessage = options.errorMessage ?? null;

  setState((state) => beginTurnReconciliation(state));

  try {
    const payload = await api.getContext();
    setState((state) => applyContext(state, payload));
  } catch (error) {
    console.error("Failed to refresh committed conversation context after streaming.", error);
    setState((state) => applyContextError(state, error));
    if (!errorMessage) {
      errorMessage = "Turn finished, but the frontend could not refresh committed conversation state.";
    }
  }

  if (errorMessage) {
    setState((state) => failActiveTurn(state, errorMessage));
    announce(ui, errorMessage);
  } else {
    setState((state) => completeActiveTurn(state));
    announce(ui, options.announcement ?? "Assistant response committed from the backend.");
  }

  window.requestAnimationFrame(() => {
    ui.composerInput.focus();
    sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);
  });
}

function registerComposer(ui, runtimeConfig, api, getState, setState, startAcceptedTurn) {
  sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);

  ui.composer.addEventListener("submit", async (event) => {
    event.preventDefault();

    const state = getState();
    const message = state.composerDraft.trim();

    if (
      !message ||
      state.uiFlags.isBootstrapping ||
      state.uiFlags.isBlocked ||
      state.uiFlags.isSubmittingChat ||
      state.activeRequestId
    ) {
      return;
    }

    setState((currentState) => beginChatSubmission(currentState));
    announce(ui, "Submitting message to the backend.");

    try {
      const accepted = await api.startChat(message);
      setState((currentState) => acceptChatSubmission(currentState, accepted, message));
      announce(ui, "Message accepted. Opening live stream.");
      startAcceptedTurn(accepted.request_id);
    } catch (error) {
      if (error?.statusCode === 409) {
        console.warn("Chat submission blocked while another turn is active.", error);
      } else {
        console.error("Failed to submit chat request.", error);
      }
      setState((currentState) => failChatSubmission(currentState, error));
      announce(ui, error instanceof Error ? error.message : "Could not send message.");
    }
  });

  ui.composerInput.addEventListener("input", (event) => {
    const draft = event.target.value;
    setState((state) => updateComposerDraft(state, draft));
    sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);
  });

  ui.composerInput.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || (!event.ctrlKey && !event.metaKey)) {
      return;
    }

    event.preventDefault();
    if (!ui.sendButton.disabled) {
      ui.composer.requestSubmit();
    }
  });
}

async function startApp() {
  const runtimeConfig = parseRuntimeConfig();
  const api = createApiClient(runtimeConfig);
  const ui = bindUi(document);
  let currentState = createInitialState(runtimeConfig);
  let activeStream = null;
  let resetFocusReturn = null;
  let drawerFocusReturn = null;
  let resizeFrame = null;
  const toastTimers = new Map();

  const setState = (updater) => {
    currentState = updater(currentState);
    renderApp(currentState, ui);
    sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);
    syncToastTimers();
    return currentState;
  };
  const getState = () => currentState;

  const closeActiveStream = () => {
    activeStream?.close();
    activeStream = null;
  };

  const syncToastTimers = () => {
    const activeToastIds = new Set(currentState.toasts.map((toast) => toast.id));

    for (const toast of currentState.toasts) {
      if (toastTimers.has(toast.id)) {
        continue;
      }

      const timeoutId = window.setTimeout(() => {
        toastTimers.delete(toast.id);
        setState((state) => dismissToast(state, toast.id));
      }, 4800);
      toastTimers.set(toast.id, timeoutId);
    }

    for (const [toastId, timeoutId] of toastTimers.entries()) {
      if (activeToastIds.has(toastId)) {
        continue;
      }

      window.clearTimeout(timeoutId);
      toastTimers.delete(toastId);
    }
  };

  const queueToast = (tone, message, announcement = message) => {
    setState((state) => enqueueToast(state, message, tone));
    if (announcement) {
      announce(ui, announcement);
    }
  };

  const focusComposer = () => {
    window.requestAnimationFrame(() => {
      ui.composerInput.focus();
      sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);
    });
  };

  const syncResponsiveUi = () => {
    if (resizeFrame !== null) {
      return;
    }

    resizeFrame = window.requestAnimationFrame(() => {
      resizeFrame = null;
      renderApp(currentState, ui);
      sizeComposer(ui.composerInput, runtimeConfig.ux.max_composer_rows);
    });
  };

  const closeResetFlow = (options = {}) => {
    const { restoreFocus = true } = options;
    const target = resetFocusReturn;
    resetFocusReturn = null;
    setState((state) => closeResetModal(state));

    if (restoreFocus) {
      focusElement(target && document.contains(target) ? target : ui.openResetButton);
    }
  };

  const closeDiagnosticsFlow = (options = {}) => {
    const { restoreFocus = true } = options;
    const target = drawerFocusReturn;
    drawerFocusReturn = null;
    setState((state) => closeDiagnosticsDrawer(state));

    if (restoreFocus) {
      focusElement(target && document.contains(target) ? target : ui.openDiagnosticsButton);
    }
  };

  const startAcceptedTurn = (requestId) => {
    closeActiveStream();
    activeStream = openRequestStream({
      url: api.getChatStreamUrl(requestId),
      connectTimeoutSeconds: runtimeConfig.stream.connect_timeout_seconds,
      onConnected(payload) {
        setState((state) => markStreamConnected(state, payload));
        announce(ui, "Request stream connected.");
      },
      onToken(payload) {
        setState((state) => appendStreamToken(state, payload));
      },
      onToolStatus(payload) {
        setState((state) => recordToolStatus(state, payload));
      },
      onComplete() {
        activeStream = null;
        void reconcileAfterTurn(api, ui, runtimeConfig, setState, {
          announcement: "Assistant response committed.",
        });
      },
      onServerError(payload) {
        activeStream = null;
        void reconcileAfterTurn(api, ui, runtimeConfig, setState, {
          errorMessage: payload?.detail || "The active turn ended with an error.",
        });
        queueToast("warning", payload?.detail || "The active turn ended with an error.");
      },
      onTransportError(error) {
        activeStream = null;
        console.error("Request stream failed.", error);
        void reconcileAfterTurn(api, ui, runtimeConfig, setState, {
          errorMessage:
            error instanceof Error
              ? error.message
              : "The request-scoped stream disconnected before completion.",
        });
        queueToast(
          "warning",
          error instanceof Error
            ? error.message
            : "The request-scoped stream disconnected before completion.",
        );
      },
    });
  };

  ui.openResetButton.addEventListener("click", () => {
    resetFocusReturn = ui.openResetButton;
    setState((state) => openResetModal(state));
    announce(ui, "Reset confirmation opened.");
    focusElement(ui.resetConfirmButton);
  });

  for (const button of ui.closeResetButtons) {
    button.addEventListener("click", () => {
      closeResetFlow();
      announce(ui, "Reset confirmation closed.");
    });
  }

  ui.resetModal.addEventListener("click", (event) => {
    if (event.target !== ui.resetModal || getState().uiFlags.isResetting) {
      return;
    }

    closeResetFlow();
    announce(ui, "Reset confirmation closed.");
  });

  ui.resetConfirmButton.addEventListener("click", async () => {
    if (getState().uiFlags.isResetting) {
      return;
    }

    setState((state) => beginResetContext(state));
    announce(ui, "Requesting backend confirmation to clear the conversation.");

    try {
      await api.resetContext();
      closeActiveStream();
      setState((state) => completeResetContext(state));
      queueToast(
        "success",
        "Conversation cleared after backend confirmation.",
      );
      focusComposer();
      resetFocusReturn = null;
    } catch (error) {
      if (error?.statusCode === 409) {
        console.warn("Reset blocked while a turn is still active.", error);
      } else {
        console.error("Failed to reset conversation context.", error);
      }
      setState((state) => failResetContext(state, error));
      queueToast(
        error?.statusCode === 409 ? "warning" : "error",
        error?.statusCode === 409
          ? "Reset is blocked while the current turn is still active."
          : error instanceof Error
            ? error.message
            : "Could not clear conversation.",
      );
      focusElement(ui.resetConfirmButton);
    }
  });

  ui.openDiagnosticsButton.addEventListener("click", () => {
    if (getState().uiFlags.isDiagnosticsDrawerOpen) {
      closeDiagnosticsFlow();
      announce(ui, "Diagnostics drawer closed.");
      return;
    }

    drawerFocusReturn = ui.openDiagnosticsButton;
    setState((state) => openDiagnosticsDrawer(state));
    announce(ui, "Diagnostics drawer opened.");
    focusElement(ui.closeDiagnosticsButton);
  });

  ui.closeDiagnosticsButton.addEventListener("click", () => {
    closeDiagnosticsFlow();
    announce(ui, "Diagnostics drawer closed.");
  });

  ui.diagnosticsBackdrop.addEventListener("click", () => {
    closeDiagnosticsFlow();
    announce(ui, "Diagnostics drawer closed.");
  });

  ui.toastRegion.addEventListener("click", (event) => {
    const button = event.target.closest("[data-dismiss-toast]");
    if (!button) {
      return;
    }

    const toastId = Number.parseInt(button.dataset.dismissToast || "", 10);
    if (!Number.isFinite(toastId)) {
      return;
    }

    if (toastTimers.has(toastId)) {
      window.clearTimeout(toastTimers.get(toastId));
      toastTimers.delete(toastId);
    }

    setState((state) => dismissToast(state, toastId));
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (getState().uiFlags.isResetModalOpen && !getState().uiFlags.isResetting) {
        event.preventDefault();
        closeResetFlow();
        announce(ui, "Reset confirmation closed.");
        return;
      }

      if (getState().uiFlags.isDiagnosticsDrawerOpen) {
        event.preventDefault();
        closeDiagnosticsFlow();
        announce(ui, "Diagnostics drawer closed.");
      }
      return;
    }

    if (event.key === "Tab") {
      if (getState().uiFlags.isResetModalOpen) {
        trapFocus(event, ui.resetModal);
        return;
      }

      if (getState().uiFlags.isDiagnosticsDrawerOpen && isCompactLayout()) {
        trapFocus(event, ui.sideRail);
      }
    }
  });

  window.addEventListener("resize", syncResponsiveUi);

  renderApp(currentState, ui);
  registerComposer(ui, runtimeConfig, api, getState, setState, startAcceptedTurn);

  await runBootstrap(api, getState, setState);
  announce(ui, startupAnnouncement(currentState));
}

startApp().catch((error) => {
  console.error("Frontend startup failed.", error);
});