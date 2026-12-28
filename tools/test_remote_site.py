"""End-to-end check of the remote control through a real relay, with a SIMULATED Coyote (nothing reaches a device).

  python tools/test_remote_site.py                              # the site the program uses
  python tools/test_remote_site.py http://127.0.0.1:8787        # "npm run dev" in remote/

It opens a link like the window does, joins it like the page does, and also tries what must NOT work: no signature, a repeated
message, a wrong secret, somebody who was not let in, values above the limits, and taking the host's place.
"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from websockets.exceptions import ConnectionClosed, InvalidStatus  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

from coyote_vrc.ble import SimulatedTransport  # noqa: E402
from coyote_vrc.engine import Engine  # noqa: E402
from coyote_vrc.remote import sign, websocket_connect  # noqa: E402
from coyote_vrc.settings import DEFAULT_REMOTE_URL, Settings  # noqa: E402

failures = 0


def check(name, ok, info=""):
    global failures
    failures += not ok
    print(("PASS  " if ok else "FAIL  ") + name + (f"   {info}" if info != "" and not ok else ""))


def until(cond, timeout=8.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return bool(cond())


class Page:
    """What app.js does."""

    def __init__(self, link, who, secret=None):
        site, _, tail = link.partition("/#")
        self.room, real = tail.split(".")
        self.secret = secret or real
        self.who, self.n, self.nonce, self.state, self.results, self.code = who, 0, None, None, [], None
        self.ws_url = site.replace("http", "ws", 1) + "/ws/" + self.room
        self.ws = connect(self.ws_url, compression=None, open_timeout=10).__enter__()

    def read(self, seconds=0.0):
        end = time.time() + seconds
        while True:
            try:
                m = json.loads(self.ws.recv(timeout=max(0.01, end - time.time())))
            except TimeoutError:
                return self
            except ConnectionClosed as exc:
                self.code = exc.rcvd.code if exc.rcvd else 0
                return self
            if m["t"] == "hello":
                self.nonce, self.n = m["nonce"], 0
            elif m["t"] == "state":
                self.state = m
            elif m["t"] == "result":
                self.results.append(m)
            elif m["t"] == "offline":
                self.nonce, self.state = None, "offline"

    def wait(self, cond, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end and not cond():
            self.read(0.1)
            if self.code is not None:
                break
        return bool(cond())

    def pack(self, body):
        self.n += 1
        text = json.dumps(body)
        return json.dumps({"n": self.n, "b": text, "m": sign(self.secret, self.nonce, self.n, text)})

    def send(self, body):
        self.ws.send(self.pack(body))

    def join(self, name):
        self.wait(lambda: self.nonce)
        self.send({"t": "ask", "name": name, "who": self.who})

    def shock(self, ch="AB", pct=20, s=1, **each):
        before = len(self.results)
        self.send({"t": "shock", "id": 1, "c": each} if each else {"t": "shock", "ch": ch, "pct": pct, "s": s})
        self.wait(lambda: len(self.results) > before, 4)
        return self.results[-1] if len(self.results) > before else None


def main() -> int:
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_REMOTE_URL
    print("site:", url)
    s = Settings().validate()
    s.remote_url, s.osc_enabled, s.chatbox_enabled, s.api_port = url, False, False, 0
    s.remote_max_pct, s.remote_max_s, s.remote_pause_s, s.ramp_up_per_s, s.remote_name = 30, 2, 1, 0, "Test"
    tmp = tempfile.TemporaryDirectory()
    engine = Engine(settings=s, settings_path=Path(tmp.name) / "settings.json", transport=SimulatedTransport())
    remote, control = engine.remote, engine.control
    people = lambda: {p["name"]: p for p in remote.status()["people"]}
    out = lambda: [control.snapshot()["channels"][c]["output"] for c in "AB"]
    try:
        link = remote.open()
        check("the program reaches the site", until(lambda: remote.status()["connected"]), remote.status()["error"])

        fox = Page(link, "f" * 32)
        fox.join("  Fox\n the  friend ")
        check("somebody with the link asks to join, by name", until(lambda: "Fox the friend" in people()), people())
        fox.wait(lambda: fox.state)
        check("... and waits", fox.state and fox.state["you"] == "waiting", fox.state)
        check("not let in yet: a shock gets no answer", fox.shock() is None)
        remote.allow("f" * 32)
        check("let in: the page gets the limits", fox.wait(lambda: fox.state.get("you") == "allowed") and
              (fox.state["max_pct"], fox.state["max_s"], fox.state["ch"]) == (30, 2, "AB"), fox.state)
        check("the Coyote is not connected: the page says so and a shock is refused",
              not fox.state["ready"] and fox.shock()["ok"] is False, fox.state)
        engine.connect()
        check("Coyote connected: the page is ready", until(lambda: engine.link.state == "connected") and
              fox.wait(lambda: fox.state.get("ready")), fox.state)

        res = fox.shock("A", 20, 1)
        check("a shock of 20% on A", res["ok"] and until(lambda: out() == [40, 0], 1), (res, out()))
        check("a second one at once is refused", fox.shock("A")["ok"] is False)
        check("it ends by itself", until(lambda: out() == [0, 0], 3), out())
        free = lambda: until(lambda: control._clock() >= max(remote._session.next_at.values()))
        free()
        res = fox.shock(A={"pct": 10, "s": 1, "hz": 200}, B={"pct": 25, "s": 2, "hz": 20})
        check("each channel with its own power, duration and frequency", res["ok"] and until(lambda: out() == [20, 50], 1) and
              until(lambda: out() == [0, 50], 2) and until(lambda: out() == [0, 0], 2) and "at 20 Hz" in res["text"], (res, out()))
        free()
        res = fox.shock("AB", 100, 30)
        left = control.snapshot()["shock"]["remaining_s"]
        check("asking for 100% and 30 s gives the limits: 30% and 2 s", res["ok"] and until(lambda: out() == [60, 60], 1) and left <= 2, (res, out(), left))
        fox.send({"t": "stop"})
        check("the page's stop button ends it at once", until(lambda: out() == [0, 0], 1), out())

        free()
        shocks = lambda: people()["Fox the friend"]["shocks"]
        before = shocks()
        packed = fox.pack({"t": "shock", "ch": "A", "pct": 5, "s": 1})
        fox.ws.send(packed); until(lambda: shocks() == before + 1, 3)
        time.sleep(2.2)
        fox.ws.send(packed); fox.ws.send(json.dumps({"n": 99, "b": '{"t":"shock","ch":"A","pct":5,"s":1}', "m": "0" * 64}))
        time.sleep(0.8)
        check("a repeated message and an unsigned one do nothing", shocks() == before + 1, (before, shocks()))

        thief = Page(link, "e" * 32, secret="x" * 22)
        thief.join("Thief")
        time.sleep(0.6)
        check("a wrong secret cannot even ask", "Thief" not in people(), people())
        try:
            websocket_connect(remote._session.url, "not the key").close()
            check("nobody else can take the host's place", False)
        except InvalidStatus as exc:
            check("nobody else can take the host's place", exc.response.status_code == 403, exc)

        engine.emergency_stop("gui")
        check("STOP ALL: the page says so and shocks are refused", fox.wait(lambda: not fox.state["ready"]) and
              fox.shock()["ok"] is False and out() == [0, 0], fox.state)
        engine.resume()
        again = Page(link, "f" * 32)
        again.join("Other name")
        check("the same browser comes back without asking again", again.wait(lambda: again.state) and
              again.state["you"] == "allowed" and len(people()) == 1, again.state)

        remote._session.ws.close()           # the internet drops for a moment
        check("after a drop the program and the page find each other again", until(lambda: remote.status()["connected"], 10)
              and fox.wait(lambda: fox.state == "offline", 5) and fox.wait(lambda: fox.nonce), fox.state)
        fox.join("Fox")
        check("... and the person is still in", fox.wait(lambda: fox.state != "offline" and fox.state["you"] == "allowed"), fox.state)
        remote.refuse("f" * 32)
        fox.wait(lambda: fox.code is not None)
        check("removing somebody closes their page", fox.code == 4003, fox.code)
        back = Page(link, "f" * 32)
        back.join("Fox")
        back.wait(lambda: back.code is not None)
        check("... and they cannot come back in on this link", back.code == 4003, (back.code, back.state))
        owl = Page(link, "b" * 32)
        owl.join("Owl")
        until(lambda: "Owl" in people())
        remote.refuse("b" * 32)
        check("somebody who is not let in is told so", owl.wait(lambda: owl.state and owl.state["you"] == "refused"), owl.state)

        # what an attacker with the link can send must not close the program's own connection
        socket = remote._session.ws
        swollen = connect(owl.ws_url, compression=None).__enter__()
        swollen.send("\x01" * 4090)                 # JSON writes each of these with 6 characters
        time.sleep(0.8)
        check("a message that grows on the way does not cut the program off", remote._session.ws is socket and socket is not None)
        swollen.close()
        silent = [connect(owl.ws_url, compression=None).__enter__() for _ in range(10)]
        wolf = Page(link, "c" * 32)
        wolf.join("Wolf")
        check("pages that never ask cannot fill the link", until(lambda: "Wolf" in people()), (wolf.code, people()))
        for w in silent + [connect(owl.ws_url, compression=None).__enter__() for _ in range(10)]:
            w.close()
        wolf.read(0.5)
        check("... and somebody who asked keeps the place", wolf.code is None, wolf.code)

        flood = Page(link, "d" * 32)
        flood.wait(lambda: flood.nonce)
        try:
            for _ in range(60):
                flood.ws.send("x")
        except ConnectionClosed:
            pass
        flood.wait(lambda: flood.code is not None, 5)
        check("flooding closes the connection", flood.code in (4003, 4008), flood.code)

        remote.close(wait=3)
        wolf.wait(lambda: wolf.code is not None)
        check("ending the link closes every page", wolf.code == 4001, wolf.code)
        late = Page(link, "c" * 32)
        late.read(1.0)
        check("the old link leads nowhere", late.state == "offline" and late.nonce is None, late.state)
        late.ws.close()
    finally:
        engine.shutdown()
        tmp.cleanup()
    print("\nFAILURES:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
