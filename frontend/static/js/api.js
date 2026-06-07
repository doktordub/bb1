class ApiError extends Error {
  constructor(message, options = {}) {
    super(message, { cause: options.cause });
    this.name = "ApiError";
    this.statusCode = options.statusCode ?? null;
    this.details = options.details ?? null;
  }
}

function normalizeTimeoutSeconds(requestTimeoutSeconds) {
  const parsed = Number(requestTimeoutSeconds);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return 15;
  }
  return parsed;
}

async function parseJsonResponse(response) {
  const text = await response.text();
  if (!text) {
    return null;
  }

  try {
    return JSON.parse(text);
  } catch (error) {
    throw new ApiError(`Received invalid JSON from ${response.url}.`, {
      cause: error,
      statusCode: response.status,
      details: text,
    });
  }
}

function buildAbortSignal(timeoutMs) {
  const controller = new AbortController();
  const timeoutId = window.setTimeout(() => controller.abort(), timeoutMs);

  return {
    signal: controller.signal,
    cleanup() {
      window.clearTimeout(timeoutId);
    },
  };
}

function createRequestError(path, error, timeoutSeconds) {
  if (error instanceof ApiError) {
    return error;
  }

  if (error instanceof DOMException && error.name === "AbortError") {
    return new ApiError(`Request to ${path} timed out after ${timeoutSeconds} seconds.`);
  }

  return new ApiError(`Could not reach ${path}.`, { cause: error });
}

async function requestJson(baseUrl, timeoutSeconds, path, options = {}) {
  const { method = "GET", body } = options;
  const url = `${baseUrl.replace(/\/+$/, "")}/${path.replace(/^\/+/, "")}`;
  const normalizedTimeout = normalizeTimeoutSeconds(timeoutSeconds);
  const { signal, cleanup } = buildAbortSignal(normalizedTimeout * 1000);

  try {
    const response = await window.fetch(url, {
      method,
      headers: {
        Accept: "application/json",
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body: body ? JSON.stringify(body) : undefined,
      signal,
    });
    const payload = await parseJsonResponse(response);

    if (!response.ok) {
      const detail =
        typeof payload?.detail === "string"
          ? payload.detail
          : `${method} ${path} failed with ${response.status}.`;
      throw new ApiError(detail, {
        statusCode: response.status,
        details: payload,
      });
    }

    return payload;
  } catch (error) {
    throw createRequestError(path, error, normalizedTimeout);
  } finally {
    cleanup();
  }
}

export { ApiError };

export function createApiClient(runtimeConfig) {
  const baseUrl = runtimeConfig.backend.api_base_url || runtimeConfig.backend.base_url;
  const timeoutSeconds = runtimeConfig.backend.request_timeout_seconds;

  return {
    getStatus() {
      return requestJson(baseUrl, timeoutSeconds, "/status");
    },
    getContext() {
      return requestJson(baseUrl, timeoutSeconds, "/context");
    },
    getCapabilities() {
      return requestJson(baseUrl, timeoutSeconds, "/mcp/capabilities");
    },
    startChat(message) {
      return requestJson(baseUrl, timeoutSeconds, "/chat", {
        method: "POST",
        body: { message },
      });
    },
    getChatStreamUrl(requestId) {
      const url = new URL(`${baseUrl.replace(/\/+$/, "")}/chat/stream`, window.location.origin);
      url.searchParams.set("request_id", requestId);
      return url.toString();
    },
    resetContext() {
      return requestJson(baseUrl, timeoutSeconds, "/context/reset", {
        method: "POST",
      });
    },
  };
}