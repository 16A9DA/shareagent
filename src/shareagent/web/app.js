import { connect } from "/static/net.js";
import { createTerminal } from "/static/term.js";
import { applyFrame, createState } from "/static/state.js";
import { renderChat } from "/static/chat.js";
import { renderQueue } from "/static/queue.js";
import { renderDriverPicker, renderPeople } from "/static/people.js";
import { renderAutoAccept, renderOwner } from "/static/panels.js";
import { createFs } from "/static/fs.js";
import { createFilesPanel } from "/static/files.js";

const $ = (id) => document.getElementById(id);
const sessionId = location.pathname.split("/").pop();
const params = new URLSearchParams(location.hash.slice(1));
const secret = params.get("secret") || "";
const ownerToken = params.get("owner") || "";
const publicUrl = params.get("public") || location.origin;
const isOwner = ownerToken !== "";
const state = createState();
const terminal = createTerminal($("terminal"));
let link = null;

// Identity lives in sessionStorage so each tab is its own member; the key
// proves to the relay that a reconnecting tab owns its id.
function randomHex(bytes) {
  return [...crypto.getRandomValues(new Uint8Array(bytes))].map((b) => b.toString(16).padStart(2, "0")).join("");
}
for (const k of ["mid", "key"]) if (!sessionStorage.getItem(`sa:${k}`)) sessionStorage.setItem(`sa:${k}`, randomHex(16));
const mid = sessionStorage.getItem("sa:mid");
const key = sessionStorage.getItem("sa:key");
const myId = isOwner ? "owner" : mid;

const send = (message) => link && link.send(message);
const fs = createFs(send);
const files = createFilesPanel({ fs, root: $("files"), onError: (m) => toast(m) });
let needFiles = true;
let lastOutput = 0;
const IDLE_MS = 3000;

function updateHost() {
  $("host-state").textContent = state.hostOnline ? "host online" : "host offline";
  $("host-state").classList.toggle("online", state.hostOnline);
  const running = state.hostOnline && Date.now() - lastOutput < IDLE_MS;
  $("run-dot").classList.toggle("running", running);
  $("run-text").textContent = !state.hostOnline ? "Host offline" : running ? "Running" : "Idle · waiting for input";
}
setInterval(updateHost, 1000);

function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  setTimeout(() => ($("toast").hidden = true), 4000);
}

function onStatus(status) {
  if (status === "online") needFiles = true;
  $("status").textContent = status;
  $("status").className = `badge ${status}`;
}

function buildUrl(after) {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const q = new URLSearchParams({ after });
  if (isOwner) q.set("owner_token", ownerToken);
  else Object.entries({ secret, mid, key, name: sessionStorage.getItem("sa:name") }).forEach(([k, v]) => q.set(k, v));
  return `${scheme}://${location.host}/ws/guest/${sessionId}?${q}`;
}

function render() {
  const me = state.members.find((m) => m.id === myId) || { role: "watch" };
  const isDriver = state.driver === myId;
  const canQueue = isOwner || ["suggest", "cowrite"].includes(me.role);
  updateHost();
  renderPeople($("people"), state.members, state.driver);
  renderDriverPicker($("driver-select"), state.members, state.driver);
  $("pass-driver").disabled = !isDriver || !$("driver-select").value;
  $("reclaim").hidden = !(isOwner && !isDriver);
  $("pause").disabled = !isDriver;
  $("pause").textContent = state.paused ? "Resume delivery" : "Pause delivery";
  $("queue-submit").disabled = !canQueue;
  $("queue-input").placeholder = canQueue ? "Suggest a prompt for the agent…" : "Your role is watch-only";
  $("queue-input").disabled = !canQueue;
  renderChat($("chat-log"), state.chat);
  const pending = renderQueue($("queue-list"), state.queue, { myId, isDriver, send, canQueue });
  $("queue-count").textContent = pending ? String(pending) : "";
  const live = state.queue.filter((i) => ["pending", "accepted"].includes(i.status));
  const mine = live.filter((i) => i.authorId === myId).length;
  $("queue-guidance").textContent = isDriver
    ? `${pending} pending · ${live.length - pending} in the send list`
    : `Your prompts · ${mine} of ${live.length} in the queue`;
  if (isDriver) renderAutoAccept($("auto-accept"), state.members, send);
  else $("auto-accept").replaceChildren();
  $("owner-panel").hidden = !isOwner;
  if (isOwner) renderOwner($("owner-list"), state.members, send);
}

// Replay can deliver thousands of events at once; one render per frame keeps
// the page responsive.
let scheduled = false;
function scheduleRender() {
  if (scheduled) return;
  scheduled = true;
  requestAnimationFrame(() => { scheduled = false; render(); });
}

let lastWaiting = 0;
function noteWaiting() {
  const waiting = state.members.filter((m) => m.admitted === false);
  if (isOwner && waiting.length > lastWaiting) toast(`${waiting.at(-1).name} wants to join`);
  lastWaiting = waiting.length;
}

function onFrame(frame) {
  if (frame.kind === "waiting") $("waiting-gate").hidden = false;
  if (frame.kind === "state") {
    $("waiting-gate").hidden = true;
    if (needFiles) { needFiles = false; files.refresh(); }
  }
  if (frame.kind === "fs") fs.handle(frame);
  if (frame.kind === "fs_changed") files.changed();
  if (frame.kind === "event" && frame.type === "output") {
    terminal.write(frame.data.data);
    lastOutput = Date.now();
  }
  else if (frame.kind === "state") terminal.resize(frame.cols, frame.rows);
  else if (frame.kind === "error") toast(frame.message);
  else if (frame.kind === "closed") toast(frame.reason);
  if (applyFrame(state, frame)) {
    noteWaiting();
    scheduleRender();
  }
}

function bindControls() {
  $("tab-chat").onclick = () => showTab("chat");
  $("tab-queue").onclick = () => showTab("queue");
  $("chat-form").onsubmit = (e) => {
    e.preventDefault();
    if ($("chat-input").value.trim()) send({ op: "chat", text: $("chat-input").value });
    $("chat-input").value = "";
  };
  $("queue-form").onsubmit = (e) => {
    e.preventDefault();
    if ($("queue-input").value.trim()) send({ op: "queue_submit", text: $("queue-input").value, mode: $("queue-mode").value });
    $("queue-input").value = "";
  };
  $("driver-select").onchange = render;
  $("follow").onclick = () => terminal.scrollToBottom();
  $("queue-input").onkeydown = (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) $("queue-form").requestSubmit();
  };
  $("pass-driver").onclick = () => send({ op: "pass_driver", to: $("driver-select").value });
  $("reclaim").onclick = () => send({ op: "reclaim_driver" });
  $("pause").onclick = () => send({ op: "pause", paused: !state.paused });
  $("copy-invite").onclick = () => {
    const url = `${publicUrl}/s/${sessionId}#secret=${secret}`;
    navigator.clipboard.writeText(url).then(() => toast("Invite copied"), () => toast(url));
  };
}

function showTab(name) {
  $("chat-tab").hidden = name !== "chat";
  $("queue-tab").hidden = name !== "queue";
  for (const tab of ["chat", "queue"]) {
    $(`tab-${tab}`).classList.toggle("active", name === tab);
    $(`tab-${tab}`).setAttribute("aria-selected", String(name === tab));
  }
}

function start() {
  link = connect({ buildUrl, onFrame, onStatus });
}

bindControls();
if (isOwner || sessionStorage.getItem("sa:name")) {
  start();
} else {
  $("name-gate").hidden = false;
  $("name-gate").onsubmit = (e) => {
    e.preventDefault();
    sessionStorage.setItem("sa:name", $("name-input").value.trim());
    $("name-gate").hidden = true;
    start();
  };
}
