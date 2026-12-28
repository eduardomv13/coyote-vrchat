// Builds (or rebuilds) a custom "Coyote Panel" child object on a VRChat avatar. (The ready-made prefab, which can simply
// be dragged onto an avatar, is built from the same pieces by CoyotePanelPrefabBuilder.)
//
// 100% non-destructive: the install only adds ONE child object of the avatar root, carrying Modular Avatar components
// (Merge Animator, Parameters, Menu Installer, Bone Proxy, Object Toggle). Nothing of the avatar itself is edited.
// Re-running it deletes the previous panel (custom or prefab) and rebuilds everything from scratch.
//
// OSC contract with the PC program (coyote-vrchat):
//   CoyoteA / CoyoteB : float 0-1 (= panel value / 200)    CoyoteFreq : int Hz (1-200, default 50)    CoyoteStop : bool
//   CoyoteZeroA / CoyoteZeroB : bool, true = that channel to 0 right now (the A / B letter buttons, "ZERO")
//   CoyotePattern : int, 1 = constant (default), 2 = breathing, 3 = staccato; 0 is ignored
using System.Collections.Generic;
using nadena.dev.modular_avatar.core;
using UnityEditor;
using UnityEngine;
using VRC.Dynamics;
using VRC.SDK3.Avatars.Components;
using VRC.SDK3.Dynamics.Constraint.Components;
using VRC.SDK3.Dynamics.Contact.Components;
using VRC.SDK3.Dynamics.PhysBone.Components;
using static CoyotePanel.Editor.Names;
using static CoyotePanel.Editor.PanelLayout;

namespace CoyotePanel.Editor
{
    public static class CoyotePanelInstaller
    {
        /// <summary>The avatar root (the object with the VRC Avatar Descriptor) that contains <paramref name="selected"/>, or null.</summary>
        public static GameObject FindAvatarRoot(GameObject selected)
        {
            if (selected == null) return null;
            var d = selected.GetComponentInParent<VRCAvatarDescriptor>(true);
            return d != null ? d.gameObject : null;
        }

        /// <summary>The avatar's panel: its "Coyote Panel" child, else a ready-made prefab placed anywhere under it.</summary>
        public static Transform FindPanel(GameObject avatar)
        {
            var all = FindPanels(avatar);
            return all.Count > 0 ? all[0].transform : null;
        }

        /// <summary>Every Coyote panel of the avatar (more than one is a mistake: they would all write CoyoteA/B).</summary>
        public static List<GameObject> FindPanels(GameObject avatar)
        {
            var found = new List<GameObject>();
            if (avatar == null) return found;
            var child = avatar.transform.Find(RootName);
            if (child != null) found.Add(child.gameObject);
            foreach (var t in avatar.GetComponentsInChildren<Transform>(true))
                if (t != child && CoyotePanelPrefab.IsPrefabPanel(t.gameObject)) found.Add(t.gameObject);
            return found;
        }

        /// <summary>Why the avatar cannot get the panel, or null if it can.</summary>
        public static string Validate(GameObject avatar, CoyotePanelOptions o)
        {
            if (avatar == null) return "Select an avatar (the object that has the VRC Avatar Descriptor) in the Hierarchy.";
            if (EditorUtility.IsPersistent(avatar)) return "Pick the avatar in the scene, not the prefab asset in the Project window.";
            var anim = avatar.GetComponent<Animator>();
            if (anim == null || anim.avatar == null || !anim.avatar.isHuman) return "The avatar needs a Humanoid rig (Animator with a Humanoid Avatar).";
            if (anim.GetBoneTransform(HandFrame.HandBone(o.hand)) == null) return "The humanoid rig has no " + o.hand + " hand bone.";
            return null;
        }

        /// <summary>Folder where this avatar's generated meshes/materials/controller live.</summary>
        public static string OutputDirFor(GameObject avatar, CoyotePanelOptions o)
        {
            var safe = new System.Text.StringBuilder();
            foreach (char ch in avatar.name) safe.Append(char.IsLetterOrDigit(ch) || ch == '-' || ch == '_' ? ch : '_');
            return o.outputFolder.TrimEnd('/') + "/" + (safe.Length > 0 ? safe.ToString() : "Avatar");
        }

        internal static void EnsureFolder(string path)
        {
            var parts = path.Split('/');
            string cur = parts[0];
            for (int i = 1; i < parts.Length; i++)
            {
                string next = cur + "/" + parts[i];
                if (!AssetDatabase.IsValidFolder(next)) AssetDatabase.CreateFolder(cur, parts[i]);
                cur = next;
            }
        }

        static void RemovePanels(GameObject avatar)
        {
            foreach (var panel in FindPanels(avatar))
                if (panel != null) Undo.DestroyObjectImmediate(panel);   // null: it was inside another one already removed
        }

        public static void Remove(GameObject avatar, CoyotePanelOptions o, bool deleteGeneratedAssets)
        {
            RemovePanels(avatar);
            if (deleteGeneratedAssets)
            {
                var dir = OutputDirFor(avatar, o);
                if (AssetDatabase.IsValidFolder(dir)) AssetDatabase.DeleteAsset(dir);
            }
            UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(avatar.scene);
        }

        public static string Install(GameObject avatar, CoyotePanelOptions o)
        {
            o.Sanitized();
            var problem = Validate(avatar, o);
            if (problem != null) throw new System.Exception("[CoyotePanel] " + problem);

            // Work out what can fail on a bad configuration BEFORE touching the avatar.
            var frame = HandFrame.Compute(avatar.GetComponent<Animator>(), o);

            AssetDatabase.Refresh();
            RemovePanels(avatar);      // also a ready-made prefab: there must be only one panel
            try
            {
                return Build(avatar, o, frame);
            }
            catch
            {
                // do not leave a half-built panel on the avatar
                RemovePanels(avatar);
                throw;
            }
        }

        static string Build(GameObject avatar, CoyotePanelOptions o, HandFrame frame)
        {
            string dir = OutputDirFor(avatar, o);
            EnsureFolder(dir);

            // ------------------------------------------------ assets
            var assets = new PanelAssets(dir);
            assets.BuildAll();

            // ------------------------------------------------ hierarchy
            var panel = new GameObject(RootName);
            Undo.RegisterCreatedObjectUndo(panel, "Coyote Panel");
            panel.transform.SetParent(avatar.transform, false);
            panel.transform.localPosition = Vector3.zero;
            panel.transform.localRotation = Quaternion.identity;

            // A target attached to the hand bone + a container that follows it through ONE VRCParentConstraint.
            // "Lock in world" turns on FreezeToWorld: the container stays at its last world pose.
            var hand = frame.hand;

            var handTarget = Child(panel, "HandTarget");
            handTarget.transform.SetPositionAndRotation(hand.position, hand.rotation);
            var bp = handTarget.AddComponent<ModularAvatarBoneProxy>();
            bp.boneReference = HandFrame.HandBone(o.hand);
            bp.attachmentMode = BoneProxyAttachmentMode.AsChildAtRoot;

            var container = AddContainer(panel, handTarget.transform);
            var content = Child(container, "Content");
            frame.Place(content.transform, o, avatar.transform.lossyScale.y);
            content.SetActive(false); // default: panel hidden (the "Show panel" toggle turns it on)
            FillContent(content, assets, o);

            // ------------------------------------------------ animator FX
            var ctrl = PanelController.Build(dir + "/CoyotePanel_FX.controller");

            // ------------------------------------------------ Modular Avatar
            var toggle = AddAvatarComponents(panel, ctrl);
            var tobj = new ToggledObject();
            tobj.Object = new AvatarObjectReference();
            tobj.Object.referencePath = RelPath(avatar.transform, content.transform);
            tobj.Active = true;
            toggle.Objects.Add(tobj);

            AssetDatabase.SaveAssets();
            UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(avatar.scene);
            o.Save();
            return "installed on '" + avatar.name + "' | " + frame.note + " | assets in " + dir + " | controller=" + AssetDatabase.GetAssetPath(ctrl);
        }

        // ================================================================ pieces shared with the ready-made prefab
        // (CoyotePanelPrefabBuilder builds the shipped prefab out of the very same parts)

        /// <summary>The object that holds the panel. It follows <paramref name="handTarget"/> through ONE VRCParentConstraint;
        /// "Lock in world" turns on FreezeToWorld, and the container then stays at its last world pose.</summary>
        internal static GameObject AddContainer(GameObject panel, Transform handTarget)
        {
            var container = Child(panel, "Container");
            container.transform.SetPositionAndRotation(handTarget.position, handTarget.rotation);
            var pc = container.AddComponent<VRCParentConstraint>();
            pc.TargetTransform = container.transform;
            pc.Sources.Add(new VRCConstraintSource(handTarget, 1f, Vector3.zero, Vector3.zero));
            pc.IsActive = true;            // always on; FreezeToWorld does the locking
            pc.FreezeToWorld = false;      // default: follows the hand
            pc.GlobalWeight = 1f;
            pc.SolveInLocalSpace = false;
            pc.Locked = true;
            return container;
        }

        /// <summary>Everything seen and touched: the plate, the digits and markers, the grips and the touch buttons.</summary>
        internal static void FillContent(GameObject content, PanelAssets assets, CoyotePanelOptions o)
        {
            var st = Child(content, "Static3D");
            var sr = st.AddComponent<SkinnedMeshRenderer>();
            sr.sharedMesh = assets.statics;
            sr.sharedMaterials = new[] { assets.matBody, assets.matGold, assets.matPlate };
            sr.localBounds = assets.statics.bounds;
            sr.updateWhenOffscreen = false;
            NoShadows(sr);

            // boost marker (animated by CoyotePad/BoostA_f|BoostB_f, 0..BOOST_MAX) - NOT grabbable
            Mesh2(content, "A_Handle", assets.cube, assets.matNeedle, new Vector3(BAR_X0, ROW_A, Z_NEEDLE), new Vector3(NEEDLE_W, NEEDLE_H, NEEDLE_D));
            Mesh2(content, "B_Handle", assets.cube, assets.matNeedle, new Vector3(BAR_X0, ROW_B, Z_NEEDLE), new Vector3(NEEDLE_W, NEEDLE_H, NEEDLE_D));
            // the marker of the frequency bar (animated by CoyotePad/Freq_f, FREQ_MIN..FREQ_MAX)
            Mesh2(content, "F_Handle", assets.cube, assets.matNeedle, new Vector3(FREQ_REST_X, ROW_F, Z_NEEDLE), new Vector3(NEEDLE_W, NEEDLE_H, NEEDLE_D));
            for (int i = 0; i < 3; i++)
            {
                Mesh2(content, "A_Digit_" + "HTO"[i], assets.quad, assets.matDigit, new Vector3(DIG_X[i], ROW_A, Z_FACE), new Vector3(CELL_W, CELL_H, 1f));
                Mesh2(content, "B_Digit_" + "HTO"[i], assets.quad, assets.matDigit, new Vector3(DIG_X[i], ROW_B, Z_FACE), new Vector3(CELL_W, CELL_H, 1f));
                Mesh2(content, "F_Digit_" + "HTO"[i], assets.quad, assets.matDigit, new Vector3(DIG_X[i], ROW_F, Z_FACE), new Vector3(CELL_W, CELL_H, 1f));
            }

            // the bright frame around the pattern in use (moved by the CoyotePad_PatternLamp layer)
            Mesh2(content, "P_Lamp", assets.frame, assets.matNeedle, new Vector3(PAT_X[0], ROW_P, Z_LAMP), Vector3.one);

            // PhysBone grips: stretch when grabbed (one long bone per grip, see the note in PanelLayout.cs)
            AddGrip(content, "A_Grip", ROW_A, BAR_X0 + PB_REST, PB_MAX_STRETCH, 0f, PFX_A, assets.cube, assets.matGold);
            AddGrip(content, "B_Grip", ROW_B, BAR_X0 + PB_REST, PB_MAX_STRETCH, 0f, PFX_B, assets.cube, assets.matGold);
            AddGrip(content, "F_Grip", ROW_F, FREQ_REST_X, PB_FREQ_STRETCH, PB_FREQ_SQUISH, PFX_F, assets.cube, assets.matGold);
            // Touch buttons: contact receivers fed by the avatars' fingertips. Every finger counts: the wearer's (both hands)
            // and other players'. With o.excludeHoldingHand the wearer's holding hand is left out.
            string selfTag = !o.excludeHoldingHand ? "Finger" : (o.hand == PanelHand.Left ? "FingerR" : "FingerL");
            var pad = new Vector2(PAD_R, PAD_R); var zero = new Vector2(ZERO_R, ZERO_R);
            AddTouch(content, "A_Minus", MINUS_X, ROW_A, pad, TB_AMINUS, selfTag, o);
            AddTouch(content, "A_Plus", PLUS_X, ROW_A, pad, TB_APLUS, selfTag, o);
            AddTouch(content, "B_Minus", MINUS_X, ROW_B, pad, TB_BMINUS, selfTag, o);
            AddTouch(content, "B_Plus", PLUS_X, ROW_B, pad, TB_BPLUS, selfTag, o);
            AddTouch(content, "A_Zero", ZERO_X, ROW_A, zero, TB_AZERO, selfTag, o);
            AddTouch(content, "B_Zero", ZERO_X, ROW_B, zero, TB_BZERO, selfTag, o);
            var names = new[] { "P_Constant", "P_Breathing", "P_Staccato" };
            for (int i = 0; i < names.Length; i++)
                AddTouch(content, names[i], PAT_X[i], ROW_P, new Vector2(PAT_W / 2f, PAT_H / 2f), PatternButtons[i], selfTag, o);
        }

        /// <summary>The Modular Avatar side: the FX controller, the parameters and the "Coyote" menu. Returns the (still
        /// empty) object toggle of the "Show panel" menu item; the caller tells it what to switch.</summary>
        internal static ModularAvatarObjectToggle AddAvatarComponents(GameObject panel, UnityEditor.Animations.AnimatorController ctrl)
        {
            var ma = panel.AddComponent<ModularAvatarMergeAnimator>();
            ma.animator = ctrl;
            ma.layerType = VRCAvatarDescriptor.AnimLayerType.FX;
            ma.deleteAttachedAnimator = false;
            ma.pathMode = MergeAnimatorPathMode.Relative;
            ma.matchAvatarWriteDefaults = true;

            var mp = panel.AddComponent<ModularAvatarParameters>();
            mp.parameters = new List<ParameterConfig>
            {
                // OSC contract with the PC program: local only (OSC is local to your own client), never saved
                Par(P_A, ParameterSyncType.Float, true, 0f),
                Par(P_B, ParameterSyncType.Float, true, 0f),
                Par(P_FREQ, ParameterSyncType.Int, false, 50f),
                Par(P_PATTERN, ParameterSyncType.Int, false, PATTERN_CONSTANT),
                Par(P_STOP, ParameterSyncType.Bool, true, 0f),
                Par(P_ZEROA, ParameterSyncType.Bool, true, 0f),
                Par(P_ZEROB, ParameterSyncType.Bool, true, 0f),
                // numbers shown on the plate (everyone sees them)
                Par(P_VALA, ParameterSyncType.Int, false, 0f),
                Par(P_VALB, ParameterSyncType.Int, false, 0f),
                // panel state (everyone sees it)
                Par(P_SHOW, ParameterSyncType.Bool, false, 0f),
                Par(P_ANCHOR, ParameterSyncType.Bool, false, 0f),
                // local only
                Par(P_ZERO, ParameterSyncType.Bool, true, 0f),
                // size of the panel: everyone sees it, and it is the one setting VRChat remembers (it moves no power)
                Par(P_SIZE, ParameterSyncType.Float, false, SIZE_DEFAULT, true),
            };

            // menu: a "Coyote" submenu in the root menu
            var menu = Child(panel, "Coyote");
            menu.AddComponent<ModularAvatarMenuInstaller>();
            var sub = menu.AddComponent<ModularAvatarMenuItem>();
            sub.PortableControl.Type = PortableControlType.SubMenu;
            sub.MenuSource = SubmenuSource.Children;

            var show = Child(menu, "Show panel");
            var showItem = show.AddComponent<ModularAvatarMenuItem>();
            showItem.PortableControl.Type = PortableControlType.Toggle;
            showItem.PortableControl.Parameter = P_SHOW;
            showItem.PortableControl.Value = 1f;
            showItem.isSynced = true; showItem.isSaved = false; showItem.isDefault = false;
            var toggle = show.AddComponent<ModularAvatarObjectToggle>();

            MenuRadial(menu, "Size", P_SIZE);
            MenuToggle(menu, "Lock in world", P_ANCHOR, true);
            MenuButton(menu, "Zero channels", P_ZERO);
            MenuButton(menu, "STOP", P_STOP);
            return toggle;
        }

        // ================================================================ scene helpers
        static void MenuToggle(GameObject menu, string name, string param, bool synced)
        {
            var g = Child(menu, name);
            var it = g.AddComponent<ModularAvatarMenuItem>();
            it.PortableControl.Type = PortableControlType.Toggle;
            it.PortableControl.Parameter = param;
            it.PortableControl.Value = 1f;
            it.isSynced = synced; it.isSaved = false; it.isDefault = false;
        }

        static void MenuRadial(GameObject menu, string name, string param)
        {
            var g = Child(menu, name);
            var it = g.AddComponent<ModularAvatarMenuItem>();
            it.PortableControl.Type = PortableControlType.RadialPuppet;
            it.PortableControl.Parameter = "";                       // nothing is switched while the radial is open
            it.PortableControl.SubParameters = System.Collections.Immutable.ImmutableList.Create(param);
            it.isSynced = true; it.isSaved = true; it.isDefault = false;
        }

        static void MenuButton(GameObject menu, string name, string param)
        {
            var g = Child(menu, name);
            var it = g.AddComponent<ModularAvatarMenuItem>();
            it.PortableControl.Type = PortableControlType.Button;
            it.PortableControl.Parameter = param;
            it.PortableControl.Value = 1f;
            it.isSynced = false; it.isSaved = false; it.isDefault = false;
        }

        internal static GameObject Child(GameObject parent, string name)
        {
            var g = new GameObject(name);
            g.transform.SetParent(parent.transform, false);
            return g;
        }

        static string RelPath(Transform root, Transform t)
        {
            var s = t.name;
            while (t.parent != null && t.parent != root) { t = t.parent; s = t.name + "/" + s; }
            return s;
        }

        static void NoShadows(Renderer r)
        {
            r.shadowCastingMode = UnityEngine.Rendering.ShadowCastingMode.Off;
            r.receiveShadows = false;
            r.lightProbeUsage = UnityEngine.Rendering.LightProbeUsage.Off;
            r.reflectionProbeUsage = UnityEngine.Rendering.ReflectionProbeUsage.Off;
            r.motionVectorGenerationMode = MotionVectorGenerationMode.ForceNoMotion;
        }

        static GameObject Mesh2(GameObject parent, string name, Mesh mesh, Material mat, Vector3 pos, Vector3 scale)
        {
            var g = Child(parent, name);
            g.transform.localPosition = pos;
            g.transform.localScale = scale;
            g.AddComponent<MeshFilter>().sharedMesh = mesh;
            var r = g.AddComponent<MeshRenderer>();
            r.sharedMaterial = mat;
            NoShadows(r);
            return g;
        }

        // A slider grip: one long PhysBone bone lying along the bar. Its root is PB_ROOT_DISTANCE to the left of where its tip
        // (carrying the knob) rests; grabbing and pulling toward the right stretches it (_Stretch 0-1), pulling toward the left
        // squishes it (_Squish 0-1; the power sliders rest at the left end and have no squish). Because the bone is long, only
        // the SIDEWAYS part of a pull counts (see PanelLayout.cs).
        static void AddGrip(GameObject parent, string name, float row, float restX, float maxStretch, float maxSquish, string prefix,
                            Mesh knobMesh, Material knobMat)
        {
            var root = Child(parent, name);
            root.transform.localPosition = new Vector3(restX - PB_ROOT_DISTANCE, row, Z_PB);
            var tip = Child(root, "Tip");
            tip.transform.localPosition = new Vector3(PB_ROOT_DISTANCE, 0f, 0f);
            Mesh2(tip, "Knob", knobMesh, knobMat, Vector3.zero, new Vector3(KNOB_W, KNOB_H, KNOB_D));
            var pb = root.AddComponent<VRCPhysBone>();
            pb.rootTransform = root.transform;
            pb.integrationType = VRCPhysBoneBase.IntegrationType.Simplified;
            pb.pull = PB_PULL;
            pb.spring = 0f;
            pb.gravity = 0f;
            pb.gravityFalloff = 0f;
            pb.immobileType = VRCPhysBoneBase.ImmobileType.AllMotion;
            pb.immobile = 1f;
            pb.allowCollision = VRCPhysBoneBase.AdvancedBool.False;
            pb.radius = PB_GRIP_RADIUS;
            pb.limitType = VRCPhysBoneBase.LimitType.Angle;   // (almost) no rotation: the knob only slides along the bar axis
            pb.maxAngleX = PB_ANGLE_LIMIT;
            pb.allowGrabbing = VRCPhysBoneBase.AdvancedBool.True;
            var gf = pb.grabFilter; gf.allowSelf = true; gf.allowOthers = true; pb.grabFilter = gf;
            // poseable grips: grab, then pull the trigger/click to LOCK the grip where it is (VRChat "Pose")
            pb.allowPosing = VRCPhysBoneBase.AdvancedBool.True;
            var pf = pb.poseFilter; pf.allowSelf = true; pf.allowOthers = true; pb.poseFilter = pf;
            pb.grabMovement = 1f;
            pb.snapToHand = false;
            pb.maxStretch = maxStretch;
            pb.maxSquish = maxSquish;         // 0: a pull toward the root changes nothing
            pb.stretchMotion = 0f;
            pb.isAnimated = false;
            pb.resetWhenDisabled = true;     // hiding/showing the panel resets the simulation
            pb.parameter = prefix;
        }

        // A touch button: two contact receivers on the same spot, both local only (they cost nothing in the avatar's
        // performance rank) and both "Constant" (the bool is on while a fingertip is inside). `half` is half the width and
        // height of the printed button; the sensor is a sphere, or a lying capsule for a wide button, that crosses the plate
        // at the button's edge and reaches o.touchReach in front of it (see TOUCH_FILL in PanelLayout.cs).
        //   Self   : the wearer's own fingers (tag "Finger" = both hands; the holding hand's side is left out when asked to)
        //   Others : any finger ("Finger") of another player
        // They are two receivers, not one, only so that the wearer's tag set can differ from the others'.
        static void AddTouch(GameObject parent, string name, float x, float y, Vector2 half, string button, string selfTag, CoyotePanelOptions o)
        {
            float across = half.y * TOUCH_FILL * o.touchSize;       // how far the sensor extends on the plate's surface
            float radius = (across * across + o.touchReach * o.touchReach) / (2f * o.touchReach);
            float length = half.x > half.y ? 2f * ((half.x - half.y) * o.touchSize + radius) : 0f;      // 0 = a sphere
            var g = Child(parent, name);
            g.transform.localPosition = new Vector3(x, y, radius - o.touchReach);       // the viewer is at -Z: + is behind the plate
            AddReceiver(g, "Self", TouchSelf(button), selfTag, true, false, radius, length);
            AddReceiver(g, "Others", TouchOthers(button), "Finger", false, true, radius, length);
        }

        static void AddReceiver(GameObject parent, string name, string parameter, string tag, bool allowSelf, bool allowOthers,
                                float radius, float length)
        {
            var g = Child(parent, name);
            var r = g.AddComponent<VRCContactReceiver>();
            r.rootTransform = g.transform;
            r.shapeType = length > 0f ? ContactBase.ShapeType.Capsule : ContactBase.ShapeType.Sphere;
            r.radius = radius;
            if (length > 0f) r.height = length;
            r.position = Vector3.zero;
            r.rotation = length > 0f ? Quaternion.Euler(0f, 0f, 90f) : Quaternion.identity;     // a capsule lies along its Y axis
            r.collisionTags = new List<string> { tag };
            r.receiverType = ContactReceiver.ReceiverType.Constant;
            r.parameter = parameter;
            r.allowSelf = allowSelf;
            r.allowOthers = allowOthers;
            r.localOnly = true;
            r.minVelocity = 0f;
        }

        static ParameterConfig Par(string name, ParameterSyncType type, bool localOnly, float def, bool saved = false)
        {
            return new ParameterConfig
            {
                nameOrPrefix = name,
                remapTo = "",
                internalParameter = false,
                isPrefix = false,
                syncType = type,
                localOnly = localOnly,
                defaultValue = def,
                saved = saved,
                hasExplicitDefaultValue = true,
            };
        }
    }
}
