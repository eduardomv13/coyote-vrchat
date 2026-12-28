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
let sent = 0;               // number of the last shock asked for: its answer carries it
let asked = false;          // this person asked to join, so a reconnection asks again by itself
let over = false;           // the link is finished: do not reconnect
let parked = false;         // the site gave this page's place away while the form was open: it connects again when the form is sent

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
    const refused = state?.you === "refused";
    nonce = null; state = null;
    if (e.code === 4001) return finish("The link was closed", "The person ended the remote control, or its time is up. Ask for a new link to continue.");
    if (e.code === 4002) return finish("This link is full", "Too many people have it open right now. Try again later.");
    if (e.code === 4003) return finish("You were removed", "The person removed you from the remote control.");
    if (e.code === 4005 && refused) { over = true; return dot("bad", "Closed"); }      // "Not this time" stays on the screen
    if (e.code === 4005 && !asked) { parked = true; return dot("warn", "Not joined"); }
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
    state = m;
    if (m.you === "allowed") for (const ch of "AB") {
      // program 1.8.0 (no "v") has one shock and one pause for both channels
      const one = m.c?.[ch] || { run: m.run, wait: m.wait };
      const c = channels[ch], now = performance.now();
      if (one.run > 0) { if (c.ends <= now) c.from = now; c.ends = now + 1000 * one.run; } else c.ends = 0;
      c.ready = now + 1000 * (one.wait || 0);
      if (one.hz && !c.hzTouched) c.hz.value = one.hz;
    }
    paint();
  } else if (m.t === "result") {
    result(m.text, m.ok ? "ok" : "bad");
    for (const ch of "AB") if (!m.id || channels[ch].asked === m.id) channels[ch].asked = 0;
    tick();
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
  if (parked) { parked = false; asked = true; connect(); }      // it asks as soon as the program says hello
  else ask();
  message("Waiting for an answer", "They see your name on their PC and have to let you in.");
});

// ---------------------------------------------------------------- a dial: three quarters of a circle around a number
const R = 46, CX = 60, CY = 56, START = 135, SWEEP = 270;       // degrees, clockwise from the right
const point = (deg) => [CX + R * Math.cos(deg * Math.PI / 180), CY + R * Math.sin(deg * Math.PI / 180)];

class Dial {
  constructor(box, name, unit, changed) {
    box.append($("dial").content.cloneNode(true));
    this.box = box; this.input = box.querySelector("input"); this.changed = changed;
    this.input.setAttribute("aria-label", name);
    box.querySelector(".name").textContent = name.split(", ").pop();
    box.querySelector(".unit").textContent = unit;
    const [x0, y0] = point(START), [x1, y1] = point(START + SWEEP);
    for (const path of box.querySelectorAll("path")) path.setAttribute("d", `M ${x0} ${y0} A ${R} ${R} 0 1 1 ${x1} ${y1}`);
    this.input.addEventListener("input", () => { this.draw(); changed(); });
    const ring = box.querySelector(".grab");
    ring.addEventListener("pointerdown", (e) => { ring.setPointerCapture(e.pointerId); this.drag(e, true); });
    ring.addEventListener("pointermove", (e) => { if (ring.hasPointerCapture(e.pointerId)) this.drag(e, false); });
  }
  get value() { return Number(this.input.value); }
  set value(v) { this.input.value = v; this.draw(); }
  set max(v) { this.input.max = v; this.draw(); }             // a value above the new maximum moves down by itself
  get share() { const min = Number(this.input.min), max = Number(this.input.max); return max > min ? (this.value - min) / (max - min) : 1; }
  drag(e, first) {
    const box = this.box.querySelector("svg").getBoundingClientRect(), scale = 120 / box.width;
    const angle = Math.atan2((e.clientY - box.top) * scale - CY, (e.clientX - box.left) * scale - CX) * 180 / Math.PI;
    let turn = (angle - START + 720) % 360;
    if (turn > SWEEP) turn = turn > SWEEP + (360 - SWEEP) / 2 ? 0 : SWEEP;       // the gap at the bottom: the nearer end
    const share = turn / SWEEP;
    if (!first && Math.abs(share - this.share) > 0.5) return;  // pulled across the gap: never jump from one end to the other
    const min = Number(this.input.min), max = Number(this.input.max), v = Math.round(min + share * (max - min));
    if (v !== this.value) { this.value = v; this.changed(); }
  }
  draw() {
    const share = this.share, [x, y] = point(START + SWEEP * share);
    this.box.querySelector(".fill").setAttribute("stroke-dasharray", `${Math.max(0.01, share * 100)} 200`);
    const knob = this.box.querySelector(".knob"); knob.setAttribute("cx", x); knob.setAttribute("cy", y);
    this.box.querySelector(".value").textContent = this.value;
  }
}

// ---------------------------------------------------------------- the two channels
const channels = {};
for (const ch of "AB") {
  const node = $("card").content.cloneNode(true).querySelector("article");
  const c = channels[ch] = { node, ends: 0, from: 0, ready: 0, asked: 0, hzTouched: false, set: false };
  node.querySelector("h2").textContent = `Channel ${ch}`;
  c.pct = new Dial(node.querySelector("[data-key=pct]"), `Channel ${ch}, Intensity`, "%", () => follow(ch));
  c.sec = new Dial(node.querySelector("[data-key=s]"), `Channel ${ch}, Duration`, "seconds", () => follow(ch));
  c.hz = node.querySelector(".hz input");
  c.hz.setAttribute("aria-label", `Channel ${ch}, Frequency in Hz`);
  c.hz.addEventListener("input", () => { c.hzTouched = true; labels(); });
  c.button = node.querySelector(".shock");
  c.button.addEventListener("click", () => shock(ch));
  $("cards").append(node);
}
$("both").addEventListener("click", () => shock("AB"));
$("stop").addEventListener("click", () => send({ t: "stop" }));

const separate = () => (state?.v || 1) >= 2;    // program 1.8.0 takes one power and duration for all channels

/** With program 1.8.0 the two cards move together, so that "Shock A + B" does what they show. */
function follow(ch) {
  if (separate()) return;
  const other = channels[ch === "A" ? "B" : "A"];
  other.pct.value = channels[ch].pct.value; other.sec.value = channels[ch].sec.value;
}

function paint() {
  if (!state) return tick();
  if (state.you === "waiting") return message("Waiting for an answer", "They see your name on their PC and have to let you in.");
  if (state.you === "refused") return message("Not this time", "They did not let you in.");
  if (state.you !== "allowed") return;
  for (const ch of "AB") {
    const c = channels[ch];
    c.node.hidden = !state.ch.includes(ch);
    c.pct.max = state.max_pct; c.sec.max = state.max_s;
    if (!c.set) { c.set = true; c.pct.value = Math.max(1, Math.round(state.max_pct / 3)); c.sec.value = Math.max(1, Math.round(state.max_s / 3)); }
    c.hz.max = state.max_hz || 100;         // a program that does not say so stops at 100 Hz
    c.node.querySelector(".hz").hidden = !state.hz;
  }
  if (!separate()) follow("A");
  $("both").hidden = state.ch.length < 2;
  labels();
  $("limits").textContent = `Their limits: ${state.max_pct}% intensity, ${state.max_s} s` + (state.pause ? `, ${state.pause} s between shocks` : "")
    + (separate() ? "" : ". Their program is an older version: both channels share the same settings.");
  show("control");
  tick();
}

function labels() { for (const ch of "AB") channels[ch].node.querySelector(".hz output").textContent = channels[ch].hz.value + " Hz"; }

function tick() {
  if ($("control").hidden) return;
  const now = performance.now();
  let anyRunning = false, bothFree = true;
  for (const ch of "AB") {
    const c = channels[ch], left = c.ends - now, pause = c.ready - now, span = c.button.querySelector("span");
    let text = `Shock ${ch}`, part = 0, label = ["ok", "Ready"], free = false;
    if (!state) { text = "Reconnecting…"; label = ["", "Offline"]; }
    else if (left > 0) {
      text = `Shocking… ${Math.ceil(left / 1000)} s`; part = left / Math.max(1, c.ends - c.from); label = ["on", "Shocking"]; anyRunning = true;
    } else if (!state.ready) { text = state.why || "Not ready"; label = ["", "Not ready"]; }
    else if (pause > 0) { text = `Wait ${Math.ceil(pause / 1000)} s`; part = pause / 1000 / Math.max(1, state.pause); label = ["", "Pause"]; }
    else if (c.asked) text = "Sending…";
    else free = true;
    c.button.disabled = !free; c.button.classList.toggle("on", left > 0);
    if (span.textContent !== text) span.textContent = text;
    c.button.querySelector("i").style.transform = `scaleX(${Math.min(1, part)})`;
    const tag = c.node.querySelector(".state"); tag.className = "state " + label[0];
    if (tag.textContent !== label[1]) tag.textContent = label[1];
    if (!free) bothFree = false;
  }
  $("both").disabled = !bothFree;
  $("stop").disabled = !anyRunning;
}
setInterval(tick, 100);

/** Asks for a shock on "A", "B" or "AB", each channel with what its card shows. One tap is one shock: the buttons wait for the answer. */
async function shock(which) {
  const id = ++sent, per = {};
  for (const ch of which) {
    const c = channels[ch];
    c.asked = id;
    per[ch] = { pct: c.pct.value, s: c.sec.value, ...(state.hz ? { hz: Number(c.hz.value) } : {}) };
  }
  result("Sending…");
  tick();
  const body = separate() ? { t: "shock", id, c: per } : { t: "shock", ch: which, pct: per[which[0]].pct, s: per[which[0]].s };
  const gone = await send(body);
  const forget = (text) => {
    if (![...which].some((ch) => channels[ch].asked === id)) return;         // it was answered
    for (const ch of which) if (channels[ch].asked === id) channels[ch].asked = 0;
    result(text, "bad"); tick();
  };
  if (!gone) forget("Not connected: nothing was sent.");
  else setTimeout(() => forget("No answer from their PC: the shock may not have happened."), ANSWER_MS);
}

addEventListener("hashchange", () => location.reload());   // another link pasted into the same tab
start();
