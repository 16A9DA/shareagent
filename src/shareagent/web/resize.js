const STEP = 16;

// Lets the person drag a divider (or use the arrow keys on it) to change the
// width of the panel beside it. The width is remembered between visits.
export function makeResizable({ handle, panel, side, min, max, fallback, key }) {
  const stored = Number(localStorage.getItem(key));
  const clamp = (w) => Math.min(max, Math.max(min, w));
  const apply = (w) => {
    const width = clamp(w);
    panel.style.width = `${width}px`;
    handle.setAttribute("aria-valuenow", String(width));
    return width;
  };
  const save = (w) => localStorage.setItem(key, String(w));
  apply(stored || fallback);
  handle.setAttribute("aria-valuemin", String(min));
  handle.setAttribute("aria-valuemax", String(max));

  handle.addEventListener("pointerdown", (e) => {
    handle.setPointerCapture(e.pointerId);
    handle.classList.add("dragging");
    document.body.classList.add("resizing");
    const startX = e.clientX;
    const startW = panel.getBoundingClientRect().width;
    const sign = side === "left" ? 1 : -1;
    const move = (ev) => apply(startW + sign * (ev.clientX - startX));
    const stop = () => {
      handle.classList.remove("dragging");
      document.body.classList.remove("resizing");
      handle.removeEventListener("pointermove", move);
      handle.removeEventListener("pointerup", stop);
      handle.removeEventListener("pointercancel", stop);
      save(panel.getBoundingClientRect().width);
    };
    handle.addEventListener("pointermove", move);
    handle.addEventListener("pointerup", stop);
    handle.addEventListener("pointercancel", stop);
  });
  handle.addEventListener("keydown", (e) => {
    const dir = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!dir) return;
    e.preventDefault();
    save(apply(panel.getBoundingClientRect().width + (side === "left" ? dir : -dir) * STEP));
  });
  handle.addEventListener("dblclick", () => save(apply(fallback)));
}
