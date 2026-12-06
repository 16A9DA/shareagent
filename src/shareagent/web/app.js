import { connect } from "/static/net.js";
import { createTerminal } from "/static/term.js";
import { applyFrame, createState } from "/static/state.js";
import { renderChat } from "/static/chat.js";
import { renderQueue } from "/static/queue.js";
import { renderPeople } from "/static/people.js";
import { createFs } from "/static/fs.js";
import { createFilesPanel } from "/static/files.js";
import { icon } from "/static/icons.js";
import { renderSummary } from "/static/summary.js";
import { makeResizable } from "/static/resize.js";

const $ = (id) => document.getElementById(id);
const sessionId = location.pathname.split("/").pop();
const params = new URLSearchParams(location.hash.slice(1));
const secret = params.get("secret") || "";
const ownerToken = params.get("owner") || "";
const publicUrl = params.get("public") || location.origin;
const isOwner = ownerToken !== "";
const state = createState();
const terminal = createTerminal($("terminal"), (atBottom) => ($("follow").hidden = atBottom));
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
let changes = [];
const files = createFilesPanel({
  fs, onError: (m) => toast(m),
  onChanges: (list) => { changes = list; if (tab === "summary") render(); },
});
let needFiles = true;
let lastOutput = 0;
let connection = "connecting";
let queueMode = "idle";
let tab = "chat";
let toastTimer = null;
const IDLE_MS = 3000;

function updateRun() {
  const running = state.hostOnline && Date.now() - lastOutput < IDLE_MS;
  $("run-dot").className = `run-dot ${running ? "running" : state.hostOnline ? "idle" : "off"}`;
  $("run-text").textContent = connection !== "online" ? "Reconnecting…"
    : !state.hostOnline ? "Host offline" : running ? "Working" : "Idle, ready for a prompt";
}
setInterval(updateRun, 1000);
setInterval(() => tab === "summary" && render(), 30000);

function toast(text) {
  $("toast").textContent = text;
  $("toast").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($("toast").hidden = true), 4000);
}

function onStatus(status) {
  connection = status;
  if (status === "online") needFiles = true;
  if (status === "refused") $("run-text").textContent = "Access was refused";
  if (status === "ended") $("run-text").textContent = "This session has ended";
  updateRun();
}

function buildUrl(after) {
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  const q = new URLSearchParams({ after });
  if (isOwner) q.set("owner_token", ownerToken);
  else {
    const name = sessionStorage.getItem("sa:name");
    Object.entries({ secret, mid, key, name }).forEach(([k, v]) => v && q.set(k, v));
  }
  return `${scheme}://${location.host}/ws/guest/${sessionId}?${q}`;
}

function showTab(name) {
  tab = name;
  $("chat-tab").hidden = name !== "chat";
  $("queue-tab").hidden = name !== "queue";
  $("summary-tab").hidden = name !== "summary";
  if (name === "summary") render();
  for (const t of ["chat", "queue", "summary"]) {
    $(`tab-${t}`).classList.toggle("on", name === t);
    $(`tab-${t}`).setAttribute("aria-pressed", String(name === t));
  }
}

function render() {
  const me = state.members.find((m) => m.id === myId) || { role: "watch" };
  const canQueue = isOwner || me.role === "cowrite";
  const host = state.members.find((m) => m.id === "owner");
  $("host-name").textContent = host ? `Host: ${host.name}` : "";
  const joined = state.members.filter((m) => m.admitted !== false);
  $("people-count").textContent = String(joined.length);
  $("people-btn").setAttribute("aria-label", `${joined.length} ${joined.length === 1 ? "person" : "people"}, open the list`);
  const waiting = renderPeople($("people-panel"), state.members, { isOwner, myId, send });
  $("people-alert").hidden = !waiting;
  updateRun();

  $("tab-queue").hidden = !canQueue;
  if (!canQueue && tab === "queue") showTab("chat");
  renderChat($("chat-log"), state.chat, myId);
  if (tab === "summary") {
    renderSummary($("summary-body"), state, changes, {
      isOwner,
      open: (path) => files.openDiff(path),
      copy: (text) => navigator.clipboard.writeText(text).then(() => toast("Summary copied"), () => toast("Could not copy")),
      save: (markdown) => send({ op: "save_summary", markdown }),
    });
  }
  if (canQueue) {
    const pending = renderQueue($("queue-list"), state.queue, { myId, isOwner, send });
    $("queue-count").textContent = pending ? String(pending) : "";
    $("queue-submit").textContent = isOwner ? "Send to agent" : "Add to queue";
    $("queue-input").placeholder = isOwner ? "Send a prompt to the agent" : "Suggest a prompt for the agent";
    $("queue-mode").textContent = queueMode === "now" ? "Right away" : "When idle";
  }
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
  else if (frame.kind === "saved") toast(frame.ok ? `Saved to ${frame.path}` : frame.error);
  else if (frame.kind === "error") toast(frame.message);
  else if (frame.kind === "closed") toast(frame.reason);
  if (applyFrame(state, frame)) {
    noteWaiting();
    scheduleRender();
  }
}

function setPeopleOpen(open) {
  $("people-panel").hidden = !open;
  $("people-btn").setAttribute("aria-expanded", String(open));
}

function bindControls() {
  $("people-icon").append(icon("users", { size: 16 }));
  $("link-icon").append(icon("link", { size: 14 }));
  $("eye-icon").append(icon("eye", { size: 13 }));
  $("close-icon").append(icon("x", { size: 16 }));
  $("down-icon").append(icon("down", { size: 14 }));
  $("chat-send").append(icon("send", { size: 16 }));
  $("copy-invite").hidden = !isOwner;
  $("tab-chat").onclick = () => showTab("chat");
  $("tab-queue").onclick = () => showTab("queue");
  $("tab-summary").onclick = () => showTab("summary");
  $("chat-input").oninput = () => ($("chat-send").disabled = !$("chat-input").value.trim());
  $("chat-form").onsubmit = (e) => {
    e.preventDefault();
    if ($("chat-input").value.trim()) send({ op: "chat", text: $("chat-input").value });
    $("chat-input").value = "";
    $("chat-send").disabled = true;
  };
  $("queue-form").onsubmit = (e) => {
    e.preventDefault();
    if ($("queue-input").value.trim()) send({ op: "queue_submit", text: $("queue-input").value, mode: queueMode });
    $("queue-input").value = "";
  };
  $("queue-mode").onclick = () => {
    queueMode = queueMode === "idle" ? "now" : "idle";
    $("queue-mode").textContent = queueMode === "now" ? "Right away" : "When idle";
  };
  $("queue-input").onkeydown = (e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) $("queue-form").requestSubmit();
  };
  $("follow").onclick = () => terminal.scrollToBottom();
  $("people-btn").onclick = (e) => {
    e.stopPropagation();
    setPeopleOpen($("people-panel").hidden);
  };
  document.addEventListener("click", (e) => {
    if (!$("people-panel").hidden && !e.composedPath().includes($("people-panel"))) setPeopleOpen(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("people-panel").hidden) { setPeopleOpen(false); $("people-btn").focus(); }
  });
  $("copy-invite").onclick = () => {
    const url = `${publicUrl}/s/${sessionId}#secret=${secret}`;
    navigator.clipboard.writeText(url).then(() => toast("Invite link copied"), () => toast(url));
  };
  makeResizable({ handle: $("resize-left"), panel: $("files"), side: "left", min: 200, max: 520, fallback: 280, key: "sa:w-left" });
  makeResizable({ handle: $("resize-right"), panel: $("sidebar"), side: "right", min: 280, max: 560, fallback: 360, key: "sa:w-right" });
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
