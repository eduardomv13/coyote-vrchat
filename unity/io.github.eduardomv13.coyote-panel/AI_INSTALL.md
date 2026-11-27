# For AI assistants: put the Coyote panel on a VRChat avatar

You are helping a user add the **DG-LAB Coyote panel** (this Unity package) to their VRChat avatar. Follow the steps in
order. The guide for people is [unity/README.md](https://github.com/eduardomv13/coyote-vrchat/blob/main/unity/README.md).

Every C# block below is a complete **method body** (C# 6, fully qualified names), to be run inside the open Unity editor,
for example with the `execute_code` tool of an MCP bridge such as MCP for Unity. Replace `AVATAR NAME`.

## Ground rules

- **Never upload or publish the avatar.** The user does *Build & Publish* themselves.
- Ask before **downloading** anything and before **saving** the scene. Work only on the avatar the user names.
- Do not enter Play Mode. Do not change anything else on the avatar (menus, animators, parameters, other objects).
- One panel per avatar. Do not edit files inside the package, and do not edit `.unity` or `.prefab` files as text.
- Before you finish, tell the user the
  [safety notes](https://github.com/eduardomv13/coyote-vrchat/blob/main/unity/README.md#safety-read-this-first):
  anyone who can grab or touch the panel can change the intensity felt by whoever wears the electrodes. Adults and
  informed consent only; first tests with the electrodes off the body and a low ceiling in the PC program. Never help to
  weaken the program's safety limits.

## 1. Check the project

- Unity **2022.3**, the VRChat Avatars SDK (`Packages/com.vrchat.avatars`, 3.10.2 or newer) and Modular Avatar
  (`Packages/nadena.dev.modular-avatar`, 1.16.2 or newer), both installed with the VRChat Creator Companion or ALCOM.
- The avatar needs a **Humanoid** rig.
- This package: `Packages/io.github.eduardomv13.coyote-panel/package.json`. If it is missing, ask the user, then download
  `https://github.com/eduardomv13/coyote-vrchat/archive/refs/heads/main.zip` and copy the folder
  `unity/io.github.eduardomv13.coyote-panel` out of it into the project's `Packages` folder.
- Wait until Unity has compiled. The console must show no compile errors.

## 2. Pick the avatar

```csharp
var sb = new System.Text.StringBuilder();
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d))
        sb.AppendLine("'" + d.gameObject.name + "' scene=" + d.gameObject.scene.name + " active=" + d.gameObject.activeInHierarchy
            + " coyotePanels=" + CoyotePanel.Editor.CoyotePanelInstaller.FindPanels(d.gameObject).Count);
return sb.ToString();
```

If there is more than one avatar, ask which one. If it already has a panel, ask whether to keep it (go to step 4) or
replace it (remove it with *Tools > Coyote Panel > Remove from selected avatar*).

## 3. Add the panel

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
CoyotePanel.Editor.CoyotePanelPrefab.AddToAvatar(avatar);
return CoyotePanel.Editor.CoyotePanelPrefab.Check(avatar);
```

This adds the ready-made prefab as a child of the avatar and moves it to the **left** hand, sized to the avatar's
forearm, with the plate facing out of the palm. The report must end with `Problems: 0`.

## 4. Look at it

Render it from the wearer's side and **look at the image** (it is written to the temp folder):

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
var content = CoyotePanel.Editor.CoyotePanelInstaller.FindPanel(avatar).Find("Container/Content");
var frame = CoyotePanel.Editor.HandFrame.Compute(avatar.GetComponent<UnityEngine.Animator>(), new CoyotePanel.Editor.CoyotePanelOptions());
var go = new UnityEngine.GameObject("CoyoteShotCamera");
go.hideFlags = UnityEngine.HideFlags.HideAndDontSave;
var cam = go.AddComponent<UnityEngine.Camera>();
cam.enabled = false; cam.fieldOfView = 40f; cam.nearClipPlane = 0.01f;
cam.clearFlags = UnityEngine.CameraClearFlags.SolidColor; cam.backgroundColor = UnityEngine.Color.gray;
var viewFrom = frame.palm;   // the wearer's side. For clipping, also look with avatar.transform.forward and .up
float size = content.lossyScale.y;
cam.transform.position = content.position + viewFrom * (1.3f * size);
cam.transform.rotation = UnityEngine.Quaternion.LookRotation(content.position - cam.transform.position, frame.up);
var rt = new UnityEngine.RenderTexture(1200, 800, 24);
cam.targetTexture = rt; cam.Render();
UnityEngine.RenderTexture.active = rt;
var tex = new UnityEngine.Texture2D(1200, 800, UnityEngine.TextureFormat.RGB24, false);
tex.ReadPixels(new UnityEngine.Rect(0, 0, 1200, 800), 0, 0); tex.Apply();
UnityEngine.RenderTexture.active = null; cam.targetTexture = null;
var file = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "coyote_panel.png");
System.IO.File.WriteAllBytes(file, UnityEngine.ImageConversion.EncodeToPNG(tex));
UnityEngine.Object.DestroyImmediate(tex); rt.Release(); UnityEngine.Object.DestroyImmediate(rt); UnityEngine.Object.DestroyImmediate(go);
return file;
```

Good: the panel is near the hand, its front (the printed plate) faces you, the title is upright, and it does not cut
into the arm, a sleeve or the body. In the T-pose the plate faces the same way as the palm, usually down. (If the panel
is switched off in the scene, switch `Container/Content` on to render it; it still starts hidden in the game.)

## 5. Adjust

Move it again with other settings:

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
var o = new CoyotePanel.Editor.CoyotePanelOptions();
o.hand = CoyotePanel.Editor.PanelHand.Left;   // or PanelHand.Right
o.alongMeters = 0.24f;   // from the wrist toward the fingers (scaled to the avatar)
o.outMeters = 0.08f;     // out of the palm: raise it for wide sleeves
o.rollDegrees = 0f;      // turns the panel about its viewing axis
o.scale = 1f;            // size (1 = proportional to the avatar)
o.flipFacing = false;    // true: on the back of the hand
var panel = CoyotePanel.Editor.CoyotePanelInstaller.FindPanel(avatar).gameObject;
return CoyotePanel.Editor.CoyotePanelPrefab.PlaceAtHand(panel, o) + "\n" + CoyotePanel.Editor.CoyotePanelPrefab.Check(avatar);
```

Small moves (world meters, along the hand's directions):

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
var panel = CoyotePanel.Editor.CoyotePanelInstaller.FindPanel(avatar);
var frame = CoyotePanel.Editor.HandFrame.Compute(avatar.GetComponent<UnityEngine.Animator>(), new CoyotePanel.Editor.CoyotePanelOptions());
UnityEditor.Undo.RecordObject(panel, "Nudge Coyote panel");
panel.position += frame.palm * 0.02f + frame.along * 0f + frame.up * 0f;   // out of the palm, toward the fingers, toward the thumb
UnityEditor.PrefabUtility.RecordPrefabInstancePropertyModifications(panel);
UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(avatar.scene);
return "moved to " + panel.position.ToString("F3");
```

Move, rotate or scale **only the root object `Coyote Panel`**, never `Container`, `Content` or anything inside them.
The avatar's pose in the editor must be its normal rest pose (usually a T-pose) while you place it. Render again after
every change, then show the user the picture and ask whether the position suits them.

## 6. Optional: DPS sensors

Only if the user asks for the *DPS penetration* feature. It needs VRCFury SPS sockets on the avatar (SPS3: VRCFury
1.15xx or newer and VRChat SDK 3.10.6 or newer).

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
return CoyotePanel.Editor.DpsSensors.Install(avatar);
```

## 7. Optional: check the build

Runs the Modular Avatar build on a temporary copy, then deletes the copy:

```csharp
UnityEngine.GameObject avatar = null;
foreach (var d in UnityEngine.Resources.FindObjectsOfTypeAll<VRC.SDK3.Avatars.Components.VRCAvatarDescriptor>())
    if (!UnityEditor.EditorUtility.IsPersistent(d) && d.gameObject.name == "AVATAR NAME") avatar = d.gameObject;
var panel = CoyotePanel.Editor.CoyotePanelInstaller.FindPanel(avatar);
var proxy = panel.GetComponentInChildren<nadena.dev.modular_avatar.core.ModularAvatarBoneProxy>(true);
var bone = proxy.boneReference;
var panelName = proxy.gameObject.name;
var copy = nadena.dev.ndmf.AvatarProcessor.ManualProcessAvatar(avatar);
var hand = copy.GetComponent<UnityEngine.Animator>().GetBoneTransform(bone);
var result = "built; panel attached to the hand: " + (hand.Find(panelName) != null);
UnityEngine.Object.DestroyImmediate(copy);
return result;
```

Check the console for errors. The build leaves generated files in `Assets/ZZZ_GeneratedAssets`; tell the user they can
be deleted.

## 8. Finish

- Ask whether to save the scene.
- Tell the user: *Build & Publish* the avatar; on the PC start [coyote-vrchat](https://github.com/eduardomv13/coyote-vrchat)
  and connect the Coyote; in VRChat turn on **Options > OSC > Enabled**, and after the first upload with these parameters
  use **Options > OSC > Reset Config**; in game open the radial menu > **Coyote > Show panel**.
- Report: the avatar, the hand, the size, the last `Check` output, and what you did **not** verify (nothing is tested in
  VRChat until the user tries it).

## If you cannot run code in the editor

Do not edit scene files. Ask the user to right-click their avatar in the Hierarchy and choose
**Coyote Panel > Add panel to this avatar** (or drag `Coyote Panel` from the package's `Prefab` folder onto the avatar),
then to adjust the `Coyote Panel` object with Move (W), Rotate (E) and Scale (R), and to send you a screenshot. For the
right hand: *Tools > Coyote Panel > Options window...*, set *Hand* to Right, then *Move the panel to the hand*.

## Troubleshooting

| Problem | What to do |
|---|---|
| `CoyotePanel` is unknown to the compiler | The package did not compile: look at the console. Usually the SDK or Modular Avatar is missing or older than listed above. |
| "needs a Humanoid rig" / no hand bone | Model import settings > Rig > Humanoid, with the lower arm and hand mapped. |
| The plate faces the wrong way or is turned | Rigs without finger bones assume a T-pose with the palms down. Use `o.flipFacing`, `o.rollDegrees`, or `o.frameMode = CoyotePanel.Editor.FrameMode.BoneAxes` with `o.palmAxis` and `o.fingersAxis` (the hand bone's local axes). |
| Check says there are two panels | Keep one: they would both write `CoyoteA`/`CoyoteB`. |
| Touch buttons too sensitive or too hard to press in game | Change the *radius* of the 16 contact receivers under `Container/Content` (prefab overrides), or use *Custom build* in the options window with other *Touch radius* / *Touch height* values. |
