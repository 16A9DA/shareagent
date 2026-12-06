import { avatar, clear, el } from "/static/dom.js";
import { icon } from "/static/icons.js";

const ROLE_LABEL = { owner: "Host", watch: "Viewer", cowrite: "Co-writer" };
let armed = null;

// Destructive actions need a second click on the same button.
function confirmButton(label, key, action, rerender, cls = "ghost") {
  const isArmed = armed === key;
  return el("button", { class: isArmed ? "danger" : cls, onclick: () => {
    if (isArmed) { armed = null; action(); } else { armed = key; rerender(); setTimeout(() => { if (armed === key) { armed = null; rerender(); } }, 4000); }
  } }, isArmed ? "Tap again to confirm" : label);
}

function roleControl(member, send) {
  const choose = (role) => () => member.role !== role && send({ op: "set_role", member_id: member.id, role });
  return el("div", { class: "segmented small", role: "group", "aria-label": `Access for ${member.name}` },
    el("button", { class: member.role === "watch" ? "on" : "", "aria-pressed": String(member.role === "watch"), onclick: choose("watch") }, "Viewer"),
    el("button", { class: member.role === "cowrite" ? "on" : "", "aria-pressed": String(member.role === "cowrite"), onclick: choose("cowrite") }, "Co-writer"));
}

function autoSwitch(member, send) {
  const input = el("input", { type: "checkbox", role: "switch", onchange: (e) =>
    send({ op: "set_autoaccept", member_id: member.id, enabled: e.target.checked }) });
  input.checked = !!member.auto_accept;
  return el("label", { class: "switch-row" }, el("span", {}, "Send their prompts without asking"), input, el("i", { class: "switch" }));
}

function personRow(member, ctx, rerender) {
  const you = member.id === ctx.myId;
  const manage = ctx.isOwner && member.id !== "owner";
  return el("li", { class: "person" },
    el("div", { class: "line" }, avatar(member.id, member.name, 32),
      el("div", { class: "who" },
        el("strong", {}, member.name, you ? el("span", { class: "tag" }, "You") : null),
        el("span", { class: "sub" }, el("i", { class: `dot ${member.online ? "on" : ""}` }),
          member.online ? "Online" : "Offline")),
      manage ? roleControl(member, ctx.send) : el("span", { class: "role-label" }, ROLE_LABEL[member.role] || member.role)),
    manage && member.role === "cowrite" ? autoSwitch(member, ctx.send) : null,
    manage ? el("div", { class: "row-end" },
      confirmButton("Remove", `kick:${member.id}`, () => ctx.send({ op: "kick", member_id: member.id }), rerender)) : null);
}

export function renderPeople(panel, members, ctx) {
  const rerender = () => renderPeople(panel, members, ctx);
  const waiting = ctx.isOwner ? members.filter((m) => m.admitted === false) : [];
  const joined = members.filter((m) => m.admitted !== false);
  clear(panel).append(
    el("h3", {}, "People"),
    waiting.length ? el("section", { class: "waiting" },
      el("h4", {}, "Asking to join"),
      el("ul", {}, waiting.map((m) => el("li", { class: "person" },
        el("div", { class: "line" }, avatar(m.id, m.name, 32), el("div", { class: "who" }, el("strong", {}, m.name)),
          el("div", { class: "actions" },
            el("button", { class: "ghost", onclick: () => ctx.send({ op: "deny", member_id: m.id }) }, "Deny"),
            el("button", { class: "primary", onclick: () => ctx.send({ op: "admit", member_id: m.id }) }, "Admit"))))))) : null,
    el("ul", { class: "roster" }, joined.map((m) => personRow(m, ctx, rerender))),
    ctx.isOwner ? el("footer", {},
      confirmButton("Revoke invite link", "revoke", () => ctx.send({ op: "revoke" }), rerender),
      confirmButton("End session", "end", () => ctx.send({ op: "end_session" }), rerender)) : null);
  return waiting.length;
}
