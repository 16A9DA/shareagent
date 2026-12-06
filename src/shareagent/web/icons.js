const NS = "http://www.w3.org/2000/svg";

const PATHS = {
  chevron: "M9 6l6 6-6 6",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  "folder-open": "M3 17V7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v1 M3 17l3-7h16l-3 7a2 2 0 0 1-2 1H5a2 2 0 0 1-2-1z",
  file: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z M14 3v5h5",
  code: "M9 8l-4 4 4 4 M15 8l4 4-4 4",
  braces: "M9 4c-2 0-3 1-3 3v2c0 1-1 2-2 3 1 1 2 2 2 3v2c0 2 1 3 3 3 M15 4c2 0 3 1 3 3v2c0 1 1 2 2 3-1 1-2 2-2 3v2c0 2-1 3-3 3",
  text: "M5 6h14 M5 10h14 M5 14h9 M5 18h6",
  image: "M4 5h16v14H4z M4 16l5-5 4 4 3-3 4 4 M15 9.5h.01",
  shell: "M4 6h16v12H4z M7 10l3 2-3 2 M12 14h4",
  config: "M5 8h9 M18 8h1 M5 16h1 M10 16h9 M14 6v4 M6 14v4",
  send: "M12 19V6 M6 12l6-6 6 6",
  users: "M16 20v-1a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v1 M10 11a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7 M20 20v-1a4 4 0 0 0-3-3.9 M15.5 4.2a3.5 3.5 0 0 1 0 6.6",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1 M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  check: "M5 12l5 5 9-10",
  x: "M6 6l12 12 M18 6L6 18",
  pencil: "M4 20l4-1 11-11-3-3L5 16z M14 7l3 3",
  down: "M12 5v14 M6 13l6 6 6-6",
  eye: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
};

const BY_EXT = {
  py: ["code", "blue"], pyi: ["code", "blue"], rs: ["code", "blue"], go: ["code", "blue"], java: ["code", "blue"],
  c: ["code", "blue"], h: ["code", "blue"], cpp: ["code", "blue"], swift: ["code", "blue"], rb: ["code", "blue"],
  js: ["code", "amber"], mjs: ["code", "amber"], cjs: ["code", "amber"], jsx: ["code", "amber"],
  ts: ["code", "blue"], tsx: ["code", "blue"], html: ["code", "red"], css: ["code", "blue"], svg: ["image", "amber"],
  json: ["braces", "amber"], yaml: ["braces", "green"], yml: ["braces", "green"], toml: ["braces", "green"],
  md: ["text", "muted"], txt: ["text", "muted"], rst: ["text", "muted"], lock: ["config", "muted"],
  png: ["image", "green"], jpg: ["image", "green"], jpeg: ["image", "green"], gif: ["image", "green"], webp: ["image", "green"],
  sh: ["shell", "green"], zsh: ["shell", "green"], bash: ["shell", "green"],
  ini: ["config", "muted"], cfg: ["config", "muted"], env: ["config", "muted"], gitignore: ["config", "muted"],
};

export function iconForFile(name) {
  const ext = name.includes(".") ? name.split(".").at(-1).toLowerCase() : "";
  const [shape, tone] = BY_EXT[ext] || ["file", "muted"];
  return { shape, tone };
}

export function icon(name, { size = 16, tone = "" } = {}) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.7");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", `icon ${tone ? `tone-${tone}` : ""}`.trim());
  const path = document.createElementNS(NS, "path");
  path.setAttribute("d", PATHS[name] || PATHS.file);
  svg.append(path);
  return svg;
}
