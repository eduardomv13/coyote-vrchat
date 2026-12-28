# Changelog

## 0.7.0

**Tried in VRChat by the author** (with a hold of 2 seconds, since shortened to 1.25), and checked in Unity and with the offline simulator
(262 checks). Rebuild the panel on your avatar and upload it again to get this.

- **The frequency slider goes from 10 to 200 Hz** (it ended at 100). It still rests at 50 Hz, which is now near the left end: right is
  up, left is down. The scale under it reads 10, 50, 100, 150, 200. A program older than this one stops at 100 Hz.
- **The pattern buttons must be held for 1.25 seconds.** They were easy to brush by accident. The button sinks in while the finger stays
  on it; leaving sooner changes nothing, and one hold is one change.

## 0.6.0

**Checked in Unity (installed on an avatar, test copy built, Play mode) and with the offline simulator; not tried in VRChat
yet.** Rebuild the panel on your avatar and upload it again to get this.

- **Menu Coyote > Size**, a radial that scales the whole panel in the game: ×0.5 at 0 %, the size it has in Unity at 50 %,
  ×2 at 100 %. Everybody sees the same size, and VRChat remembers it (the only setting of the panel that is saved). It adds
  8 bits of synced memory (42 in all) and one layer to the controller (20).

## 0.5.0

**Checked in Unity (installed on an avatar, test copy built and inspected) and with the offline simulator (257 checks); not tried
in VRChat yet.** Rebuild the panel on your avatar and upload it again to get this.

- **The power sliders add up to +40** (they added +30); the scale under the bars reads 0, +10, +20, +30, +40.
- **The frequency is a slider** instead of two buttons. It rests in the middle at 50 Hz, goes up to 100 Hz to the right and down to
  10 Hz to the left, 1 Hz at a time, and goes back to 50 when it is let go (lock it in place to keep a frequency).
- **Three pattern buttons** along the bottom, CONSTANT, BREATHING and STACCATO, for the PC program's patterns. A bright frame shows
  the one in use. They write the new synced Int `CoyotePattern` (1, 2, 3), which needs a program that knows it. The panel now adds
  34 bits of synced memory (it was 26).
- **The −/+ buttons work while a slider is locked in place** (*posed*): they move the level under the boost, and the new level stays
  when it is unlocked. − always lowers the power: when the level is 0, it takes the locked boost down by 10. While a slider is in
  somebody's hand they still do nothing.
- A finger that is on a −/+ button when the slider is let go no longer adds a step: it has to leave and touch again.
- **Bigger touch sensors**: the whole printed button reacts (it was a 5 mm ball in its middle), from 12 mm in front of the plate (it
  was 6). The options *Touch radius* and *Touch height* became *Touch size* and *Touch reach*.
- The name is now tiny, in the top left corner, and the space it took is gone. The plate is 50 × 35.6 cm (it was 50 × 34).
- The controller has 19 layers (was 17).

## 0.4.0

**Checked in Unity (VRCFury 1.1525.0 with SPS3, VRChat SDK 3.10.6, Modular Avatar 1.16.2: installed on an avatar, test
copies built and inspected) and with the offline simulator; not tried in VRChat yet.**

- **A ready-made prefab** (`Prefab/Coyote Panel`): drag it onto an avatar, or right-click the avatar > *Coyote Panel > Add
  panel to this avatar*. It jumps into the hand, sized to the avatar's forearm, and stays wherever you then move it
  (Modular Avatar Bone Proxy on its root). Hidden in the game until *Show panel*, whatever its state in the editor. Uses
  only Unity's built-in shaders.
- Menus *Add ready-made panel*, *Move panel to the hand* and *Check selected avatar*; the options window handles both
  kinds of panel. The generator ("Install on selected avatar") is now the *custom build*.
- **[AI_INSTALL.md](AI_INSTALL.md)**: instructions for an AI assistant to add, look at, adjust and verify the panel.
- **The letters A and B are buttons** (raised in gold, with **ZERO** under them): touch one and that channel goes to 0 at
  once (panel, and `CoyoteZeroA` / `CoyoteZeroB` for the PC program, which also zeroes a level set in its window). A grip
  held at that moment adds nothing until it is let go. *Zero channels* in the menu now raises both parameters too.
- **The slider answers in one frame.** Each boost level used to be reached one step per frame (up to 15 frames for a full
  pull); every state now jumps straight to the level where the grip is. Every driver also writes `CoyoteA`/`B` itself, so
  the PC program hears a button or the slider in the same frame instead of one frame later.
- **DPS sensors** (*Tools > Coyote Panel > Install DPS sensors on selected avatar*): three local-only Proximity contact
  receivers on every VRCFury SPS socket, reading other players' sockets and plugs, for the PC program's *DPS penetration*
  tab. No synced parameter memory.
- The controller has 17 layers (was 14). The simulator has 187 checks (it had 137).
- **Rebuild the panel on your avatar** and upload it again to get this.

## 0.3.0

The slider is now a **boost**, asked for because it was too easy for anyone to drag a grip to 200. **Checked offline (the
simulator replays the controller exactly as Unity built it: 137 checks) and in the Unity editor (installed on an avatar,
test copy built and inspected); not tried in VRChat yet.**

- **A grip adds at most +30 to the value that is already set.** The channel's value is remembered when the grip is grabbed;
  pulling the grip along the bar adds 0 to +30 (steps of 2, never above 200), and **letting go gives the remembered value
  back** (50 + a full pull = 80, and it goes back to 50). Posing a grip keeps the boost until the pose is released.
  Constants: `BOOST_MAX`, `BOOST_STEP`, `BOOST_HYST` in `Editor/PanelLayout.cs`.
- **The scale printed on the plate under each bar now reads 0, +10, +20, +30** (it said 0, 100, 200): the bar is the boost.
  The thin marker on the bar shows the current boost (a new local parameter, `CoyotePad/BoostA_f`/`BoostB_f`), and the
  numbers beside the −/+ buttons still show the whole value. `Textures/CoyotePlate.png` was redrawn with
  `Tools~/make_textures.py` (only the two scales changed). The marker is local, so other players' copy of it stays at 0.
- To change the level for good (or by more than 30) people have to use the **−/+ buttons**, which are still ±10 per touch.
  They now do nothing while that channel's grip is held or posed.
- STOP and "Zero channels" also forget the remembered values, and a grip that is held at that moment is parked in a new
  `Latched` state: it adds nothing, however it is moved, until it is let go (before, the boost came back as soon as the
  held grip moved).
- A grip that is let go again right away (a one-frame touch of the knob) goes straight back to idle. Before, a −/+ touch
  landing in that frame was forgotten by the next boost, which could then end up to 10 above the level plus 30. Both fixes
  came out of an independent review and a fuzzer that flips every input at random on every frame (the 68-state controller fails it, this one does not).
- Four new local (not synced) animator parameters, `CoyotePad/BaseA`/`BaseB` (the remembered values) and `BoostA_f`/`BoostB_f`; the synced parameter memory is
  unchanged (26 bits). The controller goes from 38 to 70 states (and from 31 to 35 parameters), still 14 layers.
- The offline simulator has 137 checks (it had 55) and the example export was regenerated from the 0.3.x builder.
- **Rebuild the panel on your avatar** (Tools > Coyote Panel > Install on selected avatar) and upload it again to get this.

## 0.2.1

Two fixes after the first in-game test of 0.2.0 (which worked, apart from these). **Not tried in VRChat yet.**

- **The touch buttons only fire when a fingertip is practically on the button.** The sensor sphere was 18 mm and sat 6 mm
  in front of the plate, so a finger registered up to about 2.4 cm away. It is now 5 mm, 1 mm in front of the plate: about
  6 mm of reach. Both numbers are options (options window, *Touch buttons*: radius and height) because the right values
  depend on the size of your avatar's finger colliders (6 to 7 mm on the author's avatar).
- **Both of the wearer's hands press the buttons.** 0.2.0 deliberately ignored the hand that holds the panel (the left one
  by default), so the buttons seemed to work with one hand only. New option *Ignore the holding hand*, off by default,
  brings the old behavior back.

## 0.2.0

Three behavior changes, asked for after the first in-game test of 0.1.0. **None of them has been tried in VRChat yet**
(the offline simulator and a built test copy of an avatar pass; see `unity/README.md`, "What has been tested").

- **Letting go of a slider grip sets its channel back to 0** (it used to keep the last value while the grip sprang back).
  A grip that is *posed* (grab + trigger) keeps its value until the pose is released.
- **Only a sideways pull raises a channel.** Each grip is now one 1.5 m PhysBone bone with its root to the left of the bar
  (it used to be a 12 mm bone), so VRChat's distance-based stretch is almost only the sideways distance. Pulling
  forward/back/up/down or toward the root no longer counts, and a small dead zone (3 % of the travel) hides the rest.
  Option: `PB_ROOT_DISTANCE` in `Editor/PanelLayout.cs`.
- **The −/+ and frequency buttons are pressed by touching them with a fingertip** (contact receivers fed by the avatars'
  own fingertip senders) instead of grabbing and holding a PhysBone. One step per touch; a press lasts at least 0.1 s so
  contact chatter adds no steps; no hold-to-repeat. Your own fingers count except those of the hand that holds the panel;
  every finger of other players counts. The PhysBone count drops from 8 to 2 and there are 12 local-only contact receivers.
- The offline simulator now has 55 checks (it had 46) and rejects the old behavior.

## 0.1.0

First public version. Generalized from a panel that was built for one specific avatar.

- Installs on the avatar you select (menu **Tools > Coyote Panel > Install on selected avatar**, or the options window).
  Nothing about the author's avatar is hard-coded any more.
- The hand frame (where the palm faces, where the fingers point) is derived from the humanoid skeleton, with
  configurable distances, roll, scale, left/right hand and a "flip facing" option. A fixed-bone-axes mode reproduces the
  geometry the panel was originally tuned with.
- Generated meshes, materials and the animator controller are written to `Assets/CoyotePanel/Generated/<avatar name>/`,
  one folder per avatar. The two textures ship inside the package.
- Same panel as before: 14-layer FX controller, A/B bars with PhysBone grips, -/+ buttons, one +/-10 Hz frequency pair,
  "Show panel", "Lock in world", "Zero channels", "STOP". Verified identical (controller, hierarchy, meshes) to the
  original build on the original avatar.
- Developer tools: controller JSON exporter and an offline simulator (`Tools~/simulate_controller.py`), plus tests in the
  repository that check the package without Unity.
