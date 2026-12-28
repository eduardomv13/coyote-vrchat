"""Engine: wires Controller + Bluetooth + OSC + local API together. The GUI only talks to this class."""
from __future__ import annotations

import copy
import threading
from typing import Optional

from . import dps, patterns
from .api import ApiServer
from .ble import AsyncThread, BleakTransport, CoyoteLink
from .control import ControlError, Controller
from .osc import OscListener, OscSender
from .remote import RemoteControl
from .settings import SHOCK_CHANNELS, Settings, load_settings, save_settings
from .shock import ShockTrigger, render_text

OSC_PREFIX = "/avatar/parameters/"
OSC_AVATAR_CHANGE = "/avatar/change"
DPS_WAKE_STEP = 0.01   # a closeness change smaller than this waits for the next regular packet


def _to_float(arg) -> Optional[float]:
    if isinstance(arg, bool):
        return 1.0 if arg else 0.0
    if isinstance(arg, (int, float)):
        return float(arg)
    return None


def _osc_hz(arg) -> Optional[float]:
    """Frequency from the avatar: INTEGER only, in Hz (1..200). Zero and floats are ignored on purpose:
    a parameter that is not initialized yet arrives as 0 and must not drop the frequency to 1 Hz."""
    if isinstance(arg, bool) or not isinstance(arg, int) or arg <= 0:
        return None
    return float(arg)


def _osc_pattern(arg) -> Optional[str]:
    """Pattern from the avatar: an INTEGER of patterns.OSC_PATTERNS. Anything else (0 above all) is ignored."""
    return None if isinstance(arg, bool) or not isinstance(arg, int) else patterns.OSC_PATTERNS.get(arg)


class Engine:
    def __init__(self, settings: Optional[Settings] = None, settings_path=None, transport=None):
        self.settings_path = settings_path
        self.settings = settings or load_settings(settings_path)
        self.control = Controller(self.settings)
        self.loop = AsyncThread()
        self.loop.start_and_wait()
        self.transport = transport or BleakTransport()
        self.link = CoyoteLink(self.control, self.settings, self.transport)
        self.vrc_out = OscSender()   # to VRChat (chatbox)
        self.shock = ShockTrigger(self.settings, self.control, lambda: self.link.state == "connected", self.vrc_out,
                                  is_holding=lambda: self.link.holding)
        self.remote = RemoteControl(self.settings, self.control, self.shock, lambda: self.link.state == "connected")
        self.osc: Optional[OscListener] = None
        self.osc_error = ""
        self.api: Optional[ApiServer] = None
        self.api_error = ""
        self._closed = False
        self._save_lock = threading.Lock()   # the OSC thread saves too (a new DPS socket was discovered)
        self._dps_sent = [None, None]        # closeness at the last early send

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        self.start_osc()
        self.start_api()

    def shutdown(self) -> None:
        if self._closed:  # may be called by the GUI and again by main.py
            return
        self._closed = True
        self.control.emergency_stop("program exit")
        self.remote.close("the program was closed", wait=1.5)
        try:
            self.loop.submit(self.link.disconnect()).result(timeout=6)
        except Exception:
            pass
        self.stop_osc()
        self.stop_api()
        self.shock.clear_now()     # do not leave our chatbox message on screen after the program is gone
        self.vrc_out.close()
        self.save()
        self.loop.stop()

    def save(self) -> None:
        with self._save_lock:
            save_settings(self.settings, self.settings_path)

    # ------------------------------------------------------------------ Bluetooth
    def connect(self, address: Optional[str] = None) -> None:
        self.loop.submit(self.link.connect(address or None))

    def disconnect(self) -> None:
        self.loop.submit(self.link.disconnect())

    def scan(self):
        """Returns a Future (concurrent.futures) with the list of devices."""
        return self.loop.submit(self.link.scan())

    # ------------------------------------------------------------------ control
    def emergency_stop(self, source: str = "gui") -> None:
        self.control.emergency_stop(source)
        self.shock.clear_now()     # a "Shock 37%" message must not outlive a shock that was just cancelled
        self.link.poke()

    def resume(self) -> None:
        self.control.resume("gui")

    def zero_channel(self, ch, source: str = "panel") -> None:
        """One channel to zero at once (the panel's A / B ZERO buttons, or the window)."""
        self.control.zero_channel(ch, source)
        self.link.poke()

    def set_fast_send(self, on: bool) -> None:
        on = bool(on)
        if on != self.settings.fast_send:
            self.settings.fast_send = on
            self.control.log("Instant send " + ("ON: changes go to the device at once" if on else
                                                "OFF: changes wait for the next 100 ms tick"))
            self.save()

    # ------------------------------------------------------------------ DPS (see dps.py)
    _DPS_KEYS = ("dps_channel_a", "dps_channel_b", "dps_freq_far_hz", "dps_freq_near_hz", "dps_freq_silent_idle",
                 "dps_power_min_pct", "dps_power_max_pct", "dps_socket_range_cm", "dps_release_ms",
                 "dps_silence_timeout_s", "dps_sockets")

    def set_dps_mode(self, mode: str) -> None:
        self.control.set_dps_mode(mode, "gui")
        self._dps_sent = [None, None]
        self.link.poke()

    def configure_dps(self, **kw) -> set:
        unknown = set(kw) - set(self._DPS_KEYS)
        if unknown:
            raise ControlError("unknown setting: " + ", ".join(sorted(unknown)))
        s = self.settings
        before = copy.deepcopy({k: getattr(s, k) for k in self._DPS_KEYS})
        for key, value in kw.items():
            setattr(s, key, copy.deepcopy(value))
        s.validate()
        changed = {k for k in self._DPS_KEYS if getattr(s, k) != before[k]}
        if changed:
            self.save()
            self.control.changed()
        return changed

    def set_dps_socket(self, name: str, a: bool, b: bool) -> set:
        """Routes one socket to the channels."""
        sockets = [dict(e, a=bool(a), b=bool(b)) if e["name"] == name else dict(e) for e in self.settings.dps_sockets]
        return self.configure_dps(dps_sockets=sockets)

    def forget_dps_socket(self, name: str) -> None:
        self.control.dps.forget(name)
        self.save()
        self.control.changed()

    def dps_status(self) -> dict:
        snap = self.control.snapshot()["dps"]
        return {"mode": snap["mode"], "channels": snap["channels"], "sockets": self.control.dps.status(),
                "packets": self.control.dps.packets}

    def _on_dps(self, socket: str, kind: str, value: float) -> None:
        tracker = self.control.dps
        moved = tracker.update(socket, kind, value)
        if tracker.settings_changed:
            tracker.settings_changed = False
            self.control.log(f"DPS: found socket '{socket}' on the avatar")
            self.save()
        if not moved or self.control.dps_mode == dps.MODE_OFF:
            return
        levels = [tracker.channel_level(i) for i in (0, 1)]
        if any((new is None) != (old is None) or (new is not None and abs(new - old) >= DPS_WAKE_STEP)
               for new, old in zip(levels, self._dps_sent)):
            self._dps_sent = levels
            self.control.changed()

    def configure(self, **kw) -> set:
        changed = self.control.configure(**kw)
        if changed & {"max_intensity_a", "max_intensity_b", "width_balance_a", "width_balance_b"}:
            self.link.bf_dirty = True  # rewrite the soft limits and the balances (BF) on the device
            self.link.poke()
        if changed:
            self.save()
        return changed

    # ------------------------------------------------------------------ shock trigger (ShockOSC contact)
    _SHOCK_RANGE_KEYS = tuple(f"shock_{ch}_{end}_{kind}" for ch in SHOCK_CHANNELS for kind in ("pct", "s")
                              for end in ("min", "max"))
    _SHOCK_KEYS = _SHOCK_RANGE_KEYS + ("shock_triggers", "chatbox_enabled", "chatbox_host", "chatbox_port", "chatbox_text",
                                       "chatbox_clear_s")

    def set_shock_enabled(self, on: bool) -> None:
        on = bool(on)
        if on == self.settings.shock_enabled:
            return
        self.settings.shock_enabled = on
        self.control.log("Shock trigger " + ("ENABLED" if on else "disabled"))
        if on:
            # Armed means ready: a shock needs the Coyote, so connect it now unless it is connected or on its way.
            if self.link.state in ("disconnected",):
                self.control.log("Shock trigger: the Coyote is not connected, connecting now…")
                self.connect()
        else:   # also cancel a shock that is running right now, and take our message off the screen
            self.control.stop_shock("trigger switched off")
            self.shock.clear_now()
            self.link.poke()

    def configure_shock(self, **kw) -> set:
        """Changes the shock-trigger settings (and the chatbox ones). Returns the keys that actually changed."""
        unknown = set(kw) - set(self._SHOCK_KEYS)
        if unknown:
            raise ControlError("unknown setting: " + ", ".join(sorted(unknown)))
        s = self.settings
        before = copy.deepcopy({k: getattr(s, k) for k in self._SHOCK_KEYS})
        for key, value in kw.items():
            setattr(s, key, copy.deepcopy(value))
        # moving only one end of a range past the other pushes the other end along (instead of swapping them)
        for ch in SHOCK_CHANNELS:
            for kind in ("pct", "s"):
                low, high = f"shock_{ch}_min_{kind}", f"shock_{ch}_max_{kind}"
                if low in kw and high not in kw and getattr(s, low) > getattr(s, high):
                    setattr(s, high, getattr(s, low))
                if high in kw and low not in kw and getattr(s, high) < getattr(s, low):
                    setattr(s, low, getattr(s, high))
        s.validate()
        changed = {k for k in self._SHOCK_KEYS if getattr(s, k) != before[k]}
        if changed:
            self.save()
        return changed

    def shock_status(self) -> dict:
        return self.shock.status()

    def test_shock(self, channels: str = "AB") -> dict:
        """The same as a touch on a contact that fires `channels` (it obeys every rule: switched on, no shock running on those
        channels, no emergency stop; without a connected Coyote it only shows the chatbox message)."""
        return self.shock.fire("gui", channels)

    def test_chatbox(self) -> bool:
        s = self.settings
        plan = {}
        for ch in "AB":      # the middle of each channel's limits, for the channels some contact fires (both if none)
            lo, hi, slo, shi = s.shock_limits(ch)
            plan[ch] = ((lo + hi) // 2, (slo + shi) // 2)
        used = {c for t in s.shock_triggers for c, on in (("A", t["a"]), ("B", t["b"])) if on}
        plan = {c: v for c, v in plan.items() if c in used} or plan
        text = render_text(s.chatbox_text, plan)
        return self.shock.show((text + " (test)")[:144])    # shown like a real one, so it is cleared like a real one

    # ------------------------------------------------------------------ remote control (see remote.py)
    _REMOTE_KEYS = ("remote_name", "remote_minutes", "remote_max_pct", "remote_max_s", "remote_pause_s", "remote_channel_a",
                    "remote_channel_b", "remote_hz", "remote_chatbox")

    def configure_remote(self, **kw) -> set:
        unknown = set(kw) - set(self._REMOTE_KEYS)
        if unknown:
            raise ControlError("unknown setting: " + ", ".join(sorted(unknown)))
        s = self.settings
        before = {k: getattr(s, k) for k in self._REMOTE_KEYS}
        for key, value in kw.items():
            setattr(s, key, value)
        s.validate()
        changed = {k for k in self._REMOTE_KEYS if getattr(s, k) != before[k]}
        if changed:
            self.save()
        return changed

    # ------------------------------------------------------------------ OSC
    def _on_osc(self, address: str, args: list) -> None:
        self.control.note_osc_packet()
        if address == OSC_AVATAR_CHANGE:   # the sensors of the old avatar will never say "gone"
            if self.control.dps.reset():
                self.control.log("DPS: avatar changed — nothing connected")
                self.control.changed()
            return
        if not address.startswith(OSC_PREFIX) or not args:
            return
        name = address[len(OSC_PREFIX):]
        s = self.settings
        value = _to_float(args[0])
        if value is None:
            return
        sensor = dps.parse_param(name)
        if sensor is not None:
            self._on_dps(sensor[0], sensor[1], value)
            return
        try:
            if s.osc_param_zero_a and name == s.osc_param_zero_a:
                if value >= 0.5:
                    self.zero_channel("A", "panel")
            elif s.osc_param_zero_b and name == s.osc_param_zero_b:
                if value >= 0.5:
                    self.zero_channel("B", "panel")
            elif s.osc_param_a and name == s.osc_param_a:
                self.control.record_osc_value(0, value)
                self.control.set_fraction(0, value, "osc")
            elif s.osc_param_b and name == s.osc_param_b:
                self.control.record_osc_value(1, value)
                self.control.set_fraction(1, value, "osc")
            elif s.osc_param_stop and name == s.osc_param_stop and value >= 0.5:
                self.emergency_stop("osc")
            elif s.osc_param_freq and name == s.osc_param_freq:
                hz = _osc_hz(args[0])
                if hz is not None:
                    self.control.set_frequency("AB", hz, "osc")
            elif s.osc_param_pattern and name == s.osc_param_pattern:
                pattern = _osc_pattern(args[0])
                if pattern is not None:
                    self.control.set_pattern(pattern, source="osc")
            elif self.shock.handles(name):
                self.shock.on_param(name, value >= 0.5)   # a shock contact (case-insensitive: _all / _All)
        except ControlError:
            pass  # emergency stop active etc.: ignore silently

    def start_osc(self) -> None:
        self.stop_osc()
        self.osc_error = ""
        s = self.settings
        if not s.osc_enabled:
            return
        listener = OscListener(s.osc_host, s.osc_port, self._on_osc)
        try:
            listener.start()
        except OSError as exc:
            self.osc_error = (
                f"could not listen on {s.osc_host}:{s.osc_port} ({exc.strerror or exc}) — "
                "another OSC program (e.g. another Coyote controller) may be using this port"
            )
            self.control.log("OSC: " + self.osc_error)
            return
        self.osc = listener
        self.control.log(f"OSC listening on {s.osc_host}:{s.osc_port}")

    def stop_osc(self) -> None:
        if self.osc is not None:
            self.osc.stop()
            self.osc = None
        if self.control.dps.reset():      # without OSC nobody can say a socket is gone
            self.control.changed()

    def osc_status(self) -> dict:
        o = self.osc
        return {
            "enabled": self.settings.osc_enabled,
            "listening": bool(o and o.listening),
            "error": self.osc_error,
            "packets": o.packets if o else 0,
            "host": self.settings.osc_host,
            "port": self.settings.osc_port,
        }

    # ------------------------------------------------------------------ local API
    def start_api(self) -> None:
        self.stop_api()
        self.api_error = ""
        server = ApiServer(self, "127.0.0.1", self.settings.api_port, self.settings.api_token)
        try:
            server.start()
        except OSError as exc:
            self.api_error = f"port {self.settings.api_port} unavailable ({exc.strerror or exc})"
            self.control.log("AI API: " + self.api_error)
            return
        self.api = server
        self.control.log(f"Local AI API at http://127.0.0.1:{server.port} (disabled until you allow it in the GUI)")

    def stop_api(self) -> None:
        if self.api is not None:
            self.api.stop()
            self.api = None
