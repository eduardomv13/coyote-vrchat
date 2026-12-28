"""Generates the plate texture and the digit strip of the Coyote panel (black and gold).

    python make_textures.py --out ../Textures [--font path/to/Bold.ttf]

The PNGs that ship in the package were drawn with this script and Arial Bold. Any bold TrueType/OpenType font works
(for example Inter Bold, which is under the SIL Open Font License); the layout does not depend on the font.
The layout constants below MUST match PanelLayout.cs in the Unity package (tests/test_unity_package.py checks it).
Needs Pillow: python -m pip install pillow
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont

FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
]

ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Textures"),
                help="output folder (default: the package's Textures folder)")
ap.add_argument("--font", default=None, help="bold font file to draw with (default: the first of a few common ones)")
args = ap.parse_args()

FONT_B = args.font or next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
if FONT_B is None or not os.path.exists(FONT_B):
    sys.exit("No bold font found. Pass one with --font path/to/Bold.ttf")

OUT = args.out
os.makedirs(OUT, exist_ok=True)

GOLD = (212, 168, 67, 255)
GOLD_HI = (255, 211, 106, 255)
BG = (0, 0, 0, 255)
PANEL = (0, 0, 0, 255)
INSET = (0, 0, 0, 255)
TRACK = (44, 44, 44, 255)

# ---- layout (meters, panel frame; MUST match the C# builder) ----
PW, PH = 0.50, 0.356
PPM = 2500
W, H = round(PW * PPM), round(PH * PPM)
ROW_A, ROW_B, ROW_F, ROW_P = 0.137, 0.047, -0.043, -0.133
BAR_X0, BAR_X1 = -0.12, 0.08
MINUS_X, PLUS_X, PAD_R = -0.155, 0.115, 0.024
DIG_X = [0.165, 0.195, 0.225]
CELL_W, CELL_H = 0.028, 0.044
ZERO_X, ZERO_R = -0.216, 0.024
PAT_X = [-0.158, 0, 0.158]
PAT_W, PAT_H, PAT_CORNER = 0.142, 0.056, 0.010
BOOST_SCALE = ("0", "+10", "+20", "+30", "+40")
FREQ_SCALE = ("10", "50", "100", "150", "200")    # Hz, each at its place on a linear bar; the grip rests at 50
PAT_LABEL_Y = -0.015        # the printed name below the button's center (the icon above it is a 3D relief)


def px(x, y):
    return ((x + PW / 2) * PPM, (PH / 2 - y) * PPM)


def font(size_m):
    return ImageFont.truetype(FONT_B, int(size_m * PPM))


img = Image.new("RGBA", (W, H), BG)
d = ImageDraw.Draw(img)
d.rounded_rectangle([4, 4, W - 5, H - 5], radius=30, fill=PANEL, outline=GOLD, width=9)

# the name: tiny, in the top left corner (a tenth of the size it had up to 0.4.0)
tx, ty = px(-PW / 2 + 0.013, PH / 2 - 0.0105)
d.text((tx, ty), "DGLAB COYOTE 3.0", font=font(0.0034), fill=GOLD, anchor="lm")


def inset(cx, cy, w, h):
    x0, y0 = px(cx - w / 2, cy + h / 2)
    x1, y1 = px(cx + w / 2, cy - h / 2)
    d.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=INSET, outline=GOLD, width=3)


def pad(cx, cy, r, plus):
    x0, y0 = px(cx - r, cy + r)
    x1, y1 = px(cx + r, cy - r)
    d.ellipse([x0, y0, x1, y1], fill=INSET, outline=GOLD, width=4)
    s = r * 0.55
    a, b = px(cx - s, cy), px(cx + s, cy)
    d.line([a, b], fill=GOLD_HI, width=9)
    if plus:
        a, b = px(cx, cy - s), px(cx, cy + s)
        d.line([a, b], fill=GOLD_HI, width=9)


def bar(y, labels):
    """A slider: the track with the scale under it (each label where its number is) and the box of the number on the right."""
    x0, y0 = px(BAR_X0, y + 0.008)
    x1, y1 = px(BAR_X1, y - 0.008)
    d.rounded_rectangle([x0, y0, x1, y1], radius=14, fill=TRACK, outline=GOLD, width=3)
    lo, hi = int(labels[0]), int(labels[-1])
    for t in labels:
        xm = BAR_X0 + (BAR_X1 - BAR_X0) * (int(t) - lo) / (hi - lo)
        d.line([px(xm, y - 0.014), px(xm, y - 0.024)], fill=GOLD, width=4)
        d.text(px(xm, y - 0.033), t, font=font(0.014), fill=GOLD, anchor="mm")
    inset(sum(DIG_X) / 3, y, CELL_W * 3 + 0.006, CELL_H + 0.006)


def row_bar(y):
    zero_button(y)
    pad(MINUS_X, y, PAD_R, False)
    pad(PLUS_X, y, PAD_R, True)
    # the bar is a BOOST on top of the level set with the -/+ buttons (0 ... +40), not the level itself
    bar(y, BOOST_SCALE)


def zero_button(y):
    """The ring of a channel's letter button. The A / B itself is not drawn here: it is a 3D relief (PanelAssets.cs)."""
    x0, y0 = px(ZERO_X - ZERO_R, y + ZERO_R)
    x1, y1 = px(ZERO_X + ZERO_R, y - ZERO_R)
    d.ellipse([x0, y0, x1, y1], fill=INSET, outline=GOLD, width=4)
    tx_, ty_ = px(ZERO_X, y - ZERO_R - 0.012)
    d.text((tx_, ty_), "ZERO", font=font(0.014), fill=GOLD, anchor="mm")


row_bar(ROW_A)
row_bar(ROW_B)

# frequency: a slider like the others, without buttons
bar(ROW_F, FREQ_SCALE)
d.text(px((ZERO_X + MINUS_X) / 2, ROW_F), "Hz", font=font(0.028), fill=GOLD, anchor="mm")

# patterns: the box and the name; the icon is a 3D relief and the bright frame of the one in use a 3D ring (PanelAssets.cs)
for cx, name in zip(PAT_X, ("CONSTANT", "BREATHING", "STACCATO")):
    d.rounded_rectangle([px(cx - PAT_W / 2, ROW_P + PAT_H / 2), px(cx + PAT_W / 2, ROW_P - PAT_H / 2)],
                        radius=int(PAT_CORNER * PPM), fill=INSET, outline=GOLD, width=4)
    d.text(px(cx, ROW_P + PAT_LABEL_Y), name, font=font(0.014), fill=GOLD, anchor="mm")

img.save(os.path.join(OUT, "CoyotePlate.png"))

# digit strip: 0..9 + blank (index 10)
CW, CH = 112, 176
strip = Image.new("RGBA", (CW * 11, CH), INSET)
sd = ImageDraw.Draw(strip)
fd = ImageFont.truetype(FONT_B, 150)
for i in range(10):
    sd.text((CW * i + CW // 2, CH // 2 + 4), str(i), font=fd, fill=GOLD_HI, anchor="mm")
strip.save(os.path.join(OUT, "CoyoteDigits.png"))
print("ok", W, H, "->", os.path.abspath(OUT), "| font:", FONT_B)
