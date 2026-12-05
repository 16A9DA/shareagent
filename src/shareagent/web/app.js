import { connect } from "/static/net.js";
import { createTerminal } from "/static/term.js";

const sessionId = location.pathname.split("/").pop();
const secret = location.hash.slice(1);
const terminal = createTerminal(document.getElementById("terminal"));
const statusEl = document.getElementById("status");
const banner = document.getElementById("banner");

function onStatus(status) {
  statusEl.textContent = status;
  statusEl.className = `badge ${status}`;
}

function onFrame(frame) {
  if (frame.kind === "state") {
    banner.hidden = frame.host_online;
    terminal.resize(frame.cols, frame.rows);
  } else if (frame.kind === "event" && frame.type === "output") {
    terminal.write(frame.data.data);
  }
}

const scheme = location.protocol === "https:" ? "wss" : "ws";
connect({
  buildUrl: (after) =>
    `${scheme}://${location.host}/ws/guest/${sessionId}?secret=${encodeURIComponent(secret)}&after=${after}`,
  onFrame,
  onStatus,
});
