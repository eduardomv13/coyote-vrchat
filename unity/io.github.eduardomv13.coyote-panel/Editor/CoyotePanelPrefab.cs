// The ready-made panel, Prefab/Coyote Panel.prefab. Drag it onto an avatar (or right-click the avatar >
// Coyote Panel > Add panel to this avatar) and move, rotate or scale it with Unity's tools: the Modular Avatar Bone Proxy on
// its root keeps it exactly where you put it, attached to the hand. This file adds it, moves it to the hand of any avatar,
// and checks the result.
//
// For scripts and AI assistants (see AI_INSTALL.md):
//   CoyotePanel.Editor.CoyotePanelPrefab.AddToAvatar(avatarRoot)          add it and move it to the hand
//   CoyotePanel.Editor.CoyotePanelPrefab.PlaceAtHand(panel, options)      move it to the hand again (other options)
//   CoyotePanel.Editor.CoyotePanelPrefab.Check(avatarRoot)                text report; the last line is "Problems: N"
using System.Collections.Generic;
using System.Text;
using nadena.dev.modular_avatar.core;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using static CoyotePanel.Editor.Names;

namespace CoyotePanel.Editor
{
    public static class CoyotePanelPrefab
    {
        /// <summary>Forearm length (lower arm to hand bone, meters) of the avatar the default distances and size were tuned
        /// on. The ready-made panel is moved and sized in proportion to the avatar's forearm.</summary>
        public const float ReferenceForearm = 0.184f;

        // where the prefab sits when nothing has placed it yet (a freshly dragged-in copy is recognized by this pose)
        internal static readonly Vector3 UnplacedPosition = new Vector3(-0.6f, 1.1f, 0.1f);
        internal static readonly Quaternion UnplacedRotation = Quaternion.Euler(0f, 180f, 0f);

        static string prefabPath;

        public static string PrefabPath
        {
            get { return prefabPath ?? (prefabPath = PanelAssets.PackageRoot() + "/Prefab/" + RootName + ".prefab"); }
        }

        /// <summary>True for the root object of a copy of the ready-made prefab.</summary>
        public static bool IsPrefabPanel(GameObject go)
        {
            if (go == null || !PrefabUtility.IsPartOfPrefabInstance(go)) return false;
            var source = PrefabUtility.GetCorrespondingObjectFromOriginalSource(go);
            return source != null && source.transform.parent == null && AssetDatabase.GetAssetPath(source) == PrefabPath;
        }

        /// <summary>The options of an automatic placement: the defaults, which work out the hand's direction from the
        /// avatar's skeleton, with the hand (left or right) picked in the options window.</summary>
        internal static CoyotePanelOptions AutomaticOptions()
        {
            return new CoyotePanelOptions { hand = CoyotePanelOptions.Load().hand };
        }

        /// <summary>Adds the ready-made panel to the avatar and moves it to the hand (with the automatic options unless others
        /// are given). Throws if the avatar already has a panel. Returns the new panel object.</summary>
        public static GameObject AddToAvatar(GameObject avatar, CoyotePanelOptions options = null)
        {
            var root = CoyotePanelInstaller.FindAvatarRoot(avatar);
            if (root == null) throw new System.Exception("[CoyotePanel] select an avatar (the object with the VRC Avatar Descriptor, or one of its children)");
            if (EditorUtility.IsPersistent(root)) throw new System.Exception("[CoyotePanel] pick the avatar in the scene, not the prefab asset in the Project window");
            if (CoyotePanelInstaller.FindPanels(root).Count > 0)
                throw new System.Exception("[CoyotePanel] '" + root.name + "' already has a Coyote panel. Remove it first (Tools > Coyote Panel > Remove from selected avatar).");
            var prefab = AssetDatabase.LoadAssetAtPath<GameObject>(PrefabPath);
            if (prefab == null) throw new System.Exception("[CoyotePanel] " + PrefabPath + " not found - is the package intact?");

            var panel = (GameObject)PrefabUtility.InstantiatePrefab(prefab, root.transform);
            Undo.RegisterCreatedObjectUndo(panel, "Add Coyote panel");
            EditorSceneManager.MarkSceneDirty(root.scene);
            try { Debug.Log("[CoyotePanel] " + PlaceAtHand(panel, options ?? AutomaticOptions()), panel); }
            catch (System.Exception e)
            {
                Debug.LogWarning("[CoyotePanel] panel added to '" + root.name + "', but it could not be moved to the hand automatically ("
                    + e.Message + "). Move it there yourself.", panel);
            }
            Selection.activeGameObject = panel;
            return panel;
        }

        /// <summary>Moves a ready-made panel to the hand chosen in the options, sized for the avatar, and points its Bone Proxy at
        /// that hand. The defaults come from the options window (Tools > Coyote Panel > Options window). Move it further by
        /// hand afterwards if you like. Returns what it did.</summary>
        public static string PlaceAtHand(GameObject panel, CoyotePanelOptions options = null)
        {
            if (!IsPrefabPanel(panel))
                throw new System.Exception("[CoyotePanel] this is not a copy of the ready-made panel prefab (a custom build is placed by rebuilding it)");
            var avatar = CoyotePanelInstaller.FindAvatarRoot(panel);
            if (avatar == null) throw new System.Exception("[CoyotePanel] put the panel inside an avatar first");
            var o = (options ?? CoyotePanelOptions.Load()).Sanitized();
            var problem = CoyotePanelInstaller.Validate(avatar, o);
            if (problem != null) throw new System.Exception("[CoyotePanel] " + problem);

            var animator = avatar.GetComponent<Animator>();
            var frame = HandFrame.Compute(animator, o);
            float size = SizeFor(animator, o.hand) * o.scale;       // world size of the panel (1 = 50 cm wide)
            Vector3 position;
            Quaternion rotation;
            frame.Pose(o, size, out position, out rotation);

            var t = panel.transform;
            Undo.RecordObject(t, "Move Coyote panel to the hand");
            t.SetPositionAndRotation(position, rotation);
            var parent = t.parent != null ? t.parent.lossyScale : Vector3.one;
            t.localScale = new Vector3(Divide(size, parent.x), Divide(size, parent.y), Divide(size, parent.z));
            PrefabUtility.RecordPrefabInstancePropertyModifications(t);

            var proxy = panel.GetComponent<ModularAvatarBoneProxy>();
            if (proxy != null)
            {
                Undo.RecordObject(proxy, "Move Coyote panel to the hand");
                proxy.boneReference = HandFrame.HandBone(o.hand);
                proxy.subPath = "";
                proxy.attachmentMode = BoneProxyAttachmentMode.AsChildKeepWorldPose;
                proxy.ResolveReferences();
                PrefabUtility.RecordPrefabInstancePropertyModifications(proxy);
            }
            EditorSceneManager.MarkSceneDirty(panel.scene);
            return "panel moved to the " + o.hand.ToString().ToLowerInvariant() + " hand of '" + avatar.name + "', size x"
                + size.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + " (" + frame.note + ")";
        }

        static float Divide(float size, float parentScale) { return Mathf.Abs(parentScale) > 1e-5f ? size / Mathf.Abs(parentScale) : size; }

        /// <summary>How long this avatar's forearm is compared with the avatar the panel was tuned on (1 = the same).</summary>
        public static float SizeFor(Animator animator, PanelHand hand)
        {
            var wrist = animator.GetBoneTransform(HandFrame.HandBone(hand));
            var elbow = animator.GetBoneTransform(hand == PanelHand.Left ? HumanBodyBones.LeftLowerArm : HumanBodyBones.RightLowerArm);
            if (wrist == null || elbow == null) return 1f;
            float forearm = Vector3.Distance(elbow.position, wrist.position);
            return forearm > 0.001f ? Mathf.Clamp(forearm / ReferenceForearm, 0.3f, 4f) : 1f;
        }

        /// <summary>A freshly dragged-in copy that nobody has moved yet.</summary>
        internal static bool IsUnplaced(Transform t)
        {
            return (t.localScale - Vector3.one).sqrMagnitude < 1e-6f
                && (IsUnplacedPose(t.localPosition, t.localRotation) || IsUnplacedPose(t.position, t.rotation));
        }

        static bool IsUnplacedPose(Vector3 p, Quaternion r)
        {
            return (p - UnplacedPosition).sqrMagnitude < 1e-6f && Quaternion.Angle(r, UnplacedRotation) < 0.1f;
        }

        internal static bool IsNearAHand(GameObject avatar, GameObject panel)
        {
            var animator = avatar.GetComponent<Animator>();
            if (animator == null || !animator.isHuman) return false;
            foreach (var hand in new[] { PanelHand.Left, PanelHand.Right })
            {
                var bone = animator.GetBoneTransform(HandFrame.HandBone(hand));
                if (bone != null && Vector3.Distance(bone.position, panel.transform.position) < 0.5f * SizeFor(animator, hand)) return true;
            }
            return false;
        }

        // ================================================================ check
        /// <summary>A text report about the avatar's panel; the last line says how many problems were found.</summary>
        public static string Check(GameObject avatar)
        {
            var report = new StringBuilder();
            int problems = 0;
            System.Action<string> fail = delegate (string s) { problems++; report.AppendLine("PROBLEM: " + s); };
            var root = CoyotePanelInstaller.FindAvatarRoot(avatar);
            if (root == null) fail("no VRC Avatar Descriptor on this object or its parents");
            else
            {
                report.AppendLine("Avatar: " + root.name);
                var animator = root.GetComponent<Animator>();
                if (animator == null || animator.avatar == null || !animator.avatar.isHuman)
                    fail("the avatar is not Humanoid, so the panel cannot find the hand");
                var panels = CoyotePanelInstaller.FindPanels(root);
                if (panels.Count == 0) fail("no Coyote panel on this avatar");
                if (panels.Count > 1) fail(panels.Count + " panels: they would all write CoyoteA/B; keep only one");
                foreach (var panel in panels) CheckPanel(root, animator, panel, report, fail);
                report.AppendLine("DPS sensors: " + (DpsSensors.IsInstalled(root) ? "installed" : "not installed")
                    + " (SPS sockets on the avatar: " + DpsSensors.FindSockets(root).Count + ")");
            }
            report.Append("Problems: ").Append(problems);
            return report.ToString();
        }

        static void CheckPanel(GameObject avatar, Animator animator, GameObject panel, StringBuilder report, System.Action<string> fail)
        {
            bool prefab = IsPrefabPanel(panel);
            report.AppendLine("Panel: " + PathFrom(avatar.transform, panel.transform) + " (" + (prefab ? "ready-made prefab" : "custom build") + ")");
            if (!panel.activeInHierarchy) fail("the panel object is switched off: it would never show in the game");

            Transform target = null;
            var proxy = panel.GetComponentInChildren<ModularAvatarBoneProxy>(true);
            if (proxy == null) fail("no Modular Avatar Bone Proxy: the panel would not follow the hand");
            else
            {
                proxy.ResolveReferences();
                target = proxy.target;
                if (target == null) fail("the Bone Proxy has no target bone (set it to the hand)");
                else report.AppendLine("  attached to: " + PathFrom(avatar.transform, target) + " (" + proxy.attachmentMode + ")");
                if (prefab && proxy.attachmentMode != BoneProxyAttachmentMode.AsChildKeepWorldPose)
                    fail("the Bone Proxy of the ready-made panel must use 'As child; keep position and rotation', or the panel jumps in the game");
            }

            var content = panel.transform.Find("Container/Content");
            if (content == null) { fail("Container/Content is missing: the animations would not find the panel's parts"); return; }
            bool shows = false, hides = false;
            foreach (var toggle in panel.GetComponentsInChildren<ModularAvatarObjectToggle>(true))
                foreach (var entry in toggle.Objects)
                    if (entry.Object != null && entry.Object.Get(toggle) == content.gameObject)
                    {
                        if (!entry.Active) hides = true;
                        else if (toggle.GetComponent<ModularAvatarMenuItem>() != null) shows = true;
                    }
            if (!shows) fail("no 'Show panel' menu toggle points at the panel (Coyote/Show panel > MA Object Toggle)");
            if (prefab && !hides) fail("the Object Toggle on the panel's root (keeps it hidden until 'Show panel') is missing");
            if (!prefab && content.gameObject.activeSelf)
                fail("the custom-built panel is switched ON in the scene: switch Container/Content off before uploading");

            report.AppendLine("  size x" + content.lossyScale.y.ToString("0.00", System.Globalization.CultureInfo.InvariantCulture)
                + ", center " + (target != null ? Vector3.Distance(content.position, target.position).ToString("0.00", System.Globalization.CultureInfo.InvariantCulture) + " m from that bone" : "?"));
            if (target == null || animator == null || !animator.isHuman) return;
            foreach (var hand in new[] { PanelHand.Left, PanelHand.Right })
            {
                if (animator.GetBoneTransform(HandFrame.HandBone(hand)) != target) continue;
                try
                {
                    var frame = HandFrame.Compute(animator, new CoyotePanelOptions { hand = hand });
                    report.AppendLine("  plate faces " + Mathf.RoundToInt(Vector3.Angle(-content.forward, frame.palm))
                        + " degrees away from straight out of the palm (0 = faces the palm side, 180 = back of the hand)");
                }
                catch (System.Exception e) { report.AppendLine("  (palm direction unknown: " + e.Message + ")"); }
            }
        }

        static string PathFrom(Transform root, Transform t)
        {
            var s = t.name;
            while (t.parent != null && t.parent != root) { t = t.parent; s = t.name + "/" + s; }
            return s;
        }

        // ================================================================ menus
        const string ToolsMenu = "Tools/Coyote Panel/";
        const string ObjectMenu = "GameObject/Coyote Panel/";      // also in the Hierarchy's right-click menu

        // a Hierarchy right-click calls the item once per selected object: act only once
        static bool Repeated(MenuCommand command) { return command.context != null && command.context != Selection.activeGameObject; }

        static GameObject SelectedAvatar() { return CoyotePanelInstaller.FindAvatarRoot(Selection.activeGameObject); }

        static GameObject SelectedPrefabPanel()
        {
            var go = Selection.activeGameObject;
            for (var t = go != null ? go.transform : null; t != null; t = t.parent)
                if (IsPrefabPanel(t.gameObject)) return t.gameObject;
            foreach (var p in CoyotePanelInstaller.FindPanels(SelectedAvatar()))
                if (IsPrefabPanel(p)) return p;
            return null;
        }

        [MenuItem(ToolsMenu + "Add ready-made panel to selected avatar", false, 0)]
        [MenuItem(ObjectMenu + "Add panel to this avatar", false, 20)]
        static void MenuAdd(MenuCommand command)
        {
            if (Repeated(command)) return;
            var avatar = SelectedAvatar();
            var existing = CoyotePanelInstaller.FindPanels(avatar);
            if (existing.Count > 0)
            {
                Selection.activeGameObject = existing[0];
                EditorUtility.DisplayDialog("Coyote Panel", "'" + avatar.name + "' already has a Coyote panel (it is selected now). "
                    + "Remove it first if you want a fresh one.", "OK");
                return;
            }
            try { AddToAvatar(avatar); }
            catch (System.Exception e) { EditorUtility.DisplayDialog("Coyote Panel", e.Message, "OK"); }
        }

        [MenuItem(ToolsMenu + "Add ready-made panel to selected avatar", true)]
        [MenuItem(ObjectMenu + "Add panel to this avatar", true)]
        static bool MenuAddValidate() { return SelectedAvatar() != null; }

        [MenuItem(ToolsMenu + "Move panel to the hand", false, 1)]
        [MenuItem(ObjectMenu + "Move panel to the hand", false, 21)]
        static void MenuPlace(MenuCommand command)
        {
            if (Repeated(command)) return;
            try { Debug.Log("[CoyotePanel] " + PlaceAtHand(SelectedPrefabPanel())); }
            catch (System.Exception e) { EditorUtility.DisplayDialog("Coyote Panel", e.Message, "OK"); }
        }

        [MenuItem(ToolsMenu + "Move panel to the hand", true)]
        [MenuItem(ObjectMenu + "Move panel to the hand", true)]
        static bool MenuPlaceValidate() { return SelectedPrefabPanel() != null; }

        [MenuItem(ToolsMenu + "Check selected avatar", false, 12)]
        [MenuItem(ObjectMenu + "Check this avatar", false, 22)]
        static void MenuCheck(MenuCommand command)
        {
            if (Repeated(command)) return;
            var report = Check(SelectedAvatar());
            if (report.EndsWith("Problems: 0")) Debug.Log("[CoyotePanel] " + report);
            else Debug.LogWarning("[CoyotePanel] " + report);
            EditorUtility.DisplayDialog("Coyote Panel check", report, "OK");
        }

        [MenuItem(ToolsMenu + "Check selected avatar", true)]
        [MenuItem(ObjectMenu + "Check this avatar", true)]
        static bool MenuCheckValidate() { return SelectedAvatar() != null; }
    }

    // Dragging the prefab onto an avatar puts it straight into the hand. Only a copy that nobody has placed yet is moved:
    // a duplicated, pasted or restored panel keeps its place.
    [InitializeOnLoad]
    internal static class PanelDropPlacement
    {
        static PanelDropPlacement() { ObjectChangeEvents.changesPublished += OnChanges; }

        static void OnChanges(ref ObjectChangeEventStream stream)
        {
            if (EditorApplication.isPlayingOrWillChangePlaymode) return;
            for (int i = 0; i < stream.length; i++)
            {
                var kind = stream.GetEventType(i);
                if (kind == ObjectChangeKind.CreateGameObjectHierarchy)
                {
                    CreateGameObjectHierarchyEventArgs created;
                    stream.GetCreateGameObjectHierarchyEvent(i, out created);
                    Queue(created.instanceId, false);
                }
                else if (kind == ObjectChangeKind.ChangeGameObjectParent)
                {
                    ChangeGameObjectParentEventArgs moved;
                    stream.GetChangeGameObjectParentEvent(i, out moved);
                    // only a panel that comes from outside every avatar (dropped into the scene first, then onto an avatar)
                    var from = EditorUtility.InstanceIDToObject(moved.previousParentInstanceId) as GameObject;
                    if (from == null || CoyotePanelInstaller.FindAvatarRoot(from) == null) Queue(moved.instanceId, true);
                }
            }
        }

        static void Queue(int instanceId, bool moved)
        {
            var go = EditorUtility.InstanceIDToObject(instanceId) as GameObject;
            if (go == null || !CoyotePanelPrefab.IsPrefabPanel(go)) return;
            // change the scene on the next editor update, outside the event callback (delayCall would wait for an inspector
            // to repaint, which does not happen while Unity is in the background)
            EditorApplication.CallbackFunction next = null;
            next = delegate { EditorApplication.update -= next; Place(go, moved); };
            EditorApplication.update += next;
        }

        static void Place(GameObject panel, bool moved)
        {
            if (panel == null) return;
            var avatar = CoyotePanelInstaller.FindAvatarRoot(panel);
            if (avatar == null || avatar == panel) return;
            if (!moved && !CoyotePanelPrefab.IsUnplaced(panel.transform)) return;
            if (moved && CoyotePanelPrefab.IsNearAHand(avatar, panel)) return;
            try
            {
                Debug.Log("[CoyotePanel] " + CoyotePanelPrefab.PlaceAtHand(panel, CoyotePanelPrefab.AutomaticOptions())
                    + ". Move, rotate or scale it as you like (W / E / R). Ctrl+Z undoes this automatic move.", panel);
            }
            catch (System.Exception e)
            {
                Debug.LogWarning("[CoyotePanel] could not move the panel to the hand automatically (" + e.Message + "). Move it there yourself.", panel);
            }
            if (CoyotePanelInstaller.FindPanels(avatar).Count > 1)
                Debug.LogWarning("[CoyotePanel] '" + avatar.name + "' now has more than one Coyote panel: they would all write CoyoteA/B. Remove all but one.", panel);
        }
    }
}
