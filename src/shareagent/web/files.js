import { clear, el } from "/static/dom.js";

const LABEL = { M: "Modified", A: "Added", D: "Deleted", U: "Untracked", R: "Renamed" };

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

function diffLines(text) {
  return text.split("\n").map((line) => {
    const kind = line.startsWith("@@") ? "hunk" : line.startsWith("+") ? "add" : line.startsWith("-") ? "del" : "ctx";
    return el("div", { class: `dl ${kind}` }, line || " ");
  });
}

// Left panel: project files and a VS Code style list of changes. Everything
// shown comes from the host, which already hides ignored and secret files.
export function createFilesPanel({ fs, root, onError }) {
  // The viewer sits in the terminal area, outside the left panel, so ids are
  // resolved against the whole document.
  const $ = (sel) => document.querySelector(sel);
  const state = { files: [], changes: [], tab: "files", viewing: null };
  const openDirs = new Set();

  const statusOf = (path) => (state.changes.find((c) => c.path === path) || {}).status;

  function renderNode(node, prefix) {
    const dirs = [...node.dirs.entries()].sort(([a], [b]) => a.localeCompare(b));
    const items = dirs.map(([name, child]) => {
      const key = `${prefix}${name}/`;
      const details = el("details", { open: openDirs.has(key) }, el("summary", {}, name), renderNode(child, key));
      details.addEventListener("toggle", () => (details.open ? openDirs.add(key) : openDirs.delete(key)));
      return details;
    });
    const files = node.files.sort((a, b) => a.name.localeCompare(b.name)).map((f) =>
      el("div", { class: "file", onclick: () => openFile(f.path) }, el("span", {}, f.name), statusBadge(statusOf(f.path))));
    return el("div", { class: "children" }, items, files);
  }

  function render() {
    $("#tab-files").classList.toggle("active", state.tab === "files");
    $("#tab-changes").classList.toggle("active", state.tab === "changes");
    $("#changes-count").textContent = state.changes.length ? `(${state.changes.length})` : "";
    $("#files-list").hidden = state.tab !== "files";
    $("#changes-list").hidden = state.tab !== "changes";
    clear($("#files-list")).append(
      state.files.length ? renderNode(buildTree(state.files), "") : el("p", { class: "empty" }, "No files to show."));
    clear($("#changes-list")).append(
      ...state.changes.map((c) => el("div", { class: "file", onclick: () => openDiff(c.path) },
        el("span", {}, c.path), statusBadge(c.status))),
      state.changes.length ? null : el("p", { class: "empty" }, "No changes"),
    );
  }

  function show(title, body) {
    $("#viewer-title").textContent = title;
    clear($("#viewer-body")).append(body);
    $("#viewer").hidden = false;
  }

  async function openFile(path) {
    state.viewing = { kind: "file", path };
    try {
      const data = await fs.request("read", path);
      if (data.binary) return show(path, el("p", { class: "empty" }, "Binary file"));
      const note = data.truncated ? el("p", { class: "empty" }, "Showing the first part of this file") : null;
      show(path, el("div", {}, note, el("pre", {}, data.content)));
    } catch (e) { onError(e.message); }
  }

  async function openDiff(path) {
    state.viewing = { kind: "diff", path };
    try {
      const data = await fs.request("diff", path);
      show(`${path} (changes)`, el("div", { class: "diff" }, diffLines(data.diff)));
    } catch (e) { onError(e.message); }
  }

  async function refresh() {
    try {
      [state.files, state.changes] = await Promise.all([fs.request("list"), fs.request("changes")]);
      render();
      if (state.viewing && !$("#viewer").hidden) {
        const { kind, path } = state.viewing;
        if (kind === "diff") openDiff(path); else openFile(path);
      }
    } catch (e) {
      clear($("#files-list")).append(el("p", { class: "empty" }, e.message));
    }
  }

  $("#tab-files").onclick = () => { state.tab = "files"; render(); };
  $("#tab-changes").onclick = () => { state.tab = "changes"; render(); };
  $("#viewer-close").onclick = () => { $("#viewer").hidden = true; state.viewing = null; };
  $("#files-refresh").onclick = refresh;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("#viewer").hidden) $("#viewer-close").click();
  });
  let timer = null;
  return {
    refresh,
    changed() { clearTimeout(timer); timer = setTimeout(refresh, 300); },
  };
}
