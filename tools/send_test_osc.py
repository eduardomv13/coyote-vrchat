"""Sends fake VRChat OSC avatar-parameter messages to the program, so you can test it without VRChat.

Examples (run from the project folder, with the program open):
  python tools/send_test_osc.py --a 0.10                # channel A at 10% of the ceiling
  python tools/send_test_osc.py --a 0.05 --b 0.05 --freq 60
  python tools/send_test_osc.py --stop                  # triggers the emergency stop
  python tools/send_test_osc.py --shock                 # touches the ShockOsc/_all contact (a shock, if the trigger is on)
  python tools/send_test_osc.py --a 0 --b 0             # back to zero
  python tools/send_test_osc.py --zero A                # channel A's ZERO button on the panel (A, B or AB)
  python tools/send_test_osc.py --pattern breathing     # a pattern button on the panel (constant, breathing or staccato)
  python tools/send_test_osc.py --dps                   # a fake partner: a plug goes into the "Pussy" socket and out again
  python tools/send_test_osc.py --dps Mouth --seconds 20

Values are the same ones the avatar sends: CoyoteA / CoyoteB are floats 0..1 (1 = the configured ceiling),
CoyoteFreq is an int in Hz (1..100), CoyotePattern an int (1, 2 or 3) and CoyoteStop is a bool; --shock sends the bool ShockOsc/_all on and then off,
like someone touching and letting go of the avatar's contact. --dps sends the readings of the DPS sensors
(CoyoteDPS/<socket>/Pen and /Root) as another player's 18 cm plug would: from 10 cm outside, all the way in, held, and
out again. Choose a DPS mode in the window first. Start low: this really drives the device.
"""
import argparse
import os
import socket
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from coyote_vrc.dps import SENSOR_RADIUS_M  # noqa: E402
from coyote_vrc.osc import encode_message  # noqa: E402

PREFIX = "/avatar/parameters/"
PATTERNS = {"constant": 1, "breathing": 2, "staccato": 3}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Send fake VRChat OSC parameters to the Coyote program")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=9001)
    ap.add_argument("--a", type=float, help="CoyoteA, float 0..1")
    ap.add_argument("--b", type=float, help="CoyoteB, float 0..1")
    ap.add_argument("--freq", type=int, help="CoyoteFreq, int Hz (1..100)")
    ap.add_argument("--pattern", choices=list(PATTERNS), help="CoyotePattern: " + ", ".join(f"{n} = {v}" for n, v in PATTERNS.items()))
    ap.add_argument("--stop", action="store_true", help="CoyoteStop = true (emergency stop)")
    ap.add_argument("--shock", action="store_true", help="touch the ShockOsc/_all contact (on, then off)")
    ap.add_argument("--shock-param", default="ShockOsc/_all", help="name of the contact parameter")
    ap.add_argument("--zero", choices=["A", "B", "AB"], help="press the 0 button of a channel (CoyoteZeroA/B)")
    ap.add_argument("--dps", nargs="?", const="Pussy", metavar="SOCKET", help="a fake plug moving into SOCKET and back")
    ap.add_argument("--seconds", type=float, default=12.0, help="length of the --dps movement")
    args = ap.parse_args(argv)

    messages = []
    for name, value in (("CoyoteA", args.a), ("CoyoteB", args.b)):
        if value is not None:
            messages.append((name, float(min(1.0, max(0.0, value)))))
    if args.freq is not None:
        messages.append(("CoyoteFreq", int(args.freq)))
    if args.pattern:
        messages.append(("CoyotePattern", PATTERNS[args.pattern]))
    if args.stop:
        messages.append(("CoyoteStop", True))
    if not messages and not (args.shock or args.zero or args.dps):
        ap.error("nothing to send: pass --a, --b, --freq, --pattern, --stop, --zero, --shock and/or --dps")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for name, value in messages:
        sock.sendto(encode_message(PREFIX + name, value), (args.host, args.port))
        print(f"sent {PREFIX + name} = {value!r} -> {args.host}:{args.port}")
    if args.shock:
        for value in (True, False):
            sock.sendto(encode_message(PREFIX + args.shock_param, value), (args.host, args.port))
            print(f"sent {PREFIX + args.shock_param} = {value!r} -> {args.host}:{args.port}")
            if value:
                time.sleep(0.3)   # like a finger touching and then leaving the contact
    for ch in args.zero or "":
        for value in (True, False):
            sock.sendto(encode_message(PREFIX + "CoyoteZero" + ch, value), (args.host, args.port))
            print(f"sent {PREFIX}CoyoteZero{ch} = {value!r} -> {args.host}:{args.port}")
            if value:
                time.sleep(0.2)
    if args.dps:
        fake_partner(sock, (args.host, args.port), args.dps, max(2.0, args.seconds))
    return 0


def plug_readings(base: float, length: float) -> tuple:
    """(Pen, Root) as the sensors read a plug whose base is `base` metres from the socket."""
    def reading(distance):
        return max(0.0, min(1.0, 1.0 - distance / SENSOR_RADIUS_M))
    return reading(max(0.0, base - length)), reading(base)


def fake_partner(sock, address, socket_name: str, seconds: float, length: float = 0.18, rate: float = 30.0) -> None:
    """A plug goes from 10 cm outside the entrance to all the way in (40 % of the time), stays (20 %) and leaves (40 %)."""
    far, near = length + 0.10, 0.0
    steps = int(seconds * rate)
    print(f"fake partner on the '{socket_name}' socket for {seconds:g} s (Ctrl+C stops and sends 'gone')")
    try:
        for i in range(steps + 1):
            t = i / steps
            depth = min(1.0, t / 0.4) if t < 0.6 else max(0.0, (1.0 - t) / 0.4)
            base = far + (near - far) * depth
            pen, root = plug_readings(base, length)
            for kind, value in (("Pen", pen), ("Root", root)):
                sock.sendto(encode_message(f"{PREFIX}CoyoteDPS/{socket_name}/{kind}", float(value)), address)
            if i % int(rate) == 0:
                print(f"  base {base * 100:4.1f} cm   Pen {pen:.2f}  Root {root:.2f}")
            time.sleep(1.0 / rate)
    finally:
        for kind in ("Pen", "Root"):
            sock.sendto(encode_message(f"{PREFIX}CoyoteDPS/{socket_name}/{kind}", 0.0), address)
        print("  gone")


if __name__ == "__main__":
    sys.exit(main())
