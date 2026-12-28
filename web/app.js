// The chat page. It only draws what the server sends; every decision is made in baaji/coach.py.
const $ = (id) => document.getElementById(id);
const state = { session: null, profile: null, checkInHours: 48, language: "en" };

// ---------------------------------------------------------------- server
async function call(path, options = {}) {
  const json = options.body && !(options.body instanceof FormData);
  const response = await fetch(path, { ...options, headers: json ? { "Content-Type": "application/json" } : {} });
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail || "The server did not answer.");
  return response;
}
const post = (path, body) => call(path, { method: "POST", body: JSON.stringify(body) }).then((r) => r.json());

// ---------------------------------------------------------------- drawing
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

const htmlLang = { en: "en", hinglish: "hi-Latn", hi: "hi", ur: "ur" };
const paragraph = (text) => el("p", { textContent: text, dir: "auto" });
const storyKind = { story: "A real story, name changed", theme: "Pattern across interviews", technique: "A method, not one woman's story" };
const outcome = { accepted: "She was heard", partly: "A partial yes", refused: "She was refused", apology: "He apologised", ongoing: "Still going on",
  moved: "She made the move", getting_ready: "She is getting ready to move", hired: "She got the job", worked_out: "It worked out",
  accepted_with_conditions: "Yes, with a condition", went_along: "She went along with it", mixed: "Mixed results", mostly_refused: "Mostly refused", unknown: "Ending not recorded" };

const extras = {   // what each kind of message shows besides its text
  story: (m) => ({ before: el("div", { className: "tags" },
    el("span", { textContent: m.meta.source === "ledby_case_study" ? "A LedBy teaching case" : storyKind[m.meta.kind] }),
    outcome[m.meta.outcome] ? el("span", { textContent: outcome[m.meta.outcome] }) : null,
    el("span", { className: "pending", textContent: "Not yet checked by a facilitator" })) }),
  line: (m) => ({ before: el("span", { className: "name", textContent: m.meta.title }) }),
  objection: (m) => ({ before: el("span", { className: "name", textContent: m.meta.persona }) }),
  meter: (m) => ({ after: el("div", { className: "bars" }, ...m.meta.bars.flatMap((b) => [
    el("span", { textContent: b.label }),
    el("div", { className: "track", role: "meter", ariaLabel: b.label, ariaValueNow: Math.round(b.value * 100), ariaValueMin: 0, ariaValueMax: 100 },
      Object.assign(el("i"), { style: `width:${Math.max(b.value * 100, 3)}%` }))])) }),
  safety: (m) => ({ after: el("ul", { className: "helplines" }, ...m.meta.helplines.map((h) => {
    const web = h.number.includes(".");
    return el("li", {}, el("a", { textContent: h.number, className: web ? "long" : "", href: web ? `https://${h.number}` : `tel:${h.number}` }), el("span", { textContent: h.name }));
  })) }),
  contacts: (m) => ({ after: el("ul", { className: "contact-cards" }, ...m.meta.contacts.map((c) => el("li", {},
    el("b", { textContent: c.name, dir: "auto" }),
    el("div", { className: "tags" }, ...c.tags.map((t) => el("span", { textContent: t }))),
    c.match ? el("p", { className: "match", textContent: c.match, dir: "auto" }) : null,
    paragraph(c.about),
    el("div", { className: "links" }, ...c.links.map((l) =>
      el("a", { className: l.app, textContent: l.label, href: l.url, target: "_blank", rel: "noopener noreferrer", ariaLabel: `${l.label}: ${c.name}` })))))) }),
};

const mine = (text) => el("div", { className: `msg me${text ? "" : " hidden-words"}` }, paragraph(text ?? "Your message is not kept, for your safety."));

function draw(message) {
  if (message.role === "me") return add(mine(message.text));
  const { before, after } = extras[message.kind]?.(message) ?? {};
  const isScript = message.kind === "script";
  const body = isScript
    ? [el("h3", { textContent: message.text }), el("dl", {}, ...message.meta.rows.flatMap((r) => [
        el("dt", { textContent: r.title, dir: "auto" }), el("dd", { textContent: r.text, dir: "auto" })]))]
    : [paragraph(message.text)];
  const english = message.english && !isScript ? el("p", { className: "english", textContent: message.english }) : null;
  const copyText = isScript ? message.meta.rows.map((r) => `${r.title}: ${r.text}`).join("\n") : message.text;
  const tools = el("div", { className: "tools" },
    isScript ? null : el("button", { textContent: "Listen", onclick: () => speak([message]) }),
    ["line", "script"].includes(message.kind) ? el("button", { textContent: "Copy", onclick: (e) => copy(copyText, e.target) }) : null);
  const bubble = el("div", { className: `msg ${message.role} ${message.kind}`, lang: htmlLang[state.language] }, before, ...body, english, after, tools);
  if (state.language === "ur") bubble.dir = "rtl";
  add(bubble);
}

function add(node) {
  $("log").append(node);
  $("log").scrollTop = $("log").scrollHeight;
}

function show(reply) {
  Object.assign(state, { session: reply.session, language: reply.language });
  $("english-toggle").hidden = reply.language === "en";
  reply.messages.forEach(draw);
  $("choices").replaceChildren(...reply.choices.map((c, i) =>
    el("button", { textContent: c.label, className: i ? "" : "first", lang: htmlLang[state.language], onclick: () => send({ choice: c.id }, c.label) })));
  if (reply.stage === "waiting")
    $("choices").append(el("button", { className: "demo", textContent: `Demo: skip the ${state.checkInHours} hours`, onclick: checkIn }));
  $("log").scrollTop = $("log").scrollHeight;   // again: the buttons above took some room
  explain(reply.trace);
  if ($("read-aloud").checked) speak(reply.messages);
}

async function copy(text, button) {
  await navigator.clipboard.writeText(text);
  button.textContent = "Copied";
  setTimeout(() => (button.textContent = "Copy"), 1500);
}

// ---------------------------------------------------------------- how Baaji decided
function explain(trace) {
  if (!trace.safety && !trace.scores) return;
  const rows = [el("h2", { textContent: "How Baaji decided" }), paragraph("For the demo audience. She does not see this.")];
  const section = (title, ...lines) => rows.push(el("h3", { textContent: title }), ...lines.map(paragraph));
  const s = trace.safety;
  if (s) section("1. Is it safe to coach?", `Sorted as: ${s.label.replaceAll("_", " ")}`, `Decided by: ${{ category: "the category question", danger: "the danger question", phrase: "a clear phrase", guard: "Qwen3Guard" }[s.layer]}`, `Category question, chance she needs a person: ${Math.round(s.score * 100)}%`, `Danger question, chance of yes: ${Math.round(s.danger * 100)}%`, `${trace.safety_ms} ms`);
  if (trace.route) section("2. Which conversation?", trace.route.topic ? trace.route.topic.replaceAll("_", " ") : `Not sure, asked her. Closest: ${trace.route.options.join(", ") || "none"}`, `${trace.route_ms} ms`);
  if (trace.scores) section("2. How strong was her reply?", ...Object.entries(trace.scores).map(([k, v]) => `${k}: ${v} of 2`), `${trace.score_ms} ms`);
  if (trace.writer) section("3. Opening words, by the model", trace.writer.draft, trace.writer.rejected ? `Not shown: ${trace.writer.rejected}. The written opening was used.` : "Passed the quality check.");
  $("details").replaceChildren(...rows);
  $("details-button").hidden = false;
}

// ---------------------------------------------------------------- talking to Baaji
async function busy(label, work) {
  $("status").textContent = label;
  $("send").disabled = $("mic").disabled = $("chats").inert = true;   // one reply at a time, in the chat it belongs to
  try { return await work(); }
  catch (error) { $("status").textContent = `${error.message} Your message was not lost, please try again.`; return null; }
  finally { $("send").disabled = $("mic").disabled = $("chats").inert = false; if ($("status").textContent === label) $("status").textContent = ""; }
}

async function send(body, label) {
  const bubble = mine(label);
  add(bubble);
  const reply = await busy("Baaji is thinking…", () => post(`/api/sessions/${state.session}/messages`, body));
  if (reply) return show(reply), listChats();
  bubble.remove();
  if (body.text) $("text").value = body.text;
}

async function checkIn() {
  const reply = await busy("Two days later…", () => post(`/api/sessions/${state.session}/check-in`, {}));
  if (reply) show(reply), listChats();
}

// ---------------------------------------------------------------- chats
const when = (seconds) => {
  const date = new Date(seconds * 1000);
  const today = date.toDateString() === new Date().toDateString();
  return date.toLocaleString([], today ? { hour: "2-digit", minute: "2-digit" } : { day: "numeric", month: "short" });
};

async function listChats() {
  const chats = await call("/api/sessions").then((r) => r.json());
  $("chat-list").replaceChildren(...chats.map((c) => el("li", { className: c.id === state.session ? "current" : "" },
    el("button", { className: "open", onclick: () => openChat(c.id) }, el("span", { textContent: c.title, dir: "auto" }), el("small", { textContent: when(c.updated) })),
    el("button", { className: "remove", textContent: "×", ariaLabel: `Delete the chat "${c.title}"`, onclick: () => removeChat(c) }))));
  return chats;
}

function enter(reply) {   // clears the page and draws one chat, new or old
  playing?.pause();
  $("welcome").hidden = true;
  $("chat").hidden = $("forget").hidden = $("menu").hidden = false;
  $("log").replaceChildren();
  $("details").hidden = $("details-button").hidden = true;
  $("details-button").setAttribute("aria-expanded", false);
  $("status").textContent = $("text").value = "";
  toggleChats(false);
  show(reply);
  $("text").focus();
}

async function openChat(id) {
  const chat = await call(`/api/sessions/${id}`).then((r) => r.json());
  state.profile = chat.profile;
  enter(chat);
  listChats();
}

async function newChat() {   // same name, language and consent as the chat before it
  enter(await post("/api/sessions", state.profile));
  $("choices").replaceChildren(...[...$("starters").content.cloneNode(true).children].map((b) =>
    Object.assign(b, { dir: "auto", onclick: () => send({ text: b.textContent }, b.textContent) })));
  listChats();
}

async function removeChat({ id, title }) {
  if (!(await confirmed("Delete this chat?", `"${title}" and its check-in, advisor request and shared story will be removed. It cannot be undone.`))) return;
  await call(`/api/sessions/${id}`, { method: "DELETE" });
  const left = await listChats();
  if (id !== state.session) return;
  left.length ? openChat(left[0].id) : newChat();
}

function confirmed(title, text) {
  const dialog = $("confirm-forget");
  dialog.querySelector("h2").textContent = title;
  dialog.querySelector("p").textContent = text;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((done) => dialog.addEventListener("close", () => done(dialog.returnValue === "delete"), { once: true }));
}

function toggleChats(open) {   // only matters on narrow screens; wide ones always show the list
  $("chats").classList.toggle("open", open);
  $("menu").setAttribute("aria-expanded", open);
}

$("new-chat").addEventListener("click", () => {
  if ($("log").querySelector(".me")) return newChat();
  toggleChats(false);   // this chat is still empty, so use it
  $("text").focus();
});
$("menu").addEventListener("click", () => toggleChats(!$("chats").classList.contains("open")));

$("start").addEventListener("submit", async (event) => {
  event.preventDefault();
  const consent = Object.fromEntries(["use_coach", "share_playbook", "share_research"].map((id) => [id, $(id).checked]));
  state.profile = { name: $("name").value.trim(), language: $("language").value || null, consent };
  newChat();
});

$("composer").addEventListener("submit", (event) => {
  event.preventDefault();
  const text = $("text").value.trim();
  if (!text || $("send").disabled) return;
  $("text").value = "";
  send({ text }, text);
});
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); }
});

// ---------------------------------------------------------------- voice
let recorder = null;
$("mic").addEventListener("click", async () => {
  if (recorder) return recorder.stop();
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch { return void ($("status").textContent = "The microphone is blocked. Allow it in the browser, or type instead."); }
  const parts = [];
  recorder = new MediaRecorder(stream);
  recorder.ondataavailable = (e) => parts.push(e.data);
  recorder.onstop = async () => {
    stream.getTracks().forEach((t) => t.stop());
    recorder = null;
    $("mic").classList.remove("on");
    transcribe(new Blob(parts));
  };
  recorder.start();
  $("mic").classList.add("on");
  $("status").textContent = "Recording. Press the microphone again when you are done.";
});

// The words go into the text box first, so she can correct them before Baaji answers.
async function transcribe(blob) {
  const form = new FormData();
  form.append("audio", blob, "voice-note");
  // Told "English", Whisper drops Hindi words, so say nothing unless she chose a language or already writes in another one.
  const spoken = state.profile.language || (state.language === "en" ? "" : state.language);
  const heard = await busy("Listening to your voice note…", () =>
    call(`/api/transcribe${spoken ? `?language=${spoken}` : ""}`, { method: "POST", body: form }).then((r) => r.json()));
  if (!heard) return;
  $("text").value = heard.text;
  $("text").focus();
  $("status").textContent = heard.text ? "This is what I heard. Correct it if needed, then press Send." : "I could not hear any words. Please try again.";
}

let playing = null;
async function speak(messages) {
  playing?.pause();
  const player = (playing = new Audio());
  for (const m of messages) {
    const sound = await call("/api/speak", { method: "POST", body: JSON.stringify(m.speak) }).then((r) => r.blob()).catch(() => null);
    if (!sound || playing !== player) return;
    player.src = URL.createObjectURL(sound);
    await player.play().catch(() => null);
    await new Promise((done) => { player.onended = player.onpause = done; });
  }
}

// ---------------------------------------------------------------- top bar
$("show-english").addEventListener("change", (e) => document.body.classList.toggle("english-on", e.target.checked));
$("details-button").addEventListener("click", (e) => {
  $("details").hidden = !$("details").hidden;
  e.target.setAttribute("aria-expanded", !$("details").hidden);
});
$("forget").addEventListener("click", async () => {
  if (!(await confirmed("Delete everything?", "This removes all your chats, check-ins, advisor requests and shared stories. It cannot be undone."))) return;
  await call("/api/sessions", { method: "DELETE" });
  location.reload();
});

const settings = await call("/api/config").then((r) => r.json());
$("name").value = settings.name;
state.checkInHours = settings.check_in_hours;
$("shared-notice").hidden = !settings.shared;
if (settings.where) $("shared-where").textContent = settings.where;   // a server says where it keeps things, see deploy/
$("local-notice").hidden = settings.shared;
const [latest] = await listChats();
if (latest) openChat(latest.id);   // she has been here before: back to her last chat
