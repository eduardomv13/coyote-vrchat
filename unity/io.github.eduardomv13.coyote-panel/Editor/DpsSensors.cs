// DPS sensors: contact receivers on the avatar's SPS sockets that tell the PC program how close another player's socket or
// plug is (the "DPS penetration" tab of coyote-vrchat). Works with VRCFury SPS sockets (SPS3; the other player may use SPS3 or
// the older DPS/TPS/SPS1/SPS2 compatibility contacts).
//   Tools > Coyote Panel > Install DPS sensors on selected avatar
//
// What it adds (and "Remove DPS sensors" takes away again):
//   * under every socket, a child "CoyoteDPS Sensor" with three local-only Proximity receivers, all with the radius
//     PanelLayout.DPS_RADIUS, reading OTHER players only:
//       CoyoteDPS/<socket>/Sock : their sockets   (SPS/Socket/_public, TPS_Orf_Root, SPSLL_Socket_Root)
//       CoyoteDPS/<socket>/Pen  : their plugs     (SPS/Plug/_public, TPS_Pen_Penetrating: a sphere whose radius is the length)
//       CoyoteDPS/<socket>/Root : their plug base (TPS_Pen_Root)
//   * one child of the avatar root, "Coyote DPS", with a Modular Avatar Parameters component that declares those floats as
//     local (not synced, no parameter memory) so that VRChat sends them over OSC.
// Local-only contacts do not count toward the avatar's performance rank.
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using System.Text;
using nadena.dev.modular_avatar.core;
using UnityEditor;
using UnityEngine;
using VRC.Dynamics;
using VRC.SDK3.Dynamics.Contact.Components;
using static CoyotePanel.Editor.PanelLayout;

namespace CoyotePanel.Editor
{
    public static class DpsSensors
    {
        public const string SensorName = "CoyoteDPS Sensor";
        public const string ParamsName = "Coyote DPS";
        public const string Prefix = "CoyoteDPS/";
        const string SocketType = "VRCFuryHapticSocket";   // found by name: this package does not depend on VRCFury

        static readonly string[] SockTags = { "SPS/Socket/_public", "TPS_Orf_Root", "SPSLL_Socket_Root" };
        static readonly string[] PenTags = { "SPS/Plug/_public", "TPS_Pen_Penetrating" };
        static readonly string[] RootTags = { "TPS_Pen_Root" };

        public static List<Component> FindSockets(GameObject avatar)
        {
            return avatar.GetComponentsInChildren<Component>(true)
                .Where(c => c != null && c.GetType().Name == SocketType)
                .ToList();
        }

        public static bool IsInstalled(GameObject avatar)
        {
            return avatar != null && (avatar.transform.Find(ParamsName) != null || Sensors(avatar).Count > 0);
        }

        static List<Transform> Sensors(GameObject avatar)
        {
            return avatar.GetComponentsInChildren<Transform>(true).Where(t => t.name == SensorName).ToList();
        }

        /// <summary>The name the PC program shows for a socket: the socket's own name (or the object's), safe for OSC.</summary>
        public static string SocketName(Component socket)
        {
            string name = null;
            var field = socket.GetType().GetField("name", BindingFlags.Instance | BindingFlags.Public | BindingFlags.DeclaredOnly);
            if (field != null && field.FieldType == typeof(string)) name = field.GetValue(socket) as string;
            if (string.IsNullOrWhiteSpace(name)) name = socket.gameObject.name;
            // a socket's name may be a menu path ("Handjob/Handjob Right"): only the last part identifies it
            var slash = name.TrimEnd('/').LastIndexOf('/');
            if (slash >= 0 && slash < name.Length - 1) name = name.TrimEnd('/').Substring(slash + 1);
            var sb = new StringBuilder();
            foreach (char ch in name.Trim())
            {
                bool ok = ch < 128 ? char.IsLetterOrDigit(ch) || ch == '-' : false;
                if (ok) sb.Append(ch);
                else if (sb.Length > 0 && sb[sb.Length - 1] != '_') sb.Append('_');
            }
            var s = sb.ToString().Trim('_');
            if (s.Length > 32) s = s.Substring(0, 32).Trim('_');
            return s.Length > 0 ? s : "Socket";
        }

        /// <summary>Installs (or reinstalls) the sensors. Returns a report; throws if the avatar has no SPS socket.</summary>
        public static string Install(GameObject avatar)
        {
            if (avatar == null) throw new System.Exception("[CoyotePanel] select an avatar first");
            var sockets = FindSockets(avatar);
            if (sockets.Count == 0)
                throw new System.Exception("[CoyotePanel] '" + avatar.name + "' has no VRCFury SPS socket. Add sockets first (Tools > VRCFury > SPS).");
            if (sockets.Count > 16)
                throw new System.Exception("[CoyotePanel] more than 16 sockets: the PC program handles at most 16");
            Remove(avatar);

            var used = new HashSet<string>();
            var report = new List<string>();
            var parameters = new List<ParameterConfig>();
            foreach (var socket in sockets)
            {
                var name = SocketName(socket);
                var unique = name;
                for (int i = 2; used.Contains(unique); i++) unique = name + "_" + i;
                used.Add(unique);

                var holder = new GameObject(SensorName);
                Undo.RegisterCreatedObjectUndo(holder, "Coyote DPS sensors");
                holder.transform.SetParent(socket.transform, false);
                holder.transform.localPosition = Vector3.zero;
                holder.transform.localRotation = Quaternion.identity;
                holder.transform.localScale = Vector3.one;
                var s = holder.transform.lossyScale;
                float scale = Mathf.Max(Mathf.Abs(s.x), Mathf.Abs(s.y), Mathf.Abs(s.z));
                float radius = DPS_RADIUS / (scale > 0f ? scale : 1f);   // the same size in the world whatever the socket's scale
                foreach (var kind in new[] { new { n = "Sock", t = SockTags }, new { n = "Pen", t = PenTags }, new { n = "Root", t = RootTags } })
                {
                    var go = new GameObject(kind.n);
                    go.transform.SetParent(holder.transform, false);
                    var r = go.AddComponent<VRCContactReceiver>();
                    r.rootTransform = go.transform;
                    r.shapeType = ContactBase.ShapeType.Sphere;
                    r.radius = radius;
                    r.position = Vector3.zero;
                    r.rotation = Quaternion.identity;
                    r.collisionTags = kind.t.ToList();
                    r.receiverType = ContactReceiver.ReceiverType.Proximity;
                    r.parameter = Prefix + unique + "/" + kind.n;
                    r.allowSelf = false;     // only OTHER players: your own plug or sockets never drive your Coyote
                    r.allowOthers = true;
                    r.localOnly = true;
                    r.minVelocity = 0f;
                    parameters.Add(new ParameterConfig
                    {
                        nameOrPrefix = r.parameter,
                        remapTo = "",
                        internalParameter = false,
                        isPrefix = false,
                        syncType = ParameterSyncType.Float,
                        localOnly = true,
                        defaultValue = 0f,
                        saved = false,
                        hasExplicitDefaultValue = true,
                    });
                }
                report.Add(unique);
            }

            var root = new GameObject(ParamsName);
            Undo.RegisterCreatedObjectUndo(root, "Coyote DPS sensors");
            root.transform.SetParent(avatar.transform, false);
            var mp = root.AddComponent<ModularAvatarParameters>();
            mp.parameters = parameters;
            UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(avatar.scene);
            return "DPS sensors on " + report.Count + " sockets of '" + avatar.name + "': " + string.Join(", ", report);
        }

        /// <summary>Removes every sensor and the parameter object. Returns how many sensors were removed.</summary>
        public static int Remove(GameObject avatar)
        {
            if (avatar == null) return 0;
            var sensors = Sensors(avatar);
            foreach (var t in sensors) if (t != null) Undo.DestroyObjectImmediate(t.gameObject);
            var p = avatar.transform.Find(ParamsName);
            if (p != null) Undo.DestroyObjectImmediate(p.gameObject);
            if (sensors.Count > 0 || p != null) UnityEditor.SceneManagement.EditorSceneManager.MarkSceneDirty(avatar.scene);
            return sensors.Count;
        }

        // ---------------------------------------------------------------- menu
        const string InstallMenu = "Tools/Coyote Panel/Install DPS sensors on selected avatar";
        const string RemoveMenu = "Tools/Coyote Panel/Remove DPS sensors from selected avatar";

        [MenuItem(InstallMenu, false, 20)]
        static void InstallOnSelected()
        {
            var avatar = CoyotePanelInstaller.FindAvatarRoot(Selection.activeGameObject);
            try { Debug.Log("[CoyotePanel] " + Install(avatar)); }
            catch (System.Exception e) { EditorUtility.DisplayDialog("Coyote Panel", e.Message, "OK"); }
        }

        [MenuItem(InstallMenu, true)]
        static bool InstallValidate() { return CoyotePanelInstaller.FindAvatarRoot(Selection.activeGameObject) != null; }

        [MenuItem(RemoveMenu, false, 21)]
        static void RemoveFromSelected()
        {
            var avatar = CoyotePanelInstaller.FindAvatarRoot(Selection.activeGameObject);
            Debug.Log("[CoyotePanel] removed " + Remove(avatar) + " DPS sensors from '" + avatar.name + "'");
        }

        [MenuItem(RemoveMenu, true)]
        static bool RemoveValidate() { return IsInstalled(CoyotePanelInstaller.FindAvatarRoot(Selection.activeGameObject)); }
    }
}
