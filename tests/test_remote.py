"""The remote control (remote.py): what a person with the link can and cannot do. The relay is played by a small object in
memory that behaves like remote/src/worker.js; tools/test_remote_site.py checks the same through the real one."""
import json
import queue
import tempfile
import time
import unittest
from pathlib import Path

from coyote_vrc.ble import SimulatedTransport
from coyote_vrc.control import ControlError
from coyote_vrc.engine import Engine
from coyote_vrc.remote import MAX_HZ, MIN_HZ, RemoteControl, clean_name, room_of, sign
from coyote_vrc.settings import DEFAULT_REMOTE_URL, Settings, load_settings, save_settings

FOX, OWL = "f" * 32, "b" * 32


def until(cond, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.005)
    return bool(cond())


class FakeClock:
    """Real time plus whatever a test adds, so that pauses and time limits do not have to be waited for."""

    def __init__(self):
        self.extra = 0.0

    def __call__(self):
        return time.monotonic() + self.extra


class FakeRelay:
    """The host's connection, and the pages behind it."""

    def __init__(self):
        self.inbox, self.pages, self.ended, self.lost = queue.Queue(), {}, False, False
        self.connections = 0
        self.refuse_connection = None

    def connect(self, url, host_key):
        if self.refuse_connection:
            raise self.refuse_connection
        self.url, self.key, self.lost = url, host_key, False
        self.connections += 1
        for g in self.pages:
            self.inbox.put(json.dumps({"t": "join", "g": g}))
        return self

    # ---- what the program calls
    def recv(self, timeout=None):
        if self.lost:
            raise OSError("connection lost")
        try:
            return self.inbox.get(timeout=min(timeout, 0.01))
        except queue.Empty:
            raise TimeoutError from None

    def send(self, text):
        m = json.loads(text)
        if m["t"] == "to" and m["g"] in self.pages:
            self.pages[m["g"]].receive(json.loads(m["d"]))
        elif m["t"] == "kick" and m["g"] in self.pages:
            self.pages.pop(m["g"]).kicked = True
            self.inbox.put(json.dumps({"t": "leave", "g": m["g"]}))
        elif m["t"] == "end":
            self.ended = True

    def close(self):
        pass


class Page:
    def __init__(self, relay, secret, who=FOX, g=None):
        self.relay, self.secret, self.who = relay, secret, who
        self.g = g or f"g{len(relay.pages)}{time.time_ns()}"
        self.nonce, self.n, self.state, self.results, self.kicked = None, 0, None, [], False
        self.owner = None
        relay.pages[self.g] = self
        relay.inbox.put(json.dumps({"t": "join", "g": self.g}))

    def receive(self, m):
        if m["t"] == "hello":
            self.nonce, self.n, self.owner = m["nonce"], 0, m["owner"]
        elif m["t"] == "state":
            self.state = m
        else:
            self.results.append(m)

    def pack(self, body, **kw):
        self.n += 1
        text = body if isinstance(body, str) else json.dumps(body)
        return json.dumps({"n": self.n, "b": text, "m": sign(self.secret, self.nonce, self.n, text), **kw})

    def raw(self, text):
        self.relay.inbox.put(json.dumps({"t": "msg", "g": self.g, "d": text}))

    def send(self, body):
        self.raw(self.pack(body))

    def ask(self, name="Fox"):
        until(lambda: self.nonce)
        self.send({"t": "ask", "name": name, "who": self.who})

    def shock(self, ch="AB", pct=20, s=3, **each):
        """The message of the page for program 1.8.0 or, with A=/B=, the one with each channel's own settings."""
        before = len(self.results)
        self.send({"t": "shock", "id": 7, "c": each} if each else {"t": "shock", "ch": ch, "pct": pct, "s": s})
        until(lambda: len(self.results) > before, 1)
        return self.results[-1] if len(self.results) > before else None


class RemoteCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        s = self.settings = Settings().validate()
        s.osc_enabled, s.api_port, s.ramp_up_per_s, s.chatbox_enabled = False, 0, 0, False
        s.remote_url = "https://remote.test"
        self.engine = Engine(settings=s, settings_path=Path(self.tmp.name) / "settings.json", transport=SimulatedTransport())
        self.control = self.engine.control
        self.clock, self.relay, self.connected, self.said = FakeClock(), FakeRelay(), True, []
        self.control._clock = self.clock
        self.engine.shock.announce = lambda plan: self.said.append(plan)
        self.remote = self.engine.remote = RemoteControl(s, self.control, self.engine.shock, lambda: self.connected,
                                                         connect=self.relay.connect, clock=self.clock)

    def tearDown(self):
        self.engine.shutdown()
        self.tmp.cleanup()

    def open(self):
        self.link = self.remote.open()
        self.secret = self.link.rpartition(".")[2]
        self.assertTrue(until(lambda: self.remote.status()["connected"]))

    def person(self, who=FOX):
        return next((p for p in self.remote.status()["people"] if p["who"] == who), None)

    def joined(self, who=FOX, name="Fox"):
        page = Page(self.relay, self.secret, who)
        page.ask(name)
        self.assertTrue(until(lambda: self.person(who)))
        self.remote.allow(who)
        self.assertTrue(until(lambda: page.state and page.state["you"] == "allowed"))
        return page

    def levels(self):
        shock = self.control.snapshot()["shock"]
        return [shock["level"][c] if shock["remaining"][c] > 0 else 0 for c in "AB"]


class TheLink(RemoteCase):
    def test_nothing_is_open_until_the_user_makes_a_link(self):
        st = self.remote.status()
        self.assertEqual((st["open"], st["link"], self.relay.connections), (False, "", 0))

    def test_link_room_and_key(self):
        self.open()
        site, _, tail = self.link.partition("/#")
        room, secret = tail.split(".")
        self.assertEqual((site, self.relay.url), ("https://remote.test", f"wss://remote.test/ws/{room}"))
        self.assertEqual(room, room_of(self.relay.key))
        self.assertRegex(self.link, r"^https://remote\.test/#[0-9a-f]{24}\.[A-Za-z0-9]{22}$")     # what app.js accepts
        self.assertNotIn(secret, self.relay.url + self.relay.key)

    def test_every_link_is_new_and_ends_the_old_one(self):
        self.open()
        first, key = self.link, self.relay.key
        self.joined()
        self.open()
        self.assertNotEqual((first, key), (self.link, self.relay.key))
        self.assertEqual(self.remote.status()["people"], [])

    def test_it_ends_when_its_time_is_up(self):
        self.open()
        page = self.joined()
        self.assertTrue(page.shock(s=5)["ok"])
        self.clock.extra += 60 * 60 + 1
        self.assertTrue(until(lambda: not self.remote.status()["open"]))
        self.assertEqual(self.remote.status()["ended"], "its time was up")
        self.assertTrue(until(lambda: self.relay.ended))

    def test_ending_it_stops_a_running_shock_and_says_goodbye(self):
        self.open()
        page = self.joined()
        self.assertTrue(page.shock()["ok"])
        self.remote.close()
        self.assertEqual(self.levels(), [0, 0])
        self.assertTrue(until(lambda: self.relay.ended))

    def test_closing_the_program_ends_it(self):
        self.open()
        self.engine.shutdown()
        self.assertTrue(self.relay.ended)
        self.assertFalse(self.remote.status()["open"])

    def test_no_internet_is_shown_and_tried_again(self):
        self.relay.refuse_connection = OSError("no route")
        self.remote.open()
        self.assertTrue(until(lambda: "no connection" in self.remote.status()["error"]))
        self.relay.refuse_connection = None
        self.assertTrue(until(lambda: self.remote.status()["connected"]))
        self.assertEqual(self.remote.status()["error"], "")

    def test_a_drop_keeps_the_people(self):
        self.open()
        page = self.joined()
        self.relay.lost = True
        self.assertTrue(until(lambda: self.relay.connections == 2))
        old = page.nonce
        self.assertTrue(until(lambda: page.nonce and page.nonce != old) or page.nonce)
        page.ask()
        page.state = None
        self.assertTrue(until(lambda: page.state and page.state["you"] == "allowed"))
        self.assertTrue(page.shock()["ok"])

    def test_the_address_has_to_be_https(self):
        for url in ("http://remote.test", "ftp://remote.test", "remote.test", ""):
            self.settings.remote_url = url
            with self.assertRaises(ControlError, msg=url):
                self.remote.open()
        self.assertFalse(self.remote.status()["open"])
        self.settings.remote_url = "http://127.0.0.1:8787"       # "npm run dev"
        self.assertTrue(self.remote.open().startswith("http://127.0.0.1:8787/#"))


class People(RemoteCase):
    def setUp(self):
        super().setUp()
        self.open()

    def test_a_person_waits_until_let_in(self):
        page = Page(self.relay, self.secret)
        page.ask("Fox")
        self.assertTrue(until(lambda: page.state))
        self.assertEqual((page.state, self.person()["state"]), ({"t": "state", "you": "waiting"}, "waiting"))
        self.assertIsNone(page.shock())
        self.assertEqual(self.levels(), [0, 0])
        self.assertEqual(self.remote.status()["asks"], 1)

    def test_refused_and_removed(self):
        page = Page(self.relay, self.secret)
        page.ask()
        until(lambda: self.person())
        self.remote.refuse(FOX)
        self.assertTrue(until(lambda: page.state["you"] == "refused"))
        self.assertIsNone(page.shock())
        self.assertIsNone(self.person())
        self.remote.allow("somebody who does not exist")       # nothing happens
        owl = self.joined(OWL, "Owl")
        self.assertTrue(owl.shock()["ok"])
        self.remote.refuse(OWL)
        self.assertEqual(self.levels(), [0, 0])                # their shock ends with them
        self.assertTrue(until(lambda: owl.kicked))
        again = Page(self.relay, self.secret, OWL)
        again.ask("Owl")
        self.assertTrue(until(lambda: again.kicked))

    def test_names_are_made_safe(self):
        self.assertEqual(clean_name("  Fox\n\tthe\u202e \x00friend  "), "Fox the friend")
        self.assertEqual(clean_name("x" * 99), "x" * 20)
        for bad in ("", " \n ", None, 5, ["a"], {}):
            self.assertEqual(clean_name(bad), "Somebody")

    def test_at_most_eight_people_wait(self):
        for i in range(10):
            Page(self.relay, self.secret, f"{i:032d}").ask(f"P{i}")
        self.assertTrue(until(lambda: len(self.remote.status()["people"]) == 8))
        time.sleep(0.05)
        self.assertEqual(len(self.remote.status()["people"]), 8)

    def test_the_name_of_the_owner_is_optional(self):
        page = Page(self.relay, self.secret)
        self.assertTrue(until(lambda: page.nonce))
        self.assertEqual(page.owner, "")


class Signatures(RemoteCase):
    def setUp(self):
        super().setUp()
        self.open()

    def test_the_signature_is_the_one_the_page_makes(self):
        # what crypto.subtle.sign("HMAC", "secret", "nonce\n1\n{}") gives in JavaScript
        self.assertEqual(sign("secret", "nonce", 1, "{}"), "216d9237fa5466ac43703ccec1c789a47586d67118860ad3fbdfc02558b6838e")

    def test_without_the_secret_nobody_gets_in(self):
        page = Page(self.relay, "x" * 22)
        page.ask()
        time.sleep(0.05)
        self.assertEqual(self.remote.status()["people"], [])

    def test_changed_repeated_and_malformed_messages_do_nothing(self):
        page = self.joined()
        body = {"t": "shock", "ch": "A", "pct": 5, "s": 1}
        good = page.pack(body)
        page.raw(good)
        self.assertTrue(until(lambda: self.person()["shocks"] == 1))
        self.clock.extra += 100
        page.raw(good)                                                            # repeated
        page.raw(json.dumps({**json.loads(page.pack(body)), "b": json.dumps({**body, "pct": 30})}))      # changed
        other = Page(self.relay, self.secret, FOX)
        until(lambda: other.nonce)
        other.raw(page.pack(body))                                                # made for another connection
        time.sleep(0.1)
        self.assertEqual(self.person()["shocks"], 1)

    def test_rubbish_is_dropped_and_then_the_page_is_closed(self):
        page = Page(self.relay, self.secret)
        until(lambda: page.nonce)
        for text in ("", "null", "[]", "{", '{"n":1}', '{"n":true,"b":"{}","m":"é"}', '{"n":1,"b":5,"m":5}', "9" * 4000):
            page.raw(text)
        self.relay.inbox.put("not json")
        self.relay.inbox.put('{"t":"msg"}')
        self.relay.inbox.put('{"t":"msg","g":["a"],"d":"x"}')
        self.assertTrue(until(lambda: page.kicked))
        self.assertTrue(self.remote.status()["connected"])
        self.assertEqual(self.relay.connections, 1)

    def test_signed_rubbish_does_nothing_either(self):
        page = self.joined()
        for body in ("[]", "5", {"t": "x"}, {"t": "ask", "who": "short"}, {"t": "ask", "who": 5}, {"t": "shock"},
                     {"t": "shock", "ch": "A", "pct": "9", "s": 1}, {"t": "shock", "ch": "A", "pct": True, "s": 1},
                     '{"t":"shock","ch":"A","pct":NaN,"s":1}', '{"t":"shock","ch":"A","pct":1e999,"s":1}',
                     {"t": "shock", "ch": None, "pct": 5, "s": 1}, {"t": "shock", "ch": "C", "pct": 5, "s": 1}):
            page.send(body)
        self.assertFalse(page.shock("xyz")["ok"])
        self.assertEqual((self.levels(), self.person()["shocks"]), ([0, 0], 0))
        self.assertEqual(self.relay.connections, 1)


class Limits(RemoteCase):
    def setUp(self):
        super().setUp()
        self.open()
        self.page = self.joined()

    def test_power_and_duration_never_pass_the_limits(self):
        for pct, secs, want_level, want_s in ((20, 3, 40, 3), (100, 30, 60, 5), (10 ** 9, 10 ** 9, 60, 5), (0, 0, 2, 1),
                                              (-50, -5, 2, 1), (12.4, 2.4, 24, 2)):
            self.clock.extra += 100
            res = self.page.shock("AB", pct, secs)
            self.assertTrue(res["ok"], res)
            self.assertEqual(self.levels(), [want_level] * 2, (pct, secs))
            left = self.control.snapshot()["shock"]["remaining_s"]
            self.assertTrue(want_s - 1 < left <= want_s, (secs, left))

    def test_power_is_a_share_of_each_channels_ceiling(self):
        self.engine.configure(max_intensity_a=100, max_intensity_b=0)
        self.assertTrue(until(lambda: self.page.state["ch"] == "A"))
        self.assertTrue(self.page.shock("AB", 30)["ok"])
        self.assertEqual(self.levels(), [30, 0])

    def test_only_the_channels_that_are_allowed(self):
        self.engine.configure_remote(remote_channel_a=False)
        self.assertTrue(until(lambda: self.page.state["ch"] == "B"))
        self.assertFalse(self.page.shock("A")["ok"])
        self.assertTrue(self.page.shock("AB")["ok"])
        self.assertEqual(self.levels(), [0, 40])

    def test_pause_between_shocks_for_everybody(self):
        owl = self.joined(OWL, "Owl")
        self.assertTrue(self.page.shock(s=3)["ok"])
        for wait, ok in ((1, False), (3, False), (3.5, False), (0.8, True)):       # 3 s of shock + 5 s of pause
            self.clock.extra += wait
            self.assertEqual(owl.shock(s=3)["ok"], ok, wait)

    def test_not_connected_and_stop_all(self):
        self.connected = False
        self.assertTrue(until(lambda: not self.page.state["ready"]))
        self.assertIn("not connected", self.page.shock()["text"])
        self.connected = True
        self.assertTrue(until(lambda: self.page.state["ready"]))
        self.assertTrue(self.page.shock()["ok"])
        self.engine.emergency_stop("gui")
        self.assertEqual(self.levels(), [0, 0])
        self.clock.extra += 100
        self.assertFalse(self.page.shock()["ok"])
        self.assertIn("Stopped", self.page.state["why"])

    def test_the_pages_stop_button(self):
        self.assertTrue(self.page.shock(s=5)["ok"])
        self.page.send({"t": "stop"})
        self.assertTrue(until(lambda: self.levels() == [0, 0]))

    def test_it_does_not_lower_or_change_the_panel(self):
        self.control.set_intensity("A", 90, "osc")
        self.assertTrue(self.page.shock("A", 10)["ok"])
        self.assertEqual(self.control.step(0.1).intensity[0], 90)
        self.assertEqual(self.control.snapshot()["channels"]["A"]["target"], 90)

    def test_the_page_follows_the_limits_and_the_shock(self):
        st = self.page.state
        idle = {"run": 0, "wait": 0, "hz": 50}
        self.assertEqual((st["v"], st["max_pct"], st["max_s"], st["pause"], st["hz"], st["c"]), (2, 30, 5, 5, True, {"A": idle, "B": idle}))
        self.engine.configure_remote(remote_max_pct=12, remote_max_s=2)
        self.assertTrue(until(lambda: (self.page.state["max_pct"], self.page.state["max_s"]) == (12, 2)))
        self.page.shock("B", s=2)
        self.assertTrue(until(lambda: self.page.state["c"]["B"]["run"] > 1))
        self.assertTrue(6 < self.page.state["c"]["B"]["wait"] <= 7)
        self.assertEqual(self.page.state["c"]["A"], idle)
        self.clock.extra += 3
        self.assertTrue(until(lambda: self.page.state["c"]["B"]["run"] == 0 and 3 < self.page.state["c"]["B"]["wait"] <= 4))

    # ---- each channel on its own
    def hz(self, ch):
        return self.control.step(0.1).freq["AB".index(ch)]

    def test_each_channel_has_its_own_power_duration_and_frequency(self):
        usual = self.hz("A")
        res = self.page.shock(A={"pct": 10, "s": 1, "hz": 100}, B={"pct": 30, "s": 5, "hz": 10})
        self.assertEqual((res["ok"], res["id"]), (True, 7))
        self.assertEqual(res["text"], "Done: A 10% for 1 s at 100 Hz, B 30% for 5 s at 10 Hz")
        self.assertEqual(self.levels(), [20, 60])
        self.assertEqual((self.hz("A"), self.hz("B")), ([10] * 4, [100] * 4))       # the protocol's period: 1000 / Hz, in ms
        self.clock.extra += 2
        self.assertEqual(self.levels(), [0, 60])
        self.assertEqual((self.hz("A"), self.hz("B")), (usual, [100] * 4))           # A has its own frequency again
        self.assertEqual(self.control.snapshot()["channels"]["B"]["freq_hz"], 50)    # the panel's value never changed

    def test_one_channel_does_not_wait_for_the_other(self):
        self.assertTrue(self.page.shock(A={"pct": 10, "s": 3, "hz": 50})["ok"])
        self.assertTrue(self.page.shock(B={"pct": 20, "s": 1, "hz": 50})["ok"])
        self.assertEqual(self.levels(), [20, 40])
        self.assertFalse(self.page.shock(A={"pct": 10, "s": 1})["ok"])
        self.clock.extra += 6.5                                       # B: 1 + 5 s are over; A: 3 + 5 s are not
        res = self.page.shock(A={"pct": 10, "s": 1}, B={"pct": 10, "s": 1})
        self.assertEqual((res["ok"], res["text"]), (False, "Too soon: wait for the pause on A"))
        self.assertEqual(self.levels(), [0, 0])                       # both or none
        self.assertTrue(self.page.shock(B={"pct": 10, "s": 1})["ok"])

    def test_the_limits_hold_for_each_channel(self):
        res = self.page.shock(A={"pct": 999, "s": 999, "hz": 9999}, B={"pct": -5, "s": 0, "hz": -1})
        self.assertEqual(res["text"], "Done: A 30% for 5 s at 200 Hz, B 1% for 1 s at 10 Hz")
        self.assertEqual(self.levels(), [60, 2])
        self.assertEqual(self.hz("A"), [5] * 4)                       # 200 Hz = 5 ms

    def test_a_gigantic_number_is_only_a_big_number(self):
        res = self.page.shock(A={"pct": 10 ** 400, "s": 10 ** 400, "hz": 10 ** 400}, B={"pct": -10 ** 400, "s": 1})
        self.assertEqual(res["text"], "Done: A 30% for 5 s at 200 Hz, B 1% for 1 s")

    def test_tapping_stop_does_not_push_the_history_out(self):
        self.page.shock("A", 20, 3)
        for _ in range(50):
            self.page.send({"t": "stop"})
        self.assertTrue(until(lambda: self.levels() == [0, 0]))
        time.sleep(0.3)
        texts = [t for _, t in self.engine.remote.status()["events"]]
        self.assertEqual(sum("stopped the shock" in t for t in texts), 1, texts)
        self.assertTrue(any("asks to join" in t for t in texts), texts)

    def test_the_owner_can_keep_the_frequency(self):
        self.engine.configure_remote(remote_hz=False)
        self.assertTrue(until(lambda: self.page.state["hz"] is False))
        usual = self.hz("A")
        self.assertEqual(self.page.shock(A={"pct": 10, "s": 1, "hz": 100})["text"], "Done: A 10% for 1 s")
        self.assertEqual(self.hz("A"), usual)

    def test_malformed_channels_do_nothing(self):
        for each in ({}, [], "AB", {"C": {"pct": 5, "s": 1}}, {"A": 5}, {"A": {"pct": 5}}, {"A": {"pct": 5, "s": 1}, "B": None},
                     {"A": {"pct": "5", "s": 1}}):
            before = len(self.page.results)
            self.page.send({"t": "shock", "c": each})
            self.assertTrue(until(lambda: len(self.page.results) > before), each)
            self.assertFalse(self.page.results[-1]["ok"], each)
        self.assertEqual(self.levels(), [0, 0])
        self.assertTrue(self.page.shock(A={"pct": 5, "s": 1, "hz": "fast"})["ok"])     # only the frequency makes no sense: the usual one

    def test_the_chatbox_gets_the_numbers_but_never_a_name(self):
        self.page.shock("A", 20, 3)
        self.assertEqual(self.said, [{"A": (20, 3)}])
        self.clock.extra += 100
        self.engine.configure_remote(remote_chatbox=False)
        self.page.shock("A", 20, 3)
        self.assertEqual(len(self.said), 1)


class RemoteSettings(unittest.TestCase):
    def test_kept_between_the_limits_and_saved(self):
        s = Settings(remote_max_pct=500, remote_max_s=99, remote_pause_s=-1, remote_minutes=10 ** 9, remote_url=" ",
                     remote_name=" a\nb " * 20).validate()
        self.assertEqual((s.remote_max_pct, s.remote_max_s, s.remote_pause_s, s.remote_minutes, s.remote_url),
                         (100, 30, 0, 1440, DEFAULT_REMOTE_URL))
        self.assertLessEqual(len(s.remote_name), 20)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            save_settings(Settings(api_token="x", remote_max_pct=44).validate(), path)
            self.assertEqual(load_settings(path).remote_max_pct, 44)
            self.assertNotIn("link", path.read_text(encoding="utf-8"))

    def test_the_site_and_the_program_agree(self):
        remote = Path(__file__).resolve().parents[1] / "remote"
        worker = (remote / "src" / "worker.js").read_text(encoding="utf-8")
        page = (remote / "public" / "app.js").read_text(encoding="utf-8")
        for code in ("ENDED = 4001", "REMOVED = 4003"):
            self.assertIn(code, worker)
        for code in (4001, 4002, 4003):
            self.assertIn(f"e.code === {code}", page)
        self.assertIn("X-Host-Key", worker)
        self.assertIn("`${nonce}\\n${n}\\n${b}`", page)            # what sign() signs
        html = (remote / "public" / "index.html").read_text(encoding="utf-8")
        self.assertIn(f'min="{MIN_HZ}" max="{MAX_HZ}"', html)
        self.assertNotRegex(page, r"innerHTML|insertAdjacentHTML|document\.write|eval\(")


if __name__ == "__main__":
    unittest.main()
