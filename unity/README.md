# Coyote panel for VRChat avatars

A hand-held control panel for a **DG-LAB Coyote 3.0**, built into a VRChat avatar. For each channel (A and B), −/+
buttons that set the level, a slider that only adds a short **boost** of up to +40 on top of it and a **ZERO** button
(the channel's raised letter), plus a frequency slider and three pattern buttons. Optionally, [DPS sensors](#dps-sensors-sps3) on the avatar's SPS sockets for the program's
DPS penetration modes. You grab the gold grips (PhysBones) and drag them sideways, you press the buttons by
touching them with a fingertip (contacts), the numbers show on the plate, and the values
reach the [coyote-vrchat PC program](../README.md) through VRChat OSC.

![The ready-made panel](images/prefab.png)

*The ready-made prefab: a render from the Unity editor, with the numbers, the grips and the lit pattern placed by hand. It is
not a VRChat screenshot.*

**The easy way:** a **ready-made prefab** that you drag onto your avatar (it jumps into the hand, sized to the avatar) and
then move wherever you like with Unity's normal tools: see the [Quick start](#quick-start-ready-made-prefab). You can also
[have an AI assistant install it](#let-an-ai-assistant-install-it). It uses
[Modular Avatar](https://modular-avatar.nadena.dev/), adds one child object to your avatar and changes nothing else on it.

> **This is hobby software, provided as is, with no warranty. It can make a real device deliver real stimulation to
> whoever wears it. Read [Safety](#safety-read-this-first) before you upload an avatar that has this panel.**
> Not affiliated with DG-LAB, VRChat or the Modular Avatar project.

**PC (Windows) only. Not tested on Quest/Android.** What has and has not been tested is listed
[at the end](#what-has-been-tested), and it is shorter than you might hope.

---

## Safety (read this first)

Everything in the safety section of the [main README](../README.md) applies: adults only,
informed consent, never put electrodes on or across the chest, head, neck or throat, start at zero and go slowly.
On top of that, this panel adds risks of its own:

- **Anyone who can grab or touch the panel can change the intensity of whoever wears the electrodes.** The grips accept
  grabs, and the buttons accept fingertips, from the wearer *and from other players*. "Lock in world" leaves the panel
  standing in the world so other people can walk up to it. Only do that with people you completely trust, and not in
  public instances.
- **The slider is only a boost of up to +40.** Grabbing a grip and pulling it all the way adds 40 to the value that is
  already set (50 becomes 90), no matter who pulls or for how long; **letting go gives the old value back** (90 goes
  back to 50). The power only stays boosted while the grip is held, or while it is *posed* (grab it and pull the
  trigger/click to lock it in place; that keeps the boost until you release the pose). To go further than +40 the
  **−/+ buttons** are the way: they set the level that stays until you change it. They do nothing while that channel's grip
  is in somebody's hand, but they **do work while it is locked in place**: the boost then stays on top of the new level.
  − always lowers the power: with no level left under a locked boost, it takes the boost itself down.
- **A touch button is one step per touch, never a repeat.** A fingertip resting on a button must not keep raising the
  power, so to go up by 30 you touch three times. The fingers of both of the wearer's hands count, and so do other
  players'. The whole printed button reacts, from about 12 mm in front of the plate (see
  [how the touch buttons work](#how-the-touch-buttons-work)). If the hand that holds the panel sets a button off by
  accident, use a [custom build](#custom-build-optional) with *Ignore the holding hand* turned on.
- **The panel's numbers are fractions of the program's ceiling, not device units.** The panel sends `CoyoteA` =
  value ÷ 200. The PC program turns that into a fraction of **its own intensity ceiling** (200 by default). Panel value
  200 always means "the ceiling", panel value 100 means "half of it". If you lower the ceiling in the program to 80,
  panel 200 produces 80. **Set the ceiling in the program to the highest intensity you would accept from a stranger.**
- Keep the program's **rise speed limit** on, and a **STOP** within reach: the menu button (`CoyoteStop`), the program's
  STOP ALL button, and the device's own physical controls.
- The avatar never saves an intensity: every parameter that touches the power has default 0 (frequency 50, pattern constant) and
  "Saved" off, so loading the avatar starts from zero. (Only the panel's *Size* is saved.) The program also starts every channel at zero and ramps increases.
- The numbers on the plate and the "Show panel" / "Lock in world" states are **synced**: everyone in the instance can see
  the panel and read its values.
- While the panel is installed, it writes `CoyoteA` and `CoyoteB` on every frame. **Do not also drive those two
  parameters from a radial puppet** (as in [AVATAR_SETUP.md](../docs/AVATAR_SETUP.md)): the panel overwrites them.
- Whether another player can actually grab or touch the panel also depends on VRChat's own PhysBone/contact rules and
  their settings (for example the contact and interaction safety settings). **That has not been tested** (see below), so
  do not assume that it is blocked either.

---

## What you get

![The panel, rendered in the Unity editor](images/panel.png)

*A render from the Unity editor with the numbers and grips placed by hand to illustrate the layout (A: level 50 with its
grip pulled to +20, so the plate shows 70; B: level 120 with its grip at +40, so it shows 160; 75 Hz; *breathing*). Outside the game the
animator does not run, so the plate shows zeros until you play.*

| Control | What it does |
|---|---|
| **A** / **B** gold grips | A **boost**: grab and drag **sideways** along the bar and the value rises by up to **+40** above what it was when you grabbed it (0 at the left end of the bar, +40 at the right end, in steps of 2; never above 200). **Let go and the value goes back to what it was** while the grip springs back. Pulling forward, backward, up or down, or to the left of the rest position, does not raise it (see [how the sliders work](#how-the-sliders-work)). Grabbing without pulling does not change it. A grip can also be *posed* (grab, then pull the trigger/click) to lock it where it is; a posed grip keeps its boost until the pose is released. |
| **−** / **+** buttons (per channel) | Touch with a fingertip = ±10, limited to 0…200. One step per touch; a finger left on the button does not repeat. They set the level that stays. While that channel's grip is in somebody's hand they do nothing; while it is *posed* (locked) they move the level under the boost, and − takes 10 off the boost itself when the level is already 0. |
| **A** / **B** letter buttons, marked **ZERO** | Touch = that channel to 0 at once, on the panel and in the PC program (also a level set in the program's window, and a running shock). A grip held or posed at that moment adds nothing until it is let go. |
| **Hz** gold grip | The frequency of both channels. It rests at **50 Hz**, near the left end; drag it right for up to **200 Hz** and left for down to **10 Hz**. Let go and it goes back to 50; pose it (lock it) to keep a frequency. |
| **CONSTANT** / **BREATHING** / **STACCATO** | Keep a finger on it for **1.25 seconds** = the PC program plays that pattern (a shorter touch does nothing; the button sinks in while you hold it). The bright frame shows the one in use (everybody sees it). Starts at constant. The level and the frequency stay as they are. |
| Plate numbers | Channel A, channel B and frequency, always readable (unlit). The numbers beside the −/+ buttons are the **whole value** (level + boost). The scale printed under their bars reads **0, +10 … +40**: the bar is the boost, and a thin marker on it shows the current boost. The Hz bar reads 10, 30, 50, 75, 100. |
| Menu **Coyote > Show panel** | Shows/hides the panel in your hand. Showing it also puts it back in your hand if it was locked in the world. |
| Menu **Coyote > Size** | A radial that makes the whole panel smaller or bigger: ×0.5 at 0 %, the size you gave it in Unity at 50 % (the default), ×2 at 100 %. Everybody sees the same size and VRChat remembers it. A custom build grows away from the hand, so it does not cover it; the ready-made prefab grows around its own center. The touch sensors and grab radii scale with it. |
| Menu **Coyote > Lock in world** | The panel stays where it is (VRChat's constraint "Freeze To World"), so you can leave it standing and use both hands, or let others use it. |
| Menu **Coyote > Zero channels** | Sets A and B to 0 on the panel and in the PC program. A grip that is being held at that moment adds nothing more until it is let go. |
| Menu **Coyote > STOP** | Sets `CoyoteStop`: the program's latched emergency stop (only the program window can re-enable it), and also zeroes the panel (a grip that is being held adds nothing more until it is let go). |

At size 1 the panel is 50 cm × 36 cm (the ready-made prefab sizes itself to the avatar's forearm), and in the game it is
**off by default**: the "Show panel" toggle turns it on. The menu's *Size* radial changes the size in the game.

## Requirements

- Unity **2022.3** (the version VRChat requires) and the **VRChat Avatars SDK 3.10.2 or newer**. For the DPS sensors
  with **SPS3**: VRCFury 1.15xx or newer, which itself needs the **SDK 3.10.6 or newer**.
- **[Modular Avatar](https://modular-avatar.nadena.dev/) 1.16.2 or newer** (installed through the VRChat Creator
  Companion).
- An avatar with a **Humanoid** rig, including the lower arm and the hand of the side you choose. Finger bones are
  recommended: they are used to work out which way the palm faces.
- The **[coyote-vrchat](../README.md) PC program**, a DG-LAB Coyote 3.0 and OSC enabled in VRChat.
- Optional: lilToon. A [custom build](#custom-build-optional) uses it for the black body and the gold reliefs if the
  project has it. The ready-made prefab only uses Unity's built-in shaders.

The versions above are the ones it was developed and tested with (Unity 2022.3.22f1, SDK 3.10.2 and 3.10.6, Modular Avatar
1.16.2). Older or newer ones might work; nobody has checked.

## Quick start (ready-made prefab)

1. **Get the package.** Download this repository (**Code > Download ZIP**) or clone it, and copy the folder
   [`unity/io.github.eduardomv13.coyote-panel`](io.github.eduardomv13.coyote-panel) into the **`Packages`** folder of
   your avatar project (next to `manifest.json` and `vpm-manifest.json`). The project needs the Avatars SDK and Modular
   Avatar (VRChat Creator Companion or ALCOM). Go back to Unity and let it compile: a **Tools > Coyote Panel** menu
   appears.
2. **Add the panel.** In the Hierarchy, right-click your avatar > **Coyote Panel > Add panel to this avatar**. Or drag
   **Coyote Panel** from the Project window (*Packages > DG-LAB Coyote Panel for VRChat Avatars > Prefab*) onto your
   avatar. Either way it jumps into your **left hand**, sized to your avatar's forearm, with the plate facing out of your
   palm (Ctrl+Z undoes the automatic move).
3. **Move it wherever you like.** Click the **`Coyote Panel`** object and use Unity's **Move (W)**, **Rotate (E)** and
   **Scale (R)** tools. Where you leave it is where it will be in the game, attached to that hand. Move only the
   `Coyote Panel` object, not the parts inside it, and keep the avatar in its normal pose (T-pose) while you do. Hiding it
   in the Scene view (or even switching `Container/Content` off) does not change anything in the game.
   - **Right hand:** *Tools > Coyote Panel > Options window...*, set *Hand* to *Right*, press *Move the panel to the hand*.
   - **Wide sleeve in the way:** pull it a bit away from the palm, or raise *Out of palm* in the options window and press
     *Move the panel to the hand*.
4. **Upload** the avatar as usual (*Build & Publish* or *Build & Test*). Nothing else needs to be set up. The panel starts
   hidden: in the game open the radial menu > **Coyote > Show panel**.
5. **On the PC:** start the [program](../README.md), connect the Coyote, and in VRChat turn on **Options > OSC > Enabled**.
   After the first upload of an avatar with new parameters, use **Options > OSC > Reset Config** and select the avatar
   again, as explained in [docs/AVATAR_SETUP.md](../docs/AVATAR_SETUP.md#3-turn-on-osc-in-vrchat). Start with the
   program's ceiling low and the electrodes **off your body** (or the program's `--simulate` mode), touch a **+** button,
   and check that the program follows.

**Tools > Coyote Panel > Check selected avatar** (also in the right-click menu) reports anything wrong with the panel.
**Remove from selected avatar** takes it off. Keep only one panel per avatar. When you update the package, panels already
on your avatars update with it and stay where you put them.

Two other ways to get the package *should* work, but **have not been tested**: *Unity Package Manager > + > Add package
from git URL* with `https://github.com/eduardomv13/coyote-vrchat.git?path=/unity/io.github.eduardomv13.coyote-panel`
(the package never writes inside its own folder during normal use), or *VRChat Creator Companion > Settings > Packages >
User Packages > Add* with this repository's `unity` folder. There is deliberately no `.unitypackage` and no VPM listing
yet: a plain package folder is the least to maintain. Copying the folder is the tested way (the author's copy is linked
into `Packages/`, which Unity reports as an *embedded* package).

## Let an AI assistant install it

If you use an AI coding assistant that can work in your Unity project (for example one connected to the editor through MCP
for Unity), send it this:

```
Add the DG-LAB Coyote panel to my VRChat avatar. Follow the instructions in
https://github.com/eduardomv13/coyote-vrchat/blob/main/unity/io.github.eduardomv13.coyote-panel/AI_INSTALL.md
```

[AI_INSTALL.md](io.github.eduardomv13.coyote-panel/AI_INSTALL.md) (also inside the package) tells it how to check the
project, add the panel, look at it from your side, adjust it and verify it, and what it must not do: upload your avatar,
or touch anything else on it.

## Custom build (optional)

Instead of the prefab, the package can **build** a panel into your `Assets` folder, with your own touch-button settings:

1. Select your avatar (the object with the *VRC Avatar Descriptor*; selecting any child also works).
2. **Tools > Coyote Panel > Install on selected avatar** (or *Build a custom panel* in the options window). A
   `Coyote Panel` child object appears on the avatar.
3. Check where it sits: in the **Options window...** press *Show the panel in the Scene view*, and adjust (see
   [Where the panel is held](#where-the-panel-is-held)). Press *Rebuild the custom panel* after changing an option.
   **Switch the preview off again before you upload** (the window warns you): a custom panel must start switched off.
4. Upload and set up the PC as in the quick start.

Building again **replaces** the panel (custom or prefab: it deletes the old one and rebuilds). *Remove from selected
avatar* keeps the generated assets; the options window can delete them too. The scene changes are registered with Unity's
Undo; the generated assets are not.

## What a panel adds to your avatar

All inside one `Coyote Panel` child object:

- Modular Avatar *Merge Animator* (the 20-layer FX controller), *Parameters*, *Menu Installer* + menu items, *Object
  Toggle* and *Bone Proxy* components;
- a `VRCParentConstraint` that follows the hand (and "Freeze To World" for the lock);
- the panel itself: 3 PhysBones (the slider grips), 18 contact receivers (two per touch button), 17 renderers with 5
  different materials (19 material slots);
- the prefab's meshes, materials and controller come with the package; a custom build writes its own to
  `Assets/CoyotePanel/Generated/<avatar name>/` (**one folder per avatar**).

If your avatar's root menu is already full (VRChat allows 8 controls), move the `Coyote` submenu with the *Install
Target* field of the Menu Installer on the `Coyote Panel/Coyote` object, or with your usual menu tool.

## DPS sensors (SPS3)

**Tools > Coyote Panel > Install DPS sensors on selected avatar** (or the options window) works on any avatar with VRCFury
SPS sockets, with or without the panel. Under every socket it adds a `CoyoteDPS Sensor` child with three **local-only
Proximity contact receivers** (radius 0.5 m, `PanelLayout.DPS_RADIUS`) that read **other players only**:

| Parameter (float 0–1) | Detects |
|---|---|
| `CoyoteDPS/<socket>/Sock` | their sockets: `SPS/Socket/_public` (SPS3), `TPS_Orf_Root`, `SPSLL_Socket_Root` |
| `CoyoteDPS/<socket>/Pen` | their plugs: `SPS/Plug/_public`, `TPS_Pen_Penetrating` (a sphere at the base, radius = length) |
| `CoyoteDPS/<socket>/Root` | the plug's base: `TPS_Pen_Root` (SPS3 sends it with its default older-sockets compatibility) |

A child of the avatar root, `Coyote DPS`, declares them as local Modular Avatar parameters (no synced memory), so VRChat
sends them over OSC. Upload, then in the [program](../README.md#dps-penetration-sps3) pick a mode on the **DPS
penetration** tab. After a new upload use VRChat's **Options > OSC > Reset Config** if the program receives nothing.
*Remove DPS sensors* takes it all off again. Old penetration systems that only use lights (no contacts) are not
detected.

## Where the panel is held

The panel is attached to the hand bone and sits a little past it, on the palm side, so that you look at it with your
palm facing you.

- **Ready-made prefab:** its Modular Avatar *Bone Proxy* ("as child; keep position and rotation") sits on the
  `Coyote Panel` object, so **wherever you put it in the editor is where it stays**, relative to the hand. Adding it moves
  it to the hand automatically, with the defaults below and the distances and size multiplied by the avatar's forearm
  length compared with the avatar they were tuned on (18.4 cm = size 1). *Move the panel to the hand* in the options window
  does the same with your own settings. To attach it to another bone, change the *Target* of the Bone Proxy.
- **Custom build:** the options are applied when it is built (distances and size follow the avatar's scale, not its
  forearm).

The settings:

1. **Which way the palm faces and the fingers point.** *Hand direction = Auto* (the default, and what adding the prefab
   uses) works this out from the skeleton: the forearm direction, and the index and little finger bones (little finger →
   index finger = toward the thumb, which is the panel's "up"). If the rig has no finger bones it assumes a T-pose with
   palms down and tells you in the console. If Auto gets it wrong on your rig, *Hand-bone axes* lets you say which local
   axis of the hand bone points out of the palm and which toward the fingers.
2. **The two distances**: *Toward fingers* (default 0.24 m) and *Out of palm* (default 0.08 m), measured from the hand
   bone to the center of the panel.
3. **Roll**, **Scale**, **Hand** (left/right) and **Flip facing** (plate on the back of the hand).

**These defaults were tuned by eye on one avatar** (a small avatar with a wide hoodie sleeve; 0.08 m clears that
sleeve). They are starting points, not universal values: expect to adjust them for yours. Scale multiplies the panel
*and* the two distances.

On that original avatar, *Auto* lands within 5.4° of the placement that was tuned by hand (palm direction; 2.6° for the
finger direction). *Hand-bone axes* with palm = −Z and fingers = +Y reproduces the hand-tuned placement exactly (it is
the geometry that avatar's hand bone happens to have; other rigs use other axes).

## How it talks to the PC program

The panel works through seven avatar parameters, which are the contract with the PC program. If you rename them in the
program's OSC panel, rename them in the `Names` class of `Editor/PanelLayout.cs` too and use a custom build (or rebuild
the prefab with `CoyotePanelPrefabBuilder.Rebuild()`):

| Parameter | Type | Written by the panel as | In the program |
|---|---|---|---|
| `CoyoteA` | float | `0…1` = panel value ÷ 200, updated every frame | channel A target, as a fraction of the program's ceiling |
| `CoyoteB` | float | same, channel B | channel B |
| `CoyoteFreq` | **int**, Hz | `10…200`, default 50 | frequency of both channels (the program ignores 0 and non-integers) |
| `CoyotePattern` | **int** | `1` constant (default), `2` breathing, `3` staccato; `0` for a moment when the lit button is held again | the pattern (the program ignores 0 and any other number) |
| `CoyoteStop` | bool | `true` while you press STOP | the latched emergency stop |
| `CoyoteZeroA`, `CoyoteZeroB` | bool | `true` while that channel's **ZERO** button (or *Zero channels*) is pressed | that channel to 0 at once |

VRChat itself sends these over OSC (port 9001 on your PC) once OSC is enabled; the panel does not open any network
connection. `CoyoteA`, `CoyoteB`, `CoyoteStop`, `CoyoteZeroA` and `CoyoteZeroB` are *local-only* (OSC output is local to
your own client).

### Parameter budget

The panel needs 13 avatar parameters and adds **42 bits** of synced parameter memory (VRChat's limit is 256 bits per
avatar):

| Parameter | Type | Synced | Bits |
|---|---|---|---|
| `CoyoteFreq` | int | yes | 8 |
| `CoyotePattern` | int | yes | 8 |
| `CoyotePad/ValA`, `CoyotePad/ValB` (the numbers on the plate) | int | yes | 8 + 8 |
| `CoyotePad/Show`, `CoyotePad/Anchor` | bool | yes | 1 + 1 |
| `CoyotePad/Size` (the *Size* radial, saved) | float | yes | 8 |
| `CoyoteA`, `CoyoteB`, `CoyoteStop`, `CoyoteZeroA`, `CoyoteZeroB`, `CoyotePad/Zero` | float / bool | no (local only) | 0 |

The PhysBone and contact parameters (`CoyotePad/PbA_Stretch`, `…_IsGrabbed`, `…_IsPosed`, `CoyotePad/AMinus_TouchSelf`
and so on) are not part of the avatar's expression parameters, so they are not synced and do not count. The author's avatar, with everything else it
has, came to **162 / 256** with the panel in a built test copy.

### The FX controller (20 layers)

All layers have Write Defaults on and are merged by Modular Avatar (*Match Avatar Write Defaults* is on, so it
converts them if your avatar uses Write Defaults off).

| Layer | Job |
|---|---|
| `CoyotePad_Mirror` | Copies the synced numbers to local floats for the display, and writes `CoyoteA = ValA/200`, `CoyoteB = ValB/200`. Loops every frame. |
| `CoyotePad_TrackA`, `_TrackB` | The boost. When a grip is grabbed or posed it remembers the channel's value (`CoyotePad/BaseA`/`BaseB`, local, not synced), then jumps straight to the one of 21 `Boost +0 … +40` states where the PhysBone stretch is (one frame, however far it moved); each state writes *remembered value + its boost* and `CoyoteA`/`B`. When the grip is neither grabbed nor posed it puts the remembered value back. The boost stops where it would pass 200, and it only grows while the grip is grabbed (not while it is just posed). A grip that is let go again before the first step (a one-frame touch of the knob) goes straight back to idle and changes nothing. If "Zero channels", STOP or that channel's **ZERO** button is used while the grip is held, the layer parks in a `Latched` state (channel at 0) that adds nothing until the grip is let go. |
| `CoyotePad_StepA`, `_StepB` | −/+ touch buttons: ±10 per touch, no repeat, a press lasts at least 0.1 s (contact chatter adds no steps). A touch that begins while that channel's grip is grabbed never counts (`Blocked` until the finger leaves). While the grip is only posed they move the remembered value and the value together; with a remembered value of 0, − raises `CoyotePad/CutA`/`CutB` and the Track layer takes 10 off the boost. |
| `CoyotePad_Freq` | The Hz slider: 50 at rest, the PhysBone's stretch copied to 50…200 and its squish to 50…10 every frame while it is grabbed or posed; back to 50 when it is let go. |
| `CoyotePad_Pattern` | The pattern buttons: after a finger stayed for 1.25 s (`PATTERN_HOLD`), write 1, 2 or 3 to `CoyotePattern` (first 0 for 0.1 s if it is that number already, because VRChat only sends changes). |
| `CoyotePad_PatternLamp` | Moves the bright frame to the pattern in use. |
| `CoyotePad_Clamp` | Safety clamp at 200. |
| `CoyotePad_Zero` | "Zero channels" and STOP set A and B (and the remembered values) to 0, and raise `CoyoteZeroA`/`B`. |
| `CoyotePad_ZeroA`, `_ZeroB` | The **ZERO** buttons (the A / B letters): that channel to 0, and `CoyoteZeroA`/`B` true while pressed. |
| `CoyotePad_ShowReset` | "Show panel" clears the world lock. |
| `CoyotePad_Anchor` | "Lock in world": animates `FreezeToWorld` on the constraint. |
| `CoyotePad_PressA`, `_PressB`, `_PressP`, `_PressZ` | The button "click" (blendshapes on the plate mesh). |
| `CoyotePad_Display` | Direct blend trees that move the digits (texture offset) and the markers on the bars (the boost, from the local floats `CoyotePad/BoostA_f`/`BoostB_f`, 0…40, and the frequency). |
| `CoyotePad_Size` | The menu's *Size* radial: a blend tree on `CoyotePad/Size` that scales `Container` (×0.5 … ×1 … ×2). |

Two VRChat quirks the controller is built around, so you do not trip on them if you edit it: animating a vector
property (`material._MainTex_ST`, `m_LocalPosition`) needs **all** its components or the missing ones become 0, and a
transition with **no condition and no exit time** is stripped by the avatar build (the Mirror layer uses exit time 0
and duration 0 to loop).

Performance cost, as built: 3 PhysBone components (6 bone transforms), 18 local-only contact receivers (they do not
count toward the avatar's contact rank; the DPS sensors add 3 per socket, also local only), 17 renderers with 5
materials (19 material slots), about 5.5 MB of texture memory (two uncompressed textures, no mipmaps, so the thin digits
stay sharp), and the controller's 20 layers.

## What has been tested

**The 0.6.0 change (the *Size* radial), checked on 2026-12-21 without VRChat:** installed on the author's avatar, a test copy
built with Modular Avatar and VRCFury has the radial in the Coyote menu, the 20 panel layers with every animation binding
resolved and 170/256 bits of synced memory. In the editor's Play mode, with the shipped controller on the shipped prefab,
the radial scaled the panel to ×0.5, ×1 and ×2 and the three PhysBone grips stayed on their bars. **Not tried in VRChat
yet.** To look at there: grabbing a grip and touching the buttons at the smallest and biggest sizes.

**The 0.5.0 changes (+40 boost, Hz slider, pattern buttons, −/+ under a locked slider, bigger touch sensors), checked on 2026-12-18
without VRChat:** installed on the author's avatar (SDK 3.10.6, Modular Avatar 1.16.2, VRCFury); in a VRCFury test copy the 19
panel layers have no dead transition and all their animation bindings resolve; the installed controller is identical to the example
export, which passes the simulator's 257 checks (and 360 more random sessions). **Not tried in VRChat yet.** To look at there: that
pulling the Hz grip left reaches 10 (it is the first grip that *squishes*), and whether the bigger sensors are the right size. The
paragraphs below are about earlier versions.

**Ready-made prefab (unreleased), checked on 2026-11-27 in the Unity editor, SDK 3.10.6 and Modular Avatar 1.16.2:**
added to the SDK's sample Robot Avatar at 0.5×, 1× and 2× size and to a copy of the author's avatar, it lands on the left
hand with the plate facing straight out of the palm and the title upright, and on the author's avatar at the hand-tuned
distance (24 cm toward the fingers, 8 cm out). Dropping it onto an avatar in the Hierarchy (onto the root, onto a child
object, or into the scene first) places it the same way; a duplicated copy stays put. The Modular Avatar build moves it
under the hand without changing its pose, keeps it hidden until *Show panel* (also when it was switched off in the
editor), and resolves all 223 animation bindings; 26 bits of synced memory. Its controller is identical to the example
export the simulator checks. The code blocks of [AI_INSTALL.md](io.github.eduardomv13.coyote-panel/AI_INSTALL.md) were
run as written. **Not tried in VRChat yet.**

**Tested by the author, in VRChat (PC, the author's own avatar, 2026-10-16):** the panel shown in the hand;
grabbing a grip and dragging it changes the value; that value reaches the PC program through OSC (the
slider path: `CoyoteA`/`CoyoteB` = value ÷ 200). The program side has also been tested with a real Coyote 3.0 (see the
main README).

**Reported by the author for 0.2.0 (VRChat, PC, 2026-10-18):** it worked, apart from two problems: the touch buttons
fired from too far away, and only one hand's fingers pressed them (0.2.0 left out the hand that holds the panel on
purpose). The fact that one hand's fingers did press them also shows that an avatar's own fingertip senders are detected
by its own receivers. Those two problems are what 0.2.1 changes, and 0.2.1 itself has not been tried yet.

**The 0.4.0 changes (0 buttons, direct slider, DPS sensors), checked on 2026-11-27 without VRChat:** installed on the
author's avatar with VRCFury 1.1525.0 (SPS3) and SDK 3.10.6, a VRCFury test copy was built and inspected (17 panel layers,
931 transitions none dead, the 18 DPS receivers exactly at their SPS3 sockets' entrances, 184/256 bits of synced memory),
and the controller exported from that Unity project passes the simulator's 187 checks (including the slider reaching any
position in two frames, and the 0 buttons while holding, posing, releasing or grabbing). **Not tried in VRChat yet**;
what other players' avatars do to the sensors in the game is unknown.

**Checked without VRChat (what the 0.3.x versions were verified with):**

- Up to 0.1.0: the controller built by this package was identical to the one built by the original, single-avatar
  builder (0 differences in 14 layers, 40 states, 23 parameters, all transitions, drivers and blend trees), and so are
  the hierarchy, the meshes and the hand placement (with *Hand-bone axes*). That comparison was not repeated for 0.2.0 or
  later, whose controllers are different on purpose (0.2.x: 38 states and 31 parameters; 0.3.x: 70 states and 35).
- An offline simulator ([`Tools~/simulate_controller.py`](io.github.eduardomv13.coyote-panel/Tools~/simulate_controller.py))
  replays the controller **exactly as Unity built it** (the example export was made from the 0.3.x builder, and the
  controller installed on the author's avatar was exported again and is identical to it) and passes
  **137 checks**: the boost (+30 at the end of the bar, never more, back to the old value on release, also from a jump,
  after many grabs, near the ceiling), STOP/Zero while the grip is held (the value stays at 0 until the grip is let go, however it is moved),
  a grip touched for a single frame with a −/+ touch landing right after it, and 40 random sessions of 120 grabs, pulls, poses,
  releases, Zero/STOP presses and touches checked on every frame, the buttons being ignored while the grip is held,
  letting go, posing, the dead zone, touching −/+ and the arrows, frequency limits, zero/stop, the lock, digits
  0…200, the marker on the bar following the boost (0…30) and not the level, `CoyoteA = value/200` after load. A deliberately broken controller (a Mirror transition with no exit time, the
  bug that once stopped the slider from reaching the program) fails 19 of them. It tests the *logic*, with
  VRChat's animator semantics as we understand them; it is not VRChat.
- A VRCFury *Build an Editor Test Copy* (which runs the Modular Avatar/NDMF build) of the author's avatar with 0.3.x
  installed (2026-10-26): the 14 panel layers come through with 70 states and 221 transitions, none of them without both a
  condition and an exit time, 214 animation bindings, none unresolved, 2 PhysBones and 12 contact receivers, and the
  synced parameters are the ones listed above. (Up to 0.2.1 a bare sample rig was checked the same way, and the menu items
  were looked at; that was not repeated for 0.3.x.)
- A fresh, never-touched avatar (the VRChat SDK's "Robot Avatar" sample rig, in a scratch scene that was not saved):
  installed with the default options, left and right hand, flip, roll and scale, then removed, and the placement looked
  at in the editor.
- The tests in this repository (`tests/test_unity_package.py`) check the package metadata, that every asset has a
  `.meta` file, that the layout numbers in the C# and in the texture script agree, and that the simulator passes on the
  example export (`Tools~/ctrl.example.json`).

**0.3.x (the boost slider, the buttons being ignored while the grip is held, the `Latched` state) has been checked offline
and in the Unity editor (the builder ran in the author's Unity, the controller was installed on the avatar, and a test
copy of the avatar was built and inspected), but it has not been tried in VRChat.** What to look at in the game, in this
order:

1. **One number, before anything else.** The cap rests on one assumption about VRChat that no offline test can prove: that
   the operations of a Parameter Driver run in the order they are listed, so an *Add* sees the value a *Copy* wrote just
   before it (every state of the boost chain does *Copy the remembered value into the value*, then *Add the boost*).
   Everything that is known says it does (the SDK's own help text, the Avatar 3.0 emulators), but nobody has seen it in
   the game. So try it with the electrodes off, or with the program's ceiling at a low value: set the level to 50 with the
   buttons, pull the grip all the way, and read `CoyotePad/ValA` over OSC (or look at the plate). It must say **90**,
   never more. If it says more, stop using the panel and open an issue.
2. That the value comes back to the old level when the grip is let go, and what other players see.

**Not tested (so treat all of this as unknown):**

- **Other players** grabbing the panel or touching its buttons, and the lock in the world for other players: who can grab, whether a player who
  joins after the panel was locked sees it in the right place, and what the synced values look like to them. This is
  the point of the "Lock in world" feature and it has not been tried.
- **Which input you use.** The author did not test desktop mode and VR hands/controllers separately, so treat the one you
  use as unconfirmed until you try it.
- Anything in VRChat on **any avatar other than the author's**, **the right hand** in the game, and avatars with **Write
  Defaults off** (the build converts the states, which was checked in the editor, not in the game).
- **What changed in 0.2.1:** the smaller touch sensor (5 mm radius, 1 mm in front of the plate: about 6 mm of reach; that
  suits finger colliders of 6 to 7 mm like the author's, and other avatars may need other numbers), and both of the
  wearer's hands pressing the buttons (including the one that holds the panel, which can set a button off by accident).
- Fingertip senders on **avatars other than the author's**. The author's avatar uses VRChat's automatic finger colliders,
  and the VRChat documentation says every humanoid avatar gets them; that is all this package relies on.
- In the game, separately: **Lock in world** and posing a grip.
- **Quest/Android.** The panel uses PhysBones, a constraint and built-in unlit shaders that were never checked for Quest.
  Upload PC only, or remove the panel from the Quest variant.
- Other **Unity, SDK or Modular Avatar versions**, the two other ways to get the package, and a custom build's
  Standard-shader fallback (when lilToon is not in the project).
- Whether the automatic placement suits your avatar: the numbers were tuned on one, and the automatic placement was only
  looked at on that one and on the SDK's sample robot. Check it in the Scene view and move it if needed.
- How the prefab's gold looks in VRChat worlds (it uses Unity's Standard shader, mostly glowing with its own color).

## How the sliders work

A grip is one PhysBone bone lying along the bar, and VRChat's `_Stretch` parameter says how far that bone is stretched.
VRChat stretches a bone according to the **distance** between its root and your hand, so with a short bone *any* pull
away from rest (forward, up, down, to the other side) would count as "more". To make only the sideways part count, each
bone is **1.5 m long**: its root sits 1.5 m to the left of the bar, and only its tip (with the gold knob) is near the
panel. Over such a long bone the distance is almost only the sideways distance. A forward pull of 10 cm adds about 3
mm (under 2 % of the bar), a pull of 20 cm adds about 13 mm, and on the power sliders a pull toward the root is ignored (Max Squish is 0).
A dead zone at the start of the travel hides what is left (the first boost step needs a stretch of about 7 % of the travel, see below), and the bone is only allowed to rotate 0.3°, which should keep the knob within about 8 mm of the bar.

### The frequency slider

Its grip rests in the middle of the bar, so it uses both directions of the same kind of bone: pulling right **stretches** it
(50 → 200 Hz), pulling left **squishes** it (50 → 10 Hz). VRChat reports each as 0 to 1 of its maximum, which is reached at the
ends of the bar. While the grip is grabbed or posed the frequency follows it every frame; letting go sets 50 again.

### The boost

The grip does not set the value any more; it adds to it. The controller remembers the channel's value when the grip is
grabbed, and the stretch of the grip (the dead zone at the start included) picks a **boost** between 0 and 40, in steps of
2. While the grip is held the value is *remembered value + boost*; letting go puts the remembered value back, so the
slider cannot be used to push the power up for good, and one grab never moves it by more than 40. Going further takes
touches on the − / + buttons, which are one step of 10 each and do nothing while the grip is in somebody's hand. Under a grip
that is only posed (locked) they move the remembered value, so the boost stays on top and the new level stays when the pose is
released. The boost stops where
it would pass 200. "Zero channels" and STOP set the level and the remembered value to 0, and a grip that is held at that
moment is parked in a `Latched` state: it adds nothing, however it is moved (also by someone else who keeps holding it),
until it is let go. (STOP is also latched in the PC program, which ignores everything until it is re-enabled there.) A grip
that is let go again before it got anywhere (a one-frame touch of the knob) goes straight back to idle, so a − / + touch
that lands in that frame counts and the next boost starts from the new level.

An Animator condition can only compare a parameter with a constant, never "value + 40", so the layer cannot compute the
sum itself. It has 21 states (`Boost +0` … `Boost +40`), and each of them has a transition straight to every other one: up
when the stretch is clearly past where that level begins, down when it is clearly below where the next one begins (a small
hysteresis stops it from flickering): the first +2 needs a stretch of about 0.058 and the full +40 one of about 0.951,
out of 1 at the end of the bar. Every state writes *remembered value + its own boost*. Any pull therefore arrives in one
frame (two from the moment of the grab), never past +40.

Side effects you should know about:

- The bone is invisible and **1.5 m long**, so the grip can be grabbed anywhere along a line that runs 1.5 m from the
  resting place of each knob (past the panel's left edge, as seen from the front). Whether grabbing it away from the knob
  moves the knob the way you would expect has not been tried; it is an odd, invisible handle. The length is `PB_ROOT_DISTANCE` in
  `Editor/PanelLayout.cs` (shorter = a shorter line but more leakage from forward pulls; longer = the reverse).
- A pull toward the root and a forward pull never move the knob much, but a big forward pull (30 cm or more) can still
  add a few percent. This is a physical approximation, not a guarantee.
- Letting go of the grip makes the knob spring back by itself (the PhysBone's `Pull`), and the value goes back to what it
  was at the same moment, so the marker on the plate does not wait for the knob.
- A fingertip that is already resting on a − / + button when the grip is let go does not count: it has to leave the button and
  touch it again (the end of the bar is right next to the + button).
- After "Zero channels" or STOP with the grip still held, the marker on the bar goes back to 0 at once, but the knob (the
  physical grip) stays wherever the hand holds it until it is let go.
- The marker on the bar is driven by a **local** parameter (the boost lives on the wearer's client only), so other
  players see the numbers and the knob but their copy of the marker stays at the left end. The numbers (the whole value)
  are synced for everyone as before.

## How the touch buttons work

Each button has two **contact receivers** behind the plate, one for your own fingers and one for other players'.
VRChat gives every humanoid avatar fingertip contact senders (tag `Finger`, from the standard finger colliders in the
Avatar Descriptor), so the buttons need nothing from whoever touches them. A button counts as pressed while a fingertip
overlaps its sensor.

A sphere centered on the plate is either hard to hit (small) or fires from far away (big). So each sensor is a bigger sphere (a
lying capsule for the wide pattern buttons) that sits mostly **behind** the plate: on the plate's surface it is as big as the
printed button, less the radius of a fingertip, and it reaches only **12 mm** in front of it.

- The right numbers depend on the avatar: the sensor looks at the finger *collider*, not at the skin. If buttons fire from too
  far, lower *Touch reach*; if you have to push the finger far into the plate, raise it; *Touch size* is how much of the printed
  button reacts. Both are options of a [custom build](#custom-build-optional) (rebuild after changing them). On the ready-made
  prefab, you can change the *Radius* of the receivers under `Container/Content` instead.
- The receivers are **local only**: they cost nothing in the avatar's performance rank, and it also means that only the
  wearer sees a button sink when it is pressed (everybody sees the number change, because that value is synced).
- A press lasts at least 0.1 s, so contact flicker at the edge of the sphere does not add extra steps.

## Troubleshooting

| Symptom | What to do |
|---|---|
| *Tools > Coyote Panel* is missing | The package did not compile: look for red errors in the console. Check you have the SDK and Modular Avatar at the versions above. |
| "needs a Humanoid rig" / "no hand bone" | Set the avatar's rig to Humanoid and map the hand and lower-arm bones. |
| The panel is in the wrong place or upside down | Ready-made panel: move or rotate the `Coyote Panel` object (W / E), or set the options window and press *Move the panel to the hand*. Custom build: change the options (Hand, distances, Roll, Flip facing, or *Hand-bone axes*), rebuild, and check in the Scene view. |
| The dragged-in panel did not jump to the hand | Right-click it > **Coyote Panel > Move panel to the hand**. The avatar needs a Humanoid rig; the panel must be inside the avatar. |
| In the game the panel is not where it was in Unity | Keep the Bone Proxy on *keep position and rotation*, move only the `Coyote Panel` object (not the parts inside it), and place it with the avatar in its normal rest pose. |
| Something is off and you do not know what | **Tools > Coyote Panel > Check selected avatar** lists the problems it can detect. |
| A touch button does nothing | The finger needs a contact sender with the tag `Finger`. VRChat adds them to humanoid avatars unless the avatar defines its own, so check that your avatar and the other player's are humanoid. If you have to push the finger far into the plate, raise the touch reach (see [how the touch buttons work](#how-the-touch-buttons-work)). Other players' fingers are also subject to VRChat's own safety/interaction settings (theirs and yours) |
| A touch button fires from too far away, or by itself | Make the sensors smaller (see [how the touch buttons work](#how-the-touch-buttons-work); the default reach, 12 mm, suits finger colliders of 6 to 7 mm). If it is the hand that holds the panel that sets it off, use a custom build with *Ignore the holding hand*. Props or other avatars' hands near the panel can also trigger it; move the panel |
| A custom-built panel is always visible in the game | You left the preview on. Turn off `Coyote Panel/Container/Content` (the options window has a button) and upload again. |
| In the game the panel moves but nothing reaches the program | OSC enabled? **Options > OSC > Reset Config**, then select the avatar again. Is the program running and showing "OSC: receiving"? See [docs/AVATAR_SETUP.md](../docs/AVATAR_SETUP.md). |
| `CoyoteA`/`CoyoteB` jump back to 0 or flicker | Something else also writes them (for example a radial puppet). Remove it: the panel owns those two parameters. |
| The slider only adds 40 and then goes back | That is on purpose: the slider is a boost of up to +40 on top of the level set with the −/+ buttons, and letting go gives the old level back. |
| The −/+ buttons do nothing | If someone (or you) is holding that channel's grip, the buttons are ignored until it is let go. (A grip that is only *posed* does not block them.) |
| A pattern button lights up but the program does not change | The program is older than the pattern buttons, or its *Pattern parameter* (Extras > VRChat OSC) has another name. Also do **Options > OSC > Reset Config** in VRChat once after uploading. |
| "Parameter memory exceeded" on upload | The panel adds 42 bits. Free some elsewhere, or remove the panel. |
| The Coyote submenu is not in the radial menu | The root menu is probably full (8 controls). Move the `Coyote` submenu (Install Target on its Menu Installer). |
| The digits look blurry | The two textures were re-imported with other settings. In the Project window select the package's `Textures/*.png`: Mip Maps off, Wrap Mode Clamp, Compression None. |

## For developers

- Code: [`Editor/`](io.github.eduardomv13.coyote-panel/Editor). Public entry points: `CoyotePanelPrefab`
  (`AddToAvatar`, `PlaceAtHand`, `Check`) for the ready-made panel and `CoyotePanelInstaller.Install(avatar, options)` for a
  custom build. `HandFrame` finds the hand directions; `PanelAssets` builds the meshes and materials; `PanelController`
  builds the animator controller; `PanelLayout` holds every number.
- The shipped prefab (`Prefab/`) is generated from the same code: after changing anything the panel is made of, run
  `CoyotePanel.Editor.CoyotePanelPrefabBuilder.Rebuild()` in Unity with the package in a writable folder (files keep their
  GUIDs, so avatars that use it keep working). The tests fail if the shipped controller and the example export disagree.
- **Tools > Coyote Panel > Developer > Export FX controller JSON...** dumps the controller of the selected avatar's panel;
  `python Tools~/simulate_controller.py ctrl.json` replays it.
- The plate and digit textures are drawn by [`Tools~/make_textures.py`](io.github.eduardomv13.coyote-panel/Tools~/make_textures.py)
  (needs Pillow; `--font` picks the font). If you change a layout number in `PanelLayout.cs`, change it there too: the
  repository's tests fail if the two disagree. The shipped PNGs were drawn with Arial Bold; any bold font gives the same
  layout, so if you prefer an open font (for example Inter Bold, SIL OFL), regenerate them.
- Run `python -m unittest` in the repository root.

## License

[MIT](../LICENSE), like the rest of this repository.
