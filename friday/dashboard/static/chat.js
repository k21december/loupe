"use strict";
// The chat panel. Uses h, api, ui, refresh, listen, choose and banner from app.js; all text goes in as textContent.
const talk = { busy: false, pending: [] };

// Measured values stand out in Friday's answers.
const VALUE = /(-?\d[\d.,]*\s?(?:[pnuµmkM]?(?:V|A|W|F|H|Hz|Ω)|[kM]?ohms?|%)(?![\w]))/;
const values = (text) => show(text).split(VALUE).map((part, i) => (i % 2 ? h("b", {}, part) : part));
const dots = () => h("span", { class: "dots", role: "img", "aria-label": "Friday is working" }, h("i"), h("i"), h("i"));

function chatLine(role, text, extra = {}) {
  const who = { you: "You", friday: "Friday", note: "Loupe", error: "Loupe" }[role];
  const body = h("div", { class: "body" }, role === "friday" ? values(text) : text);
  const content = h("div", {},
    extra.hazard ? h("div", { class: "danger" }, extra.hazard) : null, body,
    (extra.work || []).map((w) => h("div", { class: "work" }, w)),
    extra.change ? h("button", { type: "button", onclick: act(async () => {
      await api("/api/undo", { change: extra.change });
      await refresh();
      listen();
      await loadChat();
    }) }, "Undo") : null);
  return { row: h("li", { class: role }, h("span", { class: "who" }, who), content), content, body };
}

function confirmCard(action) {
  const answer = (path) => act(async () => {
    await api(path, { id: action.id });
    await refresh();
    listen(); // the open project may be the one that just moved
    await loadChat();
  });
  return h("li", { class: "confirm" },
    h("strong", {}, `${action.title}?`),
    h("ul", {}, action.details.map((d) => h("li", {}, d))),
    h("div", {},
      h("button", { type: "button", class: "go", onclick: answer("/api/chat/confirm") }, "Confirm"),
      h("button", { type: "button", onclick: answer("/api/chat/cancel") }, "Cancel"),
      h("span", { class: "hint" }, "Moves to the trash. You can Undo it.")));
}

const toEnd = () => { $("chat-log").scrollTop = $("chat-log").scrollHeight; };

function setBusy(busy) {
  talk.busy = busy;
  $("chat-send").disabled = busy;
  $("chat-new").disabled = busy;
  $("chat-stop").hidden = !busy;
}

async function loadChat() {
  const state = await api("/api/chat");
  const lines = state.messages.map((m) => chatLine(m.role, m.text, m).row);
  if (!state.ready) lines.push(chatLine("error", "Claude Code isn't installed on this computer, so chat is off.").row);
  if (!lines.length) {
    lines.push(h("li", { class: "none" }, "Same Friday as the glasses. Changes show up in the live feed, and deleting always asks first."));
  }
  $("chat-log").replaceChildren(...lines, ...state.pending.map(confirmCard));
  setBusy(state.busy);
  toEnd();
  if (state.busy) setTimeout(act(loadChat), 1500); // a reply started elsewhere, or before a reload
}

function scope() {
  $("chat-scope").textContent = ui.name ? `Project: ${ui.name}` : "No project open";
}

async function sendChat(message) {
  const log = $("chat-log");
  log.querySelector(".none")?.remove();
  const mine = chatLine("you", message);
  const reply = chatLine("friday", "");
  reply.body.append(dots());
  for (const line of [mine, reply]) line.row.classList.add("in");
  log.append(mine.row, reply.row);
  toEnd();
  setBusy(true);
  let text = "";
  try {
    const url = ui.name ? withProject("/api/chat") : "/api/chat";
    const response = await fetch(url, { method: "POST", headers: { "X-Loupe": "1" }, body: JSON.stringify({ message }) });
    if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || `The computer answered ${response.status}.`);
    const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const parts = buffer.split("\n");
      buffer = parts.pop();
      for (const event of parts.filter(Boolean).map((p) => JSON.parse(p))) {
        if (event.type === "delta") reply.body.textContent = (text += event.text);
        if (event.type === "hazard") reply.content.prepend(h("div", { class: "danger" }, event.text));
        if (event.type === "work") reply.content.append(h("div", { class: "work" }, event.text));
        if (event.type === "error") log.append(chatLine("error", event.text).row);
        toEnd();
      }
    }
  } catch (e) {
    log.append(chatLine("error", e.message).row);
    if (!$("chat-input").value) $("chat-input").value = message;
    setBusy(false);
    toEnd();
    return;
  }
  setBusy(false);
  await refresh();
  listen();
  await loadChat();
}

$("chat-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const message = $("chat-input").value.trim();
  if (!message || talk.busy) return;
  $("chat-input").value = "";
  act(sendChat)(message);
});
$("chat-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("chat-form").requestSubmit();
  }
});
$("chat-stop").addEventListener("click", act(async () => { await api("/api/chat/stop", {}); }));
$("chat-new").addEventListener("click", act(async () => { await api("/api/chat/new", {}); await loadChat(); }));
$("chat-size").addEventListener("click", () => {
  const tall = $("chat").classList.toggle("tall");
  $("chat-size").textContent = tall ? "Shorter" : "Taller";
  $("chat-size").setAttribute("aria-expanded", String(tall));
  toEnd();
});
new MutationObserver(scope).observe($("picker"), { childList: true });
scope();
act(loadChat)();
