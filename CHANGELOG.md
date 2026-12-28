# Changelog

Every version has a number and its own [GitHub release](https://github.com/eduardomv13/coyote-vrchat/releases) (tag
`vMAJOR.MINOR.PATCH`). Old releases are never removed or replaced: a new version is a new release. The in-game panel for
Unity (`unity/`) has its own version number, listed in [its changelog](unity/io.github.eduardomv13.coyote-panel/CHANGELOG.md).

## 1.9.0 (2026-12-27)

### New: frequencies up to 200 Hz

- **The frequency goes up to 200 Hz** (it stopped at 100) in the window, on the panel, on the remote control page, for DPS, OSC and
  the AI. The Coyote plays it although DG-LAB only documents 100 Hz; other programs do the same. Above 100 Hz the device has
  five steps: 111, 125, 143, 167 and 200 Hz. The defaults did not change. It feels stronger: lower the intensity first.
- Unity panel 0.7.0: the Hz slider goes from 10 to 200, and a pattern button must be held for 1.25 seconds.

### Security: the remote control

None of these could give a shock or pass a limit; they could get in the way of using it.

- A message made to grow on its way through the site, or a gigantic number, cut the program off from the site for a moment.
- Pages that were opened and never asked to join could take all 8 places of a link. Now they lose theirs to the next page.
- Tapping *Stop* with nothing running filled the list of what happened, so older entries disappeared from it.

### Changed: the remote control page has both channels side by side

- **Each channel has its own card**: round dials for the intensity and the duration, a **frequency slider** (10 to 200 Hz) and its own
  Shock button. **Shock A + B** fires both at once, each with its own settings.
- The channels are independent: one can be shocked while the other is running or in its pause.
- The frequency only lasts for that shock; then the channel has its own again. New option *Let them choose the frequency (Hz)* on the
  *Remote control* tab.
- The page also works with program 1.8.0, where both channels share the intensity and the duration and there is no frequency.
- Fixed: a click on *Let in*, *Refuse* or *Remove* was lost when somebody else asked to join at that very moment.

### Fixed: a shock began with the old frequency

- **The frequency of a shock is there from its first moment.** The Coyote plays the wave it receives one packet after the other, but a
  new intensity works at once. The program sent 50 Hz wave all the time, also to a channel at zero, and every early packet (a button, a
  step of the ramp) made the waiting wave longer: after some use a shock started with up to half a second of the old frequency. Now a
  channel at zero gets no wave, and one that is on never has more than 0.3 s waiting. Changes of the frequency from the panel, the
  window and DPS are felt sooner too.

487 automated tests (472 in 1.8.0).

## 1.8.0 (2026-12-20)

### New: remote control

- **A link that lets somebody else give you shocks from their browser**, on a phone or a PC, with nothing to install and no account.
  New *Remote control* tab: make the link, let each person in by name, see what they did, remove them, end the link.
- Limits of its own (highest power, longest duration, pause between shocks, channels), enforced in this program. The ceiling, the rise
  limit and STOP ALL apply as always. Off at every start; a link ends by itself after the time you choose.
- Every command is signed with a secret that the site never gets. The site (page and relay) is in `remote/`, on Cloudflare's free plan;
  anybody can run their own.
- New dependency: `websockets`.
- Tried with a real Coyote, and by another person from their own browser.

### Also

- **The avatar can choose the pattern.** New Int parameter `CoyotePattern`: 1 = constant, 2 = breathing, 3 = staccato (any other
  number is ignored). The in-game panel has a button for each; the name can be changed in *Extras > VRChat OSC*.
- A button that fails now says so at the bottom of the window and in the log (it used to fail silently).
- `tools/send_test_osc.py --pattern breathing` sends it without VRChat.
- The Unity panel (0.5.0) has +40 sliders, a frequency slider, pattern buttons and bigger touch sensors: see
  [its changelog](unity/io.github.eduardomv13.coyote-panel/CHANGELOG.md).

472 automated tests (433 in 1.7.0).

## 1.7.0 (2026-12-13)

### Changed: a dropped link is recovered much faster, and the power goes on where it was

- After a drop the saved address is tried again **at once**, then after pauses of 0.5 to 2 seconds for five minutes
  (before, the pauses grew to 10 seconds and every try also spent 10 seconds scanning). Only every sixth try scans now.
  Measured with a real Coyote switched off and on: back 6.5 s into a try; after about a minute away, 0.7 s into one.
- The levels are kept for **60 seconds** instead of 20, and the time is a slider (0 to 600 s) in the *Bluetooth
  connection* card. 0 means start again from zero after any drop.
- A running shock is no longer cancelled by a drop: it gets whatever is left of its time when the link is back. A touch
  on a contact during a drop starts a shock the same way (before, it only showed the chatbox message).
- While reconnecting, the window says how long the link has been gone and for how long the power is still kept, and
  stays on *Reconnecting…* instead of flickering to *Connecting…*. The log no longer repeats the error on every try.
- Nothing can play while the link is down: the Coyote only plays what it receives every 100 ms.

433 automated tests (417 in 1.6.0).

## 1.6.0 (2026-12-02)

### Fixed: the Coyote disconnected after about 30 seconds and never came back

- 1.5.0 asked Windows for its *throughput optimized* Bluetooth parameters (15 ms interval, 2 s supervision timeout) to
  shorten the delay. With them the Coyote dropped the link every 25–40 seconds (measured: 37, 26, 26 s). That request
  is gone; with the parameters Windows picks by itself (30 ms, 4 s) the link holds. Instant send is unchanged.
- A dropped link now comes back. When the Coyote is paired in the Windows Bluetooth settings, Windows reconnects to
  it on its own right after a drop (its light stays steady), so it stops advertising and a scan never finds it: the
  program said "not found" forever. It now connects straight to the saved address first (no scan), which joins the
  link Windows holds, and only scans by name when that fails.
- After a lost link the old connection is fully released (1.5.0 left its GATT objects open).
- The program no longer gives up after a drop. When Windows cancels a Bluetooth operation on its own (the link drops
  while it is running), bleak reports it as a cancellation, and 1.5.0 took that for the *Disconnect* button: it stopped
  trying and showed *Disconnected* with no error. It now counts as a lost link and the program keeps reconnecting.
- **A short drop no longer resets the power.** If the Coyote is back within 20 seconds, the levels that were asked for
  continue: the output starts again from 0 and rises with the ramp (*Max rise*). If the Coyote is not back after 20
  seconds, both channels go to zero at that moment, so it starts from zero when it returns. A shock that was running
  is not resumed, and connecting by hand (*Connect*, or opening the program) still starts from zero.
- The log says how long a connection lasted (*Bluetooth connection lost after N s*) and the link parameters Windows
  uses (*Bluetooth link: interval 30.0 ms, supervision timeout 4.0 s*).

### Changed: DPS follows the penetration depth

- A plug now starts at **0 % when its tip reaches the entrance** and rises the deeper it goes, up to 100 % all the
  way in (it used to reach 100 % around the moment it met the socket). Before the tip reaches the entrance it is not
  connected (silent in *Distance → power*). The setting *A plug connects N cm before the entrance* is gone.
- While another player's plug is near, it alone decides: their own sockets, which usually sit by the plug's base, no
  longer push the level up. Socket to socket (no plug near) still goes by distance, 100 % touching.
- The depth needs the plug's base (`TPS_Pen_Root`, sent by SPS3 plugs by default). A plug without it stays at 0 %
  once in, and the socket list says *plug in: depth unknown*; with it, the list says *plug in: N % deep*.

### Changed: no pulse width sliders

- The *Pulse width* sliders under Channel A and Channel B are gone: every pulse now goes out at full width (100), the
  strongest setting and the default. The AI tool `coyote_set_pulse_width`, the API route
  `/width` and the `default_width` setting went with them (an old `settings.json` that still has it loads fine).
  Patterns still shape the width over time, starting from the full width.

### Build and automation

From
[pull request #1](https://github.com/eduardomv13/coyote-vrchat/pull/1) by Mati1060:

- Every push to `main` and every pull request now builds the `.exe`, downloadable as an artifact of the run.
- Every build runs the program end to end (`tools/smoke_test.py`): a simulated Coyote is asked for its status through the
  MCP server, the way an AI does it.
- Only the step that attaches files to a release can write to the repository.
- The GitHub Actions moved to their Node 24 versions, which ends the Node 20 deprecation warning.

417 automated tests (388 in 1.5.0); 11 of the new ones run the Bluetooth transport against a fake bleak.

## 1.5.0 (2026-11-27)

- **Much shorter delay from a click to the device.** A change (window, VRChat, AI, shock, DPS) now wakes the Bluetooth
  loop, which sends it at once (at least 30 ms after the previous packet) instead of waiting for the next 100 ms tick;
  the first step of a rise goes out immediately (the rise limit still holds on average); an increase held back for the
  device's answer is sent the moment it arrives; the answer timeout is 0.25 s (was 0.5 s); the battery read no longer
  holds a packet back; and Windows 11 is asked for a short (about 15 ms) Bluetooth connection interval. *Instant send* on
  the Bluetooth card switches the early sending off.
- **Zero one channel**: the new `CoyoteZeroA` / `CoyoteZeroB` parameters (the panel's A / B **ZERO** buttons) put that channel at 0
  at once, including a level set in the window or a running shock.
- **Unity panel: a ready-made prefab** that you drag onto an avatar and move wherever you like, with instructions for AI
  assistants (see the [panel's changelog](unity/io.github.eduardomv13.coyote-panel/CHANGELOG.md)).
- **DPS penetration tab** (SPS3): the distance to another player's socket or plug drives the frequency (10–100 Hz at the
  panel's power) or the power (50–100 % of the panel's, silent while nothing is connected). Needs the new DPS sensors of
  the Unity package. Always starts off. Not tried in VRChat with a second player yet.
- `tools/send_test_osc.py --dps` (a fake partner) and `--zero`.
- 388 automated tests (it was 327).

## 1.4.0 (2026-11-06)

- **A slider for each channel.** The *Safety limits* card now has a *Channel A ceiling* and a *Channel B ceiling* slider
  (the old single *Intensity ceiling (all sources)* slider is gone), and the new *Intensity balance* card in the *Extras*
  tab has one slider per channel too. Details below.
- **One intensity ceiling per channel, and no global one.** Each ceiling applies to the window, VRChat (OSC, where 1 =
  that channel's ceiling), the AI and the contact shock, and is written to the Coyote as that channel's soft limit.
  Settings: `max_intensity_a` and `max_intensity_b` replace `max_intensity`; a settings file that still has
  `max_intensity` is converted (the old value becomes the ceiling of both channels, or of whichever is already lower), so
  a limit you had set does not go back to 200. `coyote_status` / `GET /status` show `max_intensity_a` and
  `max_intensity_b` instead of `max_intensity`.
- A contact shock draws each channel's power from that channel's own ceiling, and a channel whose ceiling is 0 is left out
  (and not announced in the chatbox) instead of being announced without delivering anything.
- **Intensity balance** (*Extras* tab): one slider per channel, 0 to 255 (default 100), for the Coyote's "Frequency Balance
  Parameter 2" (the "Pulse intensity balance" of the `BF` command): higher values make low-frequency pulses feel stronger
  at the same intensity. It is saved in the settings (`width_balance_a`, `width_balance_b`), sent to the device on every
  connection and rewritten as soon as you let go of the slider. The AI cannot change it.
- 327 automated tests (it was 298).

## 1.3.0 (2026-10-21)

- **A new window with three tabs**, like a settings dialog: *Coyote settings* (Bluetooth connection, Channel A, Channel B,
  Patterns, Safety limits), *Shock contact* (everything about the contact shock) and *Extras* (VRChat OSC, AI / Claude
  Code MCP, Log). The header with the status chips and STOP ALL stays visible on every tab.
- **No confirmation pop-up any more**: one click on the *Enabled* box switches the shock trigger on (it still starts off at
  every start, and still tries to connect the Coyote). The AI control box keeps its question.
- The tab you click keeps its size (it used to shrink a little because of the theme's own padding for the selected tab); only
  its colors change.
- **Each channel has its own shock settings**: its own lowest and highest random power and its own shortest and longest
  random duration (1 to 30 s), drawn separately for A and B at every touch. Controller: a shock now has its own level and
  end time per channel (`start_shocks`, `shock_active(channel)`); a touch is ignored only while one of ITS channels is
  shocking.
- **Several contacts**: a list of contact triggers, each with the channels it fires. The default is `ShockOsc/_all`, which
  fires **both channels**; "Add trigger" adds more (up to 8). Settings: `shock_a_*`/`shock_b_*` and `shock_triggers`
  replace `shock_min_pct`, `shock_max_pct`, `shock_seconds`, `shock_channels` and `osc_param_shock`; a settings file from an
  older version is converted (the same numbers for both channels, one contact with the old channels).
- The chatbox message now says each channel's numbers: default text `Shock {shock}`, for example
  `Shock A 37% for 5 s, B 20% for 3 s`. Also `{percent}`, `{seconds}` (the highest and the longest), `{a_percent}`,
  `{a_seconds}`, `{b_percent}`, `{b_seconds}`. A saved copy of an old default text takes the new default.
- **The chatbox message also appears when the Coyote is not connected.** A touch on a contact now shows the message
  (for example `Shock A 37% for 5 s, B 20% for 3 s`) in the VRChat chatbox, and clears it as usual, even without a connected
  Coyote, but **no shock is delivered**. The chip at the top says *Shock trigger: chatbox only* (gold) instead of *NOT READY*, and the card and the
  bottom of the window say the touch only reached the chatbox. During the announced seconds a second touch is not announced
  on top of it. If the chatbox message is off, empty or too soon after another, such a touch is still ignored. With the
  emergency stop active nothing is announced, as before.
- Switching the trigger off now also takes a message that is still on screen off the chatbox.
- 298 automated tests (it was 261).

## 1.2.1 (2026-10-20)

- **The VRChat chatbox now shows the power and the duration of the shock**: the default message is
  `Shock {percent}% for {seconds} s`, for example `Shock 37% for 5 s` (it used to say only the power). The text is still
  editable in the *Shock trigger* card. A settings file that still holds the old default (`Shock {percent}%`) takes the new
  one the next time the program starts; a text you wrote yourself is never touched.
- `build_exe.bat` also leaves `CoyoteVRChat.exe` next to `main.py` (a copy of `dist\CoyoteVRChat.exe`, not committed), and
  explains what to do when the build cannot replace an `.exe` that is open.
- 261 automated tests (it was 257).

## 1.2.0 (2026-10-19)

- **A Windows program in one file**: `CoyoteVRChat-1.2.0.exe` runs with a double-click, no Python needed. It opens only the
  window (no console), shows the logo in the title bar, the taskbar and the file icon, and carries Windows version
  information. About 13 MB. Built with PyInstaller (`build_exe.bat`, recipe in `coyote_vrchat.spec`; UPX is off on purpose).
- The file is built by GitHub Actions on a clean Windows machine when a release is published
  (`.github/workflows/release-exe.yml`: tests, then `--version`/`--selftest`/MCP checks, then it is attached together with
  `SHA256SUMS.txt`), so the build log is public.
- The file is **not code-signed**, so Windows SmartScreen asks for *More info → Run anyway* and some antivirus programs may
  complain. Compare it with `SHA256SUMS.txt`.
- **Temporary logo**: an original black-and-gold wolf's head drawn by `tools/make_icon.py` (not DG-LAB's artwork). Replace
  `assets/coyote.ico` and `assets/coyote.png` to change it.
- New options, for the `.exe` and for `python main.py`: `--selftest` (checks the logo, the window library, Windows Bluetooth
  and the two ports, then exits; non-zero if something the program needs is missing), `--version`, and `--mcp` (the MCP
  server for an AI). With the `.exe`, the command for Claude is `"<folder>\CoyoteVRChat.exe" --mcp` — the same file is the
  window and the MCP server — and the **Copy MCP command** / **Register in the Claude Desktop app** buttons produce it.
- The first time the `.exe` starts without settings of its own, it copies the settings of a copy that was run from the
  Microsoft-Store Python (Windows keeps those in a private folder the `.exe` cannot see), so the ceilings and the API token do
  not silently go back to the defaults.
- The taskbar groups the program under its own identity and logo instead of under Python.
- When started from a terminal, `--version`/`--selftest`/`--help` print into that terminal (also from the one-file layout,
  where the program runs in a child process), and leave a redirected output (`> file`, `| more`) alone.
- 257 automated tests (it was 237).

## 1.1.0 (2026-10-19)

- **Shock trigger** (new, off by default and at every start): when someone touches the avatar's `ShockOsc/_all` contact, the
  program fires one shock at a random power between a **minimum** and a **maximum** you set (percentages of the intensity
  ceiling), for 1 to 30 seconds, on channel A, B or both. A touch while a shock is running is ignored, and there is no other
  delay between shocks.
- The power is announced in the VRChat chatbox (`Shock 37%`, editable text) and the message is removed again after 3 seconds
  (editable; 0 = leave it). Removing it is done with an empty message, which VRChat does not document: it may not work on every
  VRChat version.
- A shock is a temporary *minimum* level: it never lowers what the window, a panel or the AI ask for, follows the intensity
  ceiling and the rise limit, and STOP ALL cancels it (and removes the chatbox message).
- It never fires without a connected Coyote or during the emergency stop. Ticking the trigger asks for confirmation and tries
  to connect the Coyote; the header chip says **NOT READY** in red while it cannot fire, and a touch that is ignored is shown
  with the reason.
- `tools/send_test_osc.py --shock` simulates a touch.
- The Unity panel package went from 0.1.0 to 0.2.1 (release to zero, sideways-only sliders, finger-touch buttons).
- 237 automated tests (it was 175).

## 1.0.0 (2026-10-16)

First public version: direct Bluetooth control of a DG-LAB Coyote 3.0 from VRChat OSC (`CoyoteA`, `CoyoteB`, `CoyoteFreq`,
`CoyoteStop`), a window with manual sliders and patterns, safety limits (ceiling, rise limit, latched emergency stop, OSC
watchdog) and an optional local API / MCP server for an AI.
