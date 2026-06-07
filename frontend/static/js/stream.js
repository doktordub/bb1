function normalizeTimeoutSeconds(timeoutSeconds) {
  const parsed = Number(timeoutSeconds);
  if (!Number.isFinite(parsed) || parsed <= 0) {
    return 10;
  }
  return parsed;
}

function parseEventPayload(event, eventName) {
  if (typeof event.data !== "string" || event.data.length === 0) {
    throw new Error(`Stream event '${eventName}' did not include JSON data.`);
  }

  try {
    return JSON.parse(event.data);
  } catch (error) {
    throw new Error(`Could not parse stream event '${eventName}'.`, { cause: error });
  }
}

export function openRequestStream({
  url,
  connectTimeoutSeconds,
  onConnected,
  onToken,
  onToolStatus,
  onComplete,
  onServerError,
  onTransportError,
}) {
  if (!("EventSource" in window)) {
    onTransportError?.(new Error("This browser does not support request-scoped streaming."));
    return {
      close() {},
    };
  }

  const source = new window.EventSource(url);
  const timeoutSeconds = normalizeTimeoutSeconds(connectTimeoutSeconds);
  let connected = false;
  let settled = false;

  const close = () => {
    if (settled) {
      return;
    }

    settled = true;
    window.clearTimeout(connectTimer);
    source.close();
  };

  const settle = (handler, value) => {
    if (settled) {
      return;
    }

    settled = true;
    window.clearTimeout(connectTimer);
    source.close();
    handler?.(value);
  };

  const dispatchPayload = (event, eventName, handler) => {
    if (settled) {
      return;
    }

    try {
      const payload = parseEventPayload(event, eventName);
      if (eventName === "connected") {
        connected = true;
      }
      handler?.(payload);
    } catch (error) {
      settle(onTransportError, error);
    }
  };

  source.addEventListener("connected", (event) => {
    dispatchPayload(event, "connected", onConnected);
  });

  source.addEventListener("token", (event) => {
    dispatchPayload(event, "token", onToken);
  });

  source.addEventListener("tool_status", (event) => {
    dispatchPayload(event, "tool_status", onToolStatus);
  });

  source.addEventListener("complete", (event) => {
    try {
      const payload = parseEventPayload(event, "complete");
      settle(onComplete, payload);
    } catch (error) {
      settle(onTransportError, error);
    }
  });

  source.addEventListener("error", (event) => {
    if (settled) {
      return;
    }

    if (typeof event.data === "string" && event.data.length > 0) {
      try {
        const payload = parseEventPayload(event, "error");
        settle(onServerError, payload);
      } catch (error) {
        settle(onTransportError, error);
      }
      return;
    }

    const detail = connected
      ? "The request-scoped stream disconnected before the turn completed."
      : "Could not open the accepted request stream.";
    settle(onTransportError, new Error(detail));
  });

  const connectTimer = window.setTimeout(() => {
    if (connected || settled) {
      return;
    }

    settle(
      onTransportError,
      new Error(`Stream connection timed out after ${timeoutSeconds} seconds.`),
    );
  }, timeoutSeconds * 1000);

  return {
    close,
  };
}