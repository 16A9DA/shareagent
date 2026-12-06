// Client state folded from the server's frames. Events rebuild the chat on
// replay; "state" frames replace the roster and "queue" frames replace the
// prompt list wholesale (the server only sends those to people who may see it).
export function createState() {
  return {
    members: [], hostOnline: false, chat: [], queue: [], sent: [], startedAt: 0, workSeconds: 0, lastOutputTs: 0,
  };
}

function pushLine(state, kind, ts, text, author = "", authorId = "") {
  state.chat.push({ kind, ts, text: text ?? "", author: author ?? "", authorId: authorId ?? "" });
}

const WORK_GAP_SECONDS = 3;

const FOLDERS = {
  prompt_sent: (s, e) => s.sent.push({ author: e.data.author ?? "", text: e.data.text ?? "", ts: e.ts }),
  chat: (s, e) => pushLine(s, "chat", e.ts, e.data.text, e.data.author, e.data.author_id),
  system: (s, e) => pushLine(s, "system", e.ts, e.data.text),
  presence: (s, e) => pushLine(s, "system", e.ts, `${e.data.name} ${e.data.online ? "joined" : "left"}`),
  role_change: (s, e) =>
    pushLine(s, "system", e.ts, `${e.data.name} is now ${e.data.role === "cowrite" ? "a co-writer" : "a viewer"}`),
};

// Returns true when the frame changed something worth re-rendering.
export function applyFrame(state, frame) {
  if (frame.kind === "state") {
    Object.assign(state, {
      members: frame.members || [], hostOnline: frame.host_online, startedAt: frame.started_at || state.startedAt,
    });
    return true;
  }
  if (frame.kind === "queue") {
    state.queue = frame.items.map((i) => ({
      id: i.id, authorId: i.author_id ?? "", author: i.author ?? "", text: i.text ?? "", mode: i.mode, status: i.status, ts: i.ts,
    }));
    return true;
  }
  if (frame.kind === "event" && frame.type === "output") {
    if (state.lastOutputTs) state.workSeconds += Math.min(frame.ts - state.lastOutputTs, WORK_GAP_SECONDS);
    state.lastOutputTs = frame.ts;
    return false;
  }
  const fold = frame.kind === "event" ? FOLDERS[frame.type] : null;
  if (!fold) return false;
  fold(state, frame);
  return true;
}
