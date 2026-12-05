import { clear, el } from "/static/dom.js";

const ROLES = ["watch", "suggest", "cowrite"];
let armed = null;

// Destructive owner actions need a second click on the same button.
function confirmButton(label, key, action, rerender) {
  const isArmed = armed === key;
  return el("button", { class: isArmed ? "danger" : "", onclick: () => {
    if (isArmed) { armed = null; action(); } else { armed = key; rerender(); }
  } }, isArmed ? `Confirm: ${label}` : label);
}

export function renderOwner(list, members, send) {
  const rerender = () => renderOwner(list, members, send);
  const waiting = members.filter((m) => m.admitted === false);
  clear(list).append(
    ...waiting.map((m) =>
      el("li", { class: "row waiting" }, el("strong", {}, m.name), el("span", { class: "mode" }, "wants to join"),
        el("button", { onclick: () => send({ op: "admit", member_id: m.id }) }, "Admit"),
        el("button", { onclick: () => send({ op: "deny", member_id: m.id }) }, "Deny")),
    ),
    ...members.filter((m) => m.role !== "owner" && m.admitted !== false).map((m) => {
      const select = el("select", { onchange: (e) => send({ op: "set_role", member_id: m.id, role: e.target.value }) },
        ...ROLES.map((r) => el("option", { value: r }, r)));
      select.value = m.role;
      return el("li", { class: "row" }, el("span", {}, m.name), select,
        confirmButton("Kick", `kick:${m.id}`, () => send({ op: "kick", member_id: m.id }), rerender));
    }),
    el("li", { class: "row" },
      confirmButton("Revoke link", "revoke", () => send({ op: "revoke" }), rerender),
      confirmButton("End session", "end", () => send({ op: "end_session" }), rerender)),
  );
}

export function renderAutoAccept(box, members, send) {
  const cowriters = members.filter((m) => m.role === "cowrite");
  clear(box).append(
    ...cowriters.map((m) => {
      const input = el("input", { type: "checkbox", onchange: (e) =>
        send({ op: "set_autoaccept", member_id: m.id, enabled: e.target.checked }) });
      input.checked = !!m.auto_accept;
      return el("label", {}, input, ` Auto-accept ${m.name}`);
    }),
  );
}
