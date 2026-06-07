let nextToastId = 0;

function mergeState(state, patch) {
  const nextState = {
    ...state,
    ...patch,
  };

  if (patch.uiFlags) {
    nextState.uiFlags = {
      ...state.uiFlags,
      ...patch.uiFlags,
    };
  }

  if (patch.diagnostics) {
    nextState.diagnostics = {
      ...state.diagnostics,
      ...patch.diagnostics,
    };
  }

  return nextState;
}

function errorStatusCode(error) {
  return typeof error?.statusCode === "number" ? error.statusCode : null;
}

function errorMessage(error, fallback, statusMessages = {}) {
  const statusCode = errorStatusCode(error);
  if (statusCode && statusMessages[statusCode]) {
    return statusMessages[statusCode];
  }

  if (typeof error === "string" && error.trim()) {
    return error;
  }

  if (error instanceof Error && error.message) {
    return error.message;
  }

  return fallback;
}

function resetActiveTurnFields() {
  return {
    activeRequestId: null,
    activeRequestAcceptedAt: null,
    pendingUserMessage: null,
    turnPhase: "idle",
    streamText: "",
    toolActivity: [],
  };
}

export function createInitialState(runtimeConfig) {
  return {
    runtimeConfig,
    status: null,
    messages: [],
    ...resetActiveTurnFields(),
    capabilities: [],
    composerDraft: "",
    toasts: [],
    uiFlags: {
      hasStartupSync: false,
      isBootstrapping: false,
      isBlocked: false,
      isStatusLoading: false,
      isContextLoading: false,
      isCapabilitiesLoading: Boolean(runtimeConfig.ux.enable_capability_panel),
      isCapabilityPanelEnabled: Boolean(runtimeConfig.ux.enable_capability_panel),
      isSubmittingChat: false,
      isResetModalOpen: false,
      isResetting: false,
      isDiagnosticsDrawerOpen: false,
    },
    diagnostics: {
      statusError: null,
      contextError: null,
      capabilitiesError: null,
      capabilitiesUpdatedAt: null,
      chatError: null,
      chatErrorCode: null,
      streamError: null,
      resetError: null,
      resetErrorCode: null,
    },
  };
}

export function beginBootstrap(state) {
  return mergeState(state, {
    uiFlags: {
      hasStartupSync: false,
      isBootstrapping: true,
      isStatusLoading: true,
      isContextLoading: true,
      isCapabilitiesLoading: state.uiFlags.isCapabilityPanelEnabled,
      isSubmittingChat: false,
    },
  });
}

export function applyStatus(state, status) {
  return mergeState(state, {
    status,
    uiFlags: {
      isStatusLoading: false,
      isBlocked: status?.status === "not_ready",
    },
    diagnostics: {
      statusError: null,
    },
  });
}

export function applyStatusError(state, error) {
  return mergeState(state, {
    status: null,
    uiFlags: {
      isStatusLoading: false,
      isBlocked: true,
    },
    diagnostics: {
      statusError: errorMessage(error, "Could not load backend readiness."),
    },
  });
}

export function applyContext(state, payload) {
  return mergeState(state, {
    messages: Array.isArray(payload?.messages) ? payload.messages : [],
    pendingUserMessage: null,
    uiFlags: {
      isContextLoading: false,
    },
    diagnostics: {
      contextError: null,
    },
  });
}

export function applyContextError(state, error) {
  return mergeState(state, {
    uiFlags: {
      isContextLoading: false,
    },
    diagnostics: {
      contextError: errorMessage(error, "Could not load committed conversation state."),
    },
  });
}

export function applyCapabilities(state, payload) {
  return mergeState(state, {
    capabilities: Array.isArray(payload?.capabilities) ? payload.capabilities : [],
    uiFlags: {
      isCapabilitiesLoading: false,
    },
    diagnostics: {
      capabilitiesError: null,
      capabilitiesUpdatedAt: payload?.updated_at ?? null,
    },
  });
}

export function applyCapabilitiesError(state, error) {
  return mergeState(state, {
    capabilities: [],
    uiFlags: {
      isCapabilitiesLoading: false,
    },
    diagnostics: {
      capabilitiesError: errorMessage(error, "Could not load MCP capability data."),
      capabilitiesUpdatedAt: null,
    },
  });
}

export function completeBootstrap(state) {
  return mergeState(state, {
    uiFlags: {
      hasStartupSync: true,
      isBootstrapping: false,
      isStatusLoading: false,
      isContextLoading: false,
      isCapabilitiesLoading: false,
    },
  });
}

export function updateComposerDraft(state, composerDraft) {
  return mergeState(state, {
    composerDraft,
  });
}

export function openResetModal(state) {
  return mergeState(state, {
    uiFlags: {
      isResetModalOpen: true,
    },
    diagnostics: {
      resetError: null,
      resetErrorCode: null,
    },
  });
}

export function closeResetModal(state) {
  if (state.uiFlags.isResetting) {
    return state;
  }

  return mergeState(state, {
    uiFlags: {
      isResetModalOpen: false,
    },
    diagnostics: {
      resetError: null,
      resetErrorCode: null,
    },
  });
}

export function beginResetContext(state) {
  if (state.uiFlags.isResetting) {
    return state;
  }

  return mergeState(state, {
    uiFlags: {
      isResetting: true,
    },
    diagnostics: {
      resetError: null,
      resetErrorCode: null,
    },
  });
}

export function completeResetContext(state) {
  return mergeState(state, {
    messages: [],
    ...resetActiveTurnFields(),
    uiFlags: {
      isResetModalOpen: false,
      isResetting: false,
      isSubmittingChat: false,
      isContextLoading: false,
    },
    diagnostics: {
      contextError: null,
      chatError: null,
      chatErrorCode: null,
      streamError: null,
      resetError: null,
      resetErrorCode: null,
    },
  });
}

export function failResetContext(state, error) {
  const resetErrorCode = errorStatusCode(error);
  return mergeState(state, {
    uiFlags: {
      isResetting: false,
    },
    diagnostics: {
      resetError: errorMessage(
        error,
        "Could not clear conversation.",
        {
          409: "Reset is blocked while the current turn is still active. Wait for the response to finish, then try again.",
        },
      ),
      resetErrorCode,
    },
  });
}

export function openDiagnosticsDrawer(state) {
  return mergeState(state, {
    uiFlags: {
      isDiagnosticsDrawerOpen: true,
    },
  });
}

export function closeDiagnosticsDrawer(state) {
  return mergeState(state, {
    uiFlags: {
      isDiagnosticsDrawerOpen: false,
    },
  });
}

export function beginChatSubmission(state) {
  if (state.uiFlags.isSubmittingChat || state.activeRequestId) {
    return state;
  }

  return mergeState(state, {
    uiFlags: {
      isSubmittingChat: true,
    },
    diagnostics: {
      chatError: null,
      chatErrorCode: null,
      streamError: null,
    },
  });
}

export function failChatSubmission(state, error) {
  const chatErrorCode = errorStatusCode(error);
  return mergeState(state, {
    uiFlags: {
      isSubmittingChat: false,
    },
    diagnostics: {
      chatError: errorMessage(
        error,
        "Could not send message.",
        {
          409: "Another turn is already active. Wait for the current response to finish before sending a new message.",
        },
      ),
      chatErrorCode,
    },
  });
}

export function acceptChatSubmission(state, payload, submittedDraft) {
  const normalizedSubmittedDraft = submittedDraft.trim();
  const nextComposerDraft =
    state.composerDraft.trim() === normalizedSubmittedDraft ? "" : state.composerDraft;

  return mergeState(state, {
    activeRequestId: payload?.request_id ?? null,
    activeRequestAcceptedAt: payload?.accepted_at ?? null,
    pendingUserMessage: normalizedSubmittedDraft,
    turnPhase: "connecting",
    streamText: "",
    toolActivity: [],
    composerDraft: nextComposerDraft,
    uiFlags: {
      isSubmittingChat: false,
    },
    diagnostics: {
      chatError: null,
      chatErrorCode: null,
      streamError: null,
    },
  });
}

export function markStreamConnected(state, payload) {
  if (payload?.request_id !== state.activeRequestId) {
    return state;
  }

  return mergeState(state, {
    turnPhase: "streaming",
    diagnostics: {
      streamError: null,
    },
  });
}

export function appendStreamToken(state, payload) {
  if (payload?.request_id !== state.activeRequestId) {
    return state;
  }

  return mergeState(state, {
    turnPhase: "streaming",
    streamText: `${state.streamText}${payload?.text ?? ""}`,
  });
}

export function recordToolStatus(state, payload) {
  if (payload?.request_id !== state.activeRequestId) {
    return state;
  }

  return mergeState(state, {
    toolActivity: [
      ...state.toolActivity,
      {
        toolName: payload?.tool_name ?? "unknown",
        phase: payload?.phase ?? "started",
        timestamp: payload?.timestamp ?? null,
      },
    ].slice(-4),
  });
}

export function beginTurnReconciliation(state) {
  if (!state.activeRequestId) {
    return state;
  }

  return mergeState(state, {
    turnPhase: "refreshing",
    uiFlags: {
      isContextLoading: true,
    },
  });
}

export function completeActiveTurn(state) {
  return mergeState(state, {
    ...resetActiveTurnFields(),
    uiFlags: {
      isSubmittingChat: false,
      isContextLoading: false,
    },
    diagnostics: {
      chatError: null,
      chatErrorCode: null,
      streamError: null,
    },
  });
}

export function failActiveTurn(state, error) {
  return mergeState(state, {
    ...resetActiveTurnFields(),
    uiFlags: {
      isSubmittingChat: false,
      isContextLoading: false,
    },
    diagnostics: {
      chatError: null,
      chatErrorCode: null,
      streamError: errorMessage(
        error,
        "The active turn ended before the backend could restore committed conversation state.",
      ),
    },
  });
}

export function enqueueToast(state, message, tone = "info") {
  const normalizedMessage = typeof message === "string" ? message.trim() : "";
  if (!normalizedMessage) {
    return state;
  }

  const lastToast = state.toasts[state.toasts.length - 1];
  if (lastToast && lastToast.message === normalizedMessage && lastToast.tone === tone) {
    return state;
  }

  return mergeState(state, {
    toasts: [
      ...state.toasts,
      {
        id: ++nextToastId,
        tone,
        message: normalizedMessage,
      },
    ].slice(-3),
  });
}

export function dismissToast(state, toastId) {
  return mergeState(state, {
    toasts: state.toasts.filter((toast) => toast.id !== toastId),
  });
}