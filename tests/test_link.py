import asyncio
import time
import unittest

from coyote_vrc import protocol
from coyote_vrc.ble import CoyoteLink, IntensitySync, SimulatedTransport, WavePacer
from coyote_vrc.control import Controller
from coyote_vrc.settings import Settings


async def until(cond, timeout=3.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while loop.time() < end:
        if cond():
            return True
        await asyncio.sleep(0.02)
    return cond()


class SyncTests(unittest.TestCase):
    ABS, KEEP = protocol.ABS, protocol.KEEP

    def test_first_call_is_a_zero_sync_without_ack(self):
        s = IntensitySync()
        self.assertEqual(s.next((0, 0), 0.0), (0, self.ABS, self.ABS, 0, 0))
        self.assertEqual(s.next((0, 0), 0.1), (0, self.KEEP, self.KEEP, 0, 0))

    def test_increase_waits_for_ack(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        self.assertEqual(s.next((10, 0), 0.1), (1, self.ABS, self.KEEP, 10, 0))
        self.assertEqual(s.next((20, 0), 0.15), (0, self.KEEP, self.KEEP, 0, 0))   # still no B1
        s.on_b1(1)
        self.assertEqual(s.next((20, 0), 0.2), (2, self.ABS, self.KEEP, 20, 0))

    def test_decrease_and_zero_bypass_pending(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        s.next((50, 0), 0.1)                        # pending, no B1
        seq, ia, ib, va, vb = s.next((30, 0), 0.12)  # a decrease goes straight through
        self.assertEqual((ia, va), (self.ABS, 30))
        self.assertNotEqual(seq, 0)
        seq, ia, ib, va, vb = s.next((0, 0), 0.14)   # zeroing goes straight through without requiring an ack
        self.assertEqual((seq, ia, va), (0, self.ABS, 0))

    def test_ack_timeout_releases(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        s.next((10, 0), 0.1)
        self.assertEqual(s.next((20, 0), 0.3)[0], 0)
        self.assertEqual(s.next((20, 0), 0.7)[1], self.ABS)

    def test_stale_ack_is_ignored(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        s.next((10, 0), 0.1)   # seq 1
        s.on_b1(7)             # ack for a different seq
        self.assertEqual(s.next((20, 0), 0.15)[0], 0)

    def test_sequence_cycles_1_to_15(self):
        s = IntensitySync()
        seqs = []
        for i in range(1, 31):
            seq = s.next((i, 0), float(i))[0]
            seqs.append(seq)
            s.on_b1(seq)
        self.assertEqual(seqs, [((k - 1) % 15) + 1 for k in range(1, 31)])

    def test_only_changed_channel_is_sent(self):
        s = IntensitySync()
        s.next((0, 0), 0.0)
        s.next((10, 0), 0.1)
        s.on_b1(1)
        seq, ia, ib, va, vb = s.next((10, 40), 0.2)
        self.assertEqual((ia, ib, vb), (self.KEEP, self.ABS, 40))


class PacerTests(unittest.TestCase):
    """How much wave is sent ahead (fake clock)."""
    WAVE = ([20] * 4, [100] * 4)

    def setUp(self):
        self.now = 100.0
        self.p = WavePacer(lambda: self.now)

    def send(self, level, i=0):
        return self.p.wave(i, level, *self.WAVE)

    def test_a_channel_at_zero_gets_no_wave(self):
        for _ in range(50):
            self.assertEqual(self.send(0), protocol.NO_WAVE)
            self.now += 0.1
        self.assertEqual(self.p.waiting(0), 0)
        self.assertFalse(self.p.hungry())
        self.assertTrue(any(w > 100 for w in protocol.NO_WAVE[1]))        # what makes the device drop it

    def test_nothing_is_added_when_a_channel_goes_to_zero(self):
        self.send(50)
        left = self.p.waiting(0)
        self.assertEqual(self.send(0), protocol.NO_WAVE)
        self.assertEqual(self.p.waiting(0), left)

    def test_the_first_wave_goes_out_at_once_and_a_reserve_follows(self):
        self.send(0)
        self.assertEqual(self.send(50), self.WAVE)
        self.assertTrue(self.p.hungry())
        for _ in range(2):
            self.now += 0.03
            self.assertEqual(self.send(50), self.WAVE)
        self.assertFalse(self.p.hungry())

    def test_early_packets_do_not_make_the_queue_longer(self):
        for _ in range(400):                                                # a packet every 30 ms: 3 times as many as needed
            self.send(50)
            self.assertLessEqual(self.p.waiting(0), WavePacer.LEAD + WavePacer.SLICE + 1e-9)
            self.now += 0.03
            self.assertGreater(self.p.waiting(0), 0.0)                      # and it never runs dry

    def test_the_channels_are_separate(self):
        for _ in range(5):
            self.send(50, i=0)
        self.assertEqual(self.send(50, i=0), protocol.NO_WAVE)
        self.assertEqual(self.send(50, i=1), self.WAVE)


class PlayingTransport(SimulatedTransport):
    """A device that plays its waves one after the other (100 ms each) while a new intensity works at once, like the real one."""

    def __init__(self):
        super().__init__()
        self.played, self.power, self.most = [], [], 0.0       # (start, frequency byte), (time, intensity) of channel A

    async def write(self, data):
        await super().write(data)
        now = time.perf_counter()
        if data[0] == 0xB0:
            if not self.power or self.power[-1][1] != self.a:
                self.power.append((now, self.a))
            if all(10 <= f <= 240 for f in data[4:8]) and all(w <= 100 for w in data[8:12]):
                start = max(now, self.played[-1][0] + 0.1) if self.played else now
                self.played.append((start, data[4]))
                self.most = max(self.most, start + 0.1 - now)


class LinkTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.settings = Settings().validate()
        self.settings.ramp_up_per_s = 0
        self.t = SimulatedTransport()
        self.control = Controller(self.settings)
        self.link = CoyoteLink(self.control, self.settings, self.t)

    async def asyncTearDown(self):
        await self.link.disconnect()

    async def connect(self):
        await self.link.connect()
        self.assertTrue(await until(lambda: self.link.state == "connected"))

    def b0s(self):
        return [w for w in self.t.writes if w[0] == 0xB0]

    async def test_connection_sequence_bf_first_then_zero_then_stream(self):
        await self.connect()
        self.assertTrue(await until(lambda: len(self.t.writes) >= 4))
        self.assertEqual(self.t.writes[0][0], 0xBF)                      # BF before everything
        self.assertEqual(list(self.t.writes[0][1:3]), [200, 200])
        self.assertEqual(self.t.writes[1][0], 0xB0)
        self.assertEqual(self.t.writes[1][1], 0x0F)                      # seq 0, A and B absolute
        self.assertEqual(list(self.t.writes[1][2:4]), [0, 0])            # zeroed
        self.assertEqual(self.t.writes[2][1], 0x00)                      # afterwards, wave only (without touching the intensity)
        self.assertIn("simulado", self.link.status()["name"])
        self.assertTrue(await until(lambda: self.link.battery == 87, 1.0))

    async def test_intensity_reaches_device_and_echo_updates_actual(self):
        await self.connect()
        self.control.set_intensity("A", 60, "gui")
        self.assertTrue(await until(lambda: self.t.a == 60))
        self.assertTrue(await until(lambda: self.control.snapshot()["channels"]["A"]["actual"] == 60))
        self.assertTrue(all(w[2] <= 200 and w[3] <= 200 for w in self.b0s()))

    async def test_waveform_and_frequency_reach_the_wire(self):
        await self.connect()
        self.control.set_intensity("AB", 20, "gui")
        self.control.set_frequency("A", 10, "gui")      # 100 ms -> byte 100
        width = bytes([100] * 4)                         # pulse width: always the maximum
        self.assertTrue(await until(lambda: any(w[4:12] == width + width and w[12:20] == bytes([20] * 4) + width for w in self.b0s())))

    async def test_silent_channels_get_no_wave(self):
        await self.connect()
        self.control.set_intensity("A", 20, "gui")
        self.assertTrue(await until(lambda: self.t.a == 20))
        n = len(self.b0s())
        self.assertTrue(await until(lambda: len(self.b0s()) > n + 5))
        later = self.b0s()[n:]
        self.assertTrue(any(max(w[8:12]) <= 100 for w in later))
        self.assertTrue(all(max(w[16:20]) > 100 for w in later), "B is at zero")

    async def test_a_shock_starts_with_its_own_frequency_however_many_came_before(self):
        self.settings.ramp_up_per_s = 400                 # steps of the ramp = extra packets
        self.t = self.link.transport = PlayingTransport()
        await self.connect()
        for n in range(6):
            self.control.start_shocks({"A": (60, 0.35, 10)}, "remote")       # 10 Hz = byte 100; the channel's own 50 Hz = byte 20
            self.assertTrue(await until(lambda: self.t.a == 60))
            self.assertTrue(await until(lambda: self.t.a == 0))
            await asyncio.sleep(0.15)
        on = [(t, self.t.power[i + 1][0]) for i, (t, level) in enumerate(self.t.power[:-1]) if level > 0]
        heard = [f for start, f in self.t.played for a, b in on if start + 0.1 > a + 0.001 and start < b - 0.001]
        self.assertGreater(len(heard), 12)
        self.assertEqual(set(heard), {100})
        self.assertLessEqual(self.t.most, WavePacer.LEAD + WavePacer.SLICE + 0.02)

    async def test_ramp_is_gradual(self):
        self.settings.ramp_up_per_s = 200
        await self.connect()
        self.control.set_intensity("A", 100, "gui")
        await asyncio.sleep(0.25)
        self.assertLess(self.t.a, 100)
        self.assertTrue(await until(lambda: self.t.a == 100, 3.0))

    async def test_cap_goes_to_bf_and_is_enforced(self):
        self.settings.max_intensity_a = self.settings.max_intensity_b = 80
        await self.connect()
        self.assertTrue(await until(lambda: len(self.t.writes) >= 1))
        self.assertEqual(list(self.t.writes[0][1:3]), [80, 80])
        self.control.set_intensity("AB", 200, "gui")
        self.assertTrue(await until(lambda: self.t.a == 80 and self.t.b == 80))
        self.assertEqual(self.t.soft, [80, 80])

    async def test_changing_cap_rewrites_bf(self):
        await self.connect()
        self.assertTrue(await until(lambda: len(self.b0s()) >= 2))
        self.control.configure(max_intensity_a=120, max_intensity_b=120)
        self.link.bf_dirty = True
        self.link.poke()
        self.assertTrue(await until(lambda: self.t.soft == [120, 120]))

    async def test_each_channel_has_its_own_soft_limit_on_the_device(self):
        self.settings.max_intensity_a, self.settings.max_intensity_b = 60, 140
        await self.connect()
        self.assertTrue(await until(lambda: len(self.t.writes) >= 1))
        self.assertEqual(list(self.t.writes[0][1:3]), [60, 140])
        self.control.set_intensity("AB", 200, "gui")
        self.assertTrue(await until(lambda: self.t.a == 60 and self.t.b == 140))
        self.assertEqual(self.t.soft, [60, 140])

    def bfs(self):
        return [w for w in self.t.writes if w[0] == 0xBF]

    async def test_intensity_balance_goes_to_bf_on_connect(self):
        self.settings.width_balance_a, self.settings.width_balance_b = 30, 220
        await self.connect()
        self.assertTrue(await until(lambda: len(self.bfs()) >= 1))
        # 0xBF | soft A, B | frequency balance A, B | intensity balance A, B (the doc's order)
        self.assertEqual(self.bfs()[0], bytes([0xBF, 200, 200, 160, 160, 30, 220]))

    async def test_changing_the_intensity_balance_rewrites_bf(self):
        await self.connect()
        self.assertTrue(await until(lambda: len(self.bfs()) >= 1 and len(self.b0s()) >= 2))
        n = len(self.bfs())
        self.control.configure(width_balance_a=180)
        self.link.bf_dirty = True
        self.link.poke()
        self.assertTrue(await until(lambda: len(self.bfs()) > n))
        self.assertEqual(self.bfs()[-1], bytes([0xBF, 200, 200, 160, 160, 180, 100]))

    async def test_emergency_stop_is_fast_even_with_pending_ack(self):
        await self.connect()
        self.control.set_intensity("A", 150, "gui")
        self.assertTrue(await until(lambda: self.t.a == 150))
        t0 = time.monotonic()
        self.control.emergency_stop("gui")
        self.link.poke()
        self.assertTrue(await until(lambda: self.t.a == 0, 0.6))
        self.assertLess(time.monotonic() - t0, 0.4)

    async def test_stream_cadence_is_100ms(self):
        await self.connect()
        await asyncio.sleep(0.3)
        before = len(self.b0s())
        await asyncio.sleep(1.0)
        n = len(self.b0s()) - before
        self.assertTrue(8 <= n <= 12, n)

    def logs(self):
        return self.control.log_since(0)[1]

    async def test_a_short_drop_keeps_the_level_and_rewrites_bf(self):
        await self.connect()
        self.control.set_intensity("A", 50, "gui")
        self.assertTrue(await until(lambda: self.t.a == 50))
        bf_before = sum(1 for w in self.t.writes if w[0] == 0xBF)
        self.t.drop()
        self.assertTrue(await until(lambda: self.link.state == "connected" and
                                    sum(1 for w in self.t.writes if w[0] == 0xBF) > bf_before, 4.0))
        self.assertEqual(self.control.snapshot()["channels"]["A"]["target"], 50.0)   # back within 20 s: it continues
        self.assertTrue(await until(lambda: self.t.a == 50))
        self.assertTrue(any("the levels continue (A 50, B 0)" in line for line in self.logs()))

    async def test_after_a_short_drop_the_output_rises_again_with_the_ramp(self):
        self.settings.ramp_up_per_s = 100
        await self.connect()
        self.control.set_intensity("A", 60, "gui")
        self.assertTrue(await until(lambda: self.t.a == 60, 3.0))
        n = len(self.t.writes)
        self.t.drop()
        self.assertTrue(await until(lambda: len(self.t.writes) > n + 5 and self.t.a == 60, 5.0))
        abs_a = [w[2] for w in self.t.writes[n:] if w[0] == 0xB0 and (w[1] >> 2) & 3 == protocol.ABS]
        self.assertTrue(abs_a)
        self.assertLess(abs_a[0], 60)            # the first packet after the drop restarts low: no jump straight to 60

    async def test_a_drop_longer_than_the_limit_zeroes_the_levels(self):
        self.settings.keep_levels_s = 0.4
        await self.connect()
        self.control.set_intensity("AB", 40, "gui")
        self.assertTrue(await until(lambda: self.t.a == 40 and self.t.b == 40))
        orig, blocked = self.t.connect, {"on": True}

        async def unreachable(*args):
            if blocked["on"]:
                raise RuntimeError("Coyote not found")
            return await orig(*args)

        self.t.connect = unreachable
        self.t.drop()
        self.assertTrue(await until(lambda: self.control.snapshot()["channels"]["A"]["target"] == 0.0, 3.0))
        self.assertEqual(self.control.snapshot()["channels"]["B"]["target"], 0.0)
        self.assertNotEqual(self.link.state, "connected")             # zeroed while still waiting for the device
        self.assertTrue(any("No Bluetooth for 0 s: intensities zeroed" in line for line in self.logs()))
        blocked["on"] = False
        self.assertTrue(await until(lambda: self.link.state == "connected", 12.0))
        await asyncio.sleep(0.3)
        self.assertEqual((self.t.a, self.t.b), (0, 0))

    def bf_count(self):
        return sum(1 for w in self.t.writes if w[0] == 0xBF)

    async def test_a_failed_attempt_during_a_short_drop_still_keeps_the_level(self):
        self.settings.keep_levels_s = 5
        await self.connect()
        self.control.set_intensity("A", 30, "gui")
        self.assertTrue(await until(lambda: self.t.a == 30))
        bf = self.bf_count()
        self.t.fail_next_connect = True            # the first attempt fails; the next one (half a second later) works
        self.t.drop()
        self.assertTrue(await until(lambda: self.bf_count() > bf and self.link.state == "connected", 6.0))
        self.assertEqual(self.control.snapshot()["channels"]["A"]["target"], 30.0)
        self.assertTrue(await until(lambda: self.t.a == 30))

    async def test_a_running_shock_carries_on_after_a_short_drop(self):
        await self.connect()
        self.control.start_shock("A", 30, 20)
        self.assertTrue(await until(lambda: self.t.a == 30))
        bf = self.bf_count()
        self.t.a = 0                                # the device falls silent while the link is gone
        self.t.drop()
        self.assertTrue(await until(lambda: self.bf_count() > bf and self.link.state == "connected", 4.0))
        self.assertTrue(await until(lambda: self.t.a == 30))
        shock = self.control.snapshot()["shock"]
        self.assertTrue(shock["active"])
        self.assertLessEqual(shock["remaining"]["A"], 20)   # its own time kept running: no extra seconds are added
        self.assertTrue(any("shock on A has" in line for line in self.logs()))

    async def test_a_shock_that_runs_out_during_the_drop_does_not_come_back(self):
        await self.connect()
        self.control.start_shock("A", 30, 0.3)
        self.assertTrue(await until(lambda: self.t.a == 30))
        self.t.out_of_range = True
        self.t.a = 0
        self.t.drop()
        await asyncio.sleep(0.6)
        self.t.out_of_range = False
        self.assertTrue(await until(lambda: self.link.state == "connected", 4.0))
        await asyncio.sleep(0.3)
        self.assertEqual(self.t.a, 0)
        self.assertFalse(self.control.snapshot()["shock"]["active"])

    async def drop_and_stay_out_of_range(self):
        self.t.out_of_range = True
        self.t.a = self.t.b = 0
        self.t.drop()
        self.assertTrue(await until(lambda: self.link.state == "reconnecting"))

    async def back_in_range(self, timeout=4.0):
        self.t.out_of_range = False
        self.assertTrue(await until(lambda: self.link.state == "connected", timeout))
        await asyncio.sleep(0.3)

    async def test_the_first_try_after_a_drop_is_at_once(self):
        await self.connect()
        bf = self.bf_count()
        t0 = time.monotonic()
        self.t.drop()
        self.assertTrue(await until(lambda: self.bf_count() > bf and self.link.state == "connected", 3.0))
        self.assertLess(time.monotonic() - t0, 0.5)

    async def test_recovery_knocks_on_the_saved_address_and_scans_only_now_and_then(self):
        self.link.FAST_RETRY_PAUSE, self.link.FAST_RETRY_MAX_PAUSE = 0.05, 0.05
        await self.connect()
        self.t.attempts.clear()
        await self.drop_and_stay_out_of_range()
        states = []
        end = time.monotonic() + 3.0
        while len(self.t.attempts) < 12 and time.monotonic() < end:
            states.append(self.link.state)
            await asyncio.sleep(0.01)
        self.assertEqual(self.t.attempts[:12], ([False] * 5 + [True]) * 2)
        self.assertEqual(set(states), {"reconnecting"})          # not a new "Connecting…" on every try
        self.assertTrue(self.link.status()["lost_for_s"] > 0)
        await self.back_in_range()

    async def test_it_is_back_soon_after_the_coyote_is_in_range_again(self):
        await self.connect()
        await self.drop_and_stay_out_of_range()
        await asyncio.sleep(4.0)                                  # the pauses have reached their maximum of 2 s
        t0 = time.monotonic()
        self.t.out_of_range = False
        self.assertTrue(await until(lambda: self.link.state == "connected", 4.0))
        self.assertLess(time.monotonic() - t0, 2.5)

    async def test_after_the_fast_retry_time_the_pauses_grow(self):
        self.link.FAST_RETRY_S = 0.0
        await self.connect()
        self.t.attempts.clear()
        await self.drop_and_stay_out_of_range()
        await asyncio.sleep(0.6)
        self.assertEqual(self.t.attempts, [])                     # the first try waits the ordinary 1 s
        await self.back_in_range()

    async def test_the_log_is_not_flooded_while_reconnecting(self):
        self.link.FAST_RETRY_PAUSE, self.link.FAST_RETRY_MAX_PAUSE = 0.02, 0.02
        await self.connect()
        self.t.attempts.clear()
        await self.drop_and_stay_out_of_range()
        self.assertTrue(await until(lambda: len(self.t.attempts) >= 10))
        errors = [line for line in self.logs() if "Bluetooth error" in line or "Still reconnecting" in line]
        self.assertEqual(len(errors), 1, errors)
        self.link.STILL_TRYING_LOG_S = 0.1
        self.assertTrue(await until(lambda: any("Still reconnecting after" in line for line in self.logs())))
        await self.back_in_range()

    async def test_the_emergency_stop_during_a_drop_keeps_everything_off(self):
        await self.connect()
        self.control.set_intensity("AB", 40, "gui")
        self.control.start_shock("A", 60, 20)
        self.assertTrue(await until(lambda: self.t.a == 60 and self.t.b == 40))
        await self.drop_and_stay_out_of_range()
        self.control.emergency_stop("gui")
        self.link.poke()
        await self.back_in_range()
        self.assertEqual((self.t.a, self.t.b), (0, 0))

    async def test_zero_during_a_drop_stays_zero_after_it(self):
        await self.connect()
        self.control.set_intensity("AB", 40, "gui")
        self.control.start_shock("A", 60, 20)
        self.assertTrue(await until(lambda: self.t.a == 60 and self.t.b == 40))
        await self.drop_and_stay_out_of_range()
        self.control.zero_channel("A", "panel")
        await self.back_in_range()
        self.assertTrue(await until(lambda: self.t.b == 40))
        self.assertEqual(self.t.a, 0)

    async def test_keeping_switched_off_zeroes_at_the_drop(self):
        self.settings.keep_levels_s = 0
        await self.connect()
        self.control.set_intensity("A", 40, "gui")
        self.assertTrue(await until(lambda: self.t.a == 40))
        await self.drop_and_stay_out_of_range()
        self.assertTrue(await until(lambda: self.control.snapshot()["channels"]["A"]["target"] == 0.0, 1.0))
        self.assertFalse(self.link.holding)
        await self.back_in_range()
        self.assertEqual(self.t.a, 0)

    async def test_raising_the_limit_during_a_drop_keeps_the_levels_longer(self):
        self.settings.keep_levels_s = 0.4
        await self.connect()
        self.control.set_intensity("A", 40, "gui")
        self.assertTrue(await until(lambda: self.t.a == 40))
        await self.drop_and_stay_out_of_range()
        self.settings.keep_levels_s = 30
        await asyncio.sleep(0.8)
        self.assertEqual(self.control.snapshot()["channels"]["A"]["target"], 40.0)
        await self.back_in_range()
        self.assertTrue(await until(lambda: self.t.a == 40))

    async def test_holding_only_while_a_drop_is_being_recovered(self):
        self.assertFalse(self.link.holding)
        await self.connect()
        self.assertFalse(self.link.holding)
        self.control.set_intensity("A", 20, "gui")
        self.assertTrue(await until(lambda: self.control.snapshot()["channels"]["A"]["actual"] == 20))
        await self.drop_and_stay_out_of_range()
        self.assertTrue(await until(lambda: self.control.snapshot()["channels"]["A"]["actual"] is None))
        self.assertTrue(self.link.holding)
        self.assertTrue(self.link.status()["holding"])
        await self.back_in_range()
        self.assertFalse(self.link.holding)
        self.assertIsNone(self.link.status()["lost_for_s"])

    async def test_disconnect_during_a_recovery_ends_it(self):
        await self.connect()
        await self.drop_and_stay_out_of_range()
        await self.link.disconnect()
        self.assertTrue(await until(lambda: self.link.state == "disconnected"))
        self.assertFalse(self.link.holding)
        self.assertIsNone(self.link._outage_timer)
        n = len(self.t.attempts)
        await asyncio.sleep(0.8)
        self.assertEqual(len(self.t.attempts), n)

    async def test_a_manual_reconnect_starts_from_zero(self):
        await self.connect()
        self.control.set_intensity("A", 35, "gui")
        self.assertTrue(await until(lambda: self.t.a == 35))
        await self.link.disconnect()
        await self.connect()
        self.assertEqual(self.control.snapshot()["channels"]["A"]["target"], 0.0)

    async def test_without_auto_reconnect_no_timer_is_left_behind(self):
        self.settings.auto_reconnect = False
        await self.connect()
        self.t.drop()
        self.assertTrue(await until(lambda: self.link.state == "disconnected", 2.0))
        self.assertIsNone(self.link._outage_timer)

    async def test_no_auto_reconnect(self):
        self.settings.auto_reconnect = False
        await self.connect()
        self.t.drop()
        self.assertTrue(await until(lambda: self.link.state == "disconnected", 2.0))
        await asyncio.sleep(0.3)
        self.assertEqual(self.link.state, "disconnected")

    async def test_connect_failure_is_reported_and_retried(self):
        self.t.fail_next_connect = True
        await self.link.connect()
        self.assertTrue(await until(lambda: "simulated" in self.link.error, 1.5))
        self.assertTrue(await until(lambda: self.link.state == "connected", 4.0))
        self.assertEqual(self.link.error, "")

    async def test_write_error_triggers_reconnect(self):
        await self.connect()
        orig = self.t.write
        calls = {"n": 0}

        async def flaky(data):
            calls["n"] += 1
            if calls["n"] == 3:
                raise ConnectionError("link dropped")
            await orig(data)

        self.t.write = flaky
        # the reconnection is immediate and clears link.error, so look at the log
        self.assertTrue(await until(lambda: any("link dropped" in line for line in self.logs()), 2.0))
        self.assertTrue(await until(lambda: calls["n"] > 3 and self.link.state == "connected", 4.0))

    async def test_a_cancelled_connect_from_windows_does_not_stop_reconnecting(self):
        # bleak raises CancelledError when Windows cancels a Bluetooth operation by itself: a lost link, not a stop
        orig = self.t.connect
        calls = {"n": 0}

        async def cancelled_once(*args):
            calls["n"] += 1
            if calls["n"] == 1:
                raise asyncio.CancelledError()
            return await orig(*args)

        self.t.connect = cancelled_once
        await self.link.connect()
        self.assertTrue(await until(lambda: self.link.state == "connected", 4.0))
        self.assertEqual(calls["n"], 2)
        self.assertTrue(any("Windows cancelled a Bluetooth operation" in line for line in self.control.log_since(0)[1]))

    async def test_a_cancelled_write_from_windows_is_a_lost_link(self):
        await self.connect()
        orig = self.t.write
        calls = {"n": 0}

        async def cancelled_third(data):
            calls["n"] += 1
            if calls["n"] == 3:
                raise asyncio.CancelledError()
            await orig(data)

        self.t.write = cancelled_third
        self.assertTrue(await until(lambda: any("Windows cancelled" in line for line in self.logs()), 2.0))
        self.assertTrue(await until(lambda: calls["n"] > 3 and self.link.state == "connected", 4.0))
        self.assertTrue(self.link._want)

    async def test_disconnect_still_stops_a_connection_attempt_that_hangs(self):
        started = asyncio.Event()

        async def hangs(*args):
            started.set()
            await asyncio.Event().wait()

        self.t.connect = hangs
        await self.link.connect()
        await asyncio.wait_for(started.wait(), 1.0)
        t0 = asyncio.get_running_loop().time()
        await self.link.disconnect()
        self.assertTrue(await until(lambda: self.link.state == "disconnected", 6.0))
        self.assertLess(asyncio.get_running_loop().time() - t0, 6.0)
        self.assertFalse(self.link._want)

    async def test_disconnect_leaves_device_at_zero(self):
        await self.connect()
        self.control.set_intensity("A", 40, "gui")
        self.assertTrue(await until(lambda: self.t.a == 40))
        await self.link.disconnect()
        self.assertFalse(self.t.connected)
        self.assertEqual(self.link.state, "disconnected")
        self.assertEqual((self.t.a, self.t.b), (0, 0))

    async def test_saved_address_is_remembered(self):
        await self.connect()
        self.assertEqual(self.settings.device_address, "SIM:00:00:00")


if __name__ == "__main__":
    unittest.main()
