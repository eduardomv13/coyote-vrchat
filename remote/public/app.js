// The page of the remote control. The link is  https://<site>/#<room>.<secret>  : the part after the "#" never leaves the
// browser. Every command is signed with that secret (HMAC-SHA256 over the challenge of this connection, a counter and the
// text), so the PC program can tell that it comes from somebody who has the link, and that nobody is repeating it.
const $ = (id) => document.getElementById(id);
const PING_MS = 25000, ANSWER_MS = 5000;

const link = /^#([0-9a-f]{24})\.([A-Za-z0-9]{22})$/.exec(location.hash);
const memory = (() => {     // private windows may refuse to store anything
  try { localStorage.setItem("coyote-test", "1"); localStorage.removeItem("coyote-test"); return localStorage; } catch { return null; }
})();

let ws = null, key = null, nonce = null, counter = 0, retry = 1000;
let state = null;           // the last "state" from the PC program
let readyAt = 0, shockEnds = 0, shockFrom = 0, answerTimer = 0;
let asked = false;          // this person asked to join, so a reconnection asks again by itself
let over = false;           // the link is finished: do not reconnect

const hex = (bytes) => [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
const sign = async (text) => hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(text)));

// ---------------------------------------------------------------- who is this (the program remembers who was let in)
// A random number kept in this browser, mixed with the secret of the link: it means nothing on another link.
let who = "";
async function identify() {
  let id = memory?.getItem("coyote-who");
  if (!/^[0-9a-f]{32}$/.test(id || "")) {
    id = hex(crypto.getRandomValues(new Uint8Array(16)));
    memory?.setItem("coyote-who", id);
  }
  who = (await sign("who " + id)).slice(0, 32);
}

// ---------------------------------------------------------------- what is on the screen
function dot(kind, text) { $("link").className = "dot " + kind; $("link").textContent = text; }

function show(part) { for (const id of ["message", "join", "control"]) $(id).hidden = id !== part; }

function message(title, text) { $("message-title").textContent = title; $("message-text").textContent = text; show("message"); }

function result(text, kind = "") { $("result").textContent = text || "\u00a0"; $("result").className = kind; }

function finish(title, text) { over = true; dot("bad", "Closed"); message(title, text); }

// ---------------------------------------------------------------- the connection
async function start() {
  if (!link) { dot("bad", "No link"); return message("This link is not complete", "Ask for the whole link again, and open it exactly as it was sent."); }
  key = await crypto.subtle.importKey("raw", new TextEncoder().encode(link[2]), { name: "HMAC", hash: "SHA-256" }, false, ["sign"]);
  await identify();
  $("name").value = memory?.getItem("coyote-name") || "";
  connect();
  setInterval(() => { if (ws?.readyState === WebSocket.OPEN) ws.send("ping"); }, PING_MS);
}

function connect() {
  dot("warn", "Connecting…");
  const socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/${link[1]}`);
  ws = socket;
  socket.onmessage = (e) => { if (ws === socket && e.data !== "pong") receive(e.data); };
  socket.onclose = (e) => {
    if (ws !== socket || over) return;
    nonce = null; state = null;
    if (e.code === 4001) return finish("The link was closed", "The person ended the remote control, or its time is up. Ask for a new link to continue.");
    if (e.code === 4002) return finish("This link is full", "Too many people have it open right now. Try again later.");
    if (e.code === 4003) return finish("You were removed", "The person removed you from the remote control.");
    dot("bad", "Reconnecting…");
    paint();
    setTimeout(connect, retry);
    retry = Math.min(retry * 2, 15000);
  };
}

function receive(text) {
  let m;
  try { m = JSON.parse(text); } catch { return; }
  if (m.t === "offline") {
    nonce = null; state = null;
    dot("warn", "Offline");
    message("They are offline", "The program on their PC is closed or has no internet. This page continues by itself when it is back.");
  } else if (m.t === "hello") {
    nonce = String(m.nonce); counter = 0; retry = 1000;
    $("owner").textContent = m.owner ? `${m.owner}'s Coyote` : "\u00a0";
    dot("ok", "Connected");
    if (asked) ask(); else { show("join"); }
  } else if (m.t === "state") {
    const now = performance.now();
    state = m;
    readyAt = now + 1000 * (m.wait || 0);
    if (m.run > 0) { if (shockEnds <= now) shockFrom = now; shockEnds = now + 1000 * m.run; } else shockEnds = 0;
    paint();
  } else if (m.t === "result") {
    clearTimeout(answerTimer);
    result(m.text, m.ok ? "ok" : "bad");
  }
}

// one after the other: the program refuses a command whose counter is not higher than the last one
let queue = Promise.resolve();
function send(body) { return (queue = queue.then(() => post(body), () => post(body))); }

async function post(body) {
  if (nonce === null || ws?.readyState !== WebSocket.OPEN) return false;
  const socket = ws, n = ++counter, b = JSON.stringify(body);
  const m = await sign(`${nonce}\n${n}\n${b}`);
  if (ws !== socket || socket.readyState !== WebSocket.OPEN) return false;
  socket.send(JSON.stringify({ n, b, m }));
  return true;
}

// ---------------------------------------------------------------- joining
function ask() { asked = true; send({ t: "ask", name: $("name").value.trim(), who }); }

$("join").addEventListener("submit", (e) => {
  e.preventDefault();
  if (!$("name").value.trim()) return $("name").focus();
  memory?.setItem("coyote-name", $("name").value.trim());
  ask();
  message("Waiting for an answer", "They see your name on their PC and have to let you in.");
});

// ---------------------------------------------------------------- the controls
function chosen() { return document.querySelector("input[name=ch]:checked")?.value || ""; }

function paint() {
  if (!state) {
    if (!$("control").hidden) { $("shock").disabled = true; $("shock").classList.remove("on"); $("shock-text").textContent = "Reconnecting…"; }
    return;
  }
  if (state.you === "waiting") return message("Waiting for an answer", "They see your name on their PC and have to let you in.");
  if (state.you === "refused") return message("Not this time", "They did not let you in.");
  if (state.you !== "allowed") return;
  for (const radio of document.querySelectorAll("input[name=ch]")) {
    const ok = [...radio.value].every((c) => state.ch.includes(c));
    radio.parentElement.hidden = !ok;
    if (!ok) radio.checked = false;
  }
  if (!chosen() && state.ch) document.querySelector(`input[name=ch][value=${state.ch}]`).checked = true;
  for (const [id, max] of [["pct", state.max_pct], ["sec", state.max_s]]) {
    const first = !$(id).dataset.set;
    $(id).max = max;                                        // a value above the new maximum moves down by itself
    if (first) { $(id).value = Math.max(1, Math.round(max / 3)); $(id).dataset.set = "1"; }
    $(id).disabled = max <= 1;
  }
  labels();
  $("limits").textContent = `Their limits: ${state.max_pct}% power, ${state.max_s} s` + (state.pause ? `, ${state.pause} s between shocks` : "");
  show("control");
  tick();
}

function labels() { $("pct-out").textContent = $("pct").value + "%"; $("sec-out").textContent = $("sec").value + " s"; }
$("pct").addEventListener("input", labels);
$("sec").addEventListener("input", labels);

function tick() {
  if (!state || state.you !== "allowed") return;
  const now = performance.now(), running = shockEnds > now, waiting = readyAt > now;
  const button = $("shock");
  button.classList.toggle("on", running);
  button.disabled = running || waiting || !state.ready || !state.ch;
  let text = "Shock", part = 0;
  if (running) { text = `Shocking… ${Math.ceil((shockEnds - now) / 1000)} s`; part = (shockEnds - now) / Math.max(1, shockEnds - shockFrom); }
  else if (!state.ready) text = state.why || "Not ready";
  else if (!state.ch) text = "No channel is allowed";
  else if (waiting) { text = `Wait ${Math.ceil((readyAt - now) / 1000)} s`; part = (readyAt - now) / 1000 / Math.max(1, state.pause); }
  $("shock-text").textContent = text;
  $("bar").style.transform = `scaleX(${Math.min(1, part)})`;
  $("stop").hidden = !running;
}
setInterval(tick, 100);

$("shock").addEventListener("click", async () => {
  $("shock").disabled = true;                               // until the program answers: one tap is one shock
  readyAt = Math.max(readyAt, performance.now() + 700);
  result("Sending…");
  clearTimeout(answerTimer);
  answerTimer = setTimeout(() => result("No answer from their PC: the shock may not have happened.", "bad"), ANSWER_MS);
  if (!(await send({ t: "shock", ch: chosen(), pct: Number($("pct").value), s: Number($("sec").value) }))) {
    clearTimeout(answerTimer);
    result("Not connected: nothing was sent.", "bad");
  }
});
$("stop").addEventListener("click", () => send({ t: "stop" }));

addEventListener("hashchange", () => location.reload());   // another link pasted into the same tab
start();
