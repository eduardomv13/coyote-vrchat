"""DPS penetration control (SPS3): the avatar's contact sensors -> "how close" per channel -> frequency or power.

The sensors are VRChat contact receivers that the Unity package puts on the wearer's SPS sockets
(Tools > Coyote Panel > Install DPS sensors). Each socket has three of them, all with the same radius and all reading
only OTHER players, as "Proximity" floats (0 = nothing / at the edge, 1 = at the center of the socket):

    CoyoteDPS/<socket>/Sock   another player's SOCKET (SPS3 "SPS/Socket/_public", older "TPS_Orf_Root"/"SPSLL_Socket_Root")
    CoyoteDPS/<socket>/Pen    another player's PLUG, as a sphere at its base whose radius is the plug's length
                              ("SPS/Plug/_public", "TPS_Pen_Penetrating")
    CoyoteDPS/<socket>/Root   the base of that plug, a point ("TPS_Pen_Root", sent when the plug keeps SPS3's default
                              "older sockets" compatibility)

From these a level of 0..1 is computed per socket:
  * plug (penetration depth): connected when the tip reaches the entrance, which is 0; then it rises with how deep the
    plug goes, up to 1 when it is all the way in. Depth = plug length - distance from the entrance to the plug's base
    (Root); the length is measured from Pen - Root while the plug is still outside and remembered while it is inside.
    A plug that does not send its base (no Root) cannot be measured inside: it stays at 0 once in, never jumping to 1
    at the entrance. While another player's plug is near, the plug alone decides (their own sockets, which usually sit
    next to the plug's base, do not count);
  * socket to socket (no plug near): connected within `dps_socket_range_cm`; 0 at that distance, 1 when the two sockets
    touch (two sockets have no "inside", so this is the only thing to measure).
The best (highest) socket routed to a channel gives the channel's level. Losing contact for less than
`dps_release_ms` keeps the last value (contacts flicker at the edge); longer means "not connected" (None).

Modes (the panel/window values are never changed, only what is sent to the device):
  * "freq":  the frequency follows the level, from `dps_freq_far_hz` to `dps_freq_near_hz`; the power stays the one set
             on the panel (optionally silent while nothing is connected);
  * "power": silent while nothing is connected; on connecting (a plug's tip at the entrance) `dps_power_min_pct` of the
             panel's power, rising to `dps_power_max_pct` all the way in; the frequency stays the one set on the panel.
"""
from __future__ import annotations

import math
import threading
import time
from typing import Optional

from .settings import MAX_DPS_SOCKETS, Settings

PREFIX = "CoyoteDPS/"
KINDS = ("Pen", "Root", "Sock")
SENSOR_RADIUS_M = 0.5           # radius of every sensor on the avatar: MUST match PanelLayout.DPS_RADIUS in the Unity package
DEFAULT_PLUG_LENGTH_M = 0.2     # used only until the real length can be measured
_TOUCHING = 0.999               # a Pen reading this high is saturated (the socket is inside the plug's sphere)
_DETECTED = 0.0005              # below this a reading is "nothing"

MODE_OFF, MODE_FREQ, MODE_POWER = "off", "freq", "power"
MODES = (MODE_OFF, MODE_FREQ, MODE_POWER)
MODE_LABELS = {MODE_OFF: "off", MODE_FREQ: "distance -> frequency", MODE_POWER: "distance -> power"}


def parse_param(name: str) -> Optional[tuple]:
    """"CoyoteDPS/Pussy/Pen" -> ("Pussy", "Pen"), anything else -> None."""
    if not name.startswith(PREFIX):
        return None
    socket, sep, kind = name[len(PREFIX):].rpartition("/")
    if not sep or not socket or kind not in KINDS:
        return None
    return socket, kind


def _distance(value: float) -> float:
    """Distance (m) from the socket to the sender's surface for a proximity reading."""
    return (1.0 - value) * SENSOR_RADIUS_M


def _ramp(inside: float, span: float) -> float:
    """0 at the connection point, 1 at the far end of `span`; `inside` = how far past the connection point (m)."""
    if span <= 0:
        return 1.0
    return max(0.0, min(1.0, inside / span))


PLUG_DEPTH, PLUG_NO_BASE = "depth", "no-base"


def plug_state(pen: float, root: float) -> Optional[str]:
    """Whether another player's plug is in the socket (its tip past the entrance): PLUG_DEPTH when its depth can be
    measured, PLUG_NO_BASE when it does not send its base (Root), None when no plug is in."""
    if pen < _TOUCHING:
        return None
    return PLUG_DEPTH if root > _DETECTED else PLUG_NO_BASE


def socket_closeness(pen: float, root: float, sock: float, length: Optional[float], socket_range_m: float) -> tuple:
    """-> (level 0..1 or None when not connected, the plug length to remember or None). See the module docstring."""
    memory = length
    if pen > _DETECTED:                              # another player's plug is near: it alone decides
        base = _distance(root) if root > _DETECTED else None   # entrance -> the plug's base
        if base is not None and pen < _TOUCHING:     # outside the sphere: Pen - Root measures the length exactly
            measured = (pen - root) * SENSOR_RADIUS_M
            if measured > 0.02:
                memory = measured
        state = plug_state(pen, root)
        if state is None:                            # still outside: not connected yet
            return None, memory
        if state == PLUG_NO_BASE:                    # in, but how deep cannot be measured
            return 0.0, memory
        plug = memory if memory is not None else DEFAULT_PLUG_LENGTH_M
        plug = max(plug, base)                       # saturated: the base is within one length of the entrance
        return _ramp(plug - base, plug), memory      # tip at the entrance = 0, base at the entrance = 1
    if sock > _DETECTED:
        gap = _distance(sock)
        if gap <= socket_range_m:
            return _ramp(socket_range_m - gap, socket_range_m), None
    return None, None


def apply_mode(mode: str, settings: Settings, level: Optional[float], panel_target: float, panel_hz: float) -> tuple:
    """-> (intensity target, frequency in Hz) for one DPS-controlled channel."""
    if mode == MODE_FREQ:
        far, near = settings.dps_freq_far_hz, settings.dps_freq_near_hz
        hz = far + (near - far) * (level or 0.0)
        target = 0.0 if level is None and settings.dps_freq_silent_idle else panel_target
        return target, hz
    if mode == MODE_POWER:
        if level is None:
            return 0.0, panel_hz
        lo, hi = settings.dps_power_min_pct, settings.dps_power_max_pct
        return panel_target * (lo + (hi - lo) * level) / 100.0, panel_hz
    return panel_target, panel_hz


class DpsTracker:
    """Latest sensor readings (written by the OSC thread, read by the Bluetooth thread)."""

    def __init__(self, settings: Settings, clock=time.monotonic):
        self.settings = settings
        self._clock = clock
        self._lock = threading.Lock()
        self._raw: dict = {}          # socket -> {"Pen": v, "Root": v, "Sock": v}
        self._length: dict = {}       # socket -> measured plug length (m)
        self._held = [(None, -math.inf), (None, -math.inf)]   # per channel: last connected closeness and when
        self.packets = 0
        self.settings_changed = False   # a new socket was discovered (the engine saves the settings)

    # ------------------------------------------------------------------ input
    def update(self, socket: str, kind: str, value) -> bool:
        """Stores one reading. True when something changed."""
        try:
            v = float(value)
        except (TypeError, ValueError):
            return False
        if kind not in KINDS or not math.isfinite(v):
            return False
        v = max(0.0, min(1.0, v))
        with self._lock:
            self.packets += 1
            if self._route(socket) is None:
                if len(self.settings.dps_sockets) >= MAX_DPS_SOCKETS:
                    return False
                self.settings.dps_sockets = self.settings.dps_sockets + [{"name": socket, "a": True, "b": True}]
                self.settings_changed = True
            readings = self._raw.setdefault(socket, dict.fromkeys(KINDS, 0.0))
            if readings[kind] == v:
                return False
            readings[kind] = v
            return True

    def reset(self) -> bool:
        """Forgets every reading (avatar change, VRChat gone silent, OSC restarted). True if there was something."""
        with self._lock:
            had = any(v > _DETECTED for r in self._raw.values() for v in r.values()) or any(h[0] is not None for h in self._held)
            self._raw.clear()
            self._length.clear()
            self._held = [(None, -math.inf), (None, -math.inf)]
            return had

    def forget(self, socket: str) -> None:
        """Removes a socket from the list (it comes back if the avatar sends it again)."""
        with self._lock:
            self.settings.dps_sockets = [s for s in self.settings.dps_sockets if s["name"] != socket]
            self._raw.pop(socket, None)
            self._length.pop(socket, None)

    # ------------------------------------------------------------------ output
    def _route(self, socket: str) -> Optional[dict]:
        for entry in self.settings.dps_sockets:
            if entry["name"] == socket:
                return entry
        return None

    def _level_locked(self, socket: str) -> Optional[float]:
        r = self._raw.get(socket)
        if r is None:
            return None
        s = self.settings
        level, length = socket_closeness(r["Pen"], r["Root"], r["Sock"], self._length.get(socket),
                                         s.dps_socket_range_cm / 100.0)
        if length is None:
            self._length.pop(socket, None)
        else:
            self._length[socket] = length
        return level

    def level(self, socket: str) -> Optional[float]:
        with self._lock:
            return self._level_locked(socket)

    def channel_level(self, i: int, now: Optional[float] = None) -> Optional[float]:
        """Closeness of channel `i` (0 = A, 1 = B) from the sockets routed to it, or None when nothing is connected."""
        key = "ab"[i]
        now = self._clock() if now is None else now
        with self._lock:
            levels = [self._level_locked(e["name"]) for e in self.settings.dps_sockets if e[key]]
            levels = [x for x in levels if x is not None]
            if levels:
                best = max(levels)
                self._held[i] = (best, now)
                return best
            held, when = self._held[i]
            if held is not None and now - when <= self.settings.dps_release_ms / 1000.0:
                return held
            self._held[i] = (None, -math.inf)
            return None

    def status(self) -> list:
        """One row per known socket: name, routing, raw readings, level and whether a plug is in it (for the window)."""
        with self._lock:
            rows = []
            for e in self.settings.dps_sockets:
                r = self._raw.get(e["name"])
                rows.append({"name": e["name"], "a": e["a"], "b": e["b"], "seen": r is not None,
                             "raw": dict(r) if r else None, "level": self._level_locked(e["name"]),
                             "plug": plug_state(r["Pen"], r["Root"]) if r else None})
            return rows
