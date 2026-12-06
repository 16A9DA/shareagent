// Builds elements with textContent only, so names, chat lines and prompts from
// other people can never inject markup into the page.
export function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child != null) node.append(child instanceof Node ? child : document.createTextNode(child));
  }
  return node;
}

export function clear(node) {
  node.replaceChildren();
  return node;
}

// Replaces a node's children, skipping empty values. Element.append turns null
// into the text "null", so optional children must never be passed to it.
export function fill(node, ...children) {
  node.replaceChildren(...children.flat().filter((c) => c != null && c !== false));
  return node;
}

export function clock(ts) {
  return new Date(ts * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function initials(name) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  const letters = parts.length > 1 ? parts[0][0] + parts.at(-1)[0] : (parts[0] || "?").slice(0, 2);
  return letters.toUpperCase();
}

const AVATAR_TONES = ["#6ea8fe", "#4ade80", "#fbbf24", "#f87171", "#c4a7ff", "#5eead4"];

export function avatar(id, name, size = 28) {
  let hash = 0;
  for (const ch of id) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  const node = el("span", { class: "avatar", "aria-hidden": "true" }, initials(name));
  node.style.setProperty("--tone", AVATAR_TONES[hash % AVATAR_TONES.length]);
  node.style.setProperty("--size", `${size}px`);
  return node;
}
