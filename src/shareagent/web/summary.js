import { el, fill } from "/static/dom.js";
import { duration, figures, markdown, plural, clockOf } from "/static/report.js";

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
