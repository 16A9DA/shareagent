import { avatar, clear, clock, el } from "/static/dom.js";

const GROUP_SECONDS = 300;

// Messages from one person within a few minutes share a header, like a
// conversation thread: your own sit on the right, everyone else's on the left.
export function renderChat(log, lines, myId) {
  const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 24;
  clear(log);
  if (!lines.length) {
    log.append(el("li", { class: "empty centered" }, "No messages yet. Say hello to the people here."));
  }
  let previous = null;
  for (const line of lines) {
    if (line.kind === "system") {
      log.append(el("li", { class: "note" }, el("span", {}, line.text)));
      previous = null;
      continue;
    }
    const mine = line.authorId === myId;
    const joins = previous && previous.authorId === line.authorId && line.ts - previous.ts < GROUP_SECONDS;
    const head = joins ? null : el("div", { class: "head" },
      mine ? null : el("strong", {}, line.author), el("time", {}, clock(line.ts)));
    const row = el("li", { class: `msg-row ${mine ? "mine" : "theirs"} ${joins ? "joined" : ""}` },
      mine ? null : (joins ? el("span", { class: "avatar-gap" }) : avatar(line.authorId, line.author)),
      el("div", { class: "stack" }, head, el("div", { class: "bubble" }, line.text)));
    log.append(row);
    previous = line;
  }
  if (stick) log.scrollTop = log.scrollHeight;
}
