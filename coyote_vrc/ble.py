"""Bluetooth layer: transport (bleak or simulated) and the send loop.

The protocol wants one B0 packet every 100 ms. To keep the delay between a click and the device as short as possible
("instant send", Settings.fast_send), a change of the desired output WAKES the loop, which sends the next packet right
away (never sooner than MIN_GAP after the previous one) and restarts the 100 ms rhythm from there.

On Windows bleak has to run in a thread with its own asyncio loop (the GUI uses the main
thread), which is why `AsyncThread` exists.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Callable, Optional

from . import protocol
from .control import Controller
from .settings import Settings


# ======================================================================================
# Thread with its own asyncio loop
# ======================================================================================
class AsyncThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(name="ble-asyncio", daemon=True)
        self.loop = asyncio.new_event_loop()
        self._ready = threading.Event()

    def run(self) -> None:
        asyncio.set_event_loop(self.loop)
        self._ready.set()
        try:
            self.loop.run_forever()
        finally:
            try:
                self.loop.run_until_complete(self.loop.shutdown_asyncgens())
            except Exception:
                pass
            self.loop.close()

    def start_and_wait(self) -> None:
        self.start()
        self._ready.wait(2.0)

    def submit(self, coro):
        return asyncio.run_coroutine_threadsafe(coro, self.loop)

    def stop(self) -> None:
        self.loop.call_soon_threadsafe(self.loop.stop)


# ======================================================================================
# Transports
# ======================================================================================
class BleakTransport:
    """Real transport, via bleak (WinRT on Windows)."""

    DIRECT_TIMEOUT = 10.0   # a direct connection to a Coyote that is off or out of range gives up after this

    def __init__(self) -> None:
        self.client = None
        self.direct_error = ""
        self._write_response = False

    @property
    def connected(self) -> bool:
        return bool(self.client is not None and self.client.is_connected)

    @staticmethod
    def _bleak():
        try:
            import bleak  # noqa: WPS433 (late import on purpose: the app opens even without bleak)
        except ImportError as exc:
            raise RuntimeError("'bleak' library not installed — run: pip install bleak") from exc
        return bleak

    async def discover(self, timeout: float = 6.0) -> list[dict]:
        bleak = self._bleak()
        found = await bleak.BleakScanner.discover(timeout=timeout, return_adv=True)
        out = []
        for _addr, (dev, adv) in found.items():
            name = (dev.name or adv.local_name or "").strip()
            out.append({"name": name, "address": dev.address, "rssi": adv.rssi})
        out.sort(key=lambda d: (d["name"] != protocol.DEVICE_NAME, d["name"] == "", -(d["rssi"] or -999)))
        return out

    async def connect(self, address: Optional[str], on_disconnect: Callable[[], None],
                      on_notify: Callable[[bytes], None], scan: bool = True) -> dict:
        """`scan=False` only tries the saved address: the quick way back to a Coyote whose link has just dropped."""
        bleak = self._bleak()
        self.direct_error = ""
        name = protocol.DEVICE_NAME
        client = await self._connect_direct(bleak, address, on_disconnect) if address else None
        if client is None and address and not scan:
            raise RuntimeError(f"the Coyote at {address} did not answer"
                               + (f" ({self.direct_error})" if self.direct_error else ""))
        if client is None:  # no saved address, or the direct connection failed: search by the Coyote 3.0 name
            device = await bleak.BleakScanner.find_device_by_filter(
                lambda d, adv: (d.name or adv.local_name or "").strip() == protocol.DEVICE_NAME,
                timeout=10.0,
            )
            if device is None:
                raise RuntimeError(
                    f"Coyote ({protocol.DEVICE_NAME}) not found — turn the device on, keep it near the PC and "
                    "close any other app connected to it (the Coyote accepts only one connection at a time)"
                    + (f"; direct connection: {self.direct_error}" if self.direct_error else "")
                )
            name = device.name or protocol.DEVICE_NAME
            client = bleak.BleakClient(device, disconnected_callback=lambda _c: on_disconnect())
            try:
                await client.connect()
            except BaseException:
                await self._dispose(client)
                raise
        self.client = client   # from here on a failure is cleaned up by disconnect() (CoyoteLink._goodbye)
        char = client.services.get_characteristic(protocol.CHAR_WRITE)
        if char is None:
            # bleak silently skips a service Windows answers "access denied" for: it happens for a moment while another
            # program (or one that just closed) still holds the Coyote. The next attempt usually gets it.
            raise RuntimeError("Windows did not hand over the Coyote's command characteristic (0x150A); another program "
                               "may still hold the device, or this is not a Coyote 3.0")
        self._write_response = "write-without-response" not in char.properties
        await client.start_notify(protocol.CHAR_NOTIFY, lambda _c, data: on_notify(bytes(data)))
        # No request for a shorter connection interval: 1.5.0 asked Windows for its "throughput optimized" parameters
        # (15 ms interval, 2 s supervision timeout) and the Coyote then dropped the link every 25-40 s. With the
        # parameters Windows picks by itself (30 ms, 4 s) the link holds.
        return {"name": name, "address": client.address}

    async def _connect_direct(self, bleak, address: str, on_disconnect: Callable[[], None]):
        """Connects to the saved address WITHOUT scanning first; None when that fails (the caller then scans).

        When the Coyote is paired in the Windows Bluetooth settings, Windows itself reconnects to it as soon as it is
        switched on or right after the link drops (its light goes steady). A connected Coyote stops advertising, so it
        never shows up in a scan, and the app used to report "not found" forever; a direct connection simply joins the
        link Windows already holds. It works just as well for a Coyote that is advertising.
        """
        device = bleak.BLEDevice(address, protocol.DEVICE_NAME, None)
        client = bleak.BleakClient(device, disconnected_callback=lambda _c: on_disconnect(),
                                   timeout=self.DIRECT_TIMEOUT)
        try:
            await client.connect()
            return client
        except Exception as exc:
            self.direct_error = f"{type(exc).__name__}: {exc}".rstrip(": ")
        except BaseException:   # cancelled: Disconnect pressed or the program is closing
            await self._dispose(client)
            raise
        await self._dispose(client)
        return None

    @staticmethod
    async def _dispose(client) -> None:
        """Releases everything bleak holds for this client, even when the link is already gone.

        After a lost link bleak closes only the GATT session; the GATT service objects stay open until disconnect(),
        which is also safe on a client that never connected (it returns at once)."""
        try:
            await asyncio.wait_for(client.disconnect(), timeout=5.0)
        except Exception:
            pass

    def link_parameters(self) -> str:
        """The parameters the link is really using right now, e.g. "interval 30.0 ms, supervision timeout 4.0 s"
        (diagnostic only; "" when Windows does not tell)."""
        try:
            params = self.client._backend._requester.get_connection_parameters()   # the WinRT BluetoothLEDevice
            return (f"interval {params.connection_interval * 1.25:.1f} ms, "
                    f"supervision timeout {params.link_timeout / 100:.1f} s")
        except Exception:
            return ""

    async def write(self, data: bytes) -> None:
        await self.client.write_gatt_char(protocol.CHAR_WRITE, data, response=self._write_response)

    async def read_battery(self) -> Optional[int]:
        try:
            raw = await self.client.read_gatt_char(protocol.CHAR_BATTERY)
            return int(raw[0])
        except Exception:
            return None

    async def disconnect(self) -> None:
        client, self.client = self.client, None
        if client is not None:   # also after a lost link: see _dispose
            await self._dispose(client)


class SimulatedTransport:
    """Fake device: validates commands like the Coyote would and returns B1. Used by the tests and --simulate."""

    def __init__(self) -> None:
        self.connected = False
        self.writes: list[bytes] = []
        self.a = 0
        self.b = 0
        self.soft = [200, 200]
        self.fail_next_connect = False
        self.out_of_range = False   # True: every connection attempt fails, like a Coyote the PC cannot hear
        self.attempts: list[bool] = []   # one entry per connection attempt: was it allowed to scan?
        self.battery = 87
        self._on_disc: Optional[Callable[[], None]] = None
        self._on_notify: Optional[Callable[[bytes], None]] = None

    async def discover(self, timeout: float = 6.0) -> list[dict]:
        return [{"name": protocol.DEVICE_NAME, "address": "SIM:00:00:00", "rssi": -40}]

    async def connect(self, address, on_disconnect, on_notify, scan: bool = True) -> dict:
        await asyncio.sleep(0)
        self.attempts.append(scan)
        if self.out_of_range:
            raise RuntimeError("simulated: out of range")
        if self.fail_next_connect:
            self.fail_next_connect = False
            raise RuntimeError("simulated connection failure")
        self.connected = True
        self._on_disc, self._on_notify = on_disconnect, on_notify
        return {"name": protocol.DEVICE_NAME + " (simulado)", "address": "SIM:00:00:00"}

    async def write(self, data: bytes) -> None:
        if not self.connected:
            raise ConnectionError("disconnected")
        data = bytes(data)
        self.writes.append(data)
        if data[0] == 0xBF and len(data) == 7:
            self.soft = [data[1] if data[1] <= 200 else self.soft[0], data[2] if data[2] <= 200 else self.soft[1]]
        elif data[0] == 0xB0 and len(data) == 20:
            self._apply_b0(data)

    def _apply_b0(self, d: bytes) -> None:
        seq, interp_a, interp_b = d[1] >> 4, (d[1] >> 2) & 3, d[1] & 3
        before = (self.a, self.b)
        cur = [self.a, self.b]
        for idx, (mode, val) in enumerate(((interp_a, d[2]), (interp_b, d[3]))):
            if mode == protocol.KEEP:
                continue
            new = {protocol.ADD: cur[idx] + val, protocol.SUB: cur[idx] - val, protocol.ABS: val}[mode]
            cur[idx] = max(0, min(200, self.soft[idx], new))
        self.a, self.b = cur
        if (self.a, self.b) != before and self._on_notify:
            self._on_notify(bytes([0xB1, seq, self.a, self.b]))

    async def read_battery(self) -> Optional[int]:
        return self.battery

    async def disconnect(self) -> None:
        self.connected = False

    # test helpers
    def drop(self) -> None:
        """Simulates a link loss (device switched off / out of range)."""
        self.connected = False
        if self._on_disc:
            self._on_disc()


# ======================================================================================
# Intensity sync (doc recommendation: sequence number + wait for B1)
# ======================================================================================
class IntensitySync:
    ACK_TIMEOUT = 0.25   # the device answers right away; a lost answer must not hold increases back for long

    def __init__(self) -> None:
        self.sent: list[Optional[int]] = [None, None]
        self._seq = 0
        self._pending = 0
        self._pending_at = 0.0
        self.waiting = False   # an increase is being held back until the B1 of the previous one arrives

    def reset(self) -> None:
        self.sent = [None, None]
        self._pending = 0
        self.waiting = False

    def next(self, desired: tuple[int, int], now: float) -> tuple[int, int, int, int, int]:
        """-> (seq, interp_a, interp_b, value_a, value_b). Only resends the intensity when it changes."""
        self.waiting = False
        if self._pending and now - self._pending_at > self.ACK_TIMEOUT:
            self._pending = 0
        diff = [self.sent[i] != desired[i] for i in (0, 1)]
        if not any(diff):
            return 0, protocol.KEEP, protocol.KEEP, 0, 0
        decrease = any(
            diff[i] and self.sent[i] is not None and desired[i] < self.sent[i] for i in (0, 1)
        )
        zero_only = all(desired[i] == 0 for i in (0, 1) if diff[i])
        # increases wait for B1; decreases and zeroing (safety) go straight through
        if self._pending and not (decrease or zero_only):
            self.waiting = True
            return 0, protocol.KEEP, protocol.KEEP, 0, 0
        modes = [protocol.ABS if diff[i] else protocol.KEEP for i in (0, 1)]
        vals = [desired[i] if diff[i] else 0 for i in (0, 1)]
        for i in (0, 1):
            if diff[i]:
                self.sent[i] = desired[i]
        if zero_only:
            # zeroing needs no confirmation (seq 0 = "no B1 needed") and must never wait
            return 0, modes[0], modes[1], vals[0], vals[1]
        self._seq = self._seq % 15 + 1
        self._pending, self._pending_at = self._seq, now
        return self._seq, modes[0], modes[1], vals[0], vals[1]

    def on_b1(self, seq: int) -> bool:
        """True when this answer releases an increase that is waiting (send it now)."""
        if seq and seq == self._pending:
            self._pending = 0
            if self.waiting:
                self.waiting = False
                return True
        return False


# ======================================================================================
# How much wave the device has waiting
# ======================================================================================
class WavePacer:
    """Every B0 with a valid wave gives the Coyote 100 ms more to play, and it plays them one after the other, while a change of
    the intensity works at once. So wave that was sent too early is heard too late: with a full packet for every early send
    (a button, each step of the ramp) the waiting wave grew with use, and a shock began with up to half a second of the old
    frequency at the new power.

    So a channel at zero gets no wave at all (the documented way to keep a channel quiet): when it starts, its first wave plays at
    once. A channel that is on gets wave only until LEAD is waiting, which is enough to ride out a late packet; a packet
    in between only carries the intensity."""
    SLICE = 0.1      # seconds of wave in one packet
    # once this much is waiting, a packet brings no more (so at most LEAD + SLICE is ever waiting). In the steady rhythm
    # 0.14 to 0.24 s wait; the answers of a real Coyote took 44 to 141 ms, so a packet may well be 0.1 s late
    LEAD = 0.2

    def __init__(self, clock: Callable[[], float] = time.perf_counter):
        self._clock = clock
        self.reset()

    def reset(self) -> None:
        self._until = [0.0, 0.0]         # when the wave sent so far will have been played
        self._on = [False, False]

    def waiting(self, i: int) -> float:
        return max(0.0, self._until[i] - self._clock())

    def wave(self, i: int, level: int, freq: list, width: list) -> tuple:
        """(frequencies, wave intensities) of channel `i` for this packet; `level` is the intensity it should have."""
        self._on[i] = level > 0
        if not self._on[i] or self.waiting(i) >= self.LEAD:
            return protocol.NO_WAVE
        self._until[i] = self._clock() + self.waiting(i) + self.SLICE
        return freq, width

    def hungry(self) -> bool:
        """A channel that is on has too little waiting (it just started, or a packet was late): send the next one soon."""
        return any(on and self.waiting(i) < self.LEAD for i, on in enumerate(self._on))


# ======================================================================================
# Connection + send loop
# ======================================================================================
class CoyoteLink:
    PERIOD = 0.1    # the protocol requires a B0 every 100 ms
    MIN_GAP = 0.03  # a packet sent early because something changed never follows the previous one sooner than this
    # Getting a dropped link back. The Coyote only plays what it receives every 100 ms, so every second without the link is a
    # second without output: the saved address is tried again at once, then after short pauses (not the up-to-10 s back-off
    # of a Coyote that was never there) for FAST_RETRY_S. A try on the address keeps listening for 10 s and picks the
    # Coyote up the moment it is reachable (measured: back 6.5 s into a try). A scan by name costs 10 more seconds of not
    # listening to that address, so only every SCAN_EVERY-th try does one.
    FAST_RETRY_S = 300.0
    FAST_RETRY_PAUSE = 0.5       # before the second try; doubles up to the maximum below
    FAST_RETRY_MAX_PAUSE = 2.0
    SCAN_EVERY = 6
    STILL_TRYING_LOG_S = 30.0    # how often the log repeats that it is still reconnecting

    def __init__(self, control: Controller, settings: Settings, transport, log: Optional[Callable[[str], None]] = None):
        self.control = control
        self.settings = settings
        self.transport = transport
        self.log = log or control.log
        self.sync = IntensitySync()
        self.pacer = WavePacer()
        self.bf_dirty = True
        self.state = "disconnected"
        self.name = ""
        self.address = ""
        self.battery: Optional[int] = None
        self.error = ""
        self.n_writes = 0
        self._want = False
        self._lost = False
        self._task: Optional[asyncio.Task] = None
        self._battery_task: Optional[asyncio.Task] = None
        self._interval_task: Optional[asyncio.Task] = None
        self._outage_timer: Optional[asyncio.TimerHandle] = None   # zeroes the levels if a drop lasts too long
        self._lost_at: Optional[float] = None   # time.monotonic() when an established link dropped, until it is back
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._wake = asyncio.Event()
        control.on_change = self.changed   # every change of the desired output sends the next packet right away

    # ---------------------------------------------------------------- API (coroutines on the BLE loop)
    async def connect(self, address: Optional[str] = None) -> None:
        self._loop = asyncio.get_running_loop()
        self._want = True
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._supervisor(address))

    async def disconnect(self) -> None:
        self._want = False
        self._wake.set()
        task = self._task
        if task is not None and not task.done():
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=4.0)
            except (asyncio.TimeoutError, Exception):
                task.cancel()

    async def scan(self, timeout: float = 6.0) -> list[dict]:
        return await self.transport.discover(timeout)

    def poke(self) -> None:
        """Wakes the loop (thread-safe): used by the emergency stop to send immediately."""
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self._wake.set)

    def changed(self) -> None:
        """The desired output changed (window, VRChat, AI, shock, DPS): send it now unless instant send is switched off."""
        if self.settings.fast_send and self.state == "connected":
            self.poke()

    @property
    def holding(self) -> bool:
        """True while a dropped link is still within the time the levels are kept (Settings.keep_levels_s): what is asked
        for now is what the Coyote gets when the link is back."""
        lost = self._lost_at
        return self._want and lost is not None and time.monotonic() - lost < self.settings.keep_levels_s

    def status(self) -> dict:
        lost = self._lost_at
        return {
            "state": self.state, "connected": self.state == "connected", "name": self.name,
            "address": self.address, "battery": self.battery, "error": self.error, "writes": self.n_writes,
            "holding": self.holding,
            "lost_for_s": None if lost is None else round(time.monotonic() - lost, 1),
        }

    # ---------------------------------------------------------------- internals
    def _set_state(self, state: str) -> None:
        self.state = state

    def _on_disc(self) -> None:
        self._lost = True
        self.poke()

    def _on_notify(self, data: bytes) -> None:
        msg = protocol.parse_b1(data)
        if msg is not None:
            self.control.set_actual(msg.a, msg.b)
            if self.sync.on_b1(msg.seq) and self.settings.fast_send:
                self.poke()   # the increase that was waiting for this answer goes out now

    async def _supervisor(self, address: Optional[str]) -> None:
        backoff = 1.0
        attempt = 0       # tries made since an established link dropped
        told_at = 0.0     # when the log last reported a failed try
        self._lost_at = None
        try:
            while self._want:
                connected = False
                recovering = self._lost_at is not None
                try:
                    target = address or self.settings.device_address or None
                    # a recovery shows "Reconnecting…" all the way through, not a new "Connecting…" on every try
                    self._set_state("reconnecting" if recovering else "connecting" if target else "searching")
                    self._lost = False
                    scan = not recovering or not target or attempt % self.SCAN_EVERY == self.SCAN_EVERY - 1
                    info = await self.transport.connect(target, self._on_disc, self._on_notify, scan)
                    backoff = 1.0
                    self.name, self.address, self.error = info.get("name", ""), info.get("address", ""), ""
                    if self.address:
                        self.settings.device_address = self.address
                    self.sync.reset()
                    self.pacer.reset()
                    self.bf_dirty = True
                    self._cancel_outage_timer()
                    gap = time.monotonic() - self._lost_at if recovering else None
                    if gap is not None and gap < self.settings.keep_levels_s:
                        self.control.resume_after_drop(gap)    # a short drop: carry on where it was
                    else:
                        self.control.reset_on_connect()        # first connection, or a drop longer than the limit
                    self._lost_at = None
                    connected = True
                    self._set_state("connected")
                    self.log(f"Connected to {self.name} ({self.address})")
                    self._interval_task = asyncio.create_task(self._log_link())
                    connected_at = asyncio.get_running_loop().time()
                    await self._stream()
                    if self._want:
                        lasted = asyncio.get_running_loop().time() - connected_at
                        self.log(f"Bluetooth connection lost after {lasted:.0f} s")
                except asyncio.CancelledError:
                    if self._stop_requested():
                        raise
                    # Nobody cancelled this task: bleak raises CancelledError when Windows itself cancels a Bluetooth
                    # operation (the link dropped while it was running). That is a lost link, not a stop: keep trying.
                    self.error = "Windows cancelled a Bluetooth operation (the link was lost)"
                    told_at = self._log_failure(told_at)
                except Exception as exc:
                    self.error = f"{type(exc).__name__}: {exc}"
                    told_at = self._log_failure(told_at)
                finally:
                    if connected and self._want and self.settings.auto_reconnect:
                        self._lost_at, attempt, told_at = time.monotonic(), 0, 0.0
                        self._set_state("reconnecting")
                        self._arm_outage_timer()
                        keep = self.settings.keep_levels_s
                        self.log("Reconnecting" + (f"; the levels are kept for {keep} s" if keep else ""))
                    elif recovering:
                        attempt += 1
                    await self._goodbye()
                    if connected:
                        self.control.set_actual(None, None)   # what the device last confirmed says nothing about it now
                if not self._want or not self.settings.auto_reconnect:
                    break
                self._set_state("reconnecting")
                if self._lost_at is not None and time.monotonic() - self._lost_at < self.FAST_RETRY_S:
                    pause = min(self.FAST_RETRY_PAUSE * 2 ** min(attempt - 1, 8), self.FAST_RETRY_MAX_PAUSE) if attempt else 0.0
                else:
                    pause, backoff = backoff, min(backoff * 2, 10.0)
                self._wake.clear()   # the drop itself left it set; from here only Disconnect, STOP and the like cut the pause
                if pause > 0:
                    try:
                        await asyncio.wait_for(self._wake.wait(), timeout=pause)
                    except asyncio.TimeoutError:
                        pass
        finally:
            self._cancel_outage_timer()
            self._want = False
            self._lost_at = None
            self._set_state("disconnected")
            self.log("Bluetooth disconnected")

    def _log_failure(self, told_at: float) -> float:
        """Logs a failed try. While a dropped link is being recovered the tries are seconds apart, so after the first one the
        log only says now and then that it is still at it. Returns when it last wrote."""
        now = time.monotonic()
        if self._lost_at is None or not told_at:
            self.log(f"Bluetooth error: {self.error}")
        elif now - told_at < self.STILL_TRYING_LOG_S:
            return told_at
        else:
            self.log(f"Still reconnecting after {now - self._lost_at:.0f} s: {self.error}")
        return now

    def _arm_outage_timer(self, seconds: Optional[float] = None) -> None:
        self._cancel_outage_timer()
        wait = self.settings.keep_levels_s if seconds is None else seconds
        self._outage_timer = asyncio.get_running_loop().call_later(wait, self._outage_too_long)

    def _cancel_outage_timer(self) -> None:
        timer, self._outage_timer = self._outage_timer, None
        if timer is not None:
            timer.cancel()

    def _outage_too_long(self) -> None:
        """The time the levels are kept passed without the link coming back: zero them now (the window shows it at once)."""
        self._outage_timer = None
        if self.state == "connected" or self._lost_at is None:
            return
        left = self._lost_at + self.settings.keep_levels_s - time.monotonic()
        if left > 0.05:   # the limit was raised during the drop
            self._arm_outage_timer(left)
        else:
            self.control.zero_after_outage(self.settings.keep_levels_s)

    def _stop_requested(self) -> bool:
        """True when this task really is being stopped (Disconnect, program exit), as opposed to a CancelledError
        that bleak raised for a Bluetooth operation Windows cancelled on its own."""
        if not self._want:
            return True
        task = asyncio.current_task()
        cancelling = getattr(task, "cancelling", None)   # Python 3.11+
        return bool(cancelling is not None and cancelling())

    async def _goodbye(self) -> None:
        for task in (self._battery_task, self._interval_task):
            if task is not None and not task.done():
                task.cancel()
        # a CancelledError here can also come from Windows (see _supervisor); cleanup must finish either way, and a real
        # stop has already cleared self._want, which ends the supervisor right after
        if self.transport.connected:
            try:  # leave the device at zero before exiting
                await self.transport.write(protocol.encode_zero())
            except (Exception, asyncio.CancelledError):
                pass
        try:
            await self.transport.disconnect()
        except (Exception, asyncio.CancelledError):
            pass

    def _bf(self) -> bytes:
        s = self.settings
        return protocol.encode_bf(
            s.channel_ceiling(0), s.channel_ceiling(1),
            s.freq_balance_a, s.freq_balance_b, s.width_balance_a, s.width_balance_b,
        )

    async def _read_battery(self) -> None:
        """In its own task: a slow read must never hold a packet back."""
        try:
            self.battery = await asyncio.wait_for(self.transport.read_battery(), timeout=1.5)
        except Exception:
            pass

    async def _log_link(self) -> None:
        """Diagnostic: the connection parameters Windows actually uses, a few seconds after connecting."""
        await asyncio.sleep(3.0)
        read = getattr(self.transport, "link_parameters", None)
        value = read() if read is not None and self.transport.connected else ""
        if value:
            self.log(f"Bluetooth link: {value}")

    async def _stream(self) -> None:
        loop = asyncio.get_running_loop()
        next_t = last = loop.time()
        battery_at = -1e9
        while self._want and self.transport.connected and not self._lost:
            self._wake.clear()   # whatever changes from here on wakes the loop for the next packet
            now = loop.time()
            frame = self.control.step(now - last)
            last = now
            if self.bf_dirty:  # soft limit + balances; the doc says to rewrite on every connection
                await self.transport.write(self._bf())
                self.bf_dirty = False
            seq, ia, ib, sa, sb = self.sync.next(frame.intensity, now)
            waves = [self.pacer.wave(i, frame.intensity[i], frame.freq[i], frame.width[i]) for i in (0, 1)]
            await self.transport.write(protocol.encode_b0(seq, ia, ib, sa, sb, *waves[0], *waves[1]))
            self.n_writes += 1
            sent_at = time.perf_counter()
            if now - battery_at > 60.0 and (self._battery_task is None or self._battery_task.done()):
                battery_at = now
                self._battery_task = asyncio.create_task(self._read_battery())
            next_t += self.PERIOD
            if self.pacer.hungry():
                next_t = min(next_t, loop.time() + self.MIN_GAP)
            delay = next_t - loop.time()
            if delay < -1.0:  # stalled for a long time: restart the cadence instead of "catching up"
                next_t, delay = loop.time(), 0.0
            if delay > 0:
                try:
                    await asyncio.wait_for(self._wake.wait(), timeout=delay)
                    # measured with perf_counter: the event loop's own clock is only ~16 ms precise on Windows and may
                    # let a sleep end early
                    while (gap := sent_at + self.MIN_GAP - time.perf_counter()) > 0:
                        await asyncio.sleep(gap)
                    next_t = loop.time()  # woke early (a change, emergency stop, disconnect): restart the cadence
                except asyncio.TimeoutError:
                    pass
            else:
                await asyncio.sleep(0)
