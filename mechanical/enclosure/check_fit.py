"""Fit check for enclosure.py against the KiCad STEP export of the PCB.

Checks that no PCB component touches the enclosure, that the two parts do not overlap
when closed, and that the board and then the lid can be pushed straight down. Returns
whether everything passed.

The board is checked where it ends up: resting on the ledge, 0.15 mm below its place
in the KiCad STEP. The lid holds it down there.
"""

from build123d import *
from build123d.topology import Shape
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common
from OCP.gp import gp_Trsf, gp_Vec
from OCP.TopLoc import TopLoc_Location

PCB_BODY = "tv_slider_PCB"     # label of the board itself in the KiCad STEP
EPS = 1e-3                     # mm3; smaller overlaps are numerical noise

# Contacts of the original design that are accepted, as the largest overlap in mm3 per
# component. They are reported, but do not fail the check.
KNOWN = {
    # C18 stands 0.36 mm into the inner face of the lid's rim, over the top 1 mm of the can
    ("top", "CP_Elec_8x119"): 0.7,
}


def relocated(s, loc: TopLoc_Location):
    """s moved by loc. Only the OpenCASCADE location changes, which is instant;
    build123d's moved() copies the whole shape and took half a second per call."""
    return Shape.cast(s.wrapped.Moved(loc))


def up(s, dz):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(0, 0, dz))
    return relocated(s, TopLoc_Location(t))


def load_parts(path, seat=0.0):
    """Return [(name, shape)] for every component of the PCB, placed in the global frame
    and moved by seat in z.

    A leaf of the imported assembly carries only its own location; the component's
    placement on the board is its parent's (global) location."""
    pcb = import_step(path)
    parts = [(leaf.label, relocated(leaf, leaf.parent.global_location.wrapped) if leaf.parent is not None
              else leaf) for leaf in pcb.leaves]
    return pcb, [(name, up(s, seat)) for name, s in parts]


def bbox(s) -> BoundBox:
    return s.bounding_box(optimal=False)     # the optimal box is several times slower


def overlaps(a: BoundBox, b: BoundBox) -> bool:
    return not (a.max.X < b.min.X or a.min.X > b.max.X or a.max.Y < b.min.Y or a.min.Y > b.max.Y
                or a.max.Z < b.min.Z or a.min.Z > b.max.Z)


def common(a, b) -> list:
    """Solids shared by a and b. Calls OpenCASCADE directly: build123d's & gives the same
    volumes but took up to 8x longer on the larger components."""
    if not overlaps(bbox(a), bbox(b)):
        return []
    op = BRepAlgoAPI_Common(a.wrapped, b.wrapped)
    if not op.IsDone():
        raise RuntimeError("OpenCASCADE could not intersect two shapes")
    return [s for s in Compound(op.Shape()).solids() if abs(s.volume) > EPS]


def volume(solids) -> float:
    return sum(abs(s.volume) for s in solids)


def block(x0, x1, y0, y1, z0, z1):
    return Pos(x0, y0, z0) * Solid.make_box(x1 - x0, y1 - y0, z1 - z0)


def is_sound(part) -> bool:
    """Whether booleans with this part can be trusted: cut it into cells and compare
    their total volume with the whole. OpenCASCADE can call a solid valid and still
    return nothing where it is broken, which would pass as "no collision"."""
    b, n = bbox(part), (4, 4, 3)
    lo, d = [v - 0.01 for v in b.min], [(v + 0.02) / k for v, k in zip(b.size, n)]
    total = sum(volume(common(part, block(*(v for a, i in enumerate(c) for v in
                                            (lo[a] + i * d[a], lo[a] + (i + 1) * d[a])))))
                for c in ((i, j, k) for i in range(n[0]) for j in range(n[1]) for k in range(n[2])))
    return abs(total - part.volume) < 0.1


def columns(parts, enclosure) -> list:
    """The piece of the enclosure straight above and below each component. Checking
    against that instead of the whole part is what makes the check fast."""
    e, out = bbox(enclosure), []
    for _, s in parts:
        b = bbox(s)
        out.append(common(enclosure, block(b.min.X - 0.1, b.max.X + 0.1, b.min.Y - 0.1, b.max.Y + 0.1,
                                           e.min.Z - 1, e.max.Z + 1)))
    return out


def run(step_path, bottom: Part, top: Part, m):
    """Print the fit report; returns (pcb, ok)."""
    bottom_, top_ = bottom.solids()[0], top.solids()[0]
    seat = m.Z_LEDGE
    pcb, parts = load_parts(step_path, seat)
    print(f"\nloaded {len(parts)} PCB components, board on the ledge at z {seat:.2f}")
    ok = len(parts) > 0 and len(bottom.solids()) == 1 and len(top.solids()) == 1
    for tag, enc in (("bottom", bottom_), ("top", top_)):
        if not is_sound(enc):
            print(f"  {tag}: broken solid, the checks below cannot be trusted")
            ok = False

    in_bottom, in_top = columns(parts, bottom_), columns(parts, top_)
    touching = False
    for (nm, s), *cols in zip(parts, in_bottom, in_top):
        for tag, col in zip(("bottom", "top"), cols):
            v = volume(c for e in col for c in common(s, e))
            if v > EPS:
                known = v <= KNOWN.get((tag, nm), 0)
                print(f"  {'known contact' if known else 'collision'} {tag:6s} x {nm:30s} {v:8.3f} mm3")
                touching |= not known
    if not touching:
        print("  no collisions")
    overlap = volume(common(bottom_, top_))
    print(f"  bottom x top overlap: {overlap:.3f} mm3")
    ok &= not touching and overlap <= EPS

    board = [s for nm, s in parts if nm == PCB_BODY]
    ok &= len(board) == 1
    for s in board:
        print(f"  ledge -> PCB: {bottom.distance_to(s):.3f} mm, lid -> PCB: {top.distance_to(s):.3f} mm")

    ok &= assembly_path(parts, in_bottom, in_top, bottom_, top_, m)
    print("\nFIT CHECK " + ("PASSED" if ok else "FAILED"))
    return Compound(label="pcb", children=[s for _, s in parts]), ok


def assembly_path(parts, in_bottom, in_top, bottom, top, m) -> bool:
    """Move the board straight down into the bottom part (the plug connectors sit too
    closely in their openings to tilt it in), then the lid straight down onto both. Only
    the snap wedges may be touched on the way: the long walls spring aside there."""
    print("  assembly path (vertical insertion):")
    lifts = [0.25 + 0.75 * i for i in range(24)]         # 0.25 .. 17.5 mm above seated

    def report(what, contacts):
        """contacts: (component, mm above seated, shared solid)"""
        flex, other = 0.0, []
        for nm, pos, c in contacts:
            b = bbox(c)
            at_clip = (any(x0 - 0.5 < b.min.X and b.max.X < x1 + 0.5 for x0, x1 in m.CLIP_X)
                       and min(abs(b.max.Y - m.CY1), abs(b.min.Y - m.CY0)) < m.CLIP_D)
            if at_clip and b.size.Y < m.CLIP_D:
                flex = max(flex, b.size.Y)
            elif abs(c.volume) > KNOWN.get(("top", nm), 0):
                other.append((nm, pos, [round(v, 1) for v in (*b.min, *b.max)]))
        print(f"    {what:20s}:", f"BLOCKED {other[:5]}" if other else
              f"clear, each snap wedge gives way {flex:.2f} mm" if flex else "clear")
        return not other

    ok = report("board into bottom", [(nm, dz, c) for (nm, s), col in zip(parts, in_bottom)
                                      for dz in lifts for e in col for c in common(up(s, dz), e)])
    ok &= report("lid onto board", [(nm, dz, c) for (nm, s), col in zip(parts, in_top)
                                    for dz in lifts for e in col for c in common(s, up(e, dz))])
    ok &= report("lid onto bottom", [("lid", dz, c) for dz in lifts for c in common(up(top, dz), bottom)])
    return ok
