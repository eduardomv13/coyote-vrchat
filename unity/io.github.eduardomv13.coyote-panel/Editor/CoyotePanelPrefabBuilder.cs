// Maintainer tool: writes the ready-made panel that ships in the package, Prefab/Coyote Panel.prefab and Prefab/Parts/,
// out of the same code a custom build uses. Run it after changing anything the panel is made of (PanelLayout, PanelAssets,
// PanelController, CoyotePanelInstaller), from a script or an AI bridge:
//   CoyotePanel.Editor.CoyotePanelPrefabBuilder.Rebuild()
// The package folder must be writable (an embedded or local package, or a copy under Assets/). Files that already exist
// keep their GUIDs, so avatars that use the prefab keep working after it is rebuilt.
using System.IO;
using nadena.dev.modular_avatar.core;
using UnityEditor;
using UnityEditor.Animations;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.SceneManagement;
using static CoyotePanel.Editor.Names;

namespace CoyotePanel.Editor
{
    public static class CoyotePanelPrefabBuilder
    {
        const string TempFolder = "Assets/_CoyotePanelPrefabBuild";

        public static string Rebuild()
        {
            string package = PanelAssets.PackageRoot();
            var info = UnityEditor.PackageManager.PackageInfo.FindForAssetPath(package);
            if (info != null && info.source != UnityEditor.PackageManager.PackageSource.Embedded
                && info.source != UnityEditor.PackageManager.PackageSource.Local)
                throw new System.Exception("[CoyotePanel] the package is read-only (" + info.source + "): copy it into Packages/ first");

            string parts = package + "/Prefab/Parts";
            // AssetDatabase.CreateFolder does not work inside a package: make the folders on disk, then let Unity import them
            if (!AssetDatabase.IsValidFolder(parts))
            {
                Directory.CreateDirectory(Path.Combine(info != null ? info.resolvedPath : Path.GetFullPath(package), "Prefab/Parts"));
                AssetDatabase.Refresh();
                if (!AssetDatabase.IsValidFolder(parts))    // happens when the package folder is a link (junction)
                    throw new System.Exception("[CoyotePanel] create the folder " + parts + " yourself (outside Unity), then run this again");
            }
            if (AssetDatabase.IsValidFolder(TempFolder)) AssetDatabase.DeleteAsset(TempFolder);
            CoyotePanelInstaller.EnsureFolder(TempFolder);
            try
            {
                var fresh = new PanelAssets(TempFolder, true);
                fresh.BuildAll();
                var controller = PanelController.Build(TempFolder + "/CoyotePanel_FX.controller");
                AssetDatabase.SaveAssets();
                var shipped = new PanelAssets(parts, true)
                {
                    cube = Publish(fresh.cube, parts),
                    quad = Publish(fresh.quad, parts),
                    statics = Publish(fresh.statics, parts),
                    frame = Publish(fresh.frame, parts),
                    matPlate = Publish(fresh.matPlate, parts),
                    matDigit = Publish(fresh.matDigit, parts),
                    matBody = Publish(fresh.matBody, parts),
                    matGold = Publish(fresh.matGold, parts),
                    matNeedle = Publish(fresh.matNeedle, parts),
                };
                return "prefab written to " + SavePrefab(shipped, Publish(controller, parts));
            }
            finally
            {
                AssetDatabase.DeleteAsset(TempFolder);
                AssetDatabase.SaveAssets();
            }
        }

        // puts the new contents of a generated asset at Prefab/Parts/<same file name>, keeping an existing file's .meta
        static T Publish<T>(T asset, string folder) where T : Object
        {
            string from = AssetDatabase.GetAssetPath(asset);
            string to = folder + "/" + Path.GetFileName(from);
            if (AssetDatabase.LoadMainAssetAtPath(to) == null)
            {
                if (!AssetDatabase.CopyAsset(from, to)) throw new System.Exception("[CoyotePanel] could not copy " + from + " to " + to);
            }
            else
            {
                File.Copy(FileUtil.GetPhysicalPath(from), FileUtil.GetPhysicalPath(to), true);
                AssetDatabase.ImportAsset(to, ImportAssetOptions.ForceUpdate);
            }
            var result = AssetDatabase.LoadAssetAtPath<T>(to);
            if (result == null) throw new System.Exception("[CoyotePanel] " + to + " did not import");
            return result;
        }

        static string SavePrefab(PanelAssets assets, AnimatorController controller)
        {
            var preview = EditorSceneManager.NewPreviewScene();
            try
            {
                var panel = new GameObject(RootName);
                SceneManager.MoveGameObjectToScene(panel, preview);
                // on the root: wherever the user puts the panel, it stays there, now attached to the hand
                var proxy = panel.AddComponent<ModularAvatarBoneProxy>();
                proxy.boneReference = HumanBodyBones.LeftHand;
                proxy.subPath = "";
                proxy.attachmentMode = BoneProxyAttachmentMode.AsChildKeepWorldPose;

                var handTarget = CoyotePanelInstaller.Child(panel, "HandTarget");
                var container = CoyotePanelInstaller.AddContainer(panel, handTarget.transform);
                var content = CoyotePanelInstaller.Child(container, "Content");     // visible in the editor, to place it
                CoyotePanelInstaller.FillContent(content, assets, new CoyotePanelOptions());
                var show = CoyotePanelInstaller.AddAvatarComponents(panel, controller);
                // hidden by default, whatever its state in the scene; "Show panel" shows it (lower in the hierarchy, so it wins)
                Switch(panel.AddComponent<ModularAvatarObjectToggle>(), content, false);
                Switch(show, content, true);

                panel.transform.localPosition = CoyotePanelPrefab.UnplacedPosition;
                panel.transform.localRotation = CoyotePanelPrefab.UnplacedRotation;
                bool saved;
                var path = CoyotePanelPrefab.PrefabPath;
                PrefabUtility.SaveAsPrefabAsset(panel, path, out saved);
                if (!saved) throw new System.Exception("[CoyotePanel] could not save " + path);
                return path;
            }
            finally
            {
                EditorSceneManager.ClosePreviewScene(preview);
            }
        }

        static void Switch(ModularAvatarObjectToggle toggle, GameObject target, bool on)
        {
            toggle.Objects.Add(new ToggledObject
            {
                Object = new AvatarObjectReference { referencePath = RootName + "/Container/Content" },
                Active = on,
            });
            // the direct reference lets Modular Avatar find the panel wherever on the avatar it is put
            var so = new SerializedObject(toggle);
            so.FindProperty("m_objects").GetArrayElementAtIndex(toggle.Objects.Count - 1)
                .FindPropertyRelative("Object.targetObject").objectReferenceValue = target;
            so.ApplyModifiedPropertiesWithoutUndo();
        }
    }
}
