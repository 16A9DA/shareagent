import { avatar, clear, clock, el } from "/static/dom.js";
import { icon } from "/static/icons.js";

// Edits in progress survive re-renders caused by incoming frames.
const drafts = new Map();

function editor(item, ctx, rerender) {
  const draft = drafts.get(item.id);
  const area = el("textarea", { maxlength: 500, rows: 3, "aria-label": "Edit prompt", oninput: (e) => (draft.text = e.target.value) });
  area.value = draft.text;
  const close = () => { drafts.delete(item.id); rerender(); };
  const accept = () => {
    ctx.send({ op: "queue_decide", item_id: item.id, decision: "accept", text: draft.text.trim() || item.text });
    drafts.delete(item.id);
  };
  return el("div", { class: "edit" }, area,
    el("div", { class: "actions" }, el("button", { class: "ghost", onclick: close }, "Cancel"),
      el("button", { class: "primary", onclick: accept }, "Accept edited")));
}

function actions(item, ctx) {
  if (ctx.isOwner) {
    return el("div", { class: "actions" },
      el("button", { class: "ghost", onclick: () => ctx.send({ op: "queue_decide", item_id: item.id, decision: "reject" }) }, "Reject"),
      el("button", { class: "primary", onclick: () => ctx.send({ op: "queue_decide", item_id: item.id, decision: "accept" }) }, "Accept"));
  }
  if (item.authorId === ctx.myId) {
    return el("div", { class: "actions" },
      el("button", { class: "ghost", onclick: () => ctx.send({ op: "queue_withdraw", item_id: item.id }) }, "Withdraw"));
  }
  return null;
}

function card(item, ctx, rerender) {
  const waiting = item.status === "pending";
  const editing = drafts.has(item.id);
  const edit = waiting && ctx.isOwner && !editing
    ? el("button", { class: "icon-btn", "aria-label": "Edit prompt", title: "Edit before accepting", onclick: () => {
        drafts.set(item.id, { text: item.text });
        rerender();
      } }, icon("pencil", { size: 14 }))
    : null;
  return el("li", { class: `card ${waiting ? "" : "queued"}` },
    el("div", { class: "who" }, avatar(item.authorId, item.author, 22), el("strong", {}, item.author),
      el("time", {}, clock(item.ts)), edit),
    editing ? editor(item, ctx, rerender) : el("p", { class: "text" }, item.text),
    el("div", { class: "meta" },
      el("span", { class: `pill ${item.status}` }, waiting ? "Waiting for you" : "Queued"),
      el("span", {}, item.mode === "now" ? "Sends right away" : "Sends when the agent is idle")),
    waiting && !editing ? actions(item, ctx) : null);
}

export function renderQueue(list, queue, ctx) {
  const rerender = () => renderQueue(list, queue, ctx);
  const pending = queue.filter((i) => i.status === "pending");
  const queued = queue.filter((i) => i.status === "accepted");
  clear(list).append(
    pending.length ? el("ol", {}, pending.map((i) => card(i, ctx, rerender))) : null,
    queued.length ? el("h4", {}, "Up next") : null,
    queued.length ? el("ol", {}, queued.map((i) => card(i, ctx, rerender))) : null,
  );
  if (!queue.length) {
    list.append(el("p", { class: "empty centered" },
      ctx.isOwner ? "Nothing waiting. Prompts from co-writers appear here." : "Nothing waiting. Add a prompt below."));
  }
  return pending.length;
}
