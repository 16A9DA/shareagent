import { clear, clock, el } from "/static/dom.js";

export function renderChat(log, lines) {
  const stick = log.scrollTop + log.clientHeight >= log.scrollHeight - 8;
  clear(log);
  for (const line of lines) {
    if (line.kind === "system") {
      log.append(el("li", { class: "sys" }, `${clock(line.ts)}  ${line.text}`));
    } else {
      log.append(
        el("li", {}, el("span", { class: "who" }, line.author), el("time", {}, clock(line.ts)),
          el("div", { class: "msg" }, line.text)),
      );
    }
  }
  if (stick) log.scrollTop = log.scrollHeight;
}
