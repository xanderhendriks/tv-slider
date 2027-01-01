"""
render_previews.py - PNG previews of the enclosure, for the release notes.

Renders into enclosure/out/, with the label on the lid and, when its STEP export is
given, the PCB inside:
  enclosure_closed.png   from the side of the power, motor and shaft encoder connectors
  enclosure_open.png     lid lifted, from the USB side

Run enclosure/print_label.py first: it makes the picture of the label.
Rendering is off-screen with VTK on OSMesa (software OpenGL), so it needs no
display or GPU: pip install vtk, apt install libosmesa6.

Run:  python render_previews.py [path/to/tv_slider.step]
"""

import os
import sys
from pathlib import Path

# Software rendering through OSMesa, chosen up front so VTK does not try X or EGL first.
os.environ.setdefault("VTK_DEFAULT_OPENGL_WINDOW", "vtkOSOpenGLRenderWindow")

import numpy as np
import vtk
from build123d import Location
from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "enclosure"))

import enclosure
import print_label

SIZE = (2000, 1500)          # render size; the PNG is then cropped to the model
MARGIN = 0.03                # margin around the model, as a fraction of the render size


# ================================================================== rendering

def polydata(shape, tolerance):
    """Triangulate a build123d shape into VTK polygon data (None if it has no faces)."""
    verts, tris = shape.tessellate(tolerance, angular_tolerance=0.2)
    if not tris:
        return None
    pts = vtk.vtkPoints()
    pts.SetData(numpy_to_vtk(np.array([(v.X, v.Y, v.Z) for v in verts], dtype=np.float64), deep=True))
    offsets = np.arange(0, 3 * len(tris) + 1, 3, dtype=np.int64)
    polys = vtk.vtkCellArray()
    polys.SetData(numpy_to_vtkIdTypeArray(offsets, deep=True),
                  numpy_to_vtkIdTypeArray(np.array(tris, dtype=np.int64).ravel(), deep=True))
    pd = vtk.vtkPolyData()
    pd.SetPoints(pts)
    pd.SetPolys(polys)
    return pd


def actors(shape, color, opacity=1.0, tolerance=0.05):
    """A shaded surface plus dark feature edges, for a crisp CAD look."""
    pd = polydata(shape, tolerance)
    if pd is None:
        return []
    normals = vtk.vtkPolyDataNormals()
    normals.SetInputData(pd)
    normals.SetFeatureAngle(30)
    normals.SplittingOn()
    surface = vtk.vtkPolyDataMapper()
    surface.SetInputConnection(normals.GetOutputPort())
    a = vtk.vtkActor()
    a.SetMapper(surface)
    p = a.GetProperty()
    p.SetColor(*color)
    p.SetOpacity(opacity)
    p.SetAmbient(0.25)
    p.SetDiffuse(0.75)
    p.SetSpecular(0.15)
    p.SetSpecularPower(20)

    edges = vtk.vtkFeatureEdges()
    edges.SetInputConnection(normals.GetOutputPort())
    edges.SetFeatureAngle(30)
    edges.BoundaryEdgesOn()
    edges.FeatureEdgesOn()
    edges.ManifoldEdgesOff()
    edges.NonManifoldEdgesOff()
    edge_mapper = vtk.vtkPolyDataMapper()
    edge_mapper.SetInputConnection(edges.GetOutputPort())
    edge_mapper.ScalarVisibilityOff()
    e = vtk.vtkActor()
    e.SetMapper(edge_mapper)
    e.GetProperty().SetColor(*(c * 0.35 for c in color))
    e.GetProperty().SetOpacity(opacity)
    e.GetProperty().SetLineWidth(1.0)
    return [a, e]


def label_actor(dz=0.0):
    """The printed label (out/enclosure_label.png) as a textured rectangle on the top face."""
    _, (x, y, w, h) = print_label.read_label()
    reader = vtk.vtkPNGReader()
    reader.SetFileName(str(print_label.OUT / "enclosure_label.png"))
    texture = vtk.vtkTexture()
    texture.SetInputConnection(reader.GetOutputPort())
    texture.InterpolateOn()
    texture.MipmapOn()
    plane = vtk.vtkPlaneSource()         # KiCad y points down, the model's y up
    z = enclosure.Z_TOP + 0.05 + dz
    plane.SetOrigin(x, -(y + h), z)
    plane.SetPoint1(x + w, -(y + h), z)
    plane.SetPoint2(x, -y, z)
    mapper = vtk.vtkPolyDataMapper()
    mapper.SetInputConnection(plane.GetOutputPort())
    a = vtk.vtkActor()
    a.SetMapper(mapper)
    a.SetTexture(texture)
    a.GetProperty().LightingOff()
    return a


def render(items, path, direction, up=(0, 0, 1), extra=()):
    """Render [(shape, rgb, opacity, tolerance)] seen from `direction` (towards the
    model centre) into a PNG with a transparent background, cropped to the model."""
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    ren.SetBackgroundAlpha(0.0)
    ren.SetUseDepthPeeling(1)
    ren.SetMaximumNumberOfPeels(8)
    ren.UseFXAAOn()
    for shape, color, opacity, tol in items:
        for a in actors(shape, color, opacity, tol):
            ren.AddActor(a)
    for a in extra:
        ren.AddActor(a)
    light_kit = vtk.vtkLightKit()
    light_kit.AddLightsToRenderer(ren)

    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetAlphaBitPlanes(1)
    win.SetMultiSamples(0)
    win.AddRenderer(ren)
    win.SetSize(*SIZE)

    cam = ren.GetActiveCamera()
    d = np.array(direction, dtype=float)
    cam.SetFocalPoint(0, 0, 0)
    cam.SetPosition(*(-d / np.linalg.norm(d)))
    cam.SetViewUp(*up)
    ren.ResetCamera()
    ren.ResetCameraClippingRange()
    win.Render()

    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.SetInputBufferTypeToRGBA()
    w2i.ReadFrontBufferOff()
    w2i.Update()

    # crop to the pixels the model covers (alpha > 0), plus a margin
    img = w2i.GetOutput()
    w, h, _ = img.GetDimensions()
    alpha = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(h, w, 4)[:, :, 3]
    ys, xs = np.nonzero(alpha)
    pad = int(MARGIN * max(w, h))
    crop = vtk.vtkExtractVOI()
    crop.SetInputData(img)
    crop.SetVOI(max(xs.min() - pad, 0), min(xs.max() + pad, w - 1),
                max(ys.min() - pad, 0), min(ys.max() + pad, h - 1), 0, 0)

    writer = vtk.vtkPNGWriter()
    writer.SetFileName(str(path))
    writer.SetInputConnection(crop.GetOutputPort())
    writer.Write()
    print("rendered", path.name)


# ================================================================== the design

ORANGE, WHITE = (0.82, 0.47, 0.22), (0.93, 0.93, 0.93)


def pcb_colour(name):
    if name == "tv_slider_PCB":
        return (0.1, 0.35, 0.2)
    if "Phoenix" in name:
        return (0.2, 0.55, 0.3)
    if "ESP32" in name:
        return (0.3, 0.3, 0.34)
    return (0.7, 0.7, 0.7)


def enclosure_views(pcb_step=None):
    out = enclosure.OUT
    bottom, top = enclosure.make_bottom(), enclosure.make_top()
    items = [(bottom, ORANGE, 1.0, 0.03)]
    if pcb_step:
        import check_fit
        _, parts = check_fit.load_parts(pcb_step, enclosure.Z_LEDGE)
        # the silkscreen and solder mask layers only clutter the edges
        items += [(s, pcb_colour(n), 1.0, 0.05) for n, s in parts
                  if "silkscreen" not in n and "soldermask" not in n]
    render(items + [(top, WHITE, 1.0, 0.03)], out / "enclosure_closed.png",
           direction=(-1.0, 1.3, -1.3), extra=[label_actor()])
    lift = 35
    render(items + [(top.moved(Location((0, 0, lift))), WHITE, 1.0, 0.03)], out / "enclosure_open.png",
           direction=(-0.8, -1.5, -0.8), extra=[label_actor(lift)])


if __name__ == "__main__":
    enclosure_views(sys.argv[1] if len(sys.argv) > 1 else None)
