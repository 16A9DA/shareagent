// Client state folded from the server's frames. Events rebuild chat and queue
// on replay; "state" frames replace the transient fields wholesale.
export function createState() {
  return { members: [], driver: "owner", paused: false, hostOnline: false, chat: [], queue: [] };
}

const nameOf = (state, id) => (state.members.find((m) => m.id === id) || {}).name || id;

function pushLine(state, kind, ts, text, author = "") {
  state.chat.push({ kind, ts, text, author });
}

function foldQueueDecision(state, seq, d) {
  const item = state.queue.find((i) => i.id === d.item_id);
  if (!item) return;
  if (d.action === "accept") {
    Object.assign(item, { status: "accepted", text: d.text, mode: d.mode, acceptSeq: seq });
  } else if (d.action === "reject") {
    Object.assign(item, { status: "rejected", reason: d.reason || "" });
  } else if (d.action === "withdraw") {
    item.status = "withdrawn";
  } else if (d.action === "reorder") {
    const rest = state.queue.filter((i) => i.status === "pending" && i !== item);
    rest.splice(Math.min(d.position, rest.length), 0, item);
    state.queue = [...state.queue.filter((i) => i.status !== "pending"), ...rest];
  }
}

const FOLDERS = {
  chat: (s, e) => pushLine(s, "chat", e.ts, e.data.text, e.data.author),
  system: (s, e) => pushLine(s, "system", e.ts, e.data.text),
  presence: (s, e) =>
    pushLine(s, "system", e.ts, `${e.data.name} ${e.data.online ? "joined" : "left"}`),
  role_change: (s, e) =>
    pushLine(s, "system", e.ts, `${e.data.name} is now ${e.data.role}${e.data.auto_accept ? " (auto-accept)" : ""}`),
  driver_change: (s, e) => pushLine(s, "system", e.ts, `${e.data.to_name} is now driving`),
  queue_submitted: (s, e) =>
    s.queue.push({
      id: e.data.item_id, authorId: e.data.author_id, author: e.data.author,
      text: e.data.text, mode: e.data.mode, status: "pending", reason: "", ts: e.ts,
    }),
  queue_decision: (s, e) => foldQueueDecision(s, e.seq, e.data),
  queue_sent: (s, e) => {
    const item = s.queue.find((i) => i.id === e.data.item_id);
    if (item) item.status = "sent";
  },
};

// Returns true when the frame changed something worth re-rendering.
export function applyFrame(state, frame) {
  if (frame.kind === "state") {
    Object.assign(state, {
      members: frame.members || [], driver: frame.driver || "owner",
      paused: !!frame.paused, hostOnline: frame.host_online,
    });
    return true;
  }
  const fold = frame.kind === "event" ? FOLDERS[frame.type] : null;
  if (!fold) return false;
  fold(state, frame);
  return true;
}

export { nameOf };
