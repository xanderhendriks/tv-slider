"""The PCB in the colours of its KiCad STEP export, for the viewer and the previews.

build123d's import_step gives each component one colour at most. KiCad's models are
coloured per face or per solid, so this reads the colours with OpenCASCADE itself.
"""

from build123d import Color, Compound, Location
from build123d.topology import Shape
from OCP.Quantity import Quantity_ColorRGBA
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_AsciiString, TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from OCP.TDocStd import TDocStd_Document
from OCP.XCAFDoc import XCAFDoc_ColorCurv, XCAFDoc_ColorGen, XCAFDoc_ColorSurf, XCAFDoc_DocumentTool
from OCP.collections import Sequence_TDF_Label

DEFAULT = Color(0.7, 0.7, 0.7)       # faces without a colour in the STEP


def load(path, seat=0.0) -> Compound:
    """The PCB, moved by seat in z: one child per component, with one child per colour."""
    doc = TDocStd_Document(TCollection_ExtendedString("XCAF"))
    shapes = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    colours = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    reader.ReadFile(str(path))
    if not reader.Transfer(doc):
        raise RuntimeError(f"cannot read {path}")

    def colour(s):
        c = Quantity_ColorRGBA()
        for kind in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen, XCAFDoc_ColorCurv):
            if colours.GetColor(s.wrapped, kind, c):
                return Color(c)
        return None

    def name(label):
        n = TDataStd_Name()
        return (TCollection_AsciiString(n.Get()).ToCString()
                if label.FindAttribute(TDataStd_Name.GetID_s(), n) else "part")

    def by_colour(s) -> list:
        """The shape split into one compound per colour. A solid stays whole unless its
        faces differ; the colour of a face goes before that of its solid."""
        groups = {}
        for solid in s.solids():
            own = colour(solid) or colour(s) or DEFAULT
            faces = [(f, colour(f) or own) for f in solid.faces()]
            if len({tuple(c) for _, c in faces}) == 1:
                faces = [(solid, faces[0][1])]
            for f, c in faces:
                groups.setdefault(tuple(c), []).append(f)
        return list(groups.items())

    def components(label, location):
        found, parts = Sequence_TDF_Label(), []
        shapes.GetComponents_s(label, found)
        for i in range(found.Length()):
            part, ref = found.Value(i + 1), TDF_Label()
            shapes.GetReferredShape_s(part, ref)
            place = location * Location(shapes.GetLocation_s(part))
            if shapes.IsAssembly_s(ref):
                parts += components(ref, place)
                continue
            children = []
            for n, (rgba, group) in enumerate(by_colour(Shape.cast(shapes.GetShape_s(ref)))):
                # only the OpenCASCADE location changes: build123d's moved() copies the shape
                child = Shape.cast(Compound(group).wrapped.Moved(place.wrapped))
                child.label, child.color = f"colour_{n + 1}", Color(*rgba)
                children.append(child)
            parts.append(Compound(label=name(ref), children=children))
        return parts

    roots = Sequence_TDF_Label()
    shapes.GetFreeShapes(roots)
    parts = [p for i in range(roots.Length())
             for p in components(roots.Value(i + 1), Location((0, 0, seat)))]
    if not parts:
        raise RuntimeError(f"no components in {path}")
    return Compound(label="pcb", children=parts)
