"""Shared control state (GUI, OSC and AI write here; the BLE loop reads from here every 100 ms, or at once after a
change: see `on_change`).

Safety rules implemented in this module:
  * Each channel has its own intensity ceiling (`max_intensity_a` / `max_intensity_b`) for every source; the AI has its own
    ceiling (`ai_cap`) on top and only
    acts if `ai_enabled` is switched on in the GUI (it always starts off).
  * Rise limit (`ramp_up_per_s`): intensity rises at most X units/s; lowering is immediate. (A step that was not used up
    can be spent at once, up to a tenth of a second's worth, so the first step after a click goes out without waiting.)
  * LATCHED emergency stop: zeroes everything and ignores new commands until re-enabled from the GUI.
  * On connect, intensities start at zero. A dropped link that is back within `keep_levels_s` carries on where it was;
    a longer outage zeroes them.
  * Optional watchdog: zeroes OSC-driven channels if VRChat goes silent.
  * A timed shock (the contact trigger) is only a temporary MINIMUM level, with its own level and its own end time for
    each channel: it never lowers what the window/VRChat/AI ask for, lasts at most 30 s, follows the ceiling and the rise
    limit, and the emergency stop cancels it.
  * The DPS modes (see dps.py) only change what is SENT: the panel's values stay as they are. In "distance -> power" the
    output is a percentage of the panel's value (nothing while no one is connected), so DPS never goes above the panel.
  * "Zero channel" puts one channel at zero at once and cancels its shock.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Optional

from . import dps, patterns, protocol
from .settings import Settings


SHOCK_MAX_SECONDS = 30
RAMP_BURST_S = 0.1   # the rise limiter lets at most this much time's worth of unused rise go out in one step


class ControlError(Exception):
    """Invalid request (HTTP 400)."""


class ControlForbidden(ControlError):
    """Request refused by a safety rule (HTTP 403)."""


def channels_from(ch) -> tuple[int, ...]:
    if isinstance(ch, bool):
        raise ControlError(f"invalid channel: {ch!r}")
    if isinstance(ch, int) and ch in (0, 1):
        return (ch,)
    if isinstance(ch, (list, tuple)) and ch and all(isinstance(x, int) and not isinstance(x, bool) and x in (0, 1) for x in ch):
        return tuple(sorted(set(ch)))
    if isinstance(ch, str):
        s = ch.strip().upper().replace(" ", "")
        if s in ("A", "0"):
            return (0,)
        if s in ("B", "1"):
            return (1,)
        if s in ("AB", "BA", "A+B", "BOTH"):
            return (0, 1)
    raise ControlError(f"invalid channel: {ch!r} (use 'A', 'B' or 'AB')")


def _number(value, what: str = "value") -> float:
    if isinstance(value, bool):
        raise ControlError(f"invalid {what}: {value!r}")
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ControlError(f"invalid {what}: {value!r}") from None
    if not math.isfinite(v):
        raise ControlError(f"invalid {what}: {value!r}")
    return v


def _names(chans) -> str:
    return "+".join("AB"[i] for i in chans)


@dataclass
class ChannelState:
    target: float = 0.0      # requested intensity (0..ceiling)
    output: float = 0.0      # after the rise limiter (and the DPS mode / shock)
    rise: float = 0.0        # how much the rise limiter still allows the output to go up
    freq_hz: float = 50.0
    actual: Optional[int] = None  # last intensity reported by the device (B1)


# Pulse width ("wave intensity" 0..100 in every B0 packet): always the strongest. It used to have a slider per channel
# (and an AI tool); the user asked for it to be fixed at 100 to keep the program simple. Patterns still shape it over
# time, starting from this value.
PULSE_WIDTH = float(protocol.WIDTH_MAX)


@dataclass
class Frame:
    intensity: tuple[int, int]
    freq: tuple[list[int], list[int]]
    width: tuple[list[int], list[int]]


class Controller:
    _RANGES = {
        "max_intensity_a": (0, 200),
        "max_intensity_b": (0, 200),
        "width_balance_a": (0, 255),   # BF "intensity balance" (device-level, see Settings)
        "width_balance_b": (0, 255),
        "ramp_up_per_s": (0, 400),
        "ai_cap": (0, 200),
        "osc_timeout_s": (0, 3600),
    }

    def __init__(self, settings: Settings, clock=time.monotonic):
        self.settings = settings
        self._clock = clock
        self._lock = threading.RLock()
        self.ch = [ChannelState(freq_hz=float(settings.default_freq_hz)) for _ in range(2)]
        self.last_source = ["", ""]
        self.estopped = False
        self.pattern = patterns.DEFAULT_PATTERN
        self.pattern_speed = 1.0
        self.pattern_channels: tuple[int, ...] = (0, 1)
        self.pattern_alternate = False
        self._pclock = 0.0
        self._seed = [1, 2]
        self.last_osc: Optional[float] = None
        self.osc_values: list[Optional[float]] = [None, None]
        self.ai_last_action = ""
        # Shock overlay: until `shock_until[i]`, channel i never goes below shock_level[i] (see start_shocks)
        self.shock_level: list[float] = [0.0, 0.0]
        self.shock_until: list[float] = [0.0, 0.0]
        self.shock_hz: list[Optional[float]] = [None, None]    # the frequency of that shock; None = the channel's own
        # DPS: the sensor readings and the chosen mode (not saved: it always starts off)
        self.dps = dps.DpsTracker(settings, clock)
        self.dps_mode = dps.MODE_OFF
        self.dps_effective = [(None, None), (None, None)]   # per channel: (closeness, frequency) while DPS drives it
        # Called after any change of what should be sent (the Bluetooth link wakes up and sends it at once)
        self.on_change: Optional[Callable[[], None]] = None
        self._log: deque = deque(maxlen=400)
        self._log_n = 0

    def changed(self) -> None:
        cb = self.on_change
        if cb is not None:
            cb()

    # ------------------------------------------------------------------ log
    def log(self, msg: str) -> None:
        with self._lock:
            self._log_n += 1
            self._log.append((self._log_n, time.strftime("%H:%M:%S") + "  " + msg))

    def log_since(self, after: int):
        with self._lock:
            items = [(i, t) for i, t in self._log if i > after]
            return (items[-1][0] if items else after), [t for _, t in items]

    # ------------------------------------------------------------------ limits
    def cap(self, source: str, ch) -> int:
        """Intensity ceiling of one channel (`ch`: 0/1 or "A"/"B") for `source`; the AI's own ceiling applies on top."""
        (i,) = channels_from(ch)
        c = self.settings.channel_ceiling(i)
        return min(c, self.settings.ai_cap) if source == "ai" else c

    def _guard_ai(self, source: str) -> None:
        if source == "ai" and not self.settings.ai_enabled:
            raise ControlForbidden("AI control is disabled — the user has to enable it in the GUI")

    def apply_limits(self) -> None:
        with self._lock:
            for i, c in enumerate(self.ch):
                limit = self.cap("ai" if self.last_source[i] == "ai" else "gui", i)
                c.target = min(c.target, limit)
                c.output = min(c.output, limit)

    # ------------------------------------------------------------------ commands
    def set_intensity(self, ch, value, source: str = "gui") -> dict:
        chans = channels_from(ch)
        v = _number(value, "intensity")
        with self._lock:
            self._guard_ai(source)
            if self.estopped:
                raise ControlForbidden("EMERGENCY STOP active — re-enable it from the GUI")
            limits = {i: self.cap(source, i) for i in chans}
            per = {i: max(0.0, min(float(limits[i]), v)) for i in chans}
            differs = any(self.ch[i].target != per[i] for i in chans)
            for i in chans:
                self.ch[i].target = per[i]
                self.last_source[i] = source
            applied = min(per.values())   # when the channels have different ceilings, report the lowest
            if source == "ai":
                self.ai_last_action = f"intensity {_names(chans)} = {applied:.0f}"
            out = {"channels": _names(chans), "applied": applied, "clamped": applied != v, "limit": min(limits.values())}
            if len(chans) > 1 and len(set(per.values())) > 1:
                out["per_channel"] = {"AB"[i]: per[i] for i in chans}
        if differs:
            self.changed()
        return out

    def set_fraction(self, ch, fraction, source: str = "osc") -> dict:
        f = max(0.0, min(1.0, _number(fraction, "fraction")))
        chans = channels_from(ch)
        if len(chans) == 1:
            return self.set_intensity(ch, f * self.cap(source, chans[0]), source)
        return self.set_intensity(ch, f * min(self.cap(source, i) for i in chans), source)

    def set_frequency(self, ch, hz, source: str = "gui") -> dict:
        chans = channels_from(ch)
        v = _number(hz, "frequency")
        with self._lock:
            self._guard_ai(source)
            applied = max(protocol.MIN_HZ, min(protocol.MAX_HZ, v))
            differs = any(self.ch[i].freq_hz != applied for i in chans)
            for i in chans:
                self.ch[i].freq_hz = applied
            if source == "ai":
                self.ai_last_action = f"frequency {_names(chans)} = {applied:.0f} Hz"
        if differs:
            self.changed()
        return {"channels": _names(chans), "applied": applied, "clamped": applied != v}

    def set_pattern(self, name=None, speed=None, channels=None, alternate=None, source: str = "gui") -> dict:
        with self._lock:
            self._guard_ai(source)
            if name is not None and name not in patterns.PATTERNS:
                raise ControlError(f"unknown pattern: {name!r}. Options: {', '.join(patterns.PATTERNS)}")
            new_speed = None if speed is None else max(0.25, min(4.0, _number(speed, "speed")))
            new_chans = None if channels is None else channels_from(channels)
            if alternate is not None and not isinstance(alternate, bool):
                raise ControlError("'alternate' must be true/false")
            if new_speed is not None:
                self.pattern_speed = new_speed
            if new_chans is not None:
                self.pattern_channels = new_chans
            if alternate is not None:
                self.pattern_alternate = alternate
            if name is not None:
                self.pattern = name
                self._pclock = 0.0
                self.log(f"Pattern: {patterns.PATTERNS[name].label} ({source})")
                if source == "ai":
                    self.ai_last_action = f"pattern {patterns.PATTERNS[name].label}"
            state = self._pattern_state()
        self.changed()
        return state

    def _pattern_state(self) -> dict:
        p = patterns.PATTERNS[self.pattern]
        return {
            "name": self.pattern, "label": p.label, "speed": self.pattern_speed,
            "channels": _names(self.pattern_channels), "alternate": self.pattern_alternate,
        }

    # ------------------------------------------------------------------ shock (a timed minimum level)
    def _channel_shocking(self, i: int, now: float) -> bool:
        return now < self.shock_until[i] and self.shock_level[i] > 0

    def _shock_running(self, now: float) -> bool:
        return any(self._channel_shocking(i, now) for i in (0, 1))

    def _clear_shock_locked(self) -> None:
        self.shock_level = [0.0, 0.0]
        self.shock_until = [0.0, 0.0]
        self.shock_hz = [None, None]

    def _expire_shock(self, now: float) -> None:
        """Clears the channels whose shock time is up (the caller holds the lock)."""
        for i in (0, 1):
            if self.shock_until[i] and now >= self.shock_until[i]:
                self.shock_until[i] = 0.0
                self.shock_level[i] = 0.0
                self.shock_hz[i] = None
                self.log(f"Shock ended on {'AB'[i]}")

    def shock_active(self, ch=None) -> bool:
        """True while a shock runs on any channel, or on one of `ch` ("A", "B", "AB") when it is given."""
        chans = (0, 1) if ch is None else channels_from(ch)
        with self._lock:
            now = self._clock()
            self._expire_shock(now)
            return any(self._channel_shocking(i, now) for i in chans)

    def start_shocks(self, plan: dict, source: str = "osc") -> dict:
        """Starts timed shocks, each channel with its own level and its own duration: `plan` is
        {"A": (level, seconds), "B": (level, seconds)} (one or both). For its `seconds` a channel never goes below its
        `level`. It is a MINIMUM, so it never lowers what the window, VRChat or the AI already ask for. The ceiling, the rise
        limit and the emergency stop apply. All or nothing: it refuses if any of the channels is already shocking.
        (level, seconds, hz) also gives the channel that frequency while the shock lasts; then it has its own again."""
        if not isinstance(plan, dict) or not plan:
            raise ControlError("no shock requested")
        wanted = {}
        for ch, (level, seconds, *rest) in plan.items():
            (i,) = channels_from(ch)
            hz = None if not rest or rest[0] is None else max(protocol.MIN_HZ, min(protocol.MAX_HZ, _number(rest[0], "frequency")))
            wanted[i] = (_number(level, "intensity"), _number(seconds, "seconds"), hz)
        with self._lock:
            if self.estopped:
                raise ControlForbidden("EMERGENCY STOP active — re-enable it from the GUI")
            now = self._clock()
            self._expire_shock(now)
            busy = [i for i in wanted if self._channel_shocking(i, now)]
            if busy:
                raise ControlError("a shock is already running on " + _names(busy))
            result, parts = {}, []
            for i in sorted(wanted):
                v, secs, hz = wanted[i]
                applied = max(0.0, min(float(self.cap("gui", i)), v))
                duration = max(0.0, min(float(SHOCK_MAX_SECONDS), secs))
                self.shock_level[i] = applied
                self.shock_until[i] = now + duration
                self.shock_hz[i] = hz
                result["AB"[i]] = {"applied": applied, "seconds": duration, "clamped": applied != v or duration != secs}
                parts.append(f"{'AB'[i]} at {applied:.0f} for {duration:.0f} s" + (f", {hz:.0f} Hz" if hz is not None else ""))
            self.log(f"SHOCK ({source}): " + ", ".join(parts))
        self.changed()
        return result

    def start_shock(self, ch, level, seconds, source: str = "osc") -> dict:
        """The same level and duration on one or both channels (see start_shocks)."""
        chans = channels_from(ch)
        per = self.start_shocks({"AB"[i]: (level, seconds) for i in chans}, source)
        first = per["AB"[chans[0]]]
        return {"channels": _names(chans), "applied": first["applied"], "seconds": first["seconds"],
                "clamped": any(v["clamped"] for v in per.values())}

    def stop_shock(self, reason: str = "") -> bool:
        """Cancels every running shock at once. Returns True if there was one."""
        with self._lock:
            was = self._shock_running(self._clock())
            self._clear_shock_locked()
            if was:
                self.log("Shock stopped" + (f": {reason}" if reason else ""))
        if was:
            self.changed()
        return was

    def zero_channel(self, ch, source: str = "panel") -> dict:
        """One channel (or both) to zero right now: the level asked for, the output and a running shock."""
        chans = channels_from(ch)
        with self._lock:
            for i in chans:
                c = self.ch[i]
                c.target = 0.0
                c.output = 0.0
                c.rise = 0.0
                self.shock_level[i] = 0.0
                self.shock_until[i] = 0.0
                self.last_source[i] = source
            self.log(f"Channel {_names(chans)} zeroed ({source})")
        self.changed()
        return {"channels": _names(chans)}

    # ------------------------------------------------------------------ DPS
    def set_dps_mode(self, mode: str, source: str = "gui") -> str:
        if mode not in dps.MODES:
            raise ControlError(f"unknown DPS mode: {mode!r}. Options: {', '.join(dps.MODES)}")
        if source != "gui":
            raise ControlForbidden("the DPS mode can only be chosen in the window")
        with self._lock:
            if mode == self.dps_mode:
                return mode
            self.dps_mode = mode
            self.dps_effective = [(None, None), (None, None)]
            self.log(f"DPS mode: {dps.MODE_LABELS[mode]}")
        self.changed()
        return mode

    def emergency_stop(self, source: str = "gui") -> None:
        with self._lock:
            self.estopped = True
            self._clear_shock_locked()
            for c in self.ch:
                c.target = 0.0
                c.output = 0.0
                c.rise = 0.0
            self.log(f"EMERGENCY STOP ({source}) — intensities zeroed and commands blocked")
        self.changed()

    def resume(self, source: str = "gui") -> None:
        if source != "gui":
            raise ControlForbidden("the emergency stop can only be cleared from the GUI")
        with self._lock:
            if self.estopped:
                self.estopped = False
                self.log("Emergency stop cleared — commands enabled")

    def reset_on_connect(self) -> None:
        with self._lock:
            self._clear_shock_locked()
            for c in self.ch:
                c.target = 0.0
                c.output = 0.0
                c.rise = 0.0
                c.actual = None
            self.log("Intensities zeroed for safety on connect")

    def resume_after_drop(self, gap_s: float) -> None:
        """The Bluetooth link came back soon after a drop (within Settings.keep_levels_s): carry on where it was. The
        requested levels stay, and a shock that is still within its time gets the rest of it. The output starts again from 0
        and rises with the ramp."""
        with self._lock:
            now = self._clock()
            self._expire_shock(now)
            for c in self.ch:
                c.output = 0.0
                c.rise = 0.0
                c.actual = None
            levels = ", ".join(f"{'AB'[i]} {c.target:.0f}" for i, c in enumerate(self.ch))
            shocks = "".join(f"; shock on {'AB'[i]} has {self.shock_until[i] - now:.0f} s left"
                             for i in (0, 1) if self._channel_shocking(i, now))
            self.log(f"Bluetooth back after {gap_s:.0f} s: the levels continue ({levels}){shocks}")

    def zero_after_outage(self, after_s: float) -> None:
        """No Bluetooth link for longer than Settings.keep_levels_s: the requested levels go to zero, so the device starts
        from zero when it comes back (as on a new connection)."""
        with self._lock:
            self._clear_shock_locked()
            for c in self.ch:
                c.target = 0.0
                c.output = 0.0
                c.rise = 0.0
            if after_s > 0:
                self.log(f"No Bluetooth for {after_s:.0f} s: intensities zeroed")
            else:
                self.log("Bluetooth link lost: intensities zeroed")
        self.changed()

    def configure(self, **kw) -> set:
        """Changes limits at runtime. Returns the keys that actually changed."""
        changed: set = set()
        with self._lock:
            for key, value in kw.items():
                if key == "ai_enabled":
                    new = bool(value)
                elif key in self._RANGES:
                    lo, hi = self._RANGES[key]
                    new = int(max(lo, min(hi, round(_number(value, key)))))
                else:
                    raise ControlError(f"unknown setting: {key}")
                if getattr(self.settings, key) != new:
                    setattr(self.settings, key, new)
                    changed.add(key)
            if "ai_enabled" in changed:
                on = self.settings.ai_enabled
                self.log("AI control " + ("ENABLED" if on else "disabled"))
                if not on:  # also revoke access for whatever the AI had already turned on
                    for i, c in enumerate(self.ch):
                        if self.last_source[i] == "ai" and c.target > 0:
                            c.target = 0.0
                            self.log(f"Channel {'AB'[i]} zeroed: AI disabled")
            if changed & {"max_intensity_a", "max_intensity_b", "ai_cap", "ai_enabled"}:
                self.apply_limits()
        if changed:
            self.changed()
        return changed

    # ------------------------------------------------------------------ OSC
    def note_osc_packet(self) -> None:
        self.last_osc = self._clock()

    def record_osc_value(self, idx: int, fraction: float) -> None:
        self.osc_values[idx] = fraction

    def set_actual(self, a: int, b: int) -> None:
        with self._lock:
            self.ch[0].actual = a
            self.ch[1].actual = b

    # ------------------------------------------------------------------ 100 ms step
    def _watchdog(self, now: float) -> None:
        timeout = self.settings.osc_timeout_s
        if timeout > 0 and self.last_osc is not None and now - self.last_osc > timeout:
            for i, c in enumerate(self.ch):
                if self.last_source[i] == "osc" and c.target > 0:
                    c.target = 0.0
                    self.log(f"OSC watchdog: VRChat silent for more than {timeout}s — channel {'AB'[i]} zeroed")
        silence = self.settings.dps_silence_timeout_s
        if silence > 0 and self.last_osc is not None and now - self.last_osc > silence and self.dps.reset():
            self.log(f"DPS: VRChat silent for more than {silence}s — treating every socket as not connected")

    def step(self, dt: float) -> Frame:
        """Called every 100 ms by the BLE loop: applies the ramp and produces the 4 slices of 25 ms per channel."""
        dt = max(0.0, min(dt, 0.5))
        with self._lock:
            now = self._clock()
            self._watchdog(now)
            self._expire_shock(now)
            up = self.settings.ramp_up_per_s
            intens: list[int] = []
            base_hz: list[float] = []
            for i, c in enumerate(self.ch):
                cap = self.settings.channel_ceiling(i)
                target = c.target
                hz = c.freq_hz
                if self.dps_mode != dps.MODE_OFF and (self.settings.dps_channel_b if i else self.settings.dps_channel_a):
                    level = self.dps.channel_level(i, now)
                    target, hz = dps.apply_mode(self.dps_mode, self.settings, level, target, hz)
                    self.dps_effective[i] = (level, hz)
                else:
                    self.dps_effective[i] = (None, None)
                if self._channel_shocking(i, now) and not self.estopped:
                    target = max(target, min(self.shock_level[i], float(cap)))  # a minimum, never a reduction
                    if self.shock_hz[i] is not None:
                        hz = self.shock_hz[i]
                base_hz.append(hz)
                c.rise = min(c.rise + up * dt, up * max(dt, RAMP_BURST_S))
                if self.estopped:
                    c.target = 0.0
                    c.output = 0.0
                elif up > 0 and target > c.output:
                    step = min(target - c.output, c.rise)
                    c.output += step
                    c.rise -= step
                else:
                    c.output = target
                c.output = min(c.output, float(cap))
                intens.append(int(round(c.output)))

            speed = self.pattern_speed
            half = patterns.PATTERNS[self.pattern].period / 2.0
            freqs: list[list[int]] = []
            widths: list[list[int]] = []
            for i, c in enumerate(self.ch):
                hz_l: list[float] = []
                w_l: list[float] = []
                for k in range(4):
                    t = self._pclock + k * 0.025 * speed
                    if self.pattern != "const" and i in self.pattern_channels:
                        if self.pattern_alternate and i == 1:
                            t += half
                        hz, w = patterns.sample(self.pattern, t, base_hz[i], PULSE_WIDTH, self._seed[i])
                    else:
                        hz, w = base_hz[i], PULSE_WIDTH
                    hz_l.append(hz)
                    w_l.append(w)
                fb, wb = protocol.sanitize_slices(hz_l, w_l)
                freqs.append(fb)
                widths.append(wb)
            self._pclock += dt * speed
            return Frame((intens[0], intens[1]), (freqs[0], freqs[1]), (widths[0], widths[1]))

    # ------------------------------------------------------------------ reading
    def snapshot(self) -> dict:
        with self._lock:
            now = self._clock()
            self._expire_shock(now)
            shock_on = self._shock_running(now)
            remaining = [max(0.0, self.shock_until[i] - now) if self._channel_shocking(i, now) else 0.0 for i in (0, 1)]
            return {
                "channels": {
                    "AB"[i]: {
                        "target": round(c.target, 1),
                        "output": round(c.output, 1),
                        "actual": c.actual,
                        "freq_hz": round(c.freq_hz, 1),
                        "source": self.last_source[i],
                    }
                    for i, c in enumerate(self.ch)
                },
                "estopped": self.estopped,
                "pattern": self._pattern_state(),
                "limits": {
                    "max_intensity_a": self.settings.max_intensity_a,
                    "max_intensity_b": self.settings.max_intensity_b,
                    "ai_cap": self.settings.ai_cap,
                    "ramp_up_per_s": self.settings.ramp_up_per_s,
                    "ai_enabled": self.settings.ai_enabled,
                    "osc_timeout_s": self.settings.osc_timeout_s,
                },
                "osc": {
                    "last_packet_age_s": None if self.last_osc is None else round(now - self.last_osc, 1),
                    "A": self.osc_values[0],
                    "B": self.osc_values[1],
                },
                "ai_last_action": self.ai_last_action,
                "dps": {
                    "mode": self.dps_mode,
                    "channels": {
                        "AB"[i]: {
                            "closeness": None if self.dps_effective[i][0] is None else round(self.dps_effective[i][0], 3),
                            "freq_hz": None if self.dps_effective[i][1] is None else round(self.dps_effective[i][1], 1),
                        }
                        for i in (0, 1)
                    },
                },
                "shock": {
                    "active": shock_on,
                    "remaining_s": round(max(remaining), 1),
                    "remaining": {"A": round(remaining[0], 1), "B": round(remaining[1], 1)},
                    "level": {"A": round(self.shock_level[0], 1), "B": round(self.shock_level[1], 1)},
                },
            }
