// The relay of the remote control: it passes short text messages between ONE PC program (the host) and the people who opened
// its link (the guests). It stores nothing and decides nothing: who may shock, how strong, how long and how often is decided
// by the PC program (coyote_vrc/remote.py), which also checks the signature of every message. The relay never sees the secret
// that signs them: it travels in the part of the link after the "#", which browsers do not send to the server.
//
// One room (a Durable Object) per link. The name of the room is the hash of the host's key, so only the program that made the
// link can be its host, and the relay does not need to remember any key.
import { DurableObject } from "cloudflare:workers";

const ROOM_PATH = /^\/ws\/([0-9a-f]{24})$/;
const MAX_GUESTS = 8;
const MAX_MESSAGE = 4096;           // characters
const RATE = 5, BURST = 20;         // messages per second a guest may keep up, and how many at once
const OPEN = 1;                     // WebSocket.readyState

// close codes the page and the program understand
const ENDED = 4001, FULL = 4002, REMOVED = 4003, REPLACED = 4004, TOO_FAST = 4008, TOO_BIG = 1009;

export default {
  async fetch(request, env) {
    const match = ROOM_PATH.exec(new URL(request.url).pathname);
    if (!match) return new Response("Not found", { status: 404 });
    if ((request.headers.get("Upgrade") || "").toLowerCase() !== "websocket")
      return new Response("This address only answers WebSocket connections", { status: 426 });
    const key = request.headers.get("X-Host-Key");
    if (key !== null && (await roomOf(key)) !== match[1]) return new Response("Wrong host key", { status: 403 });
    const room = env.ROOMS.get(env.ROOMS.idFromName(match[1]));
    return room.fetch(new Request(key === null ? "https://room/guest" : "https://room/host", request));
  },
};

/** The room of a host key: the first 24 hex digits of its SHA-256 (the program computes the same). */
async function roomOf(key) {
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(key)));
  return [...hash.slice(0, 12)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    // the pages say "ping" to keep their connection alive; this answers without waking the room up
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }

  open(tag) {
    return this.ctx.getWebSockets(tag).filter((ws) => ws.readyState === OPEN);
  }

  toHost(message) {
    for (const ws of this.open("host")) send(ws, JSON.stringify(message));
  }

  async fetch(request) {
    const isHost = new URL(request.url).pathname === "/host";
    const { 0: client, 1: server } = new WebSocketPair();
    const guests = this.open("guest");
    if (isHost) {
      for (const old of this.open("host")) old.close(REPLACED, "replaced");
      this.ctx.acceptWebSocket(server, ["host"]);
      server.serializeAttachment({ host: true });
      for (const ws of guests) send(server, JSON.stringify({ t: "join", g: ws.deserializeAttachment().g }));
    } else if (guests.length >= MAX_GUESTS) {
      server.accept();
      server.close(FULL, "full");
    } else {
      const g = crypto.randomUUID().replaceAll("-", "").slice(0, 12);
      this.ctx.acceptWebSocket(server, ["guest", g]);
      server.serializeAttachment({ g, left: BURST, at: Date.now() });
      if (this.open("host").length) this.toHost({ t: "join", g });
      else send(server, '{"t":"offline"}');
    }
    return new Response(null, { status: 101, webSocket: client });
  }

  webSocketMessage(ws, data) {
    if (typeof data !== "string" || data.length > MAX_MESSAGE) return ws.close(TOO_BIG, "too big");
    const me = ws.deserializeAttachment();
    if (!me.host) {
      const now = Date.now();
      me.left = Math.min(BURST, me.left + ((now - me.at) / 1000) * RATE) - 1;
      me.at = now;
      if (me.left < 0) return ws.close(TOO_FAST, "too fast");
      ws.serializeAttachment(me);
      return this.toHost({ t: "msg", g: me.g, d: data });
    }
    let m;
    try { m = JSON.parse(data); } catch { return; }
    if (!m || typeof m !== "object") return;
    if (m.t === "to" && typeof m.g === "string" && typeof m.d === "string") {
      for (const guest of this.open(m.g)) send(guest, m.d);
    } else if (m.t === "kick" && typeof m.g === "string") {
      for (const guest of this.open(m.g)) guest.close(REMOVED, "removed");
    } else if (m.t === "end") {
      for (const guest of this.open("guest")) guest.close(ENDED, "ended");
      ws.close(1000, "ended");
    }
  }

  webSocketClose(ws, code) { this.gone(ws, code); }
  webSocketError(ws) { this.gone(ws, 1011); }

  gone(ws, code) {
    // finish the closing handshake (codes such as 1005 and 1006 cannot be sent back)
    try { ws.close(code === 1000 || (code >= 3000 && code < 5000) ? code : 1000); } catch { /* already closed */ }
    const me = ws.deserializeAttachment() || {};
    if (!me.host) this.toHost({ t: "leave", g: me.g });
    else if (!this.open("host").some((other) => other !== ws))
      for (const guest of this.open("guest")) send(guest, '{"t":"offline"}');
  }
}

function send(ws, text) {
  try { ws.send(text); } catch { /* it just closed: its close event follows */ }
}
