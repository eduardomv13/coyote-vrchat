<p align="center"><img src="assets/coyote.png" width="128" alt="Coyote × VRChat logo (temporary)"></p>

# Coyote × VRChat

[![CI](https://github.com/eduardomv13/coyote-vrchat/actions/workflows/ci.yml/badge.svg)](https://github.com/eduardomv13/coyote-vrchat/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A Windows program that connects **directly over Bluetooth** to a **DG-LAB Coyote 3.0** and receives
**VRChat OSC**: avatar parameters (`CoyoteA`, `CoyoteB`, `CoyoteFreq`, `CoyoteStop`) control the intensity and
frequency of the two channels. It has a black-and-gold window, manual sliders, basic patterns, strict safety
limits, and an optional local API so an AI assistant (Claude) can adjust things — always inside the limits **you**
set.

No phone app and no second program in the middle: Bluetooth is spoken by this program itself, using the public
DG-LAB V3 protocol.

> **Not affiliated with DG-LAB or VRChat.** "DG-LAB", "Coyote" and "VRChat" are trademarks of their owners.

---

## ⚠️ Safety first — please read

This software drives an **electro-stimulation device**. Use it responsibly:

- **Adults only, with the informed consent of everyone involved.** Whoever wears the electrodes must be able to stop
  at any moment.
- **Never place electrodes on or across the chest/heart, the head, the neck or the throat**, or on broken skin.
  Do not use it with a pacemaker or other implanted electronics, during pregnancy, with epilepsy or a heart
  condition, or if a doctor told you to avoid electrical stimulation. When in doubt, ask a medical professional.
- **Start at zero and go slowly.** The first minutes should be at the lowest intensities (5–10 out of 200).
- Anything that can write to your avatar's parameters can change the intensity — including other players if you
  expose controls to them (for example a world-anchored panel). **Only let people you completely trust do that**, and
  keep the ceilings low.
- **The shock trigger lets other players shock you.** If you switch it on, whoever can touch the contact on your avatar
  fires a random shock. It is off every time the program starts and has to be switched on in the window. Keep its power
  range low, and only switch it on among people you trust (see
  [Shock trigger](#shock-trigger-a-touch-on-the-shockosc-contact)).
- **A remote control link lets other people shock you over the internet.** There is none until you make one. Send it only to people
  you trust, keep its limits low, and end it when you are done (see [Remote control](#remote-control-a-link-for-other-people)).
- Keep the **STOP ALL** button, the `CoyoteStop` parameter and the device's own physical controls within reach.
- This is a hobby project provided **as is, with no warranty** (see [LICENSE](LICENSE)). You use it at your own risk.

The program is built so that the safe thing is the default: everything starts at zero, increases are ramped, there is
an intensity ceiling, a latched emergency stop, and an optional watchdog. Details in [Safety](#7-safety-summary).

---

## What it does

- Direct Bluetooth LE connection to the Coyote 3.0 (V3 protocol), 100 ms command loop, automatic reconnection.
- **Instant send**: a click reaches the device right away instead of waiting for the next 100 ms tick (on by default).
- Receives VRChat OSC on UDP port 9001: intensity per channel, one frequency for both channels, a zero button per
  channel, and an emergency stop.
- Manual control window: per-channel sliders, frequency, 8 waveform patterns (every pulse goes out at full width).
- **Shock trigger** (optional, off by default): a touch on a contact of your avatar (`ShockOsc/_all` by default, and you can
  add more) fires timed shocks. **Each channel has its own random power and its own random duration** (up to 30 s), and the
  numbers are shown in the VRChat chatbox.
- **DPS penetration control** (SPS3): how close another player's socket or plug is to your avatar's sockets drives
  either the frequency or the power. See [DPS penetration](#dps-penetration-sps3).
- A window with **four tabs**: *Coyote settings*, *Shock contact*, *DPS penetration* and *Extras*.
- Safety layer: an intensity ceiling for each channel, maximum rise speed, latched emergency stop, OSC watchdog, zero on (re)connect.
- Optional **remote control**: a link that lets somebody you trust give shocks from their browser, on a phone or a PC, with nothing to
  install. You let each person in and set the limits. See [Remote control](#remote-control-a-link-for-other-people).
- Optional AI control through a localhost-only, token-protected API and an MCP server (Claude Code / Claude Desktop),
  with its own lower ceiling.
- An optional **in-game control panel for your avatar** (sliders, buttons, frequency, patterns): a Unity package with a ready-made
  prefab you drag onto your avatar and move wherever you like (Modular Avatar), or
  [have an AI assistant install it](unity/README.md#let-an-ai-assistant-install-it). It is a separate piece: see
  [unity/README.md](unity/README.md#quick-start-ready-made-prefab).
- **One file to run**: `CoyoteVRChat.exe` (no Python needed), with its own logo. See [Install](#1-install).
- 487 automated tests (protocol, Bluetooth with a simulated Coyote, send delay, OSC, API, MCP, interface logic, the
  shock trigger, DPS, the packaging, and checks on the Unity package that do not need Unity).

**Tested on:** Windows 11, a real Coyote 3.0, and VRChat on PC. The automated tests use a simulated Coyote. Other
operating systems are untested (the Bluetooth library, `bleak`, is cross-platform, but nothing here has been tried on
Linux or macOS).

---

## 1. Install

You need **Windows 10/11 with Bluetooth LE**.

### The easy way: the `.exe` (no Python)

1. Download `CoyoteVRChat-<version>.exe` from the [Releases](https://github.com/eduardomv13/coyote-vrchat/releases) page
   (every version stays there; see the [changelog](CHANGELOG.md)). Put it anywhere you like — it is a single file.
2. Double-click it. The window opens (the first start takes a few seconds, because the file unpacks itself).

Things to know about the `.exe`:

- **Windows SmartScreen** will probably say *"Windows protected your PC"*, because the file is not code-signed (a
  certificate costs money, and this is a hobby project). Click **More info → Run anyway**. Some antivirus programs also
  flag unsigned programs made with PyInstaller that way; if you do not trust the file, check it or build it yourself (see
  [Building the .exe yourself](#building-the-exe-yourself)). Every release lists the file's **SHA-256** in `SHA256SUMS.txt`; to compare:
  `Get-FileHash .\CoyoteVRChat-<version>.exe -Algorithm SHA256` in PowerShell.
- The logo is a **temporary**, original drawing of a wolf's head in black and gold — it is not DG-LAB's artwork. To use
  another one, replace `assets/coyote.ico` and `assets/coyote.png` and build again.
- Your settings live in `%APPDATA%\CoyoteVRChat\settings.json`, like with the Python version. If an earlier copy of the
  program had been run from the **Microsoft Store** version of Python, Windows kept that copy's settings in a private
  folder; the first time the `.exe` starts without settings of its own, it copies them over once, so your ceilings and
  your API token do not silently go back to the defaults.
- `CoyoteVRChat.exe --selftest` (from a terminal) checks that everything the program needs is present and that Windows
  Bluetooth answers, then exits. `--version` prints the version. The other options are listed below. A window program gives
  the prompt back at once, so the text may show up after it; add `| more` (`CoyoteVRChat.exe --selftest | more`) to wait for
  it, or `> result.txt` to save it.
- It is the same program as the Python version, packaged with PyInstaller. It does not download anything when it runs.

### Running it from the source (Python)

You need **Python 3.10 or newer** (<https://www.python.org/downloads/> — during installation, check *Add python.exe to PATH*).

Clone this repository (or download the source from a release) and double-click `run.bat`. The first time it creates a
`.venv` folder and installs the only dependency (`bleak`, the Bluetooth library). After that it just opens the program.

**Manual way** (in a terminal, inside the project folder):

```
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python main.py
```

Just want to look at the window without the device? `python main.py --simulate` opens the program with a fake
Coyote.

Command-line options (the same for `CoyoteVRChat.exe`): `--simulate` (fake Coyote), `--connect` (connect on startup),
`--headless` (no window, OSC and API only), `--settings <file>` (use a different settings file), `--selftest` (check the
installation and Bluetooth, then exit), `--version`, and `--mcp` (runs the MCP server for an AI; Claude starts it by
itself, see [AI control](#6-ai-control-claude-code--claude-desktop)).

## 2. First use (take it slow)

1. **Close any other program that uses the Coyote**: the DG-LAB phone app, other VRChat/OSC controllers, etc. The
   Coyote only accepts **one** Bluetooth connection at a time.
2. Turn the Coyote on (leave the device's own intensity at zero) and bring it close to the PC.
3. Open the program → **Scan** → pick your device (it usually appears as `47L121000`) → **Connect**. The dot turns
   green and the battery level shows up. (You normally do not need to pair it in Windows settings.)
4. **Test with low values first**: drag channel A's slider to 5–10 and raise it slowly.
5. The big **STOP ALL** button (or the `Esc` key with the window focused) zeroes everything and **latches** the
   controls. To control again, click **RE-ENABLE CONTROLS**. Neither the AI nor VRChat can re-enable them.

## 3. The window

The header (Bluetooth, OSC, AI and shock-trigger status, and the **STOP ALL** button) is always visible. Under it there are
five tabs:

| Tab | Panel | What it is for |
|---|---|---|
| **Coyote settings** | Bluetooth connection | Scan, connect, disconnect, battery, errors, automatic reconnection and how long the power is kept through a drop, **Instant send** |
| | Channel A / Channel B | Intensity 0–200 (slider, −10/−1/+1/+10, Zero) and frequency 1–200 Hz. There is no pulse width slider: every pulse goes out at full width (100), the strongest setting. The ▼ on the slider shows the value actually going out during the ramp-up; the red mark is the ceiling |
| | Patterns | Constant, Breathing, Pulses, Heartbeat, Ramp, Frequency sweep, Random, Staccato; speed, channels and A/B alternation |
| | Safety limits | A separate intensity ceiling for channel A and for channel B, maximum rise speed, OSC watchdog |
| **Shock contact** | Shock contact trigger | The on/off switch (always starts off), what the trigger is doing, the last touch, and test buttons (A+B, A, B) |
| | Contact triggers | The contacts (avatar parameters) that fire a shock and which channels each one fires; add as many as you like |
| | Channel A shock / Channel B shock | For each channel: a lowest and a highest random power, and a lowest and a highest random duration (up to 30 s) |
| | VRChat chatbox message | The message sent to the chatbox when a shock starts, how long it stays, the port, and a test button |
| **Remote control** | Remote control link | Make, copy and end the link, how long it works, and the name shown on the page |
| | People | Who asks to join (*Let in* / *Refuse*), who is in (*Remove*), and what they did |
| | Remote limits | The highest power and the longest duration of a remote shock, the pause between shocks, the channels, and whether they choose the frequency |
| **DPS penetration** | DPS penetration control | Off / distance → frequency / distance → power, which channels, and what is being sent |
| | Distance → frequency / → power | The two ends of each mode |
| | Sockets on your avatar | The sockets seen, how close each one is, and the channel(s) it drives |
| | Detection | When something counts as connected, flicker hold, VRChat-silence timeout |
| **Extras** | VRChat OSC | Port, address and parameter names; shows whether packets are arriving |
| | Intensity balance | One slider per channel (0–255) that makes low-frequency pulses feel stronger at the same intensity; it is stored in the Coyote itself (see section 5) |
| | AI (Claude Code / MCP) | Turns AI control on/off, AI ceiling, command to register in Claude Code |
| | Log | Everything that happened (connections, stops, AI actions…) |

Patterns change the **waveform** (Hz and pulse width, starting from the full width). The intensity is still the one
from the sliders, VRChat or the AI.

## 4. Connecting to VRChat (OSC)

1. In VRChat: radial menu → **Options → OSC → Enabled**.
2. VRChat **sends** to port **9001** of your PC; the program already listens on it.
3. Your **avatar needs the parameters below**. How to add them (and a menu to drive them) is explained step by step in
   **[docs/AVATAR_SETUP.md](docs/AVATAR_SETUP.md)**. If you would rather have a ready-made hand-held panel with
   sliders, install the Unity package in **[unity/](unity/README.md)** instead (read its safety section first).

| Avatar parameter | Type | What it does |
|---|---|---|
| `CoyoteA` | float 0–1 (or int/bool) | 0 = zero, 1 = the configured **ceiling** (200 by default) on channel A |
| `CoyoteB` | float 0–1 (or int/bool) | same, channel B |
| `CoyoteStop` | bool | `true` triggers the same emergency stop as the window (stays latched until you re-enable it) |
| `CoyoteFreq` | **int**, Hz (1–200) | frequency of **both** channels at once. Only integers count: `0` and floats are ignored (a parameter that is not initialized yet arrives as 0 and must not drop the frequency to 1 Hz). Values above 200 become 200 |
| `CoyotePattern` | **int** | the pattern: `1` constant, `2` breathing, `3` staccato. Any other number is ignored |
| `CoyoteZeroA` / `CoyoteZeroB` | bool | `true` puts that channel at 0 at once (level, ramp and shock), whatever set it |
| `CoyoteDPS/<socket>/Sock`, `/Pen`, `/Root` | float 0–1 | the [DPS](#dps-penetration-sps3) sensors of one socket |
| `ShockOsc/_all` | bool | a touch on the avatar's contact: fires shocks on **both channels** if the [shock trigger](#shock-trigger-a-touch-on-the-shockosc-contact) is switched on (the name is compared ignoring upper/lower case; more contacts can be added in the window) |

The names can be changed in the window. Any VRChat packet counts as "I am alive": if you enable the **watchdog**
(Safety limits), the channels commanded by VRChat go back to zero when it stays silent for X seconds (for example,
if the game freezes).

**Only one program can listen on port 9001.** If "another OSC program may be using this port" shows up, close any
other OSC tool, or use an OSC router.

### Shock trigger: a touch on the ShockOSC contact

Avatars set up for ShockOSC (OpenShock) have a contact receiver whose parameter is `ShockOsc/_all`, a bool that is on while
the contact is touched. This program can listen to it: **when someone touches the contact, it fires a shock on each of the
channels set for that contact**, each with its own random power and duration, and shows the numbers in the VRChat chatbox.
It is the **Shock contact** tab of the window.

- **Contacts:** the *Contact triggers* card lists the contacts that fire a shock, and for each one the channels it fires (A, B
  or both). The standard `ShockOsc/_all` is there by default and **fires both channels**. Press **Add trigger** to listen to
  more contacts of your avatar (for example one that only fires channel A); the names are bool avatar parameters and are
  compared ignoring upper/lower case. A contact has to fire at least one channel, a name cannot be listed twice, and there
  can be up to 8. With no contact in the list nothing can fire.
- **Random power, per channel:** the *Channel A shock* and *Channel B shock* cards each have a lowest and a highest power
  slider (1 to 100 %). Every touch draws a new whole-number percentage between them, separately for each channel. The
  percentage is of the *intensity ceiling*, the same scale as `CoyoteA`: with the default ceiling of 200, 30 % is 60.
- **Random duration, per channel:** the same cards have a shortest and a longest duration (1 to 30 seconds); a new duration
  is drawn for each channel at every touch. So a touch can give, for example, channel A 20 % for 4 s and channel B 60 % for 9 s.
- **Chatbox:** when a shock starts, the program sends the numbers of the channels that fire, for example
  `Shock A 37% for 5 s, B 20% for 3 s`, to VRChat's OSC input, which listens on port **9000** (OSC has to be enabled in VRChat;
  the port is a field in the *VRChat chatbox message* card). The text is editable: `{shock}` becomes
  `A 37% for 5 s, B 20% for 3 s` (only the channels that fire), `{percent}` and `{seconds}` are the highest power and the
  longest duration, and `{a_percent}`, `{a_seconds}`, `{b_percent}`, `{b_seconds}` are one channel's numbers (0 when that
  channel does not fire). The default is `Shock {shock}`. VRChat drops chatbox messages that come in too fast, so at most
  one is sent every 1.6 s. **Test chatbox** sends a test message without any shock.
- **The message goes away by itself** 3 seconds later (a field in the card; 0 = leave it to VRChat). It is also removed at
  once when you press STOP ALL, switch the trigger off, or close the program. VRChat's documentation does not describe how to
  clear a message over OSC: what chatbox tools do is send an *empty* message, and that is what this program does. It is not
  guaranteed on every VRChat version; if it does not clear for you, the message disappears after VRChat's own "chatbox
  display duration" setting.
- **One shock per touch.** A contact that stays on does not repeat: it has to turn off and on again. A touch is ignored while
  a shock is running on one of the channels that contact fires (a contact for channel B still works while channel A is
  shocking). There is no pause after a shock: as soon as it ends, the next touch can fire a new one.
- **A shock is only delivered** when the trigger is ticked, the Coyote is connected and the emergency stop is not active.
  With the emergency stop active a touch does nothing and nothing is announced (the chip says **Shock trigger: NOT READY** in
  red). Ticking the trigger also tries to connect the Coyote if it is not connected.
- **With the Coyote not connected, a touch still shows the message in the chatbox**: the power and the duration are drawn and
  announced as usual (`Shock 37% for 5 s`) and the message is cleared as usual, but **no shock is delivered**. The chip at the
  top says **Shock trigger: chatbox only** in gold, and the card and the bottom of the window say that the touch only reached
  the chatbox. For those seconds the program behaves as if a shock were running on those channels, so a second touch is not
  announced on top of it. If the chatbox message is switched off, empty or would come too soon after another, such a touch is ignored. Keep
  in mind that the people around you see a message for a shock that was not delivered.
- **A touch that is ignored** is shown in red at the bottom of the window and in the card (with the reason and how long ago),
  and the card also shows when the contact was last touched, so you can tell "VRChat never sent the touch" from "the program
  ignored it".
- **It is a floor, not a replacement.** During the shock each channel is held at *at least* its drawn power: what the
  window, a panel or the AI ask for is never lowered, and afterwards the channel goes back to it. The ceiling and the rise
  limit still apply (with the default rise limit of 100 per second, a 100 % shock takes 2 s to reach full power; set the limit
  to unlimited if you want instant shocks), and **STOP ALL** cancels it at once.
- **It starts off every time**, because other players pull this trigger, not you. One click on the box switches it on (there
  is no confirmation pop-up). Switching it off also cancels a shock that is running.
- Contact names can be changed in the *Contact triggers* card (some avatars spell the standard one `ShockOsc/_All`; the
  comparison ignores upper/lower case). Changes to the contact list, the channel cards and the chatbox card are saved at once.

### DPS penetration (SPS3)

The **DPS penetration** tab uses how deep **another player's** plug goes into your avatar's SPS sockets (or, with no
plug near, how close another player's socket is). Your own plug and sockets never count.

**On the avatar** (VRCFury SPS sockets; SPS3 needs VRCFury 1.15xx or newer and VRChat SDK 3.10.6 or newer): add the
[Unity package](unity/README.md) to your project and run **Tools → Coyote Panel → Install DPS sensors on selected
avatar**, then upload.
It puts three local contact receivers on every socket (they cost no synced parameters and do not count toward the
performance rank) that send `CoyoteDPS/<socket>/Sock`, `/Pen` and `/Root` over OSC. Other players are detected by the
contacts of SPS3, and of the older SPS/TPS compatibility contacts (SPS3 sends those by default).

**In the program:** the sockets appear in the list the first time something comes near them; tick the channel(s) each one
drives. A level of 0 to 100 % is computed per channel (the highest socket wins):

- a **plug** (penetration depth): **0 % when its tip reaches the entrance**, then it rises the deeper it goes, up to
  100 % all the way in. Before the tip reaches the entrance it is not connected. The plug's length is measured from
  its two readings while it is still outside. The depth needs the plug's base (`Root`), which SPS3 plugs send by
  default ("older sockets" compatibility); a plug without it can only be seen going in, so it stays at 0 % inside
  and the socket list says *depth unknown*. While a plug is near, it alone decides: the other player's own sockets,
  which usually sit by the plug's base, do not count;
- another **socket**, with no plug near: connects within 20 cm (setting), 100 % touching (two sockets have no
  "inside").

Two modes (it always starts **Off**; the panel keeps choosing the values, DPS only changes what is sent):

| Mode | Power | Frequency | Nothing connected |
|---|---|---|---|
| **Distance → frequency** | the panel's | 10 Hz at the entrance → 100 Hz all the way in, both ends adjustable | the panel's power at the far frequency (or silent, optional) |
| **Distance → power** | 50 % of the panel's at the entrance → 100 % all the way in, both adjustable | the panel's | silent |

The ceilings, the rise limit, the zero buttons and STOP ALL apply as usual. If VRChat stops sending (30 s by default) or
you change avatar, every socket counts as disconnected. **Not yet tried in VRChat with a second player.**

### Remote control: a link for other people

Somebody else can give you shocks from their browser. They need nothing but the link: no program, no account, no VRChat.

1. On the **Remote control** tab, set the limits: the highest power (30 % by default), the longest duration (5 s) and the pause
   between shocks (5 s, on each channel).
2. Click **Create remote link**. It is copied: paste it to the person.
3. They open it, type a name and ask to join. The program rings and shows the name: click **Let in**.
4. They see one card per channel, with the intensity, the duration and the frequency, and a **Shock** button on each; **Shock A + B**
   fires both, each with its own settings. **End it** (or closing the program) ends everything.

How it is kept safe:

- **Everything is decided in this program, on your PC**: the limits, the pause, who is in. The site only passes messages. On top of
  the remote limits the channel's ceiling, the rise limit and STOP ALL apply, and nothing fires while the Coyote is not connected.
- One tap is one shock, with its end set on your PC: if the internet drops, the shock still ends on time.
- A link works for one hour by default (15 minutes to 12 hours) and dies when you end it. A new link never opens an old one. Somebody you
  removed cannot come back on the same link with that browser.
- The secret of the link is in the part after the `#`, which is never sent to the site, and every command is signed with it.
- The chatbox message says the power and the duration, never the name somebody typed.

**Whoever gets the link can ask to join**, also if your friend passes it on. The name is whatever they type, so if you are not sure who
it is, ask them somewhere else before you let them in.

The site runs on Cloudflare's free plan, under the author's account, with no promise that it is always up. You can
[run your own](remote/README.md). The site sees your IP address while the link is open, and the one of whoever opens it, as any site does;
neither of you sees the other's.

### Testing without VRChat

With the program open, send fake avatar parameters from another terminal:

```
python tools/send_test_osc.py --a 0.05            # channel A at 5% of the ceiling
python tools/send_test_osc.py --a 0.05 --b 0.05 --freq 60
python tools/send_test_osc.py --stop              # emergency stop
python tools/send_test_osc.py --shock             # touches the ShockOsc/_all contact (needs the shock trigger switched on)
python tools/send_test_osc.py --pattern breathing # a pattern button on the panel (constant, breathing, staccato)
python tools/send_test_osc.py --zero A            # channel A's ZERO button on the panel
python tools/send_test_osc.py --dps               # a fake partner's plug moving into the Pussy socket and out (pick a DPS mode first)
python tools/send_test_osc.py --a 0 --b 0         # back to zero
```

Start the program with `--simulate` if you do not want the real device to react.

## 5. Coyote 3.0 limits (read this)

- **Frequency: 1 to 200 Hz, and above 100 Hz it is unofficial.** The frequency is sent as a *period in milliseconds*.
  DG-LAB documents 10 to 1000 ms (100 to 1 Hz) and its own app stops at 100 Hz, but the device also plays 5 to 9 ms, as
  [Howl](https://github.com/Amethyst-Sysadmin/Howl) and [restim-coyote3](https://github.com/breadfan-69/restim-coyote3) do. The
  period is a whole number, so above 100 Hz only **111, 125, 143, 167 and 200 Hz** exist: anything between them plays the
  nearest. More pulses per second is also more energy: it feels stronger at the same intensity and can go numb, so lower
  the intensity before you go up.
- **Intensity: 0 to 200.** The program writes each channel's ceiling into the device itself (the protocol's `BF` command,
  "soft limit") on every connection and uses 200 by default. If your device does not go above a lower value, check
  the limit configured in the device / DG-LAB app.
- **Intensity balance (0 to 255, default 100).** The same `BF` command carries two more settings per channel, which the
  device keeps across power cycles. *Frequency Balance Parameter 2*, the "Pulse intensity balance", is the **Intensity
  balance** slider of the *Extras* tab: at a fixed channel intensity, higher values make low-frequency pulses feel
  stronger. It is not the **pulse width**, which travels in every 100 ms packet and is always at its maximum (100).
  Raise it little by little: the same intensity feels stronger at low frequencies.
  (*Frequency Balance Parameter 1*, which affects the throbbing feel of low frequencies, is sent with its default of 160
  and has no slider.)
- **Instant send** (on by default): a change goes out right away (at most one packet every 30 ms) and the 100 ms rhythm
  restarts from there. Switch it off on the Bluetooth card if the output ever feels irregular: the protocol documents
  only the 100 ms rhythm. (Version 1.5.0 also asked Windows for a shorter Bluetooth connection interval, 15 ms; the
  Coyote then dropped the link every 25–40 seconds, so that request is gone: Windows' own choice, 30 ms, is used.)
- The Coyote needs a command **every 100 ms**; the program handles that in a separate task, so dragging or freezing
  the window does not interrupt anything.

## 6. AI control (Claude Code / Claude Desktop)

The AI talks to the program through an API that only exists on your computer (`127.0.0.1`) and requires a secret
token. **It is off by default and always starts off.**

There are **two places** where Claude can be registered, and they are independent:

- **Claude Code in the terminal:** in the **AI** panel, click **Copy MCP command**, paste it into a terminal and
  press Enter (only once). The command looks like this:
  `claude mcp add --scope user coyote -- "<python>" "<folder>\coyote_mcp.py"`
  (with the packaged `.exe` it is `claude mcp add --scope user coyote -- "<folder>\CoyoteVRChat.exe" --mcp`: the same
  file is both the window and the MCP server, so no Python is needed. If you move the `.exe`, register it again.)
  Check with `claude mcp list` (or `/mcp` inside Claude Code). It applies to **new** terminal sessions.
- **Claude Desktop app:** click **Register in the Claude Desktop app** in the **AI** panel (or run
  `python register_claude_desktop.py`). This adds `coyote` to `claude_desktop_config.json` without deleting anything
  already there (it makes a `.bak-...` copy first). Then **fully quit the Claude app, including from the Windows
  tray, and open it again**. If the file has a JSON error, the program does not touch it and tells you; use
  `python register_claude_desktop.py --print` and paste the snippet into Settings > Developer > Edit Config.

Then:

1. Tick **Allow an AI to control** in the window and confirm the warning. The app has to be open (the MCP only talks
   to it).
2. Adjust the **AI ceiling** (default **50**) to the maximum you accept it using.
3. Ask, for example: *"turn channel A on at 20 with 40 Hz and set the Breathing pattern"*.

To test the MCP path without depending on a Claude session, run `mcp_sequence_check.py` (with the app open, the
Coyote connected and AI allowed): it starts `coyote_mcp.py` the way Claude Code does and sends 50 for 2 s, 100 for 5 s
and 200 for 1 s through the MCP tools only, showing what the app applied. It respects the same ceilings (it works
around nothing), asks for Enter before starting, and zeroes the channel at the end or on Ctrl+C. Use `--channel AB`
for both channels.

Tools the AI gets: `coyote_status`, `coyote_set_intensity`, `coyote_set_frequency`, `coyote_list_patterns`,
`coyote_set_pattern`, `coyote_stop`. (The pulse width is always 100, so there is no tool for it.)

Rules the AI **cannot** get around:

- it only works with the box ticked; unticking it also zeroes what it had turned on;
- intensity is limited to the **AI ceiling** (default **50**, adjustable on the slider) and to the ceiling of each channel;
- the rise respects the configured maximum rise speed;
- `coyote_stop` zeroes everything, but **only you** can re-enable it, from the window.

If you want to use the API directly (other tools): `GET /status`, `GET /patterns`, `POST /intensity`, `/frequency`,
`/width`, `/pattern`, `/stop`, with the header `Authorization: Bearer <token>` (**Copy token** button).

## 7. Safety (summary)

- Intensities go to **zero** when Bluetooth connects, when the program closes, and when a dropped link is not back in
  time (60 seconds by default, adjustable from 0 to 600 in the *Bluetooth connection* card).
- **A dropped link:** nothing plays while the link is down, because the Coyote only plays what it receives every 100 ms
  (the protocol has no buffer). The program reconnects at once and keeps trying. Back in time, it carries on where it
  was: the levels (rising again with the ramp) and whatever is left of a running shock. A touch on a contact during the
  drop counts too. So **switching the Coyote off is not a stop**: switched on again in that time, the power returns. To
  stop, use **STOP ALL** or a zero button (both work while the link is down), or *Disconnect*.
- Increasing is gradual (default: 100 per second; 0 → 200 in 2 s). Decreasing is immediate.
- The emergency stop is **latched**: only the window re-enables it. It works through the button, `Esc`, the VRChat
  `CoyoteStop` parameter and the AI.
- The shock trigger is off at every start (and is switched on with one click), fires one shock per touch (never
  longer than 30 s), delivers a shock only with the Coyote connected and no emergency stop (without a connected Coyote a
  touch only shows the chatbox message), and always inside the ceiling and the rise limit.
- The AI API only accepts connections from this same PC, with a token, and refuses web pages (a site open in the
  browser cannot send a shock).
- The `Esc` key only works with the program window focused. Inside the game, use the `CoyoteStop` parameter (and the
  device's physical button still works).
- Your settings, including the API token, live in `%APPDATA%\CoyoteVRChat\settings.json` — never in this folder, so
  they cannot end up in a commit by accident.

## 8. Troubleshooting

| Symptom | What to do |
|---|---|
| "Coyote not found" | Turn the device on, get closer, close the DG-LAB app/other controllers, check that the PC's Bluetooth is on |
| The Coyote's light is steady (connected) but the program says "not found" | Something else holds the Coyote: the DG-LAB or XToys phone app, another controller on the PC, or Windows itself when the Coyote is paired in *Settings → Bluetooth & devices* (Windows then reconnects to it on its own and it stops advertising, so *Scan* cannot see it). The program connects straight to the address it saved the first time, which also picks up a Coyote held by Windows; if that address is wrong, *Scan* and *Connect* once. Pairing is not needed: you can remove the Coyote from the Windows Bluetooth list |
| The connection drops every half a minute or so | Fixed in 1.6.0 (1.5.0 asked Windows for a connection the Coyote does not keep). The log says *Bluetooth connection lost after N s* and the program reconnects by itself |
| The output stops for a moment when I move or the Coyote is behind something | The radio link is lost and nothing can reach the Coyote meanwhile. The program reconnects on its own, usually a second or two after the Coyote is reachable again, and carries on where it was (see [Safety](#7-safety-summary)). Raise the time in the *Bluetooth connection* card if your drops last longer |
| It connects but I feel nothing | The channel only outputs with intensity > 0; check the electrodes and the device's physical knob |
| OSC "receiving" never shows up | Is OSC enabled in VRChat? Is port 9001 free? Does the avatar have the parameters? After adding parameters, use *Options → OSC → Reset Config* in VRChat and re-select the avatar. See [docs/AVATAR_SETUP.md](docs/AVATAR_SETUP.md) |
| OSC shows packets but nothing changes | Only parameters named exactly `CoyoteA`/`CoyoteB`/`CoyoteFreq`/`CoyoteStop` count (names can be changed in the OSC panel). `CoyoteFreq` must be an **int** parameter |
| Frequency never changes | `CoyoteFreq` ignores `0` and floats on purpose; send an int between 1 and 100 |
| Touching the contact does nothing | Open the *Shock contact* tab, read the red/gold line in the *Shock contact trigger* card and the chip at the top: **chatbox only** (gold) means the Bluetooth chip is not *Connected*: a touch then shows the message in the chatbox but delivers no shock; **NOT READY** (red) means the emergency stop is active. The Coyote has to be on, close to the PC and not held by another app (the DG-LAB phone app, OpenShock Desktop): while another app holds it, it does not even show up in *Scan*. Then: is *Shock trigger* ticked (it starts off every time)? Is the contact name right (in the *Contact triggers* card; `ShockOsc/_all` is the standard one on your avatar) and does that contact fire the channel you expect? Does the card say the contact was touched? If it says *not touched since the program started*, VRChat never sent the touch: the contact on the avatar may not accept your hand (for example, "Allow Self" off means only OTHER players can trigger it, and a small radius means the hand has to be close) |
| The chatbox message does not appear | Is OSC enabled in VRChat? VRChat normally listens for OSC input on port 9000; if your setup changed that (an OSC router, another program holding 9000), put the right port in the *VRChat chatbox message* card. Try *Test chatbox*. VRChat can also hide chatbox messages (check its settings) |
| Windows says "protected your PC" / the antivirus complains about the `.exe` | The file is not code-signed. Windows: **More info → Run anyway**. Compare the SHA-256 with `SHA256SUMS.txt` from the release, or build the `.exe` yourself ([how](#building-the-exe-yourself)) |
| The `.exe` does nothing when I double-click it | Wait a few seconds (it unpacks itself the first time). If nothing shows, open a terminal and run `CoyoteVRChat.exe --selftest` to see what is missing. Is it already open (check the tray/taskbar)? Two copies cannot both hold the OSC port |
| "tkinter missing" | Reinstall Python with *tcl/tk and IDLE* checked (or use `--headless`) |
| My configuration got lost | It lives in `%APPDATA%\CoyoteVRChat\settings.json` (if it gets corrupted, the program keeps a `.bak` copy and starts over) |

## 9. Development

```
python -m unittest        (inside the project folder)
```

The tests cover the protocol (with the hexadecimal examples from the official documentation), Bluetooth with a
simulated Coyote, OSC, the API, the MCP server and the interface logic. **What they do not cover:** a real Coyote,
Windows Bluetooth and the real look of the window — that can only be checked by opening the program. CI runs the
tests on Windows with Python 3.10 and 3.12.

### Building the .exe yourself

Double-click `build_exe.bat`, or from a terminal inside the project folder:

```
build_exe.bat
```

It makes a separate `.venv-build` folder, installs the dependencies and PyInstaller there, and writes
`dist\CoyoteVRChat.exe` (one file, no console window, with the logo and the Windows version information; about 13 MB),
then copies it next to `main.py` as `CoyoteVRChat.exe`, so it is in the first folder and easy to double-click (that copy is
not committed). The recipe is `coyote_vrchat.spec`. UPX compression is deliberately **off**, because compressed programs are
flagged by antivirus software much more often. Check the result with `CoyoteVRChat.exe --selftest`.

**Where the files on the Releases page come from.** They are not built on a personal computer: publishing a release
triggers `.github/workflows/build-exe.yml`, which builds the `.exe` on a clean GitHub Windows machine from the tagged
source, runs the tests, checks that `--version` matches the tag and that `--selftest` and the MCP handshake work, runs the
program end to end (`tools/smoke_test.py`: a simulated Coyote asked for its status through MCP), and then attaches
`CoyoteVRChat-<version>.exe` and `SHA256SUMS.txt` to the release. Only that last step can write to the repository. (To
repeat it for an existing release, use *Actions → Build exe → Run workflow* with the tag.) The log of each build is
public, so you can see exactly what produced the file.

**Development builds.** The same workflow runs on every push to `main` and on every pull request: open the run under
*Actions → Build exe* and download the `CoyoteVRChat-windows` artifact (you need to be signed in to GitHub). Its
`CoyoteVRChat-dev-<commit>.exe` is not a release.

What the tests do **not** cover: that PyInstaller really produces a working `.exe` that looks right. The window, the logo
and the three options were checked by opening the program on Windows 11 before each release. The logo is drawn by
`tools/make_icon.py` (needs Pillow: `pip install pillow`), which rewrites `assets/coyote.ico` and `assets/coyote.png`.

```
main.py                      entry point (--simulate, --connect, --headless, --settings, --selftest, --mcp, --version)
coyote_mcp.py                MCP server for Claude Code / Claude Desktop
register_claude_desktop.py   registers the MCP in the Claude Desktop app
mcp_sequence_check.py        tests the MCP with a sequence of intensities
run.bat                      installs and opens (Windows)
build_exe.bat                builds CoyoteVRChat.exe (PyInstaller, recipe in coyote_vrchat.spec; also left in dist\)
assets/                      the logo (coyote.ico, coyote.png); tools/make_icon.py draws it
tools/send_test_osc.py       sends fake VRChat OSC parameters to the program
tools/smoke_test.py          end-to-end check of the source or a built .exe (simulated Coyote, local API, MCP)
tools/test_remote_site.py    end-to-end check of the remote control through its site (simulated Coyote)
remote/                      the remote control site: page and relay (Cloudflare Workers), with its guide
docs/AVATAR_SETUP.md         adding the parameters and a menu to a VRChat avatar
unity/                       Unity package: a hand-held control panel for your avatar (Modular Avatar), with its guide
coyote_vrc/
  protocol.py                B0/BF/B1 packets of the BLE V3 protocol and frequency conversion
  ble.py                     Bluetooth connection (bleak), 100 ms sending, reconnection
  control.py                 channel state, limits, ramp, emergency stop, patterns
  patterns.py                the 8 patterns
  osc.py                     OSC reader (UDP) and sender (VRChat chatbox)
  shock.py                   the ShockOSC-contact trigger: random power, timing, chatbox message
  remote.py                  the remote control: link, people, limits, signatures
  api.py / mcp_server.py     bridge for the AI
  engine.py                  wires everything together
  gui.py                     the window
  mcp_register.py            registers the MCP in the Claude Desktop app
  resources.py               where the bundled logo is (next to the source, or inside the .exe)
  selftest.py                --selftest: checks the installation and Bluetooth
tests/                       automated tests
```

The Unity package has its own checks in `tests/test_unity_package.py` (metadata, `.meta` files, layout numbers, the
offline controller simulator). They do **not** compile the C# or build a panel: that needs Unity, and is described in
[unity/README.md](unity/README.md#what-has-been-tested).

Issues and pull requests are welcome. Please keep the safety behavior intact: anything that raises the intensity must
go through the ceiling, the ramp limit and the latched stop.

## Credits

The Bluetooth protocol implementation follows DG-LAB's public documentation
(<https://github.com/dungeonlab-open/dglab-bluetooth-protocol>, Coyote V3). Thanks to DG-LAB for publishing it.

## License

[MIT](LICENSE).
