"""Remote control: people who open an invitation link in their browser can give shocks, within the limits set here.

The link points to a small website (remote/ in the repository, on Cloudflare) whose only job is to pass messages between the
page and this program. EVERYTHING is decided here, on the user's PC:

  * off every time the program starts: the user makes a link, which dies when it is closed, when its time is up or when the
    program ends. A new link never opens an old one again.
  * the user lets every person in by hand, sees who did what, and can remove them.
  * one shock per tap, never above the power and duration limits of this module, with a pause between the shocks of a channel. The
    two channels are independent: each has its own power, duration, frequency and pause. On top of that
    the channel's ceiling, the rise limit and the latched emergency stop apply as for every other source: a shock is a timed
    minimum level (Controller.start_shocks), so it ends by itself on this PC even if the internet drops.
  * nothing is delivered unless the Coyote is connected.

Why the relay cannot fire a shock by itself: the link carries a secret after the "#", which browsers never send to a server.
Every message of a page is signed with it (HMAC-SHA256 over a challenge that is new for each connection, a counter and the
text), so a message that was made up, changed or repeated on the way is dropped. The room is named after the hash of a key
only this program has, so nobody else can take the host's place.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import math
import secrets
import string
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional
from urllib.parse import urlsplit

from . import __version__
from .control import ControlError, Controller
from .settings import Settings
from .shock import CHANNELS, ShockTrigger, describe

ALPHABET = string.ascii_letters + string.digits      # no "-" or "_": chat programs cut them off the end of a link
POLL_S = 0.25                # how often the state of the Coyote is looked at for the pages
RETRY_MIN_S, RETRY_MAX_S = 0.5, 15.0
MAX_BAD = 5                  # wrong signatures before a connection is closed
MAX_NAME = 20
MAX_EVENTS = 30
MIN_HZ, MAX_HZ = 10, 200     # the frequencies the page offers (the same as the panel's slider)
VERSION = 2                  # what this program understands; the page adapts: 1 (program 1.8.0) = one power for all channels, no Hz
ENDED, REMOVED, REPLACED = 4001, 4003, 4004          # close codes of the relay (worker.js)

WAITING, ALLOWED, REFUSED = "waiting", "allowed", "refused"


def room_of(host_key: str) -> str:
    """The room of a host key (the relay computes the same, so it accepts only this program as the host)."""
    return hashlib.sha256(host_key.encode()).hexdigest()[:24]


def sign(secret: str, nonce: str, n: int, body: str) -> str:
    return hmac.new(secret.encode(), f"{nonce}\n{n}\n{body}".encode(), hashlib.sha256).hexdigest()


def clean_name(value) -> str:
    """A name somebody typed on the page, safe to show: one line of printable characters."""
    text = "".join(c if c.isprintable() else " " for c in str(value)) if isinstance(value, str) else ""
    return " ".join(text.split())[:MAX_NAME].strip() or "Somebody"


def _whole(value, lo: int, hi: int) -> Optional[int]:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):      # an int can be too big for isfinite(), so it never gets there
        return None
    return int(round(max(lo, min(hi, value))))


def websocket_connect(url: str, host_key: str):
    """Opens the host's connection to the relay. Raises OSError, TimeoutError or a websockets exception."""
    from websockets.sync.client import connect

    # entered by hand, because the connection outlives this function (the thread closes it); works with every version >= 15
    # max_size: the relay passes on up to 4096 characters of a page, and JSON writes some of them with 6. A message over the limit
    # would close this connection, so it must be higher than anything a page can cause.
    return connect(url, additional_headers={"X-Host-Key": host_key, "X-Host-Slots": "1"}, user_agent_header=f"coyote-vrchat/{__version__}",
                   compression=None, open_timeout=10, close_timeout=2, ping_interval=20, ping_timeout=20,
                   max_size=65536).__enter__()


@dataclass
class Person:
    who: str                  # the identity of a browser on this link
    name: str
    state: str = WAITING
    shocks: int = 0
    last: str = ""
    removed: bool = False     # was let in and then taken out: their page is closed


@dataclass
class Guest:
    """One open page."""
    nonce: str
    last_n: int = 0
    bad: int = 0
    who: str = ""             # empty until it asks to join
    sent: Optional[tuple] = None
    keep: bool = False        # the relay was told to keep its place (see _push)


@dataclass
class Session:
    """One link."""
    url: str                  # wss://<site>/ws/<room>
    link: str
    host_key: str
    secret: str
    expires: float
    guests: Dict[str, Guest] = field(default_factory=dict)
    people: Dict[str, Person] = field(default_factory=dict)
    closed: threading.Event = field(default_factory=threading.Event)
    ws: object = None
    error: str = ""
    next_at: Dict[str, float] = field(default_factory=lambda: {"A": 0.0, "B": 0.0})    # no shock before this (the last one + pause)
    thread: Optional[threading.Thread] = None


class RemoteControl:
    def __init__(self, settings: Settings, control: Controller, shock: ShockTrigger, is_connected: Callable[[], bool],
                 connect: Callable = websocket_connect, clock=time.monotonic):
        self.settings = settings
        self.control = control
        self.shock = shock
        self._is_connected = is_connected
        self._connect = connect
        self._clock = clock
        self._lock = threading.RLock()
        self._session: Optional[Session] = None
        self._events: List[tuple] = []       # (time, text), newest last
        self.ended = ""                      # why the last link stopped working
        self.asks = 0                        # how many people asked to join since the start (the window rings for each)

    # ------------------------------------------------------------------ the link
    def open(self) -> str:
        """Makes a new link (and forgets the old one). Raises ControlError if the site's address is not usable."""
        site = urlsplit(self.settings.remote_url)
        if site.scheme not in ("https", "http") or not site.netloc:
            raise ControlError("the address of the remote control site is not valid")
        if site.scheme == "http" and site.hostname not in ("127.0.0.1", "localhost"):
            raise ControlError("the remote control site must use https")
        self.close("a new link was made")
        key, secret = (("".join(secrets.choice(ALPHABET) for _ in range(n))) for n in (43, 22))
        room = room_of(key)
        s = Session(url=f"{'wss' if site.scheme == 'https' else 'ws'}://{site.netloc}/ws/{room}",
                    link=f"{site.scheme}://{site.netloc}/#{room}.{secret}", host_key=key, secret=secret,
                    expires=self._clock() + 60 * self.settings.remote_minutes)
        with self._lock:
            self._session = s
            self._events = []
            self.ended = ""
        self.control.log(f"Remote control: new link, valid for {self.settings.remote_minutes} min")
        s.thread = threading.Thread(target=self._run, args=(s,), name="remote-control", daemon=True)
        s.thread.start()
        return s.link

    def close(self, reason: str = "closed here", wait: float = 0.0) -> None:
        """Ends the link: everybody is disconnected and a shock they started stops."""
        with self._lock:
            s, self._session = self._session, None
        if s is None:
            return
        self.ended = reason
        running = any(p.shocks for p in s.people.values()) and self._clock() < max(s.next_at.values())
        s.closed.set()               # its thread says goodbye to the relay
        self.control.log(f"Remote control: link ended ({reason})")
        if running:
            self._stop_shock("the remote control ended")
        if wait and s.thread is not None and s.thread is not threading.current_thread():
            s.thread.join(wait)

    def _run(self, s: Session) -> None:
        pause = RETRY_MIN_S
        while not s.closed.is_set():
            try:
                ws = self._connect(s.url, s.host_key)
            except Exception as exc:          # no internet, site down, wrong address...: keep trying until the time is up
                s.error = self._explain(exc)
                if self._expired(s) or s.closed.wait(pause):
                    break
                pause = min(pause * 2, RETRY_MAX_S)
                continue
            pause = RETRY_MIN_S
            with self._lock:
                s.ws, s.error = ws, ""
                s.guests.clear()              # the relay names everybody who is there again
            try:
                while not s.closed.is_set() and not self._expired(s):
                    try:
                        text = ws.recv(timeout=POLL_S)
                    except TimeoutError:
                        text = None
                    if text is not None:
                        self._on_relay(s, text)
                    self._push(s)
                self._send(s, {"t": "end"})
            except Exception as exc:
                s.error = self._explain(exc)
            finally:
                with self._lock:
                    s.ws = None
                    s.guests.clear()
                try:
                    ws.close()
                except Exception:
                    pass
            if not s.closed.is_set():
                self.control.log("Remote control: connection to the site lost, trying again")
                s.closed.wait(RETRY_MIN_S)

    def _expired(self, s: Session) -> bool:
        if self._clock() < s.expires:
            return False
        if self._session is s:
            self.close("its time was up")
        s.closed.set()
        return True

    @staticmethod
    def _explain(exc: Exception) -> str:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        if status is not None:
            return f"the site answered with error {status}"
        return f"no connection to the site ({type(exc).__name__})"

    # ------------------------------------------------------------------ messages
    def _send(self, s: Session, message: dict) -> None:
        ws = s.ws
        if ws is not None:
            ws.send(json.dumps(message, separators=(",", ":")))

    def _to_guest(self, s: Session, g: str, message: dict) -> None:
        self._send(s, {"t": "to", "g": g, "d": json.dumps(message, separators=(",", ":"))})

    def _on_relay(self, s: Session, text) -> None:
        try:
            m = json.loads(text)
            kind, g = m["t"], m["g"]
        except (ValueError, TypeError, KeyError):
            return
        if not isinstance(g, str):
            return
        if kind == "join":
            guest = s.guests[g] = Guest(nonce=secrets.token_hex(16))
            self._to_guest(s, g, {"t": "hello", "nonce": guest.nonce, "owner": self.settings.remote_name})
        elif kind == "leave":
            s.guests.pop(g, None)
        elif kind == "msg" and g in s.guests:
            body = self._verified(s, g, m.get("d"))
            if body is not None:
                self._on_guest(s, g, body)

    def _verified(self, s: Session, g: str, text) -> Optional[dict]:
        """The command inside a guest's message, or None if it is not signed with the link's secret or is a repetition."""
        guest = s.guests[g]
        try:
            m = json.loads(text)
            n, body, mac = m["n"], m["b"], m["m"]
            good = (type(n) is int and isinstance(body, str) and isinstance(mac, str) and n > guest.last_n
                    and hmac.compare_digest(sign(s.secret, guest.nonce, n, body).encode(), mac.encode()))
            command = json.loads(body) if good else None
        except (ValueError, TypeError, KeyError, RecursionError):
            good, command = False, None
        if good:
            guest.last_n = n
            return command if isinstance(command, dict) else None
        guest.bad += 1
        if guest.bad >= MAX_BAD:
            self._send(s, {"t": "kick", "g": g})
        return None

    def _on_guest(self, s: Session, g: str, body: dict) -> None:
        guest, kind = s.guests[g], body.get("t")
        if kind == "ask":
            who = body.get("who")
            if not isinstance(who, str) or len(who) != 32 or not who.isalnum():
                return
            with self._lock:
                guest.who, guest.sent = who, None
                person = s.people.get(who)
                if person is None:
                    if sum(p.state == WAITING for p in s.people.values()) >= 8:
                        return self._to_guest(s, g, {"t": "state", "you": REFUSED})
                    person = s.people[who] = Person(who, clean_name(body.get("name")))
                    self.asks += 1
                    self._event(f"{person.name} asks to join")
            return
        person = s.people.get(guest.who)
        if person is None or person.state != ALLOWED:
            return
        if kind == "shock":
            ok, text = self._fire(s, person, body)
            self._to_guest(s, g, {"t": "result", "ok": ok, "text": text, "id": body.get("id") if type(body.get("id")) is int else 0})
            for other in s.guests.values():       # everybody's buttons start counting again
                other.sent = None
        elif kind == "stop":
            if not self._stop_shock(f"stopped by {person.name}"):
                return               # nothing was running: no entry, or tapping Stop would push everything else out of the list
            for c in s.next_at:
                s.next_at[c] = min(s.next_at[c], self._clock() + self.settings.remote_pause_s)
            self._event(f"{person.name} stopped the shock")
            for other in s.guests.values():
                other.sent = None

    # ------------------------------------------------------------------ a shock
    def _not_ready(self) -> str:
        """Why no shock can be given right now (shown on the page), or ''."""
        if self.control.estopped:
            return "Stopped by the owner"
        if not self._is_connected():
            return "The Coyote is not connected"
        return ""

    def _channels(self) -> str:
        s = self.settings
        return "".join(c for c, on in (("A", s.remote_channel_a), ("B", s.remote_channel_b)) if on and self.control.cap("gui", c) > 0)

    def _plan(self, body: dict) -> Optional[dict]:
        """What a page asks for, as {"A": (percent, seconds, hz or None), "B": ...} inside the limits; None if it makes no sense.
        {"c": {"A": {"pct": 20, "s": 3, "hz": 60}, "B": {...}}} or, from a page for program 1.8.0, {"ch": "AB", "pct": 20, "s": 3}."""
        st, per = self.settings, body.get("c")
        if per is None and isinstance(body.get("ch"), str):
            per = {c: body for c in CHANNELS if c in body["ch"]}
        if not isinstance(per, dict) or not per:
            return None
        plan = {}
        for c in CHANNELS:
            if c not in per:
                continue
            want = per[c]
            if not isinstance(want, dict):
                return None
            pct, secs = _whole(want.get("pct"), 1, st.remote_max_pct), _whole(want.get("s"), 1, st.remote_max_s)
            hz = _whole(want["hz"], MIN_HZ, MAX_HZ) if st.remote_hz and want.get("hz") is not None else None
            if pct is None or secs is None:
                return None
            plan[c] = (pct, secs, hz)
        return plan or None

    def _fire(self, s: Session, person: Person, body: dict) -> tuple:
        ctl, plan = self.control, self._plan(body)
        if plan is None:
            return False, "That is not a shock"
        why = self._not_ready()
        if why:
            return False, why
        allowed = self._channels()
        plan = {c: want for c, want in plan.items() if c in allowed}
        if not plan:
            return False, "That channel is not allowed"
        now = self._clock()
        early = [c for c in plan if now < s.next_at[c]]
        if any(ctl.shock_active(c) for c in plan):
            return False, "A shock is already running"
        if early:
            return False, "Too soon: wait for the pause on " + " and ".join(early)
        try:
            ctl.start_shocks({c: (max(1, int(round(pct * ctl.cap("gui", c) / 100.0))), secs, hz)
                              for c, (pct, secs, hz) in plan.items()}, "remote")
        except ControlError as exc:
            return False, str(exc)
        for c, (_, secs, _) in plan.items():
            s.next_at[c] = self._clock() + secs + self.settings.remote_pause_s
        text = ", ".join(describe({c: want[:2]}) + (f" at {want[2]} Hz" if want[2] is not None else "") for c, want in plan.items())
        person.shocks += 1
        person.last = text
        self._event(f"{person.name}: {text}")
        if self.settings.remote_chatbox:
            self.shock.announce({c: want[:2] for c, want in plan.items()})   # numbers only: a typed name never goes to the chatbox
        return True, f"Done: {text}"

    def _stop_shock(self, reason: str) -> bool:
        if not self.control.stop_shock(reason):
            return False
        self.shock.clear_now()
        return True

    # ------------------------------------------------------------------ what the pages show
    def _push(self, s: Session) -> None:
        """Sends every page its state when something it shows has changed."""
        st, now = self.settings, self._clock()
        snap = self.control.snapshot()
        run = snap["shock"]["remaining"]
        wait = {c: max(0.0, s.next_at[c] - now) for c in CHANNELS}
        why, chans = self._not_ready(), self._channels()
        common = (st.remote_max_pct, st.remote_max_s, st.remote_pause_s, st.remote_hz, chans, why,
                  tuple(run[c] > 0 for c in CHANNELS), tuple(wait[c] > 0 for c in CHANNELS))
        with self._lock:
            guests = [(g, guest, s.people.get(guest.who)) for g, guest in s.guests.items()]
        for g, guest, person in guests:
            # the link has 8 places: only people who wait for an answer or were let in keep theirs when somebody else opens it
            keep = person is not None and person.state != REFUSED
            if keep != guest.keep:
                guest.keep = keep
                self._send(s, {"t": "keep", "g": g, "on": keep})
            if person is None:
                continue
            if person.removed:
                self._send(s, {"t": "kick", "g": g})
                continue
            key = (person.state,) + (common if person.state == ALLOWED else ())
            if key == guest.sent:
                continue
            guest.sent = key
            message = {"t": "state", "you": person.state}
            if person.state == ALLOWED:
                message.update(v=VERSION, max_pct=st.remote_max_pct, max_s=st.remote_max_s, pause=st.remote_pause_s, ch=chans,
                               hz=st.remote_hz, max_hz=MAX_HZ, ready=not why, why=why, c={
                                   c: {"run": round(run[c], 1), "wait": round(wait[c], 1),
                                       "hz": int(round(max(MIN_HZ, min(MAX_HZ, snap["channels"][c]["freq_hz"]))))} for c in CHANNELS})
            self._to_guest(s, g, message)

    # ------------------------------------------------------------------ people (from the window)
    def _person(self, who: str) -> Optional[Person]:
        s = self._session
        return s.people.get(who) if s is not None else None

    def allow(self, who: str) -> None:
        self._decide(who, ALLOWED, "let in")

    def refuse(self, who: str) -> None:
        """Also takes away the permission of somebody who was let in. They cannot ask again on this link."""
        p = self._person(who)
        if p is not None and p.state == ALLOWED and self.control.shock_active():
            self._stop_shock(f"{p.name} was removed")
        self._decide(who, REFUSED, "not let in" if p is not None and p.state == WAITING else "removed")

    def _decide(self, who: str, state: str, word: str) -> None:
        with self._lock:
            p = self._person(who)
            if p is None or p.state == state:
                return
            p.removed = state == REFUSED and p.state == ALLOWED
            p.state = state
            self._event(f"{p.name} was {word}")

    def _event(self, text: str) -> None:
        with self._lock:
            self._events = (self._events + [(time.strftime("%H:%M"), text)])[-MAX_EVENTS:]
        self.control.log("Remote control: " + text)

    # ------------------------------------------------------------------ for the window
    def status(self) -> dict:
        with self._lock:
            s = self._session
            online = {g.who for g in s.guests.values()} if s is not None else set()
            return {
                "open": s is not None,
                "link": s.link if s is not None else "",
                "connected": s is not None and s.ws is not None,
                "error": s.error if s is not None else "",
                "left_s": max(0.0, s.expires - self._clock()) if s is not None else 0.0,
                "ended": self.ended,
                "asks": self.asks,
                "people": [] if s is None else [
                    {"who": p.who, "name": p.name, "state": p.state, "online": p.who in online, "shocks": p.shocks,
                     "last": p.last} for p in s.people.values() if p.state != REFUSED],
                "events": list(self._events),
            }
