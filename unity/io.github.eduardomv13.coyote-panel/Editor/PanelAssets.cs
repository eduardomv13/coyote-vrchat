// Meshes, materials and textures of the panel. A custom build writes them to a per-avatar folder under Assets/; the
// ready-made prefab ships its own copy in Prefab/Parts (written by CoyotePanelPrefabBuilder).
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;
using static CoyotePanel.Editor.Names;
using static CoyotePanel.Editor.PanelLayout;

namespace CoyotePanel.Editor
{
    internal sealed class PanelAssets
    {
        public Mesh cube, quad, statics, frame;
        public Material matPlate, matDigit, matBody, matGold, matNeedle;

        readonly string dir;
        readonly bool portable;     // only shaders that every Unity project has (for the prefab shipped in the package)

        public PanelAssets(string outputDir, bool builtInShadersOnly = false)
        {
            dir = outputDir;
            portable = builtInShadersOnly;
        }

        public void BuildAll()
        {
            cube = BuildCube();
            quad = BuildQuad();
            frame = BuildFrame();
            matPlate = UnlitMat("CoyotePlate", Tex("CoyotePlate"), 1f);
            matDigit = UnlitMat("CoyoteDigits", Tex("CoyoteDigits"), 1f / 11f);
            matBody = LitMat("CoyoteBody", new Color(0f, 0f, 0f, 1f));
            matGold = LitMat("CoyoteGold", new Color(0.90f, 0.68f, 0.20f, 1f));
            matNeedle = ColorMat("CoyoteNeedle", new Color(1f, 0.83f, 0.42f, 1f));
            // static mesh: body (black) + reliefs (gold, with click blendshapes) + plate = 1 renderer, 3 materials
            statics = BuildStaticMesh(cube, quad);
        }

        // ---------------------------------------------------------------- textures
        // Folder of this package (or of the loose folder, if someone copied it into Assets/): the parent of our Editor/ folder.
        internal static string PackageRoot()
        {
            foreach (var guid in AssetDatabase.FindAssets("CoyotePanel.Editor t:AssemblyDefinitionAsset"))
            {
                var p = AssetDatabase.GUIDToAssetPath(guid);
                if (System.IO.Path.GetFileName(p) != "CoyotePanel.Editor.asmdef") continue;
                var editorDir = System.IO.Path.GetDirectoryName(p).Replace("\\", "/");
                return System.IO.Path.GetDirectoryName(editorDir).Replace("\\", "/");
            }
            throw new System.Exception("[CoyotePanel] cannot locate the package folder (CoyotePanel.Editor.asmdef)");
        }

        // The two PNGs ship inside the package with their import settings already in the .meta files.
        // We only look them up (the package folder is read-only when installed from git or as an immutable package).
        static Texture2D Tex(string name)
        {
            string path = PackageRoot() + "/Textures/" + name + ".png";
            if (AssetDatabase.LoadAssetAtPath<Texture2D>(path) == null)
                throw new System.Exception("[CoyotePanel] texture " + path + " not found - is the package intact?");
            var imp = AssetImporter.GetAtPath(path) as TextureImporter;
            if (imp != null && NeedsTextureFix(imp))
            {
                if (path.StartsWith("Assets/"))
                {
                    imp.textureType = TextureImporterType.Default;
                    imp.mipmapEnabled = false;
                    imp.wrapMode = TextureWrapMode.Clamp;
                    imp.filterMode = FilterMode.Bilinear;
                    imp.maxTextureSize = 2048;
                    imp.npotScale = TextureImporterNPOTScale.None;
                    imp.textureCompression = TextureImporterCompression.Uncompressed;
                    imp.alphaIsTransparency = false;
                    imp.SaveAndReimport();
                }
                else
                {
                    Debug.LogWarning("[CoyotePanel] " + path + " has unexpected import settings and the package is read-only; the digits may look blurry. Re-import the package.");
                }
            }
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        static bool NeedsTextureFix(TextureImporter imp)
        {
            return imp.mipmapEnabled || imp.wrapMode != TextureWrapMode.Clamp || imp.npotScale != TextureImporterNPOTScale.None
                || imp.textureCompression != TextureImporterCompression.Uncompressed || imp.filterMode != FilterMode.Bilinear;
        }

        // ---------------------------------------------------------------- materials
        Material GetMat(string name, Shader shader)
        {
            string path = dir + "/" + name + ".mat";
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null)
            {
                m = new Material(shader);
                AssetDatabase.CreateAsset(m, path);
            }
            m.shader = shader;
            return m;
        }

        // digits and plate: unlit (always readable); the digits' ST is animated in full (x,y,z,w)
        Material UnlitMat(string name, Texture2D tex, float scaleX)
        {
            var m = GetMat(name, Shader.Find("Unlit/Texture"));
            m.mainTexture = tex;
            m.mainTextureScale = new Vector2(scaleX, 1f);
            m.mainTextureOffset = Vector2.zero;
            EditorUtility.SetDirty(m);
            return m;
        }

        Material ColorMat(string name, Color c)
        {
            var m = GetMat(name, Shader.Find("Unlit/Color"));
            m.SetColor("_Color", c);
            EditorUtility.SetDirty(m);
            return m;
        }

        // body and reliefs: lit (give volume). lilToon if the project has it, the built-in Standard shader otherwise (and
        // always for the shipped prefab, which must not depend on lilToon).
        Material LitMat(string name, Color c)
        {
            var sh = portable ? null : Shader.Find("lilToon");
            if (sh == null) sh = Shader.Find("Standard");
            var m = GetMat(name, sh);
            if (m.HasProperty("_Color")) m.SetColor("_Color", c);
            if (m.HasProperty("_LightMinLimit")) m.SetFloat("_LightMinLimit", 0.35f);
            if (m.HasProperty("_UseShadow")) m.SetFloat("_UseShadow", 0f);
            if (m.HasProperty("_Cull")) m.SetFloat("_Cull", 2f);
            if (portable) MatteWithOwnGlow(m, c);
            EditorUtility.SetDirty(m);
            return m;
        }

        // Standard shader for the prefab: matte (the black body stays black), and the gold glows with its own color and takes
        // only a little of the world's light. Side by side in the editor it matches the lilToon material of a custom build,
        // and it stays readable in dark worlds.
        static void MatteWithOwnGlow(Material m, Color c)
        {
            m.SetFloat("_Metallic", 0f);
            m.SetFloat("_Glossiness", 0.2f);
            m.SetFloat("_SpecularHighlights", 0f);
            m.EnableKeyword("_SPECULARHIGHLIGHTS_OFF");
            m.SetFloat("_GlossyReflections", 0f);
            m.EnableKeyword("_GLOSSYREFLECTIONS_OFF");
            if (c.maxColorComponent <= 0f) return;      // pure black: no glow
            m.SetColor("_Color", new Color(c.r * DIFFUSE, c.g * DIFFUSE, c.b * DIFFUSE, 1f));
            m.SetColor("_EmissionColor", c);
            m.EnableKeyword("_EMISSION");
            m.globalIlluminationFlags = MaterialGlobalIlluminationFlags.RealtimeEmissive;
        }

        const float DIFFUSE = 0.1f;

        // ---------------------------------------------------------------- meshes
        Mesh Persist(Mesh m, string file)
        {
            // Re-create the asset: CopySerialized would leave the old mesh cached on the editor's GPU.
            string path = dir + "/" + file + ".asset";
            AssetDatabase.DeleteAsset(path);
            m.name = file;
            AssetDatabase.CreateAsset(m, path);
            EditorUtility.SetDirty(m);
            return m;
        }

        // unit quad visible from -Z (the viewer's side)
        Mesh BuildQuad()
        {
            var m = new Mesh();
            m.vertices = new[] { new Vector3(-.5f, -.5f, 0), new Vector3(.5f, -.5f, 0), new Vector3(-.5f, .5f, 0), new Vector3(.5f, .5f, 0) };
            m.uv = new[] { new Vector2(0, 0), new Vector2(1, 0), new Vector2(0, 1), new Vector2(1, 1) };
            m.normals = new[] { Vector3.back, Vector3.back, Vector3.back, Vector3.back };
            m.triangles = new[] { 0, 2, 1, 2, 3, 1 };
            m.RecalculateBounds();
            return Persist(m, "CoyoteQuad");
        }

        // centered unit cube, per-face normals
        Mesh BuildCube()
        {
            var v = new List<Vector3>(); var n = new List<Vector3>(); var uv = new List<Vector2>(); var t = new List<int>();
            Vector3[] faces = { Vector3.right, Vector3.left, Vector3.up, Vector3.down, Vector3.forward, Vector3.back };
            foreach (var face in faces)
            {
                Vector3 u = (face == Vector3.up || face == Vector3.down) ? Vector3.right : Vector3.up;
                Vector3 w = Vector3.Cross(face, u);   // cross(u,w) = face  => front = outside
                int b = v.Count;
                v.Add(face * .5f - u * .5f - w * .5f); v.Add(face * .5f + u * .5f - w * .5f);
                v.Add(face * .5f + u * .5f + w * .5f); v.Add(face * .5f - u * .5f + w * .5f);
                for (int i = 0; i < 4; i++) n.Add(face);
                uv.Add(new Vector2(0, 0)); uv.Add(new Vector2(1, 0)); uv.Add(new Vector2(1, 1)); uv.Add(new Vector2(0, 1));
                t.Add(b); t.Add(b + 1); t.Add(b + 2); t.Add(b); t.Add(b + 2); t.Add(b + 3);
            }
            var m = new Mesh { vertices = v.ToArray(), normals = n.ToArray(), uv = uv.ToArray(), triangles = t.ToArray() };
            m.RecalculateBounds();
            return Persist(m, "CoyoteCube");
        }

        // a flat convex polygon facing `normal`, appended to the mesh lists
        static void AddFlat(List<Vector3> V, List<Vector3> N, List<Vector2> UV, List<int> tris, Vector3[] pts, Vector3 normal)
        {
            int b = V.Count;
            foreach (var p in pts) { V.Add(p); N.Add(normal); UV.Add(Vector2.zero); }
            for (int i = 1; i + 1 < pts.Length; i++)
            {
                // Unity draws the side that Cross(second - first, third - first) points to
                bool flip = Vector3.Dot(Vector3.Cross(pts[i] - pts[0], pts[i + 1] - pts[0]), normal) < 0f;
                tris.Add(b); tris.Add(b + (flip ? i + 1 : i)); tris.Add(b + (flip ? i : i + 1));
            }
        }

        // The bright frame around the pattern in use: a flat rounded ring, LAMP_T thick, along the edge of a pattern button.
        Mesh BuildFrame()
        {
            const int N = 6;        // segments per corner
            var V = new List<Vector3>(); var Nr = new List<Vector3>(); var UV = new List<Vector2>(); var tris = new List<int>();
            System.Func<float, List<Vector3>> loop = delegate (float inset)
            {
                var pts = new List<Vector3>();
                float r = PAT_CORNER - inset, cx = PAT_W / 2f - PAT_CORNER, cy = PAT_H / 2f - PAT_CORNER;
                for (int q = 0; q < 4; q++)
                    for (int k = 0; k <= N; k++)
                    {
                        float a = Mathf.PI / 2f * (q + k / (float)N);
                        pts.Add(new Vector3((q == 0 || q == 3 ? cx : -cx) + r * Mathf.Cos(a), (q < 2 ? cy : -cy) + r * Mathf.Sin(a), 0f));
                    }
                return pts;
            };
            var o = loop(0f); var i = loop(LAMP_T);
            for (int k = 0; k < o.Count; k++)
            {
                int n = (k + 1) % o.Count;
                AddFlat(V, Nr, UV, tris, new[] { o[k], o[n], i[n], i[k] }, Vector3.back);
            }
            var m = new Mesh();
            m.SetVertices(V); m.SetNormals(Nr); m.SetUVs(0, UV); m.SetTriangles(tris, 0);
            m.RecalculateBounds();
            return Persist(m, "CoyoteFrame");
        }

        // Block letters for the A / B buttons, centered on (0, 0), in meters. They are drawn here as geometry (no font is
        // needed): `faces` are convex pieces of the front, `edges` are the outline as polylines that keep the letter on
        // their LEFT (counter-clockwise around it, clockwise around its holes) - that tells which way each side faces.
        sealed class LetterShape
        {
            const float H = 0.026f;     // height of both letters
            public readonly List<Vector2[]> faces = new List<Vector2[]>();
            public readonly List<Vector2[]> edges = new List<Vector2[]>();

            static Vector2 P(float x, float y) { return new Vector2(x, y); }

            public static LetterShape A()
            {
                const float W = 0.025f, TOP = 0.0062f, LEG = 0.0064f;       // width, flat top, horizontal width of a leg
                const float y0 = -H / 2f, y1 = H / 2f, c0 = y0 + 0.0052f, c1 = c0 + 0.0048f;   // c0..c1: the crossbar
                const float k = (W - TOP) / 2f / H;                          // slope of the legs
                System.Func<float, float> outer = delegate (float y) { return -W / 2f + k * (y - y0); };   // left leg
                System.Func<float, float> inner = delegate (float y) { return outer(y) + LEG; };
                float apex = y0 + (W / 2f - LEG) / k;                        // where the two inner edges meet
                var s = new LetterShape();
                var cuts = new[] { y0, c0, c1, apex };
                foreach (var m in new[] { 1f, -1f })                         // left leg, then its mirror image
                    for (int i = 0; i < 3; i++)
                        s.faces.Add(new[] { P(m * outer(cuts[i]), cuts[i]), P(m * inner(cuts[i]), cuts[i]),
                                            P(m * inner(cuts[i + 1]), cuts[i + 1]), P(m * outer(cuts[i + 1]), cuts[i + 1]) });
                s.faces.Add(new[] { P(inner(c0), c0), P(-inner(c0), c0), P(-inner(c1), c1), P(inner(c1), c1) });
                s.faces.Add(new[] { P(-TOP / 2f, y1), P(TOP / 2f, y1), P(-outer(apex), apex), P(0f, apex), P(outer(apex), apex) });
                s.edges.Add(new[] { P(outer(y0), y0), P(inner(y0), y0), P(inner(c0), c0), P(-inner(c0), c0), P(-inner(y0), y0),
                                    P(-outer(y0), y0), P(TOP / 2f, y1), P(-TOP / 2f, y1), P(outer(y0), y0) });
                s.edges.Add(new[] { P(inner(c1), c1), P(0f, apex), P(-inner(c1), c1), P(inner(c1), c1) });    // the hole
                return s;
            }

            public static LetterShape B()
            {
                const float W = 0.0185f, STEM = 0.006f, BAR = 0.005f, SIDE = 0.0058f, MID = 0.0006f;
                const float y0 = -H / 2f, y1 = H / 2f, x0 = -W / 2f, x1 = x0 + STEM;
                const float lowTop = MID + BAR / 2f, upBottom = MID - BAR / 2f;
                // two bowls: half ellipses, the upper one a little narrower
                const float upRx = 0.0078f, upX = W / 2f - 0.0012f - upRx, lowRx = 0.0086f, lowX = W / 2f - lowRx;
                var s = new LetterShape();
                System.Action<float, float, float, float> box = delegate (float ax, float bx, float ay, float by)
                {
                    s.faces.Add(new[] { P(ax, ay), P(bx, ay), P(bx, by), P(ax, by) });
                };
                box(x0, x1, y0, y1);                                    // stem
                box(x1, upX, y1 - BAR, y1);                             // top, middle and bottom bars
                box(x1, Mathf.Max(upX, lowX), upBottom, lowTop);
                box(x1, lowX, y0, y0 + BAR);
                var low = Bowl(s, lowX, (y0 + lowTop) / 2f, lowRx, (lowTop - y0) / 2f, SIDE, BAR);
                var up = Bowl(s, upX, (upBottom + y1) / 2f, upRx, (y1 - upBottom) / 2f, SIDE, BAR);
                // outline: left, bottom, the two outer bowls, top
                s.edges.Add(new[] { P(x0, y1), P(x0, y0), P(lowX, y0) });
                s.edges.Add(low[0]);
                s.edges.Add(up[0]);
                s.edges.Add(new[] { P(upX, y1), P(x0, y1) });
                // the two holes: up the stem, along the bar above, then round the inner bowl (clockwise) back to the bar below
                foreach (var hole in new[] { new { b = low, bottom = y0 + BAR, top = upBottom }, new { b = up, bottom = lowTop, top = y1 - BAR } })
                {
                    var line = new List<Vector2> { P(x1, hole.bottom), P(x1, hole.top) };
                    for (int i = hole.b[1].Length - 1; i >= 0; i--) line.Add(hole.b[1][i]);
                    line.Add(P(x1, hole.bottom));
                    s.edges.Add(line.ToArray());
                }
                return s;
            }

            // The right-hand half of an elliptic ring: adds its front and returns { outer arc, inner arc }, bottom to top.
            static Vector2[][] Bowl(LetterShape s, float cx, float cy, float rx, float ry, float side, float bar)
            {
                const int N = 10;
                var o = new Vector2[N + 1]; var i = new Vector2[N + 1];
                for (int k = 0; k <= N; k++)
                {
                    float a = Mathf.PI * (k / (float)N - 0.5f);
                    o[k] = P(cx + rx * Mathf.Cos(a), cy + ry * Mathf.Sin(a));
                    i[k] = P(cx + (rx - side) * Mathf.Cos(a), cy + (ry - bar) * Mathf.Sin(a));
                }
                for (int k = 0; k < N; k++)
                {
                    s.faces.Add(new[] { o[k], o[k + 1], i[k + 1] });
                    s.faces.Add(new[] { o[k], i[k + 1], i[k] });
                }
                return new[] { o, i };
            }
        }

        // Merges everything into one mesh, keeping track of which vertices belong to each button,
        // and creates one click blendshape per button (sinks by PRESS_DEPTH and shrinks by PRESS_SCALE).
        Mesh BuildStaticMesh(Mesh cube, Mesh quad)
        {
            var V = new List<Vector3>(); var N = new List<Vector3>(); var UV = new List<Vector2>();
            var subs = new[] { new List<int>(), new List<int>(), new List<int>() };
            var groups = new Dictionary<string, List<Vector2Int>>();
            var centers = new Dictionary<string, Vector3>();

            System.Func<Mesh, Vector3, Vector3, Vector3, int, Vector2Int> add = delegate (Mesh m, Vector3 pos, Vector3 euler, Vector3 scale, int sub)
            {
                var mat = Matrix4x4.TRS(pos, Quaternion.Euler(euler), scale);
                var nmat = mat.inverse.transpose;
                int start = V.Count;
                var mv = m.vertices; var mn = m.normals; var muv = m.uv; var mt = m.triangles;
                for (int i = 0; i < mv.Length; i++)
                {
                    V.Add(mat.MultiplyPoint3x4(mv[i]));
                    N.Add(nmat.MultiplyVector(mn[i]).normalized);
                    UV.Add(i < muv.Length ? muv[i] : Vector2.zero);
                }
                foreach (var t in mt) subs[sub].Add(start + t);
                return new Vector2Int(start, V.Count);
            };
            System.Action<string, Vector2Int, Vector3> group = delegate (string name, Vector2Int range, Vector3 center)
            {
                if (!groups.ContainsKey(name)) groups[name] = new List<Vector2Int>();
                groups[name].Add(range);
                centers[name] = center;
            };

            // submesh 0: body
            add(cube, new Vector3(0f, 0f, 0.0015f + BODY_D / 2f), Vector3.zero, new Vector3(PW + 0.016f, PH + 0.016f, BODY_D), 0);

            // submesh 1: gold reliefs (low: RELIEF_D)
            var bar = new Vector3(0.026f, 0.007f, RELIEF_D);
            var barV = new Vector3(0.007f, 0.026f, RELIEF_D);
            foreach (var row in new[] { new { y = ROW_A, m = BS_AMINUS, p = BS_APLUS }, new { y = ROW_B, m = BS_BMINUS, p = BS_BPLUS } })
            {
                var cm = new Vector3(MINUS_X, row.y, Z_RELIEF);
                var cp = new Vector3(PLUS_X, row.y, Z_RELIEF);
                group(row.m, add(cube, cm, Vector3.zero, bar, 1), cm);
                group(row.p, add(cube, cp, Vector3.zero, bar, 1), cp);
                group(row.p, add(cube, cp, Vector3.zero, barV, 1), cp);
            }

            // the raised A and B (also gold, submesh 1): each channel's letter is its ZERO button
            foreach (var lt in new[] { new { y = ROW_A, n = BS_AZERO, l = LetterShape.A() }, new { y = ROW_B, n = BS_BZERO, l = LetterShape.B() } })
            {
                var c = new Vector3(ZERO_X, lt.y, Z_RELIEF);
                int start = V.Count;
                foreach (var f in lt.l.faces)                       // the front, in convex pieces
                {
                    var pts = new Vector3[f.Length];
                    for (int i = 0; i < f.Length; i++) pts[i] = c + new Vector3(f[i].x, f[i].y, -RELIEF_D / 2f);
                    AddFlat(V, N, UV, subs[1], pts, Vector3.back);
                }
                foreach (var line in lt.l.edges)                    // the sides, along the outline
                    for (int i = 0; i + 1 < line.Length; i++)
                    {
                        Vector2 p = line[i], q = line[i + 1];
                        var outward = new Vector3(q.y - p.y, p.x - q.x, 0f).normalized;
                        AddFlat(V, N, UV, subs[1], new[]
                        {
                            c + new Vector3(p.x, p.y, -RELIEF_D / 2f), c + new Vector3(q.x, q.y, -RELIEF_D / 2f),
                            c + new Vector3(q.x, q.y, RELIEF_D / 2f), c + new Vector3(p.x, p.y, RELIEF_D / 2f),
                        }, outward);
                    }
                group(lt.n, new Vector2Int(start, V.Count), c);
            }

            // the pattern icons (also gold): what the power does over time. Constant = one solid block, breathing = it swells
            // and fades, staccato = short separate taps
            const float IW = PAT_ICON_W, IH = PAT_ICON_H;
            for (int b = 0; b < PatternShapes.Length; b++)
            {
                var c = new Vector3(PAT_X[b], ROW_P + PAT_ICON_Y, Z_RELIEF);
                int start = V.Count;
                if (b == 0) add(cube, c, Vector3.zero, new Vector3(IW, IH, RELIEF_D), 1);
                else if (b == 2)
                    for (int k = 0; k < 7; k++)
                        add(cube, c + new Vector3(IW * ((k + 0.2f) / 6.4f - 0.5f), 0f, 0f), Vector3.zero, new Vector3(IW / 16f, IH, RELIEF_D), 1);
                else
                {
                    const int SEG = 32;     // two breaths
                    System.Func<int, float> h = delegate (int k) { return 0.0006f + (IH / 2f - 0.0006f) * (0.5f - 0.5f * Mathf.Cos(4f * Mathf.PI * k / SEG)); };
                    System.Func<int, float, float, Vector3> at = delegate (int k, float side, float z) { return c + new Vector3(IW * (k / (float)SEG - 0.5f), side * h(k), z); };
                    const float F = -RELIEF_D / 2f, B = RELIEF_D / 2f;
                    for (int k = 0; k < SEG; k++)
                    {
                        AddFlat(V, N, UV, subs[1], new[] { at(k, -1f, F), at(k + 1, -1f, F), at(k + 1, 1f, F), at(k, 1f, F) }, Vector3.back);
                        foreach (var side in new[] { 1f, -1f })
                        {
                            var along = at(k + 1, side, F) - at(k, side, F);
                            AddFlat(V, N, UV, subs[1], new[] { at(k, side, F), at(k + 1, side, F), at(k + 1, side, B), at(k, side, B) },
                                    new Vector3(-along.y * side, along.x * side, 0f).normalized);
                        }
                    }
                }
                group(PatternShapes[b], new Vector2Int(start, V.Count), c);
            }

            // submesh 2: the textured plate
            add(quad, Vector3.zero, Vector3.zero, new Vector3(PW, PH, 1f), 2);

            var mesh = new Mesh { name = "CoyoteStatic" };
            mesh.SetVertices(V);
            mesh.SetNormals(N);
            mesh.SetUVs(0, UV);
            mesh.subMeshCount = 3;
            for (int i = 0; i < 3; i++) mesh.SetTriangles(subs[i], i);

            var shapes = new List<string> { BS_AMINUS, BS_APLUS, BS_BMINUS, BS_BPLUS, BS_AZERO, BS_BZERO };
            shapes.AddRange(PatternShapes);
            foreach (var name in shapes)
            {
                var deltas = new Vector3[V.Count];
                var c = centers[name];
                foreach (var r in groups[name])
                    for (int i = r.x; i < r.y; i++)
                    {
                        var p = V[i];
                        var pressed = new Vector3(c.x + (p.x - c.x) * PRESS_SCALE, c.y + (p.y - c.y) * PRESS_SCALE, p.z + PRESS_DEPTH);
                        deltas[i] = pressed - p;
                    }
                mesh.AddBlendShapeFrame(name, 100f, deltas, null, null);
            }
            mesh.RecalculateBounds();
            return Persist(mesh, "CoyoteStatic");
        }
    }
}
