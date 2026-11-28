"""End-to-end check of the program the way an AI uses it: no window, no Coyote, no VRChat.

Starts the program with `--simulate --headless` (a fake Coyote) on a settings folder of its own, runs it a second time with
`--mcp` (what Claude starts), sends `initialize` and `coyote_status`, and fails unless the running program answers.

    python tools/smoke_test.py                              checks the source (this Python runs main.py)
    python tools/smoke_test.py dist\\CoyoteVRChat.exe        checks a built .exe

It can run while your own copy is open: temporary settings, a free local port, VRChat OSC input and chatbox off, no Bluetooth.
The GitHub workflow that builds the .exe runs it on every build.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REQUESTS = (
    {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
    {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "coyote_status", "arguments": {}}},
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def isolated_environment(folder: Path) -> dict:
    """This process's environment, with the settings in `folder` and nothing that could point at another copy."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("COYOTE_API_")}
    env["APPDATA"] = str(folder)
    return env


def write_settings(folder: Path) -> None:
    path = folder / "CoyoteVRChat" / "settings.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"api_port": free_port(), "api_token": secrets.token_urlsafe(24),
                                "osc_enabled": False, "chatbox_enabled": False}), encoding="utf-8")


def ask(command: list, env: dict) -> dict:
    """Runs `<program> --mcp`, sends the requests and returns the replies by id."""
    stdin = "".join(json.dumps(r) + "\n" for r in REQUESTS).encode("utf-8")
    done = subprocess.run(command + ["--mcp"], input=stdin, capture_output=True, env=env, timeout=60)
    replies = {}
    for line in done.stdout.decode("utf-8", "replace").splitlines():
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict):
            replies[message.get("id")] = message
    return replies


def answer(replies: dict):
    """(program version, status) once the MCP server reached the running program, otherwise None."""
    server = replies.get(1, {}).get("result", {}).get("serverInfo", {})
    result = replies.get(2, {}).get("result")
    if server.get("name") != "coyote-vrchat" or not result or result.get("isError") is not False:
        return None
    status = json.loads(result["content"][0]["text"])
    return (server.get("version"), status) if {"ble", "control"} <= set(status) else None


def stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":     # the one-file .exe runs the program in a CHILD process: end the whole tree
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
    else:
        process.kill()
    process.wait(timeout=30)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="End-to-end check: simulated Coyote, local API, MCP server.")
    ap.add_argument("exe", nargs="?", help="CoyoteVRChat.exe to check (default: run main.py with this Python)")
    ap.add_argument("--timeout", type=float, default=60, help="seconds to wait for the program to answer (default 60)")
    args = ap.parse_args(argv)
    command = [str(Path(args.exe).resolve())] if args.exe else [sys.executable, str(ROOT / "main.py")]

    with tempfile.TemporaryDirectory(prefix="coyote-smoke-", ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        env = isolated_environment(folder)
        write_settings(folder)
        log = folder / "program.log"
        with open(log, "wb") as output:
            app = subprocess.Popen(command + ["--simulate", "--headless"], env=env, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT)
            try:
                deadline = time.monotonic() + args.timeout
                replies: dict = {}
                while True:
                    if app.poll() is not None:
                        problem = f"the program exited early (code {app.returncode})"
                        break
                    replies = ask(command, env)
                    found = answer(replies)
                    if found:
                        version, status = found
                        print(f"OK: Coyote x VRChat {version} answered coyote_status through MCP "
                              f"(simulated Coyote, Bluetooth {status['ble'].get('state')}).")
                        return 0
                    if time.monotonic() >= deadline:
                        problem = f"the MCP server could not reach the program within {args.timeout:.0f} s"
                        break
                    time.sleep(1)
            finally:
                stop(app)
        print(f"FAILED: {problem}")
        print("Last MCP replies:", json.dumps(replies, ensure_ascii=False)[:2000])
        print("Program output:", log.read_text(encoding="utf-8", errors="replace")[-2000:] or "(none)")
        return 1


if __name__ == "__main__":
    sys.exit(main())
