// Keeps a sealed copy of her chats in this browser and gives it back when the server has forgotten them. See deploy/keep.py.
// It stands between app.js and the server, so app.js needs no change.
const NAME = "baaji-chats", WAKING = "Baaji was asleep and is waking up. This can take half a minute…";
const ask = window.fetch.bind(window);
let last = Promise.resolve(), checked = false;

function sync(forget = []) {   // one at a time: server learns what it lacks, browser gets a fresh copy
  return (last = last.then(async () => {
    const response = await ask("/api/keep", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sealed: localStorage.getItem(NAME) ?? "", forget }) });
    if (!response.ok) return 0;
    const { sealed, restored } = await response.json();
    localStorage.setItem(NAME, sealed);
    return restored;
  }).catch(() => 0));
}

window.fetch = async (path, options = {}) => {
  if (!String(path).startsWith("/api/sessions")) return ask(path, options);
  if (!checked && localStorage.getItem(NAME)) { checked = true; await sync(); }
  const status = document.getElementById("status");
  let before = "";
  const slow = setTimeout(() => { before = status.textContent; if (before) status.textContent = WAKING; }, 10000);
  try {
    let response = await ask(path, options);
    if (response.status === 404 && (await sync())) response = await ask(path, options);
    if (!response.ok || !options.method) return response;
    if (options.method !== "DELETE") sync();
    else if (path === "/api/sessions") { await last; localStorage.removeItem(NAME); }
    else await sync([path.split("/").pop()]);
    return response;
  } finally {
    clearTimeout(slow);
    if (status.textContent === WAKING) status.textContent = before;   // app.js clears its own line
  }
};

// Smaller voice notes: quicker on a phone, and Modal sends uploads over 2 MB through the United States.
const Recorder = window.MediaRecorder;
if (Recorder) window.MediaRecorder = class extends Recorder { constructor(stream) { super(stream, { audioBitsPerSecond: 32000 }); } };
