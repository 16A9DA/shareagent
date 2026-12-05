import { clear, el } from "/static/dom.js";

export function renderPeople(container, members, driver) {
  clear(container).append(
    ...members.filter((m) => m.admitted !== false).map((m) =>
      el("span", { class: `person ${m.online ? "on" : "off"}` },
        el("i", { class: "dot" }), m.name, el("em", { class: "role" }, m.role),
        m.id === driver ? el("em", { class: "role driver" }, "driver") : null),
    ),
  );
}

// The dropdown offers every online member except the current driver.
export function renderDriverPicker(select, members, driver) {
  const previous = select.value;
  clear(select).append(el("option", { value: "" }, "Pass driver to…"));
  for (const m of members) {
    if (m.online && m.id !== driver) select.append(el("option", { value: m.id }, m.name));
  }
  select.value = [...select.options].some((o) => o.value === previous) ? previous : "";
}
