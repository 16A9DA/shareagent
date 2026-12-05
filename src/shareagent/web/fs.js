const TIMEOUT_MS = 15000;

// Sends file requests over the shared socket and resolves each one when the
// reply with the same request number arrives.
export function createFs(send) {
  let next = 1;
  const pending = new Map();
  return {
    request(action, path = null) {
      const req = next++;
      return new Promise((resolve, reject) => {
        pending.set(req, { resolve, reject });
        setTimeout(() => pending.delete(req) && reject(new Error("request timed out")), TIMEOUT_MS);
        send({ op: "fs", req, action, path });
      });
    },
    handle(frame) {
      const waiter = pending.get(frame.req);
      if (!waiter) return;
      pending.delete(frame.req);
      if (frame.ok) waiter.resolve(frame.data);
      else waiter.reject(new Error(frame.error));
    },
  };
}
