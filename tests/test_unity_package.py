"""Checks on the Unity package in unity/ that do not need Unity.

What these cover: the package metadata, that every asset has a .meta (Unity ignores assets without one when the
package is installed from git), that the panel layout in C# matches the script that draws the plate texture, and that
the offline controller simulator still passes on the example controller export.
What they do NOT cover: that the C# compiles, that the panel builds, or anything that happens in VRChat. That needs
Unity (see unity/README.md, "What has been tested").
"""
import ast
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from coyote_vrc import protocol, remote

ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "unity" / "io.github.eduardomv13.coyote-panel"
LAYOUT_CS = PKG / "Editor" / "PanelLayout.cs"
TEXTURE_PY = PKG / "Tools~" / "make_textures.py"
EXAMPLE = PKG / "Tools~" / "ctrl.example.json"

SCALARS = ["PW", "PH", "ROW_A", "ROW_B", "ROW_F", "ROW_P", "BAR_X0", "BAR_X1", "MINUS_X", "PLUS_X", "PAD_R",
           "CELL_W", "CELL_H", "ZERO_X", "ZERO_R", "PAT_W", "PAT_H", "PAT_CORNER"]
ARRAYS = ["DIG_X", "PAT_X"]


def cs_scalar(src: str, name: str) -> float:
    m = re.search(r"\b%s\s*=\s*(-?\d+(?:\.\d+)?)f" % re.escape(name), src)
    if not m:
        raise AssertionError("constant %s not found in PanelLayout.cs" % name)
    return float(m.group(1))


def cs_int(src: str, name: str) -> int:
    m = re.search(r"\b%s\s*=\s*(\d+)(?![\d.f])" % re.escape(name), src)
    if not m:
        raise AssertionError("integer constant %s not found in PanelLayout.cs" % name)
    return int(m.group(1))


def cs_array(src: str, name: str):
    m = re.search(r"\b%s\s*=\s*\{([^}]*)\}" % re.escape(name), src)
    if not m:
        raise AssertionError("array %s not found in PanelLayout.cs" % name)
    return [float(x.strip().rstrip("f")) for x in m.group(1).split(",") if x.strip()]


def py_constants(path: Path) -> dict:
    """Top-level constant assignments of the texture script, read without running it."""
    out = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, SyntaxError):
            continue
        if isinstance(target, ast.Name):
            out[target.id] = value
        elif isinstance(target, ast.Tuple) and isinstance(value, tuple):
            for t, v in zip(target.elts, value):
                if isinstance(t, ast.Name):
                    out[t.id] = v
    return out


class PackageMetadata(unittest.TestCase):
    def test_package_json(self):
        data = json.loads((PKG / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(data["name"], PKG.name)
        self.assertRegex(data["version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(data["license"], "MIT")
        self.assertIn("nadena.dev.modular-avatar", data["vpmDependencies"])
        self.assertIn("com.vrchat.avatars", data["vpmDependencies"])

    def test_asmdef_references_the_sdk_and_modular_avatar(self):
        asm = json.loads((PKG / "Editor" / "CoyotePanel.Editor.asmdef").read_text(encoding="utf-8"))
        self.assertEqual(asm["includePlatforms"], ["Editor"])
        self.assertIn("nadena.dev.modular-avatar.core", asm["references"])
        for dll in ("VRCSDKBase.dll", "VRCSDK3A.dll", "VRC.SDK3.Dynamics.PhysBone.dll", "VRC.SDK3.Dynamics.Contact.dll",
                    "VRC.SDK3.Dynamics.Constraint.dll"):
            self.assertIn(dll, asm["precompiledReferences"])


class MetaFiles(unittest.TestCase):
    """Unity ignores an asset that has no .meta when the package is immutable (git URL / PackageCache)."""

    def assets(self):
        for p in PKG.rglob("*"):
            rel = p.relative_to(PKG)
            if any(part.endswith("~") or part.startswith(".") for part in rel.parts):
                continue  # hidden by Unity: Tools~, Documentation~ ...
            if p.suffix == ".meta":
                continue
            yield p

    def test_every_asset_has_a_meta(self):
        missing = [str(p.relative_to(PKG)) for p in self.assets() if not Path(str(p) + ".meta").exists()]
        self.assertEqual(missing, [], "assets without a .meta file")

    def test_no_orphan_metas_and_unique_guids(self):
        guids = {}
        for meta in PKG.rglob("*.meta"):
            rel = meta.relative_to(PKG)
            if any(part.endswith("~") for part in rel.parts):
                self.fail("meta inside a hidden folder: %s" % rel)
            self.assertTrue(Path(str(meta)[:-5]).exists(), "orphan meta: %s" % rel)
            m = re.search(r"^guid: ([0-9a-f]{32})$", meta.read_text(encoding="utf-8"), re.M)
            self.assertIsNotNone(m, "no guid in %s" % rel)
            self.assertNotIn(m.group(1), guids, "duplicate guid in %s and %s" % (rel, guids.get(m.group(1))))
            guids[m.group(1)] = rel

    def test_texture_import_settings_are_shipped(self):
        for name in ("CoyotePlate.png", "CoyoteDigits.png"):
            meta = (PKG / "Textures" / (name + ".meta")).read_text(encoding="utf-8")
            self.assertIn("enableMipMap: 0", meta, name)       # no mipmaps: thin digits stay sharp
            self.assertIn("wrapU: 1", meta, name)              # clamp
            self.assertIn("nPOTScale: 0", meta, name)          # do not rescale to a power of two
            self.assertRegex(meta, r"buildTarget: DefaultTexturePlatform\s+maxTextureSize: 2048\s+resizeAlgorithm: 0\s+textureFormat: -1\s+textureCompression: 0", name)


class LayoutMatchesTextureScript(unittest.TestCase):
    def test_constants_match(self):
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        py = py_constants(TEXTURE_PY)
        for name in SCALARS:
            self.assertIn(name, py, "%s missing from make_textures.py" % name)
            self.assertAlmostEqual(cs_scalar(cs, name), float(py[name]), places=6, msg=name)
        for name in ARRAYS:
            self.assertEqual(cs_array(cs, name), [float(x) for x in py[name]], name)

    def test_the_letter_buttons_fit_between_the_border_and_the_minus_buttons(self):
        py = py_constants(TEXTURE_PY)
        self.assertGreater(py["ZERO_X"] - py["ZERO_R"], -py["PW"] / 2 + 0.005, "ring clear of the plate border")
        self.assertLess(py["ZERO_X"] + py["ZERO_R"], py["MINUS_X"] - py["PAD_R"] - 0.005, "ring clear of the - button")


    def test_every_row_fits_on_the_plate_and_the_pattern_buttons_do_not_touch(self):
        py = py_constants(TEXTURE_PY)
        half = py["PH"] / 2
        self.assertLess(py["ROW_A"] + py["CELL_H"] / 2 + 0.003, half - 0.010, "the little title fits above channel A")
        self.assertGreater(py["ROW_P"] - py["PAT_H"] / 2, -half + 0.010)
        self.assertGreater(py["ROW_F"] - 0.040, py["ROW_P"] + py["PAT_H"] / 2, "the Hz scale ends above the pattern buttons")
        left, middle, right = py["PAT_X"]
        self.assertGreater(middle - left, py["PAT_W"] + 0.010)
        self.assertGreater(right - middle, py["PAT_W"] + 0.010)
        self.assertGreater(left - py["PAT_W"] / 2, -py["PW"] / 2 + 0.010)
        self.assertLess(right + py["PAT_W"] / 2, py["PW"] / 2 - 0.010)

    def test_the_frequency_scale_is_the_slider(self):
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        lo, rest, hi = (cs_int(cs, n) for n in ("FREQ_MIN", "FREQ_REST", "FREQ_MAX"))
        self.assertEqual((lo, rest, hi), (10, 50, 200))
        self.assertEqual((lo, hi), (remote.MIN_HZ, remote.MAX_HZ), "the page of the remote control has the same range")
        self.assertEqual(hi, protocol.MAX_HZ)
        scale = py_constants(TEXTURE_PY)["FREQ_SCALE"]
        self.assertEqual((scale[0], scale[-1]), (str(lo), str(hi)))
        self.assertIn(str(rest), scale)


class TouchSensors(unittest.TestCase):
    """The receivers of the shipped prefab: one size per printed button, and no two buttons under one fingertip."""
    FINGERTIP = 0.0072      # the biggest automatic fingertip collider measured on an avatar

    def test_they_cover_their_buttons_and_stay_apart(self):
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        fill = cs_scalar(cs, "TOUCH_FILL")
        py = py_constants(TEXTURE_PY)
        docs = yaml_docs(PREFAB)
        names = {i: field(b, "m_Name") for i, (c, b) in docs.items() if c == 1}
        place = {}          # GameObject -> (own transform's fileID, parent's, position)
        for i, (c, b) in docs.items():
            if c == 4:
                go = int(re.search(r"m_GameObject: \{fileID: (-?\d+)\}", b).group(1))
                pos = [float(v) for v in re.search(r"m_LocalPosition: \{x: (\S+), y: (\S+), z: (\S+)\}", b).groups()]
                place[go] = (i, int(re.search(r"m_Father: \{fileID: (-?\d+)\}", b).group(1)), pos)
        owner = {t: go for go, (t, _, _) in place.items()}
        found = {}
        for c, b in docs.values():
            if c == 114 and "collisionTags:" in b:
                go = int(re.search(r"m_GameObject: \{fileID: (-?\d+)\}", b).group(1))
                button = owner[place[go][1]]
                found.setdefault(names[button], []).append(
                    (place[button][2], field(b, "shapeType"), float(field(b, "radius")), float(field(b, "height"))))
        pads = {"%s_%s" % (ch, n): (py[x], row) for ch, row in (("A", py["ROW_A"]), ("B", py["ROW_B"]))
                for n, x in (("Minus", "MINUS_X"), ("Plus", "PLUS_X"), ("Zero", "ZERO_X"))}
        pills = {"P_" + n: (x, py["ROW_P"]) for n, x in zip(("Constant", "Breathing", "Staccato"), py["PAT_X"])}
        self.assertEqual(set(found), set(pads) | set(pills))
        ends = []           # every sensor as a segment (a sphere has no length) and its radius, on the plate's plane
        for name, sensors in found.items():
            self.assertEqual(len(sensors), 2, name + ": one receiver for the wearer, one for the others")
            self.assertEqual(sensors[0], sensors[1], name)
            (x, y, z), shape, radius, height = sensors[0]
            self.assertAlmostEqual(x, (pads.get(name) or pills[name])[0], places=5)
            self.assertAlmostEqual(y, (pads.get(name) or pills[name])[1], places=5)
            half = py["PAD_R"] if name in pads else py["PAT_H"] / 2
            self.assertAlmostEqual((radius ** 2 - z ** 2) ** 0.5, half * fill, places=4, msg=name + ": size on the surface")
            self.assertAlmostEqual(radius - z, 0.012, places=5, msg=name + ": reach in front of the plate")
            self.assertEqual(shape, "0" if name in pads else "1", name)
            reach = 0.0 if name in pads else height / 2 - radius
            if name in pills:
                self.assertAlmostEqual(reach, py["PAT_W"] / 2 - half, places=5)
            ends.append((name, x - reach, x + reach, y, radius))
        for i, (n1, a1, b1, y1, r1) in enumerate(ends):
            for n2, a2, b2, y2, r2 in ends[i + 1:]:
                gap = max(0.0, a2 - b1, a1 - b2)
                apart = (gap ** 2 + (y1 - y2) ** 2) ** 0.5 - r1 - r2
                self.assertGreater(apart, 2 * self.FINGERTIP - 0.002, "%s and %s" % (n1, n2))


class BoostCap(unittest.TestCase):
    """The +40 cap of the slider is a safety feature. The simulator replays a frozen export of the controller, and Python cannot
    run the C# builder, so these tie the two together: change a boost constant in PanelLayout.cs and forget to re-export the
    controller (or to redraw the plate) and one of them fails."""

    @classmethod
    def setUpClass(cls):
        cls.cs = LAYOUT_CS.read_text(encoding="utf-8")
        cls.boost_max = cs_int(cls.cs, "BOOST_MAX")
        cls.step = cs_int(cls.cs, "BOOST_STEP")
        cls.hyst = cs_scalar(cls.cs, "BOOST_HYST")
        cls.smin = cs_scalar(cls.cs, "STR_SRC_MIN")
        cls.smax = cs_scalar(cls.cs, "STR_SRC_MAX")
        cls.export = json.loads(EXAMPLE.read_text(encoding="utf-8"))

    def states(self, channel):
        layer = next(l for l in self.export["layers"] if l["layer"] == "CoyotePad_Track" + channel)
        return {s["name"]: s for s in layer["states"]}

    def test_the_cap_is_40(self):
        # deliberately hard-coded: raising the cap must be a conscious edit of this test as well as of PanelLayout.cs
        self.assertEqual(self.boost_max, 40)
        self.assertEqual(self.boost_max % self.step, 0)

    def test_the_export_has_exactly_the_boost_chain_of_the_constants(self):
        steps = self.boost_max // self.step
        span = self.smax - self.smin
        for ch in "AB":
            states = self.states(ch)
            base, val, stretch = "CoyotePad/Base" + ch, "CoyotePad/Val" + ch, "CoyotePad/Pb%s_Stretch" % ch
            boosts = sorted(int(n.split("+")[1]) for n in states if n.startswith("Boost +"))
            self.assertEqual(boosts, [k * self.step for k in range(steps + 1)], "Boost states of channel " + ch)
            for k in range(steps + 1):
                st = states["Boost +%d" % (k * self.step)]
                drivers = [(d["type"], d["name"], d.get("src") or None, d["value"]) for d in st["drivers"]]
                expected = [("Copy", val, base, 0)] + ([("Add", val, None, k * self.step)] if k else []) + \
                           [("Set", "CoyotePad/Boost%s_f" % ch, None, k * self.step), ("Copy", "Coyote" + ch, val, 0),
                            ("Set", "CoyotePad/Cut" + ch, None, 0)]
                self.assertEqual(drivers, expected, "%s Boost +%d" % (ch, k * self.step))
                # straight to every higher level: one transition for "the grip is in that level's range", one more (below the
                # top) for "it is beyond it but the next level would pass 200"
                for j in range(k + 1, steps + 1):
                    ups = [t for t in st["transitions"] if t["to"] == "Boost +%d" % (j * self.step)]
                    self.assertEqual(len(ups), 1 if j == steps else 2, "%s Boost +%d -> +%d" % (ch, k * self.step, j * self.step))
                    for n, t in enumerate(ups):
                        conds = {(c["p"], c["mode"]): c["thr"] for c in t["conds"]}
                        begins = j if n == 0 else j + 1
                        self.assertAlmostEqual(conds[(stretch, "Greater")], self.smin + span * (begins - 0.5 + self.hyst) / steps, places=4)
                        # a level is only reachable while base + boost stays at or below 200
                        self.assertEqual(conds[(base, "Less")], 201 - self.step * j)
                        # and only in somebody's hand: a locked slider never grows by itself
                        self.assertIn(("CoyotePad/Pb%s_IsGrabbed" % ch, "If"), conds)
                        if n == 1:
                            self.assertEqual(conds[(base, "Greater")], 200 - self.step * (j + 1))
                downs = {t["to"] for t in st["transitions"] if t["to"].startswith("Boost +")
                         and int(t["to"].split("+")[1]) < k * self.step}
                self.assertEqual(downs, {"Boost +%d" % (j * self.step) for j in range(k)})

    def test_every_driver_that_changes_a_value_also_writes_the_osc_parameter(self):
        for layer in self.export["layers"]:
            for st in layer["states"]:
                if layer["layer"] == "CoyotePad_Mirror":
                    continue
                for ch in "AB":
                    val, osc = "CoyotePad/Val" + ch, "Coyote" + ch
                    if any(d["name"] == val for d in st["drivers"]):
                        self.assertTrue(any(d["name"] == osc for d in st["drivers"]), "%s %s" % (layer["layer"], st["name"]))

    def test_each_channel_has_its_own_zero_button_layer(self):
        for ch in "AB":
            layer = next(l for l in self.export["layers"] if l["layer"] == "CoyotePad_Zero" + ch)
            zero = next(s for s in layer["states"] if s["name"] == "Zero")
            sets = {d["name"]: d["value"] for d in zero["drivers"] if d["type"] == "Set"}
            self.assertEqual(sets, {"CoyotePad/Val" + ch: 0, "CoyotePad/Base" + ch: 0, "Coyote" + ch: 0, "CoyoteZero" + ch: 1})

    def test_zero_and_stop_latch_a_held_grip_and_a_one_frame_grab_changes_nothing(self):
        for ch in "AB":
            states = self.states(ch)
            grabbed, posed = "CoyotePad/Pb%s_IsGrabbed" % ch, "CoyotePad/Pb%s_IsPosed" % ch
            for name, st in states.items():
                if name != "Hold" and not name.startswith("Boost +"):
                    continue
                latch = sorted(c["p"] for t in st["transitions"] if t["to"] == "Latched" for c in t["conds"] if c["mode"] == "If")
                self.assertEqual(latch, sorted(["CoyotePad/Zero", "CoyoteStop", "CoyotePad/%sZero_TouchOthers" % ch,
                                                "CoyotePad/%sZero_TouchSelf" % ch]), "%s %s: Zero, STOP and 0 must latch" % (ch, name))
            hold = states["Hold"]["transitions"]
            self.assertEqual(hold[0]["to"], "Idle", "Hold: letting go again comes first")
            self.assertEqual(sorted((c["p"], c["mode"]) for c in hold[0]["conds"]), sorted([(grabbed, "IfNot"), (posed, "IfNot")]))
            self.assertTrue(hold[-1]["exit"] and hold[-1]["to"] == "Boost +0", "Hold: the exit-time transition comes last")
            leave = states["Latched"]["transitions"]
            self.assertEqual([t["to"] for t in leave], ["Idle"])
            self.assertEqual(sorted((c["p"], c["mode"]) for c in leave[0]["conds"]), sorted([(grabbed, "IfNot"), (posed, "IfNot")]))

    def test_the_printed_scale_is_the_cap(self):
        labels = py_constants(TEXTURE_PY)["BOOST_SCALE"]
        self.assertEqual(labels, ("0",) + tuple("+%d" % v for v in range(10, self.boost_max + 1, 10)))


class DpsSensorsMatchTheProgram(unittest.TestCase):
    def test_the_radius_and_the_parameter_names_match(self):
        from coyote_vrc import dps
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        self.assertAlmostEqual(cs_scalar(cs, "DPS_RADIUS"), dps.SENSOR_RADIUS_M, places=6)
        sensors = (PKG / "Editor" / "DpsSensors.cs").read_text(encoding="utf-8")
        self.assertIn('Prefix = "%s"' % dps.PREFIX, sensors)
        for kind in dps.KINDS:
            self.assertRegex(sensors, r'n = "%s"' % kind)

    def test_the_zero_button_parameters_match_the_program(self):
        from coyote_vrc.settings import Settings
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        s = Settings()
        self.assertIn('P_ZEROA = "%s", P_ZEROB = "%s"' % (s.osc_param_zero_a, s.osc_param_zero_b), cs)

    def test_the_pattern_numbers_match_the_program(self):
        from coyote_vrc.patterns import OSC_PATTERNS
        from coyote_vrc.settings import Settings
        cs = LAYOUT_CS.read_text(encoding="utf-8")
        self.assertIn('P_PATTERN = "%s"' % Settings().osc_param_pattern, cs)
        numbers = {cs_int(cs, "PATTERN_" + n): key for n, key in (("CONSTANT", "const"), ("BREATHING", "breathing"), ("STACCATO", "staccato"))}
        self.assertEqual(numbers, OSC_PATTERNS)


PREFAB = PKG / "Prefab" / "Coyote Panel.prefab"
PARTS = PKG / "Prefab" / "Parts"
# scripts and built-ins the prefab may point to, besides files of this package: nothing from anybody's own project
EXTERNAL_GUIDS = {
    "0000000000000000f000000000000000": "Unity built-in shaders",
    "1bb122659f724ebf85fe095ac02dc339": "MA Merge Animator",
    "3b29d45007c5493d926d2cd45a489529": "MA Menu Item",
    "42581d8044b64899834d3d515ab3a144": "MA Bone Proxy",
    "71a96d4ea0c344f39e277d82035bf9bd": "MA Parameters",
    "7ef83cb0c23d4d7c9d41021e544a1978": "MA Menu Installer",
    "a162bb8ec7e24a5abcf457887f1df3fa": "MA Object Toggle",
    "2a2c05204084d904aa4945ccff20d8e5": "VRC.SDK3.Dynamics.PhysBone.dll",
    "58e2f01a24261a14cb82e6d3399e8b16": "VRC.SDK3.Dynamics.Constraint.dll",
    "67cc4cb7839cd3741b63733d5adf0442": "VRCSDK3A.dll",
    "80f1b8067b0760e4bb45023bc2e9de66": "VRC.SDK3.Dynamics.Contact.dll",
}


def meta_guid(path: Path) -> str:
    return re.search(r"^guid: ([0-9a-f]{32})$", Path(str(path) + ".meta").read_text(encoding="utf-8"), re.M).group(1)


def yaml_docs(path: Path) -> dict:
    """fileID -> (Unity class id, body) of a text-serialized Unity asset."""
    docs = {}
    for block in re.split(r"^--- !u!", path.read_text(encoding="utf-8"), flags=re.M)[1:]:
        head, body = block.split("\n", 1)
        cls, anchor = re.match(r"(\d+) &(-?\d+)", head).groups()
        docs[int(anchor)] = (int(cls), body)
    return docs


def field(body: str, name: str, indent: str = "  ") -> str:
    m = re.search(r"^%s%s: ?(.*)$" % (indent, re.escape(name)), body, re.M)
    value = m.group(1).strip() if m else ""
    return value[1:-1] if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"" else value


def file_ids(body: str, start: str, end: str):
    section = body.split("\n  %s:" % start, 1)[1].split("\n  %s:" % end, 1)[0]
    return [int(x) for x in re.findall(r"fileID: (-?\d+)", section)]


class ReadyMadePrefab(unittest.TestCase):
    """The prefab shipped in the package is generated by CoyotePanelPrefabBuilder. These catch a stale or broken one."""

    def test_it_only_points_into_the_package_modular_avatar_and_the_sdk(self):
        own = {meta_guid(Path(str(m)[:-5])) for m in PKG.rglob("*.meta")}
        files = [PREFAB] + [p for p in PARTS.iterdir() if p.suffix != ".meta"]
        for f in files:
            for guid in re.findall(r"guid: ([0-9a-f]{32})", f.read_text(encoding="utf-8")):
                self.assertTrue(guid in own or guid in EXTERNAL_GUIDS, "%s points to %s" % (f.name, guid))

    def test_it_attaches_to_the_left_hand_where_it_is_put_and_starts_hidden_by_two_toggles(self):
        docs = yaml_docs(PREFAB)
        names = {i: field(body, "m_Name") for i, (cls, body) in docs.items() if cls == 1}
        content = next(i for i, n in names.items() if n == "Content")
        self.assertEqual(field(docs[content][1], "m_IsActive"), "1", "visible in the editor, to place it")
        proxies = [b for c, b in docs.values() if c == 114 and "attachmentMode:" in b]
        self.assertEqual(len(proxies), 1)
        self.assertEqual(field(proxies[0], "boneReference"), "17", "HumanBodyBones.LeftHand")
        self.assertEqual(field(proxies[0], "attachmentMode"), "2", "keep world pose")
        root = int(re.search(r"m_GameObject: \{fileID: (-?\d+)\}", proxies[0]).group(1))
        self.assertEqual(names[root], "Coyote Panel", "on the root, so moving the panel moves the attachment")
        toggles = []
        for c, body in docs.values():
            for target, active in re.findall(r"referencePath: Coyote Panel/Container/Content\n\s+targetObject: \{fileID: (-?\d+)\}"
                                             r"\n\s+Active: (\d)", body):
                owner = int(re.search(r"m_GameObject: \{fileID: (-?\d+)\}", body).group(1))
                toggles.append((names[owner], int(target), active, field(body, "m_inverted")))
        self.assertEqual(sorted(toggles), [("Coyote Panel", content, "0", "0"), ("Show panel", content, "1", "0")])
        controller = meta_guid(PARTS / "CoyotePanel_FX.controller")
        self.assertIn("animator: {fileID: 9100000, guid: %s" % controller, PREFAB.read_text(encoding="utf-8"))

    def test_its_controller_is_the_one_the_simulator_checks(self):
        """Same layers, states, transitions, conditions and parameter drivers as Tools~/ctrl.example.json (which the
        simulator below replays), so the shipped prefab cannot lag behind or differ from what is tested."""
        docs = yaml_docs(PARTS / "CoyotePanel_FX.controller")
        export = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        ctrl = next(b for c, b in docs.values() if c == 91)
        kinds = {"1": "Float", "3": "Int", "4": "Bool", "9": "Trigger"}
        params = []
        for chunk in ctrl.split("m_AnimatorParameters:", 1)[1].split("m_AnimatorLayers:", 1)[0].split("- m_Name: ")[1:]:
            name = chunk.split("\n", 1)[0].strip()
            kind = kinds[field(chunk, "m_Type", "    ")]
            default = {"Float": "m_DefaultFloat", "Int": "m_DefaultInt", "Bool": "m_DefaultBool"}[kind]
            params.append((name, kind, float(field(chunk, default, "    "))))
        self.assertEqual(params, [(p["n"], p["t"], float(p["d"])) for p in export["params"]])

        layers = re.findall(r"- serializedVersion: \d+\n\s+m_Name: (\S+)\n\s+m_StateMachine: \{fileID: (-?\d+)\}", ctrl)
        self.assertEqual([n for n, _ in layers], [l["layer"] for l in export["layers"]])
        modes = {"1": "If", "2": "IfNot", "3": "Greater", "4": "Less", "6": "Equals", "7": "NotEqual"}
        drivers = {"0": "Set", "1": "Add", "2": "Random", "3": "Copy"}
        for (layer, machine), expected in zip(layers, export["layers"]):
            sm = docs[int(machine)][1]
            default = int(re.search(r"m_DefaultState: \{fileID: (-?\d+)\}", sm).group(1))
            states = file_ids(sm, "m_ChildStates", "m_ChildStateMachines")
            self.assertEqual([field(docs[s][1], "m_Name") for s in states], [s["name"] for s in expected["states"]], layer)
            for sid, want in zip(states, expected["states"]):
                body = docs[sid][1]
                where = "%s / %s" % (layer, want["name"])
                self.assertEqual(sid == default, want["default"], where)
                self.assertEqual(field(body, "m_WriteDefaultValues") == "1", want["wd"], where)
                transitions = file_ids(body, "m_Transitions", "m_StateMachineBehaviours")
                self.assertEqual(len(transitions), len(want["transitions"]), where)
                for tid, t in zip(transitions, want["transitions"]):
                    tb = docs[tid][1]
                    dst = int(re.search(r"m_DstState: \{fileID: (-?\d+)\}", tb).group(1))
                    self.assertEqual(field(docs[dst][1], "m_Name"), t["to"], where)
                    self.assertEqual(field(tb, "m_HasExitTime") == "1", t["exit"], where)
                    self.assertAlmostEqual(float(field(tb, "m_ExitTime")), t["exitTime"], places=5, msg=where)
                    conds = re.findall(r"m_ConditionMode: (\d+)\n\s+m_ConditionEvent: (.*)\n\s+m_EventTreshold: (\S+)", tb)
                    self.assertEqual([(p.strip(), modes[m]) for m, p, _ in conds], [(c["p"], c["mode"]) for c in t["conds"]], where)
                    for (_, _, thr), c in zip(conds, t["conds"]):
                        self.assertAlmostEqual(float(thr), c["thr"], places=5, msg=where)
                found = []
                for bid in file_ids(body, "m_StateMachineBehaviours", "m_Position"):
                    behaviour = docs[bid][1]
                    local = field(behaviour, "localOnly") == "1"
                    for chunk in re.split(r"^  - type: ", behaviour, flags=re.M)[1:]:
                        kind = chunk.split("\n", 1)[0].strip()
                        get = lambda key: field(chunk, key, "    ")
                        found.append((drivers[kind], get("name"), get("source"), float(get("value")), get("convertRange") == "1",
                                      float(get("sourceMin")), float(get("sourceMax")), float(get("destMin")), float(get("destMax")), local))
                self.assertEqual(found, [(d["type"], d["name"], d["src"] or "", float(d["value"]), d["conv"], float(d["sMin"]),
                                          float(d["sMax"]), float(d["dMin"]), float(d["dMax"]), d["local"]) for d in want["drivers"]], where)


class ControllerSimulator(unittest.TestCase):
    def test_simulator_passes_on_the_example_export(self):
        sim = PKG / "Tools~" / "simulate_controller.py"
        res = subprocess.run([sys.executable, "-I", str(sim), str(EXAMPLE)], capture_output=True, text=True, timeout=120)
        self.assertEqual(res.returncode, 0, res.stdout[-3000:] + res.stderr[-1000:])
        self.assertIn("FAILURES: 0", res.stdout)
        self.assertGreaterEqual(res.stdout.count("PASS "), 250)      # 187 before the pattern buttons and the Hz slider


if __name__ == "__main__":
    unittest.main()
