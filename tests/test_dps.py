"""DPS penetration control (dps.py), the "zero channel" parameters and the low-latency send path."""
import asyncio
import tempfile
import time
import unittest
from pathlib import Path

from coyote_vrc import dps, protocol
from coyote_vrc.ble import CoyoteLink, IntensitySync, SimulatedTransport
from coyote_vrc.control import ControlError, ControlForbidden, Controller
from coyote_vrc.engine import Engine
from coyote_vrc.osc import encode_message
from coyote_vrc.settings import MAX_DPS_SOCKETS, Settings, load_settings, save_settings

R = dps.SENSOR_RADIUS_M


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def make(**kw):
    clock = Clock()
    s = Settings(**kw).validate()
    return Controller(s, clock), s, clock


def clamp01(x):
    return max(0.0, min(1.0, x))


def socket_reading(distance):
    """What a VRChat proximity receiver reads for another socket (a point) at `distance` metres."""
    return clamp01(1 - distance / R)


def plug_readings(base, length):
    """(Pen, Root) readings for a plug whose base is `base` metres from the socket: Pen is a sphere of radius `length` there."""
    return clamp01(1 - max(0.0, base - length) / R), clamp01(1 - base / R)


def level(pen=0.0, root=0.0, sock=0.0, length=None, socket_range=0.20):
    return dps.socket_closeness(pen, root, sock, length, socket_range)


class ParamNames(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(dps.parse_param("CoyoteDPS/Pussy/Pen"), ("Pussy", "Pen"))
        self.assertEqual(dps.parse_param("CoyoteDPS/Handjob_Left/Sock"), ("Handjob_Left", "Sock"))
        for bad in ("CoyoteDPS/Pussy", "CoyoteDPS//Pen", "CoyoteDPS/Pussy/Nope", "CoyoteA", "ShockOsc/_all"):
            self.assertIsNone(dps.parse_param(bad), bad)


class SocketToSocket(unittest.TestCase):
    def test_connects_at_the_range_and_reaches_1_when_touching(self):
        for distance, expected in ((0.20, 0.0), (0.10, 0.5), (0.05, 0.75), (0.0, 1.0)):
            got, _ = level(sock=socket_reading(distance))
            self.assertAlmostEqual(got, expected, places=6, msg=distance)

    def test_outside_the_range_is_not_connected(self):
        self.assertEqual(level(sock=socket_reading(0.21))[0], None)
        self.assertEqual(level(sock=socket_reading(0.45))[0], None)
        self.assertEqual(level()[0], None)


class Plugs(unittest.TestCase):
    """Penetration depth: 0 when the tip reaches the entrance, 1 when the plug is all the way in."""
    LENGTH = 0.2

    def run_in(self, bases, length=LENGTH):
        memory, out = None, []
        for base in bases:
            pen, root = plug_readings(base, length)
            got, memory = level(pen=pen, root=root, length=memory)
            out.append(got)
        return out, memory

    def test_zero_when_the_tip_reaches_the_entrance_and_1_all_the_way_in(self):
        bases = [0.30, 0.21, 0.20, 0.15, 0.10, 0.0]   # tip 10 cm out, 1 cm out, at the entrance, 5 cm in, half, all in
        got, memory = self.run_in(bases)
        self.assertIsNone(got[0])
        self.assertIsNone(got[1])                       # just outside: not connected yet
        self.assertAlmostEqual(got[2], 0.0, places=6)   # the tip at the entrance is the start: 0 %
        self.assertAlmostEqual(got[3], 0.25, places=6)
        self.assertAlmostEqual(got[4], 0.5, places=6)
        self.assertAlmostEqual(got[5], 1.0, places=6)
        self.assertAlmostEqual(memory, self.LENGTH, places=6)

    def test_the_length_is_measured_so_long_and_short_plugs_both_go_0_to_1(self):
        for length in (0.12, 0.2, 0.35):
            got, memory = self.run_in([length + 0.05, length, length / 2, 0.0], length=length)
            self.assertAlmostEqual(memory, length, places=6, msg=length)
            self.assertIsNone(got[0])
            self.assertAlmostEqual(got[1], 0.0, places=6)
            self.assertAlmostEqual(got[2], 0.5, places=6)
            self.assertAlmostEqual(got[3], 1.0, places=6)

    def test_monotonic_going_in_and_back_out(self):
        bases = [0.25 - i * 0.005 for i in range(51)]
        got, _ = self.run_in(bases + bases[::-1])
        going_in = [g for g in got[:51] if g is not None]
        self.assertEqual(going_in, sorted(going_in))
        self.assertEqual(going_in[0], 0.0)
        self.assertEqual(going_in[-1], 1.0)
        self.assertIsNone(got[-1])                      # out again: not connected

    def test_first_seen_already_inside_uses_a_plausible_length(self):
        pen, root = plug_readings(0.05, 0.3)       # the base is 5 cm away, deep inside a 30 cm plug: Pen is saturated
        got, memory = level(pen=pen, root=root)
        self.assertIsNone(memory)
        self.assertTrue(0.5 < got <= 1.0, got)

    def test_without_the_base_the_depth_is_unknown_and_never_jumps_to_100(self):
        # a plug without the "older sockets" compatibility sends no Root: only "outside" or "in" can be told
        far, _ = level(pen=plug_readings(0.30, 0.2)[0])        # tip 10 cm out
        near, _ = level(pen=plug_readings(0.21, 0.2)[0])       # tip 1 cm out
        entrance, _ = level(pen=plug_readings(0.20, 0.2)[0])
        deep, _ = level(pen=plug_readings(0.02, 0.2)[0])
        self.assertIsNone(far)
        self.assertIsNone(near)
        self.assertEqual((entrance, deep), (0.0, 0.0))

    def test_the_plug_state_for_the_window(self):
        self.assertIsNone(dps.plug_state(*plug_readings(0.30, 0.2)))
        self.assertEqual(dps.plug_state(*plug_readings(0.10, 0.2)), dps.PLUG_DEPTH)
        self.assertEqual(dps.plug_state(plug_readings(0.10, 0.2)[0], 0.0), dps.PLUG_NO_BASE)

    def test_the_memory_is_forgotten_when_the_plug_is_gone(self):
        pen, root = plug_readings(0.22, 0.2)
        _, memory = level(pen=pen, root=root)
        self.assertIsNotNone(memory)
        self.assertEqual(level(length=memory), (None, None))

    def test_a_plug_near_decides_alone(self):
        # the other player's own socket usually sits by the plug's base: it must not raise the level before the plug
        # is in, nor above its depth
        sock = socket_reading(0.05)                                   # alone it would be 75 %
        self.assertIsNone(level(*plug_readings(0.30, 0.2), sock=sock)[0])
        self.assertAlmostEqual(level(*plug_readings(0.20, 0.2), sock=sock)[0], 0.0, places=6)
        self.assertAlmostEqual(level(*plug_readings(0.10, 0.2), sock=sock, length=0.2)[0], 0.5, places=6)

    def test_with_no_plug_near_a_socket_still_counts(self):
        self.assertAlmostEqual(level(sock=socket_reading(0.05))[0], 0.75, places=6)


class Modes(unittest.TestCase):
    def setUp(self):
        self.s = Settings().validate()

    def test_distance_to_frequency_keeps_the_panel_power(self):
        for lvl, hz in ((None, 10), (0.0, 10), (0.5, 55), (1.0, 100)):
            self.assertEqual(dps.apply_mode("freq", self.s, lvl, 80.0, 50.0), (80.0, hz), lvl)

    def test_distance_to_frequency_can_be_silent_while_alone(self):
        self.s.dps_freq_silent_idle = True
        self.assertEqual(dps.apply_mode("freq", self.s, None, 80.0, 50.0), (0.0, 10))
        self.assertEqual(dps.apply_mode("freq", self.s, 0.0, 80.0, 50.0), (80.0, 10))

    def test_distance_to_power_is_50_to_100_percent_of_the_panel(self):
        for lvl, power in ((None, 0.0), (0.0, 40.0), (0.5, 60.0), (1.0, 80.0)):
            self.assertEqual(dps.apply_mode("power", self.s, lvl, 80.0, 33.0), (power, 33.0), lvl)

    def test_the_percentages_are_settings(self):
        self.s.dps_power_min_pct, self.s.dps_power_max_pct = 20, 70
        self.assertAlmostEqual(dps.apply_mode("power", self.s, 0.5, 100.0, 50.0)[0], 45.0)

    def test_off_passes_through(self):
        self.assertEqual(dps.apply_mode("off", self.s, 1.0, 77.0, 22.0), (77.0, 22.0))


class Tracker(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.s = Settings().validate()
        self.t = dps.DpsTracker(self.s, self.clock)

    def test_sockets_are_discovered_and_drive_both_channels(self):
        self.assertTrue(self.t.update("Pussy", "Sock", 0.9))
        self.assertTrue(self.t.settings_changed)
        self.assertEqual(self.s.dps_sockets, [{"name": "Pussy", "a": True, "b": True}])
        self.assertAlmostEqual(self.t.channel_level(0), 0.75, places=6)
        self.assertAlmostEqual(self.t.channel_level(1), 0.75, places=6)

    def test_the_routing_picks_the_channels(self):
        self.t.update("A_only", "Sock", 1.0)
        self.t.update("B_only", "Sock", 0.8)
        self.s.dps_sockets = [{"name": "A_only", "a": True, "b": False}, {"name": "B_only", "a": False, "b": True}]
        self.assertAlmostEqual(self.t.channel_level(0), 1.0)
        self.assertAlmostEqual(self.t.channel_level(1), 0.5)

    def test_the_closest_socket_of_a_channel_wins(self):
        self.t.update("One", "Sock", 0.7)
        self.t.update("Two", "Sock", 0.95)
        self.assertAlmostEqual(self.t.channel_level(0), 0.875)

    def test_a_flicker_keeps_the_value_for_the_release_time(self):
        self.t.update("S", "Sock", 1.0)
        self.assertEqual(self.t.channel_level(0), 1.0)
        self.t.update("S", "Sock", 0.0)
        self.clock.t += 0.2
        self.assertEqual(self.t.channel_level(0), 1.0)
        self.clock.t += 0.2
        self.assertIsNone(self.t.channel_level(0))

    def test_reset_forgets_everything_including_the_held_value(self):
        self.t.update("S", "Sock", 1.0)
        self.t.channel_level(0)
        self.assertTrue(self.t.reset())
        self.assertIsNone(self.t.channel_level(0))
        self.assertFalse(self.t.reset())

    def test_forget_and_the_limit(self):
        for i in range(MAX_DPS_SOCKETS + 3):
            self.t.update(f"S{i}", "Sock", 0.1)
        self.assertEqual(len(self.s.dps_sockets), MAX_DPS_SOCKETS)
        self.t.forget("S0")
        self.assertNotIn("S0", [e["name"] for e in self.s.dps_sockets])

    def test_bad_values_are_ignored(self):
        self.assertFalse(self.t.update("S", "Sock", float("nan")))
        self.assertFalse(self.t.update("S", "Nope", 1.0))
        self.assertTrue(self.t.update("S", "Sock", 7.0))
        self.assertEqual(self.t.level("S"), 1.0)


class InTheController(unittest.TestCase):
    def setUp(self):
        self.c, self.s, self.clock = make(ramp_up_per_s=0)
        self.c.set_intensity("AB", 80, "gui")
        self.c.set_frequency("AB", 33, "gui")

    def frame(self):
        return self.c.step(0.1)

    def touch(self, value=1.0, socket="S"):
        self.c.dps.update(socket, "Sock", value)

    def test_power_mode_is_silent_alone_and_follows_the_distance(self):
        self.c.set_dps_mode("power")
        self.assertEqual(self.frame().intensity, (0, 0))
        self.touch(0.6)                                   # at the connection distance: 50 %
        self.assertEqual(self.frame().intensity, (40, 40))
        self.touch(1.0)
        f = self.frame()
        self.assertEqual(f.intensity, (80, 80))
        self.assertEqual(f.freq[0], [protocol.hz_to_byte(33)] * 4)       # the panel's frequency
        snap = self.c.snapshot()
        self.assertEqual(snap["channels"]["A"]["target"], 80.0)          # the panel's value is untouched
        self.assertEqual(snap["dps"]["mode"], "power")
        self.assertEqual(snap["dps"]["channels"]["A"]["closeness"], 1.0)

    def test_frequency_mode_keeps_the_power_and_moves_the_frequency(self):
        self.c.set_dps_mode("freq")
        f = self.frame()
        self.assertEqual((f.intensity, f.freq[0]), ((80, 80), [protocol.hz_to_byte(10)] * 4))
        self.touch(1.0)
        f = self.frame()
        self.assertEqual((f.intensity, f.freq[1]), ((80, 80), [protocol.hz_to_byte(100)] * 4))
        self.assertEqual(self.c.snapshot()["channels"]["A"]["freq_hz"], 33.0)

    def test_only_the_chosen_channels_are_controlled(self):
        self.s.dps_channel_b = False
        self.c.set_dps_mode("power")
        self.assertEqual(self.frame().intensity, (0, 80))

    def test_switching_off_gives_the_panel_back(self):
        self.c.set_dps_mode("power")
        self.frame()
        self.c.set_dps_mode("off")
        self.assertEqual(self.frame().intensity, (80, 80))

    def test_rise_limit_and_ceiling_still_apply(self):
        self.s.ramp_up_per_s = 100
        self.s.max_intensity_a = 50
        self.c.apply_limits()
        self.c.set_dps_mode("power")
        self.frame()
        self.touch(1.0)
        self.assertEqual(self.frame().intensity[0], 10)
        for _ in range(10):
            f = self.frame()
        self.assertEqual(f.intensity[0], 50)

    def test_emergency_stop_and_zero_beat_dps(self):
        self.c.set_dps_mode("power")
        self.touch(1.0)
        self.assertEqual(self.frame().intensity, (80, 80))
        self.c.zero_channel("A", "panel")
        self.assertEqual(self.frame().intensity, (0, 80))
        self.c.emergency_stop("gui")
        self.assertEqual(self.frame().intensity, (0, 0))

    def test_vrchat_silence_disconnects_every_socket(self):
        self.s.dps_silence_timeout_s = 10
        self.c.set_dps_mode("power")
        self.c.note_osc_packet()
        self.touch(1.0)
        self.assertEqual(self.frame().intensity, (80, 80))
        self.clock.t += 11
        self.assertEqual(self.frame().intensity, (0, 0))

    def test_only_the_window_picks_the_mode(self):
        with self.assertRaises(ControlForbidden):
            self.c.set_dps_mode("power", "ai")
        with self.assertRaises(ControlError):
            self.c.set_dps_mode("turbo")
        self.assertEqual(self.c.dps_mode, "off")


class ZeroChannel(unittest.TestCase):
    def test_zeroes_one_channel_and_its_shock(self):
        c, s, clock = make(ramp_up_per_s=0)
        c.set_intensity("AB", 90, "gui")
        c.start_shock("AB", 120, 10)
        self.assertEqual(c.step(0.1).intensity, (120, 120))
        c.zero_channel("B")
        self.assertEqual(c.step(0.1).intensity, (120, 0))
        self.assertTrue(c.shock_active("A"))
        self.assertFalse(c.shock_active("B"))
        self.assertEqual(c.snapshot()["channels"]["B"]["target"], 0.0)


class ChangeNotification(unittest.TestCase):
    def test_only_real_changes_wake_the_link(self):
        c, _, _ = make()
        calls = []
        c.on_change = lambda: calls.append(1)
        c.set_intensity("A", 10, "osc")
        c.set_intensity("A", 10, "osc")                      # VRChat repeats: nothing new
        c.set_frequency("AB", 50, "osc")                     # already 50
        c.set_frequency("AB", 60, "osc")
        c.set_dps_mode("off")
        self.assertEqual(len(calls), 2)
        c.zero_channel("A")
        c.emergency_stop("gui")
        self.assertEqual(len(calls), 4)


class RiseLimiter(unittest.TestCase):
    def test_a_click_after_a_quiet_moment_goes_out_at_once(self):
        c, _, _ = make(ramp_up_per_s=100)
        for _ in range(5):
            c.step(0.1)
        c.set_intensity("A", 10, "osc")
        self.assertEqual(c.step(0.002).intensity[0], 10)        # sent right away, not a tick later

    def test_early_packets_never_exceed_the_rise_limit(self):
        c, _, _ = make(ramp_up_per_s=100)
        c.step(0.1)
        c.set_intensity("A", 200, "gui")
        first = c.step(0.001).intensity[0]
        total = 0.001
        value = first
        for _ in range(100):                                     # 1 s of packets 10 ms apart
            value = c.step(0.01).intensity[0]
            total += 0.01
        self.assertLessEqual(value, 10 + 100 * total + 1e-6)     # one burst of a tenth of a second, then 100 per second


class SyncRelease(unittest.TestCase):
    def test_the_answer_releases_a_waiting_increase(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        s.next((10, 0), 0.1)
        self.assertEqual(s.next((20, 0), 0.11)[1], protocol.KEEP)
        self.assertTrue(s.on_b1(1))                              # send it now
        self.assertEqual(s.next((20, 0), 0.12)[3], 20)
        self.assertFalse(s.on_b1(2))                             # nothing waiting


async def until(cond, timeout=2.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if cond():
            return True
        await asyncio.sleep(0.001)
    return cond()


class Latency(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s = Settings().validate()
        self.s.ramp_up_per_s = 400
        self.t = SimulatedTransport()
        self.c = Controller(self.s)
        self.link = CoyoteLink(self.c, self.s, self.t)

    async def asyncTearDown(self):
        await self.link.disconnect()

    async def connect(self):
        await self.link.connect()
        self.assertTrue(await until(lambda: self.link.state == "connected"))
        await asyncio.sleep(0.25)

    async def measure(self, value):
        await asyncio.sleep(0.137)                               # somewhere inside a 100 ms period
        start = time.perf_counter()
        self.c.set_intensity("A", value, "osc")
        self.assertTrue(await until(lambda: self.t.a == value))
        return time.perf_counter() - start

    async def test_a_click_reaches_the_device_at_once(self):
        await self.connect()
        delays = [await self.measure(v) for v in (10, 20, 30, 20, 10, 40)]
        self.assertLess(max(delays), 0.06, delays)

    async def test_without_instant_send_it_waits_for_the_tick(self):
        self.s.fast_send = False
        await self.connect()
        delays = [await self.measure(v) for v in (10, 20, 30, 40, 50, 60)]
        self.assertGreater(max(delays), 0.02, delays)

    async def test_a_flood_of_changes_is_limited_to_one_packet_per_gap(self):
        await self.connect()
        before = len(self.t.writes)
        start = time.perf_counter()
        v = 0
        while time.perf_counter() - start < 0.6:
            v = (v + 1) % 40
            self.c.set_intensity("A", v, "osc")
            await asyncio.sleep(0.002)
        packets = len(self.t.writes) - before
        self.assertLessEqual(packets, 0.6 / CoyoteLink.MIN_GAP + 3, packets)
        self.assertGreaterEqual(packets, 8)

    async def test_dps_reaches_the_device(self):
        await self.connect()
        self.c.set_intensity("AB", 100, "gui")
        self.c.set_dps_mode("power")
        self.assertTrue(await until(lambda: self.t.a == 0))
        await asyncio.sleep(0.1)
        self.c.dps.update("S", "Sock", 1.0)
        self.c.changed()
        self.assertTrue(await until(lambda: self.t.a == 100, 1.0))


class ThroughTheEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        s = Settings().validate()
        s.osc_port = 0
        s.api_port = 0
        s.api_token = "x"
        s.ramp_up_per_s = 0
        self.path = Path(self.tmp.name) / "settings.json"
        self.e = Engine(settings=s, settings_path=self.path, transport=SimulatedTransport())

    def tearDown(self):
        self.e.shutdown()
        self.tmp.cleanup()

    def osc(self, name, *args):
        self.e._on_osc("/avatar/parameters/" + name, list(args))

    def test_the_zero_parameters_zero_their_channel(self):
        self.osc("CoyoteA", 0.5)
        self.osc("CoyoteB", 0.25)
        self.osc("CoyoteZeroA", True)
        snap = self.e.control.snapshot()["channels"]
        self.assertEqual((snap["A"]["target"], snap["B"]["target"]), (0.0, 50.0))
        self.osc("CoyoteZeroB", False)                           # the button being released does nothing
        self.assertEqual(self.e.control.snapshot()["channels"]["B"]["target"], 50.0)
        self.osc("CoyoteZeroB", True)
        self.assertEqual(self.e.control.snapshot()["channels"]["B"]["target"], 0.0)

    def test_zero_works_for_a_level_set_in_the_window(self):
        self.e.control.set_intensity("A", 70, "gui")
        self.osc("CoyoteZeroA", True)
        self.assertEqual(self.e.control.snapshot()["channels"]["A"]["target"], 0.0)

    def test_sensor_messages_are_stored_and_the_socket_is_saved(self):
        self.osc("CoyoteDPS/Pussy/Sock", 0.9)
        self.assertAlmostEqual(self.e.control.dps.channel_level(0), 0.75, places=6)
        self.assertEqual(load_settings(self.path).dps_sockets, [{"name": "Pussy", "a": True, "b": True}])

    def test_changing_avatar_disconnects_the_sensors(self):
        self.osc("CoyoteDPS/Pussy/Sock", 1.0)
        self.e._on_osc("/avatar/change", ["avtr_x"])
        self.assertIsNone(self.e.control.dps.channel_level(0))

    def test_the_mode_is_not_saved_but_the_settings_are(self):
        self.e.set_dps_mode("power")
        self.e.configure_dps(dps_power_min_pct=30, dps_freq_near_hz=90)
        raw = self.path.read_text(encoding="utf-8")
        self.assertNotIn('"dps_mode"', raw)
        s = load_settings(self.path)
        self.assertEqual((s.dps_power_min_pct, s.dps_freq_near_hz), (30, 90))
        with self.assertRaises(ControlError):
            self.e.configure_dps(ai_cap=3)

    def test_routing_a_socket(self):
        self.osc("CoyoteDPS/Anal/Sock", 1.0)
        self.e.set_dps_socket("Anal", False, True)
        self.assertIsNone(self.e.control.dps.channel_level(0, self.e.control._clock() + 10))
        self.assertEqual(self.e.control.dps.channel_level(1), 1.0)
        self.e.forget_dps_socket("Anal")
        self.assertEqual(self.e.settings.dps_sockets, [])

    def test_real_udp_packets_arrive(self):
        self.e.start_osc()
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.sendto(encode_message("/avatar/parameters/CoyoteDPS/Mouth/Sock", 1.0), ("127.0.0.1", self.e.osc.port))
            end = time.time() + 2
            while time.time() < end and self.e.control.dps.channel_level(0) is None:
                time.sleep(0.01)
            self.assertEqual(self.e.control.dps.channel_level(0), 1.0)
        finally:
            sock.close()


class SettingsCleaning(unittest.TestCase):
    def test_values_are_clamped_and_sockets_cleaned(self):
        s = Settings(dps_freq_far_hz=0, dps_freq_near_hz=500, dps_socket_range_cm=999,
                     dps_release_ms="x", dps_sockets=[{"name": " A "}, {"name": "A"}, {"name": ""}, "junk",
                                                       {"name": "B", "a": False, "b": False}]).validate()
        self.assertEqual((s.dps_freq_far_hz, s.dps_freq_near_hz, s.dps_socket_range_cm, s.dps_release_ms),
                         (1, 100, 45, 300))
        self.assertFalse(hasattr(s, "dps_plug_start_cm"))   # a plug now starts exactly at the entrance
        self.assertEqual(s.dps_sockets, [{"name": "A", "a": True, "b": True}, {"name": "B", "a": False, "b": False}])

    def test_old_settings_files_get_the_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "settings.json"
            p.write_text('{"ramp_up_per_s": 400}', encoding="utf-8")
            s = load_settings(p)
            self.assertEqual((s.fast_send, s.osc_param_zero_a, s.dps_power_min_pct, s.dps_sockets),
                             (True, "CoyoteZeroA", 50, []))
            save_settings(s, p)
            self.assertEqual(load_settings(p).ramp_up_per_s, 400)


if __name__ == "__main__":
    unittest.main()
