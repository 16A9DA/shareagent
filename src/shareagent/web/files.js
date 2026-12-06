import { fill, el } from "/static/dom.js";
import { icon, iconForFile } from "/static/icons.js";

const LABEL = { M: "Modified", A: "Added", D: "Deleted", U: "Untracked", R: "Renamed" };
const INDENT = 14;

function buildTree(paths) {
  const root = { dirs: new Map(), files: [] };
  for (const path of paths) {
    const parts = path.split("/");
    let node = root;
    for (const dir of parts.slice(0, -1)) {
      if (!node.dirs.has(dir)) node.dirs.set(dir, { dirs: new Map(), files: [] });
      node = node.dirs.get(dir);
    }
    node.files.push({ name: parts.at(-1), path });
  }
  return root;
}

function statusBadge(status) {
  return status ? el("span", { class: `st st-${status}`, title: LABEL[status] || status }, status) : null;
}

function codeView(text) {
  const lines = text.split("\n");
  if (lines.at(-1) === "") lines.pop();
  return el("div", { class: "code" }, lines.map((line, i) =>
    el("div", { class: "cl" }, el("span", { class: "ln" }, String(i + 1)), el("span", { class: "tx" }, line || " "))));
}

function diffView(text) {
  return el("div", { class: "code diff" }, text.split("\n").map((line) => {
    const kind = line.startsWith("@@") ? "hunk" : line.startsWith("+") && !line.startsWith("+++") ? "add"
      : line.startsWith("-") && !line.startsWith("---") ? "del" : "ctx";
    return el("div", { class: `cl ${kind}` }, el("span", { class: "ln" }, kind === "add" ? "+" : kind === "del" ? "−" : ""),
      el("span", { class: "tx" }, line || " "));
  }));
}

// Left panel: project files and a list of changes, laid out like an editor's
// explorer. It is strictly read-only: the only things it can ask the host for
// are a listing, the changes, a file's text and a diff.
export function createFilesPanel({ fs, onError, onChanges }) {
  const $ = (sel) => document.querySelector(sel);
  const state = { files: [], changes: [], tab: "files", viewing: null };
  const openDirs = new Set();

  const statusOf = (path) => (state.changes.find((c) => c.path === path) || {}).status;
  const dirChanged = (key) => state.changes.some((c) => c.path.startsWith(key));

  function fileRow(path, name, depth, extra) {
    const { shape, tone } = iconForFile(name);
    const status = statusOf(path);
    const selected = state.viewing && state.viewing.path === path;
    return el("button", { class: `row file ${selected ? "selected" : ""} ${status ? `is-${status}` : ""}`, style: `--depth:${depth}`,
      title: path, onclick: () => (extra ? openDiff(path) : openFile(path)) },
      el("span", { class: "twisty" }), icon(shape, { tone }), el("span", { class: "name" }, name), statusBadge(status));
  }

  function renderNode(node, prefix, depth) {
    const out = [];
    for (const [name, child] of [...node.dirs.entries()].sort(([a], [b]) => a.localeCompare(b))) {
      const key = `${prefix}${name}/`;
      const open = openDirs.has(key);
      out.push(el("button", { class: `row dir ${open ? "open" : ""}`, style: `--depth:${depth}`, "aria-expanded": String(open),
        onclick: () => { open ? openDirs.delete(key) : openDirs.add(key); render(); } },
        el("span", { class: "twisty" }, icon("chevron", { size: 12 })), icon(open ? "folder-open" : "folder", { tone: "blue" }),
        el("span", { class: "name" }, name), dirChanged(key) ? el("i", { class: "pip", title: "Contains changes" }) : null));
      if (open) out.push(...renderNode(child, key, depth + 1));
    }
    for (const f of node.files.sort((a, b) => a.name.localeCompare(b.name))) out.push(fileRow(f.path, f.name, depth, false));
    return out;
  }

  function render() {
    $("#tab-files").classList.toggle("on", state.tab === "files");
    $("#tab-changes").classList.toggle("on", state.tab === "changes");
    $("#tab-files").setAttribute("aria-pressed", String(state.tab === "files"));
    $("#tab-changes").setAttribute("aria-pressed", String(state.tab === "changes"));
    $("#changes-count").textContent = state.changes.length ? String(state.changes.length) : "";
    $("#files-list").hidden = state.tab !== "files";
    $("#changes-list").hidden = state.tab !== "changes";
    fill($("#files-list"), 
      state.files.length ? el("div", {}, renderNode(buildTree(state.files), "", 0)) : el("p", { class: "empty" }, "No files to show."));
    fill($("#changes-list"), 
      state.changes.length
        ? el("div", {}, state.changes.map((c) => fileRow(c.path, c.path, 0, true)))
        : el("p", { class: "empty" }, "No changes yet. Edits the agent makes appear here."));
  }

  function show(path, kind, body) {
    const { shape, tone } = iconForFile(path.split("/").at(-1));
    fill($("#viewer-title"), icon(shape, { tone }), el("span", { class: "path" }, path),
      el("span", { class: "chip" }, kind));
    fill($("#viewer-body"), body);
    $("#viewer").hidden = false;
  }

  async function openFile(path) {
    state.viewing = { kind: "file", path };
    render();
    try {
      const data = await fs.request("read", path);
      if (data.binary) return show(path, "Read only", el("p", { class: "empty" }, "Binary file"));
      const note = data.truncated ? el("p", { class: "empty" }, "Showing the first part of this file") : null;
      show(path, "Read only", el("div", {}, note, codeView(data.content)));
    } catch (e) { onError(e.message); }
  }

  async function openDiff(path) {
    state.viewing = { kind: "diff", path };
    render();
    try {
      const data = await fs.request("diff", path);
      show(path, "Changes · read only", diffView(data.diff));
    } catch (e) { onError(e.message); }
  }

  function closeViewer() {
    $("#viewer").hidden = true;
    state.viewing = null;
    render();
  }

  async function refresh() {
    try {
      [state.files, state.changes] = await Promise.all([fs.request("list"), fs.request("changes")]);
      render();
      onChanges(state.changes);
      if (state.viewing && !$("#viewer").hidden) {
        const { kind, path } = state.viewing;
        if (kind === "diff") openDiff(path); else openFile(path);
      }
    } catch (e) {
      fill($("#files-list"), el("p", { class: "empty" }, e.message));
    }
  }

  $("#tab-files").onclick = () => { state.tab = "files"; render(); };
  $("#tab-changes").onclick = () => { state.tab = "changes"; render(); };
  $("#viewer-close").onclick = closeViewer;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#viewer").hidden) closeViewer();
  });
  let timer = null;
  return {
    refresh,
    openDiff,
    changed() { clearTimeout(timer); timer = setTimeout(refresh, 300); },
  };
}
