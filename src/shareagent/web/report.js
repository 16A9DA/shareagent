export const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function duration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`;
}

export function figures(state, changes, now) {
  const people = state.members.filter((m) => m.admitted !== false).length;
  const added = changes.reduce((n, c) => n + (c.added || 0), 0);
  const removed = changes.reduce((n, c) => n + (c.removed || 0), 0);
  return {
    people, added, removed,
    elapsed: state.startedAt ? now / 1000 - state.startedAt : 0,
    working: state.workSeconds,
  };
}

export const clockOf = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

export function markdown(state, changes, now) {
  const f = figures(state, changes, now);
  const host = (state.members.find((m) => m.id === "owner") || {}).name || "Host";
  const lines = [
    "# Session summary", "",
    `- Host: ${host}`, `- Length: ${duration(f.elapsed)}`, `- Agent working time: ${duration(f.working)}`,
    `- People: ${f.people}`, `- Prompts sent: ${state.sent.length}`, `- Files changed: ${changes.length} (+${f.added} -${f.removed})`,
    "", "## What was asked", "",
    ...(state.sent.length ? state.sent.map((p) => `- ${clockOf(p.ts)} ${p.author}: ${p.text.replace(/\s+/g, " ")}`) : ["Nothing was sent to the agent."]),
    "", "## What changed", "",
    ...(changes.length ? changes.map((c) => `- ${c.status} \`${c.path}\`${c.added || c.removed ? ` (+${c.added || 0} -${c.removed || 0})` : ""}`) : ["No files changed."]),
    "",
  ];
  return lines.join("\n");
}
