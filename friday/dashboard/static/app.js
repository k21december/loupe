"use strict";
// Everything from the project is put on the page with textContent, never as HTML.
const $ = (id) => document.getElementById(id);
const TABS = ["Map", "Readings", "Calculations", "Parts", "Files", "PCB"];
const ui = { name: null, tab: "Map", mode: "schematic", photo: null, picked: null, data: null, seen: null, shown: "" };
let stream = null;

function h(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v !== null && v !== undefined) node.setAttribute(k, v === true ? "" : v);
  }
  node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return node;
}
const fileUrl = (path) => `/file?project=${encodeURIComponent(ui.name)}&path=${encodeURIComponent(path)}`;
const empty = (title, hint, name) => h("div", { class: "empty marks" }, icon(name), h("strong", {}, title), hint);
const clock = (t) => String(t || "").slice(11, 16);
const unitText = (u) => String(u || "").replace(/ohms?$/i, "Ω").replace(/^u(?=[FAVHW])/, "µ");
const show = (v) => (v === null || v === undefined ? "" : String(v));
const SYMBOL = /\b((?:[VIPQR]_\w+|CALC\d+|[RCLQVIDU]\d+)(?:\.\d+)?)\b/;
const sym = (s) => h("b", { class: "sym" }, show(s));
const marked = (text) => show(text).split(SYMBOL).map((part, i) => (i % 2 ? sym(part) : part));
// Certainty is only worth a line when it is less than certain.
const doubt = (c) => (c === null || c === undefined || c === "" || c === "high" || Number(c) >= 1 ? "" : String(c));
// "R1 resistance" next to the symbol R1 only needs to say "resistance".
const about = (name, id) => show(name).split(" ").filter((word) => word !== id).join(" ");

// One line each, drawn like the video: 24 px grid, round ends.
const ICONS = {
  undo: "M9 14 4 9l5-5 M4 9h10.5a5.5 5.5 0 0 1 0 11H11",
  heard: "M4 10v4 M8 7v10 M12 4v16 M16 8v8 M20 10.5v3",
  reading: "M7 3h10a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z M8.5 7.5h7 M12 18a3.2 3.2 0 1 0 0-6.4 3.2 3.2 0 0 0 0 6.4z",
  calc: "M5 9.5h14 M5 14.5h14",
  part: "M8 4h8v16H8z M8 8H4 M8 12H4 M8 16H4 M16 8h4 M16 12h4 M16 16h4",
  note: "M5 4h14v11l-5 5H5z M14 20v-5h5 M8 8.5h8 M8 12h4",
  flagged: "M12 4 21 19.5H3z M12 10v4.5 M12 17v.2",
  trashed: "M5 7h14 M9.5 7V4h5v3 M7 7l1 13h8l1-13",
  sent: "M3 11 21 4l-6 17-4-7z M11 14 21 4",
  export: "M12 4v11 M7.5 10.5 12 15l4.5-4.5 M5 20h14",
  changed: "M4 20l1.2-4.5L16 4.7l3.3 3.3L8.5 18.8z M13.5 7.2l3.3 3.3",
  schematic: "M2 12h4l1.7-5 3.3 10 3-10 3.3 10L19 12h3",
  photo: "M3 7h5l2-2.5h4L16 7h5v12H3z M12 16a3.4 3.4 0 1 0 0-6.8 3.4 3.4 0 0 0 0 6.8z",
  file: "M6 3h8l4 4v14H6z M14 3v4h4 M9 12h6 M9 16h6",
  board: "M3 5h18v14H3z M6 9h5l3 3.5h4 M6 15h6 M17.5 8.5v.2 M16 16v.2",
  check: "M4.5 12.8 9.8 18 20 6",
  cross: "M6 6l12 12 M18 6 6 18",
};
function icon(name) {
  const svg = Schematic.el("svg", { viewBox: "0 0 24 24", "aria-hidden": "true", class: "icon" });
  Schematic.el("path", { d: ICONS[name] || ICONS.changed, pathLength: 1 }, svg);
  return svg;
}
const still = matchMedia("(prefers-reduced-motion: reduce)");

function banner(message) {
  $("banner").textContent = message || "";
  $("banner").hidden = !message;
}

async function api(url, body) {
  const options = body === undefined ? {} : {
    method: "POST", headers: { "X-Loupe": "1" }, body: body instanceof Blob ? body : JSON.stringify(body),
  };
  const reply = await fetch(url, options);
  const data = await reply.json().catch(() => ({}));
  if (!reply.ok) throw new Error(data.error || `The computer answered ${reply.status}.`);
  return data;
}
const act = (fn) => async (...args) => {
  try { await fn(...args); } catch (e) { banner(e.message); }
};
const withProject = (path) => `${path}?project=${encodeURIComponent(ui.name)}`;

function ago(seconds) {
  const minutes = Math.round((Date.now() / 1000 - seconds) / 60);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  if (minutes < 1440) return `${Math.round(minutes / 60)} hr ago`;
  return `${Math.round(minutes / 1440)} days ago`;
}

function chip(id, label, value, live) {
  $(id).replaceChildren(label, h("i"), h("b", {}, value));
  $(id).classList.toggle("live", live);
}

let ticket = 0;
async function refresh() {
  const mine = ++ticket;
  const state = await api("/api/state");
  const names = state.projects.map((p) => p.name);
  if (!names.includes(ui.name)) {
    let saved = null;
    try { saved = localStorage.getItem("loupe-project"); } catch { /* private window */ }
    ui.name = names.includes(saved) ? saved : names[0] || null;
  }
  const data = ui.name ? await api(withProject("/api/project")) : null;
  if (mine !== ticket) return; // a newer refresh has started
  const { glasses, friday } = state.status;
  chip("glasses", "Glasses", glasses === true ? "Connected" : glasses === false ? "Not connected" : "No signal", glasses === true);
  chip("friday", "Friday", friday ? friday[0].toUpperCase() + friday.slice(1) : "No signal", !!friday && friday !== "idle");
  $("projects").replaceChildren(...state.projects.map((p) => h("li", {},
    h("button", { "aria-current": String(p.name === ui.name), onclick: () => choose(p.name) },
      p.name, h("small", {}, `${p.sample ? "Sample data · " : ""}Last active ${ago(p.active)}`)))));
  $("picker").replaceChildren(...(names.length ? names : ["No projects yet"]).map((n) =>
    h("option", { value: n, selected: n === ui.name }, n)));
  const hasSample = state.projects.some((p) => p.sample);
  $("load-sample").hidden = hasSample;
  $("remove-sample").hidden = !hasSample;
  $("export").hidden = !data;
  $("excel").hidden = !(data && data.workbook && data.can_open);
  $("excel").textContent = state.local ? "Open in Excel" : "Download Excel";
  ui.local = state.local;
  $("settings").textContent = state.highres ? "Settings · high-res on" : "Settings";
  const newest = data && data.photos.filter(isHighres).at(-1);
  if (newest && ui.newest && ui.newest.name === ui.name && ui.newest.photo !== newest) ui.photo = newest;
  ui.newest = data && { name: ui.name, photo: newest };
  // What turned up while this project was open. Only that gets a highlight when the page is redrawn.
  const keys = data ? [...data.readings.map((r) => r.id), ...data.calculations.map((c) => c.id),
    ...data.parts.map((p) => `part ${p.ID}`), ...data.map.components.map((c) => `map ${c.ref}`)] : [];
  const before = ui.keys && ui.keys.name === ui.name && ui.keys.all;
  ui.fresh = new Set(before ? keys.filter((k) => !before.has(k)) : []);
  ui.keys = { name: ui.name, all: new Set(keys) };
  ui.data = data;
  ui.changes = state.changes; // still shown when the last project has just been deleted
  banner(data && (data.problem || (data.sample ? "SAMPLE project: made-up practice data, not your measurements." : "")));
  renderFeed();
  const next = JSON.stringify([ui.name, data && { ...data, feed: null }]);
  if (next !== ui.shown) { ui.shown = next; render(); } // don't redraw under the pointer for a status change
}

function listen() {
  if (stream) stream.close();
  stream = new EventSource(ui.name ? withProject("/api/events") : "/api/events");
  stream.onmessage = act(refresh);
}

const choose = act(async (name) => {
  Object.assign(ui, { name, photo: null, picked: null, seen: null, mode: "schematic" });
  try { localStorage.setItem("loupe-project", name); } catch { /* private window */ }
  await refresh();
  sweep();
  listen();
});

// The video's signature move, for opening a project: a loupe ring widens over the page.
function sweep() {
  if (still.matches) return;
  const main = document.querySelector("main"), ring = h("div", { class: "sweep" });
  main.querySelector(".sweep")?.remove();
  main.classList.add("sweeping");
  main.append(ring);
  ring.addEventListener("animationend", () => { ring.remove(); main.classList.remove("sweeping"); });
}

const PREFIX = [["note", /^Note: /], ["calc", /^Calculated /], ["part", /^Part: /]];

// What happened, without the words every row would repeat. A plain logged reading needs no tag.
function entry(e) {
  const gone = e.removed && (e.undo === null && ["changed", "trashed"].includes(e.kind) ? "undone" : "removed");
  if (e.reading) {
    const r = e.reading, sure = doubt(r.confidence);
    return [
      h("p", { class: "measure" }, sym(e.id), h("span", { class: "value" }, show(r.value), h("small", {}, unitText(r.unit)))),
      h("div", { class: "sub" }, h("span", {}, about(r.name, e.id)),
        sure ? h("span", { class: "doubt" }, `confidence ${sure}`) : null,
        gone ? h("span", { class: "tag" }, gone) : null),
    ];
  }
  const [tag, prefix] = (e.kind === "logged" && PREFIX.find(([, p]) => p.test(e.text))) || [e.kind, null];
  const text = prefix ? e.text.replace(prefix, "") : e.text;
  return [
    h("p", {}, tag === "calc" && e.id ? [sym(e.id), " "] : null, marked(text)),
    h("div", { class: "sub" }, h("span", { class: "kind" }, gone || tag)),
  ];
}
const kindOf = (e) => (e.reading ? "reading" : ((e.kind === "logged" && PREFIX.find(([, p]) => p.test(e.text))) || [e.kind])[0]);

function renderFeed() {
  const items = ui.data ? ui.data.feed : ui.changes || [];
  const key = (e) => `${e.time}|${e.kind}|${e.text}`;
  const was = new Map([...$("feed").children].map((li) => [li.dataset.key, li.offsetTop]));
  $("feed").replaceChildren(...items.map((e) => h("li",
    { "data-key": key(e), class: [e.kind, e.reading && "reading", e.removed && "removed", ui.seen && !ui.seen.has(key(e)) && "new"].filter(Boolean).join(" ") },
    icon(kindOf(e)),
    h("div", { class: "what" }, entry(e)),
    h("div", { class: "side" }, h("time", {}, clock(e.time)), e.undo ? h("button", { class: "undo", title: "Undo", "aria-label": "Undo",
      onclick: act(async () => { await api(ui.name ? withProject("/api/undo") : "/api/undo", e.undo); await refresh(); listen(); }) },
    icon("undo")) : null))));
  if (!still.matches && ui.seen) { // the rest of the list glides down to make room
    for (const li of $("feed").children) {
      const moved = was.has(li.dataset.key) ? was.get(li.dataset.key) - li.offsetTop : 0;
      if (moved) li.animate([{ transform: `translateY(${moved}px)` }, { transform: "none" }],
        { duration: 450, easing: "cubic-bezier(.16, 1, .3, 1)" });
    }
  }
  if (!items.length) $("feed").append(h("li", { class: "none" }, "Nothing heard or logged yet."));
  ui.seen = new Set(items.map(key));
}

function table(head, rows) {
  return h("div", { class: "scroll" }, h("table", {},
    h("thead", {}, h("tr", {}, head.map((c) => h("th", {}, c)))),
    h("tbody", {}, rows.map((r) => h("tr", { class: ui.fresh && ui.fresh.has(r.key) && "fresh" }, r.map((c) => (c instanceof Node && c.tagName === "TD" ? c : h("td", {}, c))))))));
}
const num = (v) => h("td", { class: "num" }, show(v));

function sparkline(values) {
  if (values.length < 2) return "";
  const svg = Schematic.el("svg", { class: "spark", viewBox: "0 0 120 28", role: "img",
    "aria-label": `${values.length} readings` });
  const low = Math.min(...values), span = Math.max(...values) - low;
  const points = values.map((v, i) => [3 + (i * 114) / (values.length - 1), span ? 24 - ((v - low) / span) * 20 : 14]);
  Schematic.el("polyline", { points: points.join(" "), class: "wire", pathLength: 1 }, svg);
  for (const [cx, cy] of points) Schematic.el("circle", { cx, cy, r: 2, class: "node" }, svg);
  return svg;
}

const upload = act(async (files) => {
  for (const file of files) {
    const done = await api(`${withProject("/api/upload")}&name=${encodeURIComponent(file.name)}`, file);
    ui.photo = `photos/${done.saved}`;
    ui.mode = "photo";
  }
  await refresh();
});

const pretty = (math) => show(math).replace(/\*\*/g, "^").replace(/\s*\*\s*/g, " × ").replace(/\s*\/\s*/g, " / ")
  .replace(/(?<![\deE.][eE])\s*\+\s*/g, " + ");
const isHighres = (path) => path.startsWith("photos/hires-");

function film(data) {
  return h("div", { class: "film" },
    data.photos.map((p, i) => h("button", { "aria-pressed": String(ui.mode === "photo" && p === ui.photo),
      onclick: () => { ui.photo = p; ui.mode = "photo"; render(); } },
    h("img", { src: fileUrl(p), alt: `${isHighres(p) ? "High-res photo" : "Capture"} ${i + 1}`, loading: "lazy" }),
      isHighres(p) ? h("span", { class: "hires" }, "HI-RES") : null)),
    ui.name && h("label", {}, icon("photo"), "Add photo", h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", multiple: true,
      onchange: (e) => upload([...e.target.files]) })));
}

function stage(data) {
  const map = data.map;
  const pick = (ref) => { ui.picked = ref; render(); };
  const state = { highlight: map.highlight, picked: ui.picked, draw: ui.drawn === ui.name ? ui.fresh : "all" };
  if (!state.highlight) {
    const said = data.feed.find((e) => map.components.some((c) => e.text.split(/\W+/).includes(c.ref)));
    if (said) state.highlight = map.components.find((c) => said.text.split(/\W+/).includes(c.ref)).ref;
  }
  const box = h("div", { class: "stage marks" });
  const mount = (svg) => { box.append(svg); Schematic.lens(box, svg); };
  if (ui.mode === "schematic") {
    if (!map.components.length) return empty("No schematic yet", "Ask Friday to look at your board, or to save a circuit.", "schematic");
    ui.drawn = ui.name;
    mount(Schematic.ladder(map, state, pick));
  } else {
    if (!data.photos.length) return empty("No photos yet", "Say “log this” with the glasses, drop a photo here, or use Add photo.", "photo");
    if (!data.photos.includes(ui.photo)) ui.photo = data.photos[0];
    const path = ui.photo, image = new Image();
    image.onload = () => mount(Schematic.photo(map, fileUrl(path), path, image.naturalWidth, image.naturalHeight, state, pick));
    image.onerror = () => box.append(empty("This photo can't be shown", path, "photo"));
    image.src = fileUrl(path);
  }
  return box;
}

const VIEWS = {
  Map(data) {
    const part = data.map.components.find((c) => c.ref === ui.picked);
    const shown = data.photos.includes(ui.photo) ? ui.photo : data.photos[0];
    const label = ui.mode === "schematic" ? "Schematic" : shown && isHighres(shown) ? "Photo hi-res" : "Photo";
    const toggle = h("div", { class: "bar-row" }, h("span", { class: "eyebrow" }, label), h("div", { class: "toggle" }, ["schematic", "photo"].map((m) => h("button",
      { "aria-pressed": String(ui.mode === m), onclick: () => { ui.mode = m; render(); } },
      m[0].toUpperCase() + m.slice(1)))));
    const latest = [...new Map(data.readings.map((r) => [r.name, r])).values()].slice(-3);
    return [
      toggle, stage(data),
      h("div", { class: "caption" },
        h("span", {}, ui.mode === "photo" && data.photos.length
          ? (isHighres(shown) ? "High-res photo." : "Live-stream or added photo.")
          : data.map.source ? `From ${data.map.source}. Dashed means low confidence.` : ""),
        h("span", {}, data.map.components.length ? "Move over the drawing to magnify. Click a part." : "")),
      part ? h("div", { class: "details", role: "status" }, h("strong", {}, `${part.ref} ${part.value}`),
        h("div", { class: "num" }, part.pins.map((p) => `${p.pin} → ${p.net}`).join("   ")),
        h("div", {}, part.confidence === null ? "No confidence score." :
          `Confidence ${part.confidence.toFixed(2)}${part.confidence < 0.8 ? ". Get closer to confirm." : ""}`)) : null,
      film(data),
      latest.length ? h("div", { class: "cards" }, latest.map((r) => h("div", { class: `card stat${ui.fresh.has(r.id) ? " fresh" : ""}` },
        h("div", { class: "big" }, h("span", {}, show(r.value), h("small", {}, unitText(r.unit)))),
        h("div", { class: "label" }, sym(r.id), about(r.name, r.id)))))
        : h("div", { class: "cards" }, empty("No readings yet", "Say “log this”.", "reading")),
    ];
  },
  Readings(data) {
    if (!data.readings.length) return empty("No readings yet", "Say “log this”.", "reading");
    const series = {};
    for (const r of data.readings) if (r.si !== null) (series[`${r.name} (${r.si_unit})`] ||= []).push(r.si);
    return [h("h3", {}, "Trends"),
      table(["Name", "Count", "Trend, oldest to newest"], Object.entries(series).map(([k, v]) => [h("td", {}, marked(k)), num(v.length), sparkline(v)])),
      h("h3", {}, "All readings"),
      table(["Label", "Part", "Board", "Name", "Value", "Unit", "Time", "Confidence"], [...data.readings].reverse().map((r) =>
        Object.assign([h("td", {}, sym(r.id)), h("td", {}, r.component ? sym(r.component) : ""), show(r.board), h("td", {}, marked(r.name)),
          h("td", { class: "num value" }, show(r.value)), unitText(r.unit), h("td", { class: "num quiet" }, show(r.time)),
          h("td", { class: "num doubt" }, doubt(r.confidence))], { key: r.id })))];
  },
  Calculations(data) {
    if (!data.calculations.length) return empty("No calculations yet", "Ask Friday to work something out from your readings.", "calc");
    return h("div", { class: "cards wide" }, [...data.calculations].reverse().map((c) => h("article",
      { class: `card${ui.fresh.has(c.id) ? " fresh" : ""}` },
      h("h2", {}, sym(c.id), " ", marked(c.label)), h("div", { class: "formula" }, pretty(c.expression)),
      h("dl", {}, c.inputs.flatMap((i) => [h("dt", {}, i.name), h("dd", {}, i.ref ? `${i.value} (${i.ref})` : i.value)])),
      h("div", { class: "result" }, `= ${c.result}`))));
  },
  Parts(data) {
    const out = [h("h3", {}, "Parts"), data.parts.length
      ? table(["ID", "Board", "Part", "Value", "Qty", "Notes"], data.parts.map((p) =>
        Object.assign([num(p.ID), show(p.Board), show(p.Part), num(p.Value), num(p.Qty), show(p.Notes)], { key: `part ${p.ID}` })))
      : empty("No parts yet", "Tell Friday what is on the board.", "part")];
    for (const b of data.bom) {
      out.push(h("h3", {}, `BOM from design ${b.design}`), table(["Value", "Footprint", "LCSC", "Qty", "References"],
        b.rows.map((r) => [num(r.Value), show(r.Footprint), num(r.LCSC), num(r.Qty), num(r.References)])));
    }
    out.push(h("h3", {}, "Notes"), data.notes.length
      ? table(["ID", "Board", "Note", "Time"], data.notes.map((n) => [num(n.ID), show(n.Board), show(n.Note), num(n.Time)]))
      : empty("No notes yet", "Say “note that…”.", "note"));
    return out;
  },
  Files(data) {
    const out = [];
    const list = (paths, name, attrs) => h("ul", { class: "files" }, paths.map((p) => h("li", {}, h("a", { href: fileUrl(p), ...attrs },
      name === "photo" ? h("img", { src: fileUrl(p), alt: "", loading: "lazy" }) : icon(name), p))));
    if (data.workbook) out.push(h("h3", {}, "Workbook"), list([data.workbook], "calc", {}));
    for (const [kind, title, name] of [["schematics", "Schematics", "schematic"], ["documents", "Datasheets", "file"],
      ["photos", "Board photos", "photo"], ["pcb", "PCB files", "board"]]) {
      const files = data.files.filter((f) => f.kind === kind);
      if (files.length) out.push(h("h3", {}, title), list(files.map((f) => f.path), name, { target: "_blank", rel: "noopener" }));
    }
    return out.length ? out : empty("No files yet", "Photos, schematics and datasheets in this project show up here.", "file");
  },
  PCB(data) {
    if (!data.designs.length) return empty("No PCB designs yet", "Ask Friday to design a board. Every design is a draft for your review.", "board");
    return data.designs.map((d) => h("article", { class: "card" },
      h("h2", {}, d.name, h("span", { class: "draft" }, "DRAFT")),
      h("p", { class: "hint" }, d.status), d.hazard ? h("div", { class: "hazard" }, d.hazard) : null,
      d.checks.length ? h("ul", { class: "checks" }, d.checks.map((c) => h("li", { class: c.ok ? "pass" : "fail" }, h("b", {}, c.name),
        h("span", {}, show(c.detail)), h("em", {}, icon(c.ok ? "check" : "cross"), c.ok ? "pass" : "fail")))) : null,
      h("div", { class: "renders" }, d.renders.map((p) => h("img", { src: fileUrl(p), alt: `${d.name} ${p.split("/").pop()}` }))),
      h("ul", {}, d.review.map((r) => h("li", {}, r))),
      h("div", { class: "links" }, d.files.map((p) => h("a", { class: "link", href: fileUrl(p) }, p.split("/").pop())))));
  },
};

const openTab = (t) => { ui.tab = t; render(); };
$("tabs").append(...TABS.map((t) => h("button", { role: "tab", "aria-controls": "view", onclick: () => openTab(t) }, t)),
  h("i", { class: "bar" }));
$("tabs").addEventListener("keydown", (e) => {
  const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!step) return;
  openTab(TABS[(TABS.indexOf(ui.tab) + step + TABS.length) % TABS.length]);
  $("tabs").children[TABS.indexOf(ui.tab)].focus();
});
function markTab() {
  TABS.forEach((t, i) => {
    $("tabs").children[i].setAttribute("aria-selected", String(t === ui.tab));
    $("tabs").children[i].tabIndex = t === ui.tab ? 0 : -1;
  });
  const tab = $("tabs").children[TABS.indexOf(ui.tab)];
  $("tabs").lastChild.style.transform = `translateX(${tab.offsetLeft + 12}px) scaleX(${(tab.offsetWidth - 24) / 100})`;
}
document.fonts.ready.then(markTab);

function render() {
  markTab();
  const view = $("view"), scroll = view.scrollTop;
  const none = { readings: [], calculations: [], parts: [], notes: [], bom: [], files: [], photos: [], designs: [],
    feed: [], workbook: null, map: { components: [], source: null } };
  const place = `${ui.name}|${ui.tab}|${ui.mode}`, moved = ui.place !== place; // a data update redraws without an entrance
  ui.place = place;
  ui.fresh ||= new Set();
  view.classList.toggle("enter", moved);
  view.replaceChildren(...[VIEWS[ui.tab](ui.data || none)].flat().filter(Boolean));
  view.scrollTop = moved ? 0 : scroll;
  ui.fresh.clear();
}

$("picker").addEventListener("change", (e) => choose(e.target.value));
$("load-sample").addEventListener("click", act(async () => { await choose((await api("/api/sample", {})).project); }));
$("remove-sample").addEventListener("click", act(async () => {
  await api("/api/sample/remove", {});
  ui.name = null;
  await refresh();
  listen();
}));
// What the ticked boxes will make, before making it. "schematics", "photos" and "pcb" are files, the rest are sheets.
function preview() {
  const on = [...document.querySelectorAll("#export-form fieldset input:checked")].map((i) => i.value);
  const zip = on.some((v) => ["schematics", "photos", "pcb"].includes(v));
  $("export-made").classList.remove("done");
  $("export-made").replaceChildren(icon(on.length ? "export" : "changed"), h("div", {},
    h("b", {}, on.length ? `${ui.name}.${zip ? "zip" : "xlsx"}` : "Nothing ticked"),
    h("span", { class: "hint" }, on.join(", ") || "Pick at least one thing to include.")));
  $("export-result").replaceChildren();
}
$("export-form").addEventListener("change", preview);
$("export").addEventListener("click", () => { preview(); $("dialog").showModal(); });
$("do-export").addEventListener("click", async () => {
  const include = [...document.querySelectorAll("#export-form input:checked")].map((i) => i.value);
  try {
    const made = await api(withProject("/api/export"), { include });
    $("export-made").classList.add("done");
    $("export-result").replaceChildren(h("span", {}, made.say), h("a", { class: "link on", href: fileUrl(made.path) }, "Download"));
  } catch (e) { $("export-result").textContent = e.message; }
});
$("excel").addEventListener("click", act(async () => {
  if (ui.local) await api(withProject("/api/open"), {});
  else location.href = fileUrl(ui.data.workbook);
}));
function fillSettings(s) {
  $("set-highres").checked = s.highres;
  $("pair-link").hidden = !ui.local;
  $("set-folder").value = s.folder;
  $("set-folder").readOnly = !ui.local;
  $("set-any").checked = s.any_camera;
  $("set-status").textContent = !s.highres ? "Off." : [s.problem || "On and watching.",
    s.last && `Last added: ${s.last}.`, s.skipped && `Last left alone: ${s.skipped}.`].filter(Boolean).join(" ");
}
$("settings").addEventListener("click", act(async () => {
  fillSettings(await api("/api/settings"));
  $("settings-dialog").showModal();
}));
$("set-save").addEventListener("click", async () => {
  try {
    fillSettings(await api("/api/settings", { highres: $("set-highres").checked, folder: $("set-folder").value,
      any_camera: $("set-any").checked }));
    await refresh();
  } catch (e) { $("set-status").textContent = e.message; }
});
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault();
  if (ui.name && e.dataTransfer.files.length) upload([...e.dataTransfer.files]);
});

act(async () => { await refresh(); listen(); })();
