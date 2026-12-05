const NO_RETRY = new Set([4401, 4403, 4410]);
const MAX_BACKOFF_MS = 10000;

// Opens a guest socket and keeps it open. Every reconnect asks for events
// after the last seq already handled, and frames at or below it are dropped,
// so a flaky link never repeats or skips output.
export function connect({ buildUrl, onFrame, onStatus }) {
  let lastSeq = 0;
  let attempt = 0;
  let ws = null;

  function open() {
    ws = new WebSocket(buildUrl(lastSeq));
    ws.onopen = () => {
      attempt = 0;
      onStatus("online");
    };
    ws.onmessage = (e) => {
      const frame = JSON.parse(e.data);
      if (frame.kind === "event") {
        if (frame.seq <= lastSeq) return;
        lastSeq = frame.seq;
      }
      onFrame(frame);
    };
    ws.onclose = (e) => {
      if (NO_RETRY.has(e.code)) {
        onStatus(e.code === 4410 ? "ended" : "refused");
        return;
      }
      onStatus("reconnecting");
      setTimeout(open, Math.min(1000 * 2 ** attempt++, MAX_BACKOFF_MS));
    };
  }

  open();
  return {
    send(message) {
      if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(message));
    },
  };
}
