import { el, fill } from "/static/dom.js";

const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export function duration(seconds) {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m}m` : `${Math.floor(m / 60)}h ${m % 60}m`;
}

function figures(state, changes, now) {
  const people = state.members.filter((m) => m.admitted !== false).length;
  const added = changes.reduce((n, c) => n + (c.added || 0), 0);
  const removed = changes.reduce((n, c) => n + (c.removed || 0), 0);
  return {
    people, added, removed,
    elapsed: state.startedAt ? now / 1000 - state.startedAt : 0,
    working: state.workSeconds,
  };
}

const clockOf = (ts) => new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });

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

function stat(value, label) {
  return el("div", { class: "stat" }, el("strong", {}, value), el("span", {}, label));
}

export function renderSummary(root, state, changes, ctx) {
  const now = Date.now();
  const f = figures(state, changes, now);
  const actions = el("div", { class: "actions start" },
    el("button", { onclick: () => ctx.copy(markdown(state, changes, Date.now())) }, "Copy as Markdown"),
    ctx.isOwner ? el("button", { class: "primary", onclick: () => ctx.save(markdown(state, changes, Date.now())) }, "Save to project") : null);
  fill(root,
    el("div", { class: "stats" }, stat(duration(f.elapsed), "Length"), stat(duration(f.working), "Agent working"),
      stat(String(f.people), f.people === 1 ? "Person" : "People"), stat(String(state.sent.length), state.sent.length === 1 ? "Prompt sent" : "Prompts sent")),
    el("h4", {}, "What was asked"),
    state.sent.length
      ? el("ol", { class: "timeline" }, state.sent.map((p) => el("li", {},
          el("div", { class: "who" }, el("strong", {}, p.author), el("time", {}, clockOf(p.ts))), el("p", {}, p.text))))
      : el("p", { class: "empty" }, "Nothing has been sent to the agent yet."),
    el("h4", {}, "What changed"),
    changes.length
      ? el("ul", { class: "changed" },
          el("li", { class: "total" }, `${plural(changes.length, "file")} `, el("span", { class: "plus" }, `+${f.added}`), " ", el("span", { class: "minus" }, `-${f.removed}`)),
          changes.map((c) => el("li", {}, el("button", { class: "row", onclick: () => ctx.open(c.path) },
            el("span", { class: `st st-${c.status}` }, c.status), el("span", { class: "name" }, c.path),
            c.added || c.removed ? el("span", { class: "counts" }, el("span", { class: "plus" }, `+${c.added || 0}`), " ", el("span", { class: "minus" }, `-${c.removed || 0}`)) : null))))
      : el("p", { class: "empty" }, "No files have changed yet."),
    actions);
}
