import { clear, clock, el } from "/static/dom.js";

// In-progress edits survive re-renders caused by incoming frames.
const drafts = new Map();
const open = new Set();

function draftOf(item) {
  if (!drafts.has(item.id)) drafts.set(item.id, { text: item.text, mode: item.mode, reason: "" });
  return drafts.get(item.id);
}

function modeSelect(value, onchange) {
  const select = el("select", { onchange: (e) => onchange(e.target.value) },
    el("option", { value: "idle" }, "when idle"), el("option", { value: "now" }, "send now"));
  select.value = value;
  return select;
}

function editor(item, send, rerender) {
  const d = draftOf(item);
  const area = el("textarea", { maxlength: 500, oninput: (e) => (d.text = e.target.value) });
  area.value = d.text;
  const reason = el("input", { placeholder: "reason (optional)", maxlength: 200,
    oninput: (e) => (d.reason = e.target.value) });
  reason.value = d.reason;
  const accept = () => send({ op: "queue_decide", item_id: item.id, decision: "accept", text: d.text, mode: d.mode });
  return el("div", { class: "edit" }, area, modeSelect(d.mode, (v) => (d.mode = v)),
    el("button", { class: "primary", onclick: accept }, "Accept edited"), reason,
    el("button", { onclick: () => send({ op: "queue_decide", item_id: item.id, decision: "reject", reason: d.reason || null }) }, "Reject"),
    el("button", { onclick: () => { open.delete(item.id); rerender(); } }, "Close"));
}

function driverButtons(item, send, rerender) {
  const move = (delta) => send({ op: "queue_reorder", item_id: item.id, position: Math.max(0, item.index + delta) });
  return el("div", { class: "row" },
    el("button", { class: "primary", onclick: () => send({ op: "queue_decide", item_id: item.id, decision: "accept" }) }, "Accept"),
    el("button", { onclick: () => send({ op: "queue_decide", item_id: item.id, decision: "reject" }) }, "Reject"),
    el("button", { onclick: () => { open.add(item.id); rerender(); } }, "Edit"),
    el("button", { onclick: () => move(-1) }, "Up"), el("button", { onclick: () => move(1) }, "Down"));
}

function itemView(item, ctx, rerender) {
  const node = el("li", { class: "item" },
    el("div", { class: "row" }, el("span", { class: "author" }, item.author), el("time", {}, clock(item.ts)),
      el("span", { class: `pill ${item.status}` }, item.status)),
    el("div", { class: "msg" }, item.text),
    item.status === "rejected" && item.reason ? el("div", { class: "reason" }, `Reason: ${item.reason}`) : null,
    el("span", { class: "mode" }, item.mode === "now" ? "send now" : "send when idle"));
  if (item.status !== "pending") return node;
  if (ctx.isDriver) node.append(open.has(item.id) ? editor(item, ctx.send, rerender) : driverButtons(item, ctx.send, rerender));
  if (item.authorId === ctx.myId) {
    node.append(el("button", { onclick: () => ctx.send({ op: "queue_withdraw", item_id: item.id }) }, "Withdraw"));
  }
  return node;
}

function section(title, items, ctx, rerender) {
  if (!items.length) return null;
  return el("section", {}, el("h4", {}, title), el("ol", {}, items.map((i) => itemView(i, ctx, rerender))));
}

export function renderQueue(list, queue, ctx) {
  const rerender = () => renderQueue(list, queue, ctx);
  const pending = queue.filter((i) => i.status === "pending");
  pending.forEach((item, index) => (item.index = index));
  const accepted = queue.filter((i) => i.status === "accepted").sort((a, b) => a.acceptSeq - b.acceptSeq);
  const done = queue.filter((i) => !["pending", "accepted"].includes(i.status)).reverse();
  clear(list).append(
    section("Pending", pending, ctx, rerender), section("Send list", accepted, ctx, rerender),
    section("History", done, ctx, rerender));
  if (!queue.length) {
    list.append(el("p", { class: "empty" },
      ctx.canQueue ? "No prompts yet. Suggest one below." : "No prompts yet. Ask the owner for suggest access to propose one."));
  }
  return pending.length;
}
