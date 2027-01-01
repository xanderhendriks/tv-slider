"""
enclosure.py - build123d port of the Fusion 360 design "tv_slider_enclosure"
(NX Solutions): the snap-fit box for the TV slider PCB.

Two printed parts, no screws between them:
  * bottom - tray with two screw flanges. The PCB rests on a 3.2 mm ledge. The
             short sides are cut down to just under the PCB top, so the board
             with its connectors drops straight in. The USB and UART plugs of the
             ESP32-C6 DevKitC pass through two openings in the back wall.
  * top    - lid. Its short sides reach down between the connectors and, in front
             of every connector, end above it. Five ribs brace those sides. Two
             wedge clips on each long side snap into grooves. A light pipe
             (Lumex LFB037CTP) brings the DevKitC's LED to the top face.

The top face carries the printed label, see label/.

Coordinate frame = KiCad 3D/STEP export frame, as in Fusion: x = KiCad x,
y = -KiCad y, z = 0 at the PCB bottom. Units mm.

Run:  python enclosure.py [path/to/tv_slider.step]
      -> writes ./out/enclosure_*.step and .stl (STL in print orientation: the
         bottom floor down, the top upside down).
         With the PCB STEP (from the PCB release) it also runs check_fit.py.
         The parts (and the PCB) are shown in OCP CAD Viewer if ocp_vscode is
         installed.
"""

import sys
import tempfile
from pathlib import Path

from build123d import *

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

# ------------------------------------------------------------------ plan (x, y)
OX0, OX1 = 78.888, 185.272           # outside of the box
OY0, OY1 = -134.472, -53.488
WALL = 2.7
CX0, CX1 = OX0 + WALL, OX1 - WALL    # cavity
CY0, CY1 = OY0 + WALL, OY1 - WALL    # 0.2 mm clear of the PCB all round
XC = (OX0 + OX1) / 2
LEDGE = 3.2                          # PCB support ledge, measured from the cavity wall
CORNER_R = 1.0                       # vertical corners

# ------------------------------------------------------------------ heights (z)
Z_BOT = -7.15
Z_FLOOR = -4.65                      # floor top; also the flange top
Z_LEDGE = -0.15                      # the PCB rests here (0.15 below its bottom)
Z_SILL = 1.35                        # bottom part, short sides: top of the low wall
Z_SPLIT = 15.35                      # top of the bottom part's long walls
Z_TOP = 17.85

# ------------------------------------------------------------------ flanges
FLANGE_W = 15.0                      # reach of the flanges past the box
FLANGE_SLOPE = (6.4254, 0.992)       # the flange narrows by this much next to the box
FLANGE_CORNER = 10.0                 # the corner arc ends this far from the flange corner
FLANGE_R = 10.1185
HOLE_D = 4.0
HOLE_Y = (-121.48, -93.98, -66.48)
HOLE_X = (OX0 - FLANGE_W / 2, OX1 + FLANGE_W / 2)
FLANGE_FILLET = 0.5                  # top edge of the flange and of the screw holes

# ------------------------------------------------------------------ USB openings
USB_X = (110.118, 124.578)           # USB, UART
USB_Z = 7.75
USB_HOLE = (9.94, 4.31, 1.8)         # width, height, corner radius: the plug's metal shell
USB_RECESS = (13.94, 8.31, 3.8)      # the plug's overmould
USB_RECESS_DEPTH = 1.5

# ------------------------------------------------------------------ lid
RIM_H = 3.0                          # rim that drops into the bottom part
RIM_T = 2.5
RIM_CLR = (0.2431, 0.2391, 0.1601)   # rim to cavity wall: short sides, front (-y), back (+y)
Z_RIM = Z_SPLIT - RIM_H
Z_LID_SILL = 1.36                    # lid sides between the connectors: 0.01 above the low wall
Z_CONN = 9.045                       # lid sides over the connectors: bottom edge
TOP_FILLET = 0.5

# The short sides interlock with the corners of the bottom part through a step.
# Corner of that step in the bottom part, and the same corner in the lid (x, y):
STEP_BOTTOM = {"x0y1": (80.138, -60.700, -59.450), "x1y1": (184.022, -60.954, -59.704),
               "x1y0": (184.022, -127.260, -128.510), "x0y0": (79.938, -127.260, -128.510)}
STEP_TOP = {"x0y1": (80.338, -60.900, -59.650), "x1y1": (183.822, -61.154, -59.904),
            "x1y0": (183.822, -127.060, -128.310), "x0y0": (80.138, -127.060, -128.310)}

# Posts of the lid between the connectors (y ranges)
POSTS_X0 = ((-114.04, -109.48), (-96.26, -91.70), (-78.48, -73.92))    # J7-J6, J6-J5, J5-J4
POSTS_X1 = ((-102.610, -95.256), (-78.226, -70.364))                   # J2-J3, J3-J1

# Ribs that brace the posts
RIB_T = 2.5
RIB_Y_X0 = (-111.76, -93.98, -76.20)
RIB_Y_X1 = (-98.933, -74.295)
RIB_FILLET = 1.0                     # where a rib meets the lid
# Free edge of a rib: the quintic B-spline of the Fusion sketch, as control points
# (distance from the cavity wall, z) on uniform clamped knots.
RIB_POLES = ((0.0, 1.36), (2.17199, 1.36), (6.01642, 1.60718), (10.28592, 2.71872),
             (13.57823, 5.4089), (16.31062, 9.62318), (19.70024, 12.69369),
             (24.10766, 14.34429), (28.07611, 15.07624), (30.31815, 15.35))
RIB_KNOTS = (0,) * 6 + (0.2, 0.4, 0.6, 0.8) + (1,) * 6

# ------------------------------------------------------------------ snap clips
CLIP_X = ((97.08, 112.08), (152.08, 167.08))
CLIP_D = RIM_H / 2                   # depth of the 45 degree wedge: it spans the rim height
CLIP_Z = Z_SPLIT - RIM_H / 2         # height of its edge
CLIP_CHAMFER = 0.7                   # lead-in under the groove in the lid

# ------------------------------------------------------------------ light pipe
LED_X, LED_Y = 123.598, -75.104
LED_HOLE_D = 2.9
LED_HEAD_D, LED_HEAD_DEPTH = 3.4, 0.4     # counterbore for the head of the light pipe
LED_BOSS_D, LED_BOSS_H = 7.9, 2.0         # boss around the hole under the lid
LED_BOSS_FILLET = 1.0


# ================================================================== helpers

def box(x0, x1, y0, y1, z0, z1) -> Part:
    return Pos(x0, y0, z0) * Box(x1 - x0, y1 - y0, z1 - z0, align=Align.MIN)


def cyl(x, y, r, z0, z1) -> Part:
    return Pos(x, y, z0) * Cylinder(r, z1 - z0, align=(Align.CENTER, Align.CENTER, Align.MIN))


def prism(pts, z0, z1) -> Part:
    """Polygon of (x, y) points, extruded from z0 to z1."""
    return Pos(0, 0, z0) * extrude(make_face(Polyline(*pts, close=True)), z1 - z0, dir=(0, 0, 1))


def prism_yz(pts, x0, x1) -> Part:
    """Polygon of (y, z) points, extruded from x0 to x1."""
    return extrude(make_face(Polyline(*[(x0, y, z) for y, z in pts], close=True)), x1 - x0, dir=(1, 0, 0))


def side_outline(steps, x_in0, x_in1):
    """Outlines of the two short sides between the corner steps, out to the box side."""
    a, b = steps["x0y1"], steps["x0y0"]
    left = [(OX0, a[1]), (a[0], a[1]), (a[0], a[2]), (x_in0, a[2]),
            (x_in0, b[2]), (b[0], b[2]), (b[0], b[1]), (OX0, b[1])]
    a, b = steps["x1y1"], steps["x1y0"]
    right = [(OX1, a[1]), (a[0], a[1]), (a[0], a[2]), (x_in1, a[2]),
             (x_in1, b[2]), (b[0], b[2]), (b[0], b[1]), (OX1, b[1])]
    return left, right


def slot_y(xc, size, y0, y1) -> Part:
    """Rounded-rectangle tunnel along Y."""
    w, h, r = size
    return fillet((Pos(xc, (y0 + y1) / 2, USB_Z) * Box(w, y1 - y0, h)).edges().filter_by(Axis.Y), r)


def roof(x0, x1, y_base, inward, depth) -> Part:
    """Roof-shaped snap wedge: its edge lies `depth` from y_base in the direction
    `inward` (+1 / -1 in y), at height CLIP_Z. All four sides slope at 45 degrees, so
    it prints without support. x0, x1 and the full height are at y_base."""
    y1 = y_base + inward * depth
    plan = prism([(x0, y_base), (x1, y_base), (x1 - depth, y1), (x0 + depth, y1)],
                 CLIP_Z - depth, CLIP_Z + depth)
    return plan & prism_yz([(y_base, CLIP_Z - depth), (y_base, CLIP_Z + depth), (y1, CLIP_Z)], x0, x1)


# ================================================================== bottom

def flange(side) -> Part:
    """Screw flange on the left (-1) or right (+1) side."""
    xb = OX0 if side < 0 else OX1
    dx, dy = FLANGE_SLOPE
    x1, x2 = xb + side * dx, xb + side * FLANGE_W
    ya, yb = OY1 - dy, OY0 + dy

    def arc(p, q):
        return RadiusArc(p, q, FLANGE_R if side > 0 else -FLANGE_R)

    a = (x1, ya), (x2, ya - FLANGE_CORNER)
    b = (x2, yb + FLANGE_CORNER), (x1, yb)
    edges = [Line((xb, OY1), a[0]), arc(*a), Line(a[1], b[0]), arc(*b), Line(b[1], (xb, OY0)),
             Line((xb, OY0), (xb, OY1))]
    return Pos(0, 0, Z_BOT) * extrude(make_face(edges), Z_FLOOR - Z_BOT, dir=(0, 0, 1))


def make_bottom() -> Part:
    # floor slab with the flanges, top edges of the flanges and screw holes rounded
    slab = box(OX0, OX1, OY0, OY1, Z_BOT, Z_FLOOR) + flange(-1) + flange(1)
    for x in HOLE_X:
        for y in HOLE_Y:
            slab -= cyl(x, y, HOLE_D / 2, Z_BOT - 1, Z_FLOOR + 1)
    rim = [e for e in slab.edges().filter_by_position(Axis.Z, Z_FLOOR - 1e-3, Z_FLOOR + 1e-3)
           if not OX0 - 1e-2 < e.center().X < OX1 + 1e-2]
    slab = fillet(rim, FLANGE_FILLET)

    # walls and ledge
    b = box(OX0, OX1, OY0, OY1, Z_FLOOR, Z_SPLIT)
    b = fillet(b.edges().filter_by(Axis.Z), CORNER_R)
    b -= box(CX0, CX1, CY0, CY1, Z_LEDGE, Z_SPLIT + 1)
    b -= box(CX0 + LEDGE, CX1 - LEDGE, CY0 + LEDGE, CY1 - LEDGE, Z_FLOOR - 1, Z_LEDGE + 1)
    b += slab

    # short sides: low walls between the stepped corners
    for outline in side_outline(STEP_BOTTOM, CX0, CX1):
        b -= prism(outline, Z_SILL, Z_SPLIT + 1)

    # USB and UART openings
    for x in USB_X:
        b -= slot_y(x, USB_HOLE, CY1 - 1, OY1 + 1)
        b -= slot_y(x, USB_RECESS, OY1 - USB_RECESS_DEPTH, OY1 + USB_RECESS_DEPTH)

    # snap wedges on the long walls
    for x0, x1 in CLIP_X:
        b += roof(x0, x1, CY1, -1, CLIP_D) + roof(x0, x1, CY0, 1, CLIP_D)
    return b


# ================================================================== top

RIB_END = RIB_POLES[-1][0] + 2        # untrimmed length of a rib
RIB_FOOT = Z_LID_SILL - 2             # untrimmed underside


def rib_block(yc, side, posts) -> Part:
    """Rib before trimming: a full block, with the post behind it just as deep."""
    def x(d):
        return CX0 + d if side < 0 else CX1 - d
    y0, y1 = next(p for p in posts if p[0] < yc < p[1])
    xa, xb = sorted((x(0), x(RIB_END)))
    xc, xd = sorted((x(0), x(-WALL)))
    return (box(xa, xb, yc - RIB_T / 2, yc + RIB_T / 2, RIB_FOOT, Z_SPLIT)
            + box(xc, xd, y0, y1, RIB_FOOT, Z_CONN))


def rib_trim(yc, side) -> Part:
    """Everything below the free edge of a rib and below the post behind it. Trimming
    after the fillets matters: the free edge starts tangent to the underside of the
    post, and a fillet that runs out there gives a broken solid."""
    def xz(d, z):
        return (CX0 + d if side < 0 else CX1 - d, yc, z)

    curve = BSpline([xz(*p) for p in RIB_POLES], RIB_KNOTS, degree=5)
    rest = Polyline(curve @ 1, xz(RIB_END + 1, Z_SPLIT), xz(RIB_END + 1, RIB_FOOT - 1),
                    xz(-WALL - 1, RIB_FOOT - 1), xz(-WALL - 1, Z_LID_SILL), curve @ 0)
    return extrude(make_face([curve, *rest.edges()]), RIB_T / 2 + RIB_FILLET + 2, both=True)


def make_rim() -> Part:
    """Rim under the lid that drops into the bottom part, with the snap grooves.
    The short sides of the lid stand in the openings of the bottom part, so the rim
    runs flush with them there and keeps RIM_CLR only in the corners."""
    def outline(inset):
        y0, y1 = CY0 + RIM_CLR[1] + inset, CY1 - RIM_CLR[2] - inset
        r = box(CX0 + RIM_CLR[0] + inset, CX1 - RIM_CLR[0] - inset, y0, y1, Z_RIM, Z_SPLIT)
        left, right = STEP_TOP["x0y0"][2] + inset, STEP_TOP["x0y1"][2] - inset
        r += box(CX0 + inset, XC, left, right, Z_RIM, Z_SPLIT)
        left, right = STEP_TOP["x1y0"][2] + inset, STEP_TOP["x1y1"][2] - inset
        return r + box(XC, CX1 - inset, left, right, Z_RIM, Z_SPLIT)

    rim = outline(0) - outline(RIM_T)
    slab = box(OX0, OX1, OY0, OY1, Z_RIM, Z_SPLIT)
    # Grooves for the wedges, RIM_CLR[2] clear of them on both sides. Behind a groove
    # the rim bulges inwards, so that it stays RIM_T thick there.
    for x0, x1 in CLIP_X:
        for y_wall, inward in ((CY1, -1), (CY0, 1)):
            y = y_wall + inward * RIM_CLR[2]
            grow = RIM_T * 2 ** 0.5
            shift = grow - RIM_T            # the bulge starts at the inner face of the rim
            rim += roof(x0 - shift, x1 + shift, y + inward * RIM_T, inward, CLIP_D + shift) & slab
        for y_wall, inward in ((CY1, -1), (CY0, 1)):
            y = y_wall + inward * RIM_CLR[2]
            rim -= roof(x0, x1, y, inward, CLIP_D)
            # lead-in: chamfer where the groove meets the underside of the rim
            c = CLIP_CHAMFER
            s = c / 2 ** 0.5
            lead = prism_yz([(y, Z_RIM), (y + inward * c, Z_RIM), (y + inward * s, Z_RIM + s)], x0, x1)
            rim -= lead & prism([(x0, y), (x1, y), (x1 - c, y + inward * c), (x0 + c, y + inward * c)],
                                Z_RIM, Z_SPLIT)
    return rim


def make_top() -> Part:
    plate = box(OX0, OX1, OY0, OY1, Z_SPLIT, Z_TOP)
    plate = fillet(plate.edges().filter_by(Axis.Z), CORNER_R)
    plate = fillet(plate.faces().sort_by(Axis.Z)[-1].edges(), TOP_FILLET)
    t = plate + make_rim()

    # short sides: closed above the connectors, posts between them
    for outline, posts in zip(side_outline(STEP_TOP, CX0, CX1), (POSTS_X0, POSTS_X1)):
        t += prism(outline, Z_CONN, Z_SPLIT)
        x0, x1 = sorted((outline[0][0], outline[3][0]))
        for y0, y1 in posts:
            t += box(x0, x1, y0, y1, Z_LID_SILL, Z_CONN)

    # ribs behind the posts, rounded where they meet the lid, then trimmed to shape
    ribs = [(y, -1, POSTS_X0) for y in RIB_Y_X0] + [(y, 1, POSTS_X1) for y in RIB_Y_X1]
    for r in ribs:
        t += rib_block(*r)
    t = fillet(rib_root_edges(t), RIB_FILLET)
    for y, side, _ in ribs:
        t -= rib_trim(y, side)

    # boss and stepped hole for the light pipe
    boss = cyl(LED_X, LED_Y, LED_BOSS_D / 2, Z_SPLIT - LED_BOSS_H, Z_SPLIT)
    t += boss
    root = [e for e in t.edges().filter_by(GeomType.CIRCLE)
            if abs(e.radius - LED_BOSS_D / 2) < 1e-3 and abs(e.center().Z - Z_SPLIT) < 1e-3]
    t = fillet(root, LED_BOSS_FILLET)
    t -= cyl(LED_X, LED_Y, LED_HOLE_D / 2, 0, Z_TOP + 1)
    t -= cyl(LED_X, LED_Y, LED_HEAD_D / 2, Z_TOP - LED_HEAD_DEPTH, Z_TOP + 1)
    return t


def rib_root_edges(t: Part):
    """Edges where the flat sides of the untrimmed ribs meet the lid."""
    planes = [y + s * RIB_T / 2 for y in RIB_Y_X0 + RIB_Y_X1 for s in (-1, 1)]
    ends = (CX0 + RIB_END, CX1 - RIB_END)

    def is_root(e):
        a, b = e.start_point(), e.end_point()
        return (any(abs(a.Y - y) < 1e-4 and abs(b.Y - y) < 1e-4 for y in planes)
                and max(a.Z, b.Z) > RIB_FOOT + 1e-3                             # not the underside
                and not any(abs(a.X - x) < 1e-3 and abs(b.X - x) < 1e-3 for x in ends))
    return [e for e in t.edges().filter_by(GeomType.LINE) if is_root(e)]


# ================================================================== export

def export(bottom: Part, top: Part):
    OUT.mkdir(exist_ok=True)
    export_step(bottom, OUT / "enclosure_bottom.step")
    export_step(top, OUT / "enclosure_top.step")
    bottom.label, bottom.color = "bottom", Color(0.82, 0.47, 0.22)
    top.label, top.color = "top", Color(0.93, 0.93, 0.93)
    export_step(Compound(label="enclosure", children=[bottom, top]), OUT / "enclosure_assembly.step")
    # print orientation: bottom floor down, top upside down (top face on the bed)
    flipped = Rot(180, 0, 0) * top
    for part, name in ((bottom, "bottom"), (flipped, "top")):
        part = Pos(-part.bounding_box().min) * part
        export_stl(part, OUT / f"enclosure_{name}.stl", tolerance=0.02, angular_tolerance=0.1)


def summary(bottom: Part, top: Part):
    print(f"box     : {OX1 - OX0:.1f} x {OY1 - OY0:.1f} x {Z_TOP - Z_BOT:.1f} mm, "
          f"{OX1 - OX0 + 2 * FLANGE_W:.1f} mm wide over the flanges")
    for name, part in (("bottom", bottom), ("top", top)):
        print(f"{name:8s}: {part.volume / 1000:.3f} cm3, {len(part.solids())} solid(s), valid: {part.is_valid}")


def view(bottom: Part, top: Part, pcb_step=None):
    """Show the parts in OCP CAD Viewer: the lid with its label, and the PCB in colour."""
    try:
        from ocp_vscode import Collapse, ImageFace, show
    except ImportError:
        print("ocp_vscode not installed; skipping the viewer (pip install ocp_vscode)")
        return
    lid = {"top": top}
    try:
        import print_label
        _, (x, y, _, _) = print_label.read_label()
        # placed by its upper left corner; KiCad's y points down
        with tempfile.TemporaryDirectory() as folder:
            picture = Path(folder) / "label.png"
            print_label.picture(picture, "white")     # the viewer shows transparent as black
            lid["label"] = ImageFace(str(picture), scale=25.4 / print_label.PNG_DPI,
                                     location=Location((x, -y, Z_TOP + 0.05)), name="label")
    except FileNotFoundError:
        print("rsvg-convert not installed; showing the lid without its label (apt install librsvg2-bin)")
    shown, names = [bottom, lid], ["bottom", "lid"]
    if pcb_step:
        import pcb_colours
        shown.append(pcb_colours.load(pcb_step, Z_LEDGE))
        names.append("pcb")
    show(*shown, names=names, collapse=Collapse.ROOT)


if __name__ == "__main__":
    bottom, top = make_bottom(), make_top()
    summary(bottom, top)
    export(bottom, top)
    print("written to", OUT)
    pcb_step, ok = (sys.argv[1] if len(sys.argv) > 1 else None), True
    if pcb_step:
        import check_fit
        ok = check_fit.run(pcb_step, bottom, top, sys.modules[__name__])
    view(bottom, top, pcb_step)
    sys.exit(0 if ok else 1)
