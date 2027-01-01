"""
print_label.py - 1:1 print sheet of the label for the top of the enclosure.

Puts label/tv_slider_label.svg, unscaled, on an A4 landscape page with crop marks
and two scale bars, and writes
  out/enclosure_label.pdf   the sheet to print
  out/enclosure_label.png   the label by itself, used for the previews

Print the PDF at 100 % / "Actual size" (not "Fit to page"), and measure the scale
bars before cutting. Cut along the crop marks and punch out the circle: the head of
the light pipe goes through it.

Needs rsvg-convert (apt: librsvg2-bin) and Arial or Liberation Sans
(apt: fonts-liberation). The fonts are embedded in the PDF.

Run:  python print_label.py
"""

import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
LABEL = HERE / "label" / "tv_slider_label.svg"

PAGE_W, PAGE_H = 297.0, 210.0        # A4 landscape
MARK_GAP, MARK_L = 2.0, 6.0          # crop marks: distance from the label, length
BAR = 100.0                          # scale bars
PNG_DPI = 300

# Printed on the sheet, to match it to its release. Set by the mechanical workflow.
REVISION = os.environ.get("MECH_VERSION", "dev")


def read_label():
    """Contents of the label SVG and its viewBox. Its size in mm must equal the
    viewBox: that is what makes it 1:1."""
    svg = LABEL.read_text(encoding="utf-8")
    head = re.search(r"<svg\b[^>]*>", svg).group(0)
    box = [float(v) for v in re.search(r'viewBox="([^"]+)"', head).group(1).split()]
    size = [float(re.search(rf'\b{a}="([\d.]+)mm"', head).group(1)) for a in ("width", "height")]
    if any(abs(s - b) > 1e-6 for s, b in zip(size, box[2:])):
        raise SystemExit(f"{LABEL.name}: size {size} mm differs from its viewBox {box[2:]}, not 1:1")
    return svg[svg.index(head) + len(head):svg.rindex("</svg>")], box


def line(x0, y0, x1, y1):
    return f'<path d="M{x0:.3f},{y0:.3f} L{x1:.3f},{y1:.3f}" style="stroke: #000; stroke-width: 0.1"/>'


def text(x, y, s, extra=""):
    return (f'<text x="{x:.3f}" y="{y:.3f}" {extra} style="fill: #000; font-size: 3px; '
            f'font-family: Arial, Liberation Sans, sans-serif; text-anchor: middle">{s}</text>')


def sheet(body, box) -> str:
    x, y, w, h = box
    x0, y0 = (PAGE_W - w) / 2, (PAGE_H - h) / 2
    x1, y1 = x0 + w, y0 + h
    page = []
    for cx, sx in ((x0, -1), (x1, 1)):
        for cy, sy in ((y0, -1), (y1, 1)):
            page.append(line(cx + sx * MARK_GAP, cy, cx + sx * (MARK_GAP + MARK_L), cy))
            page.append(line(cx, cy + sy * MARK_GAP, cx, cy + sy * (MARK_GAP + MARK_L)))
    # scale bars, one along each side of the sheet
    bx, by = (PAGE_W - BAR) / 2, y1 + 25
    page += [line(bx, by, bx + BAR, by), line(bx, by - 2, bx, by + 2), line(bx + BAR, by - 2, bx + BAR, by + 2),
             text(PAGE_W / 2, by - 1.5, f"{BAR:.0f} mm")]
    bx, by = x0 - 30, (PAGE_H - BAR) / 2
    page += [line(bx, by, bx, by + BAR), line(bx - 2, by, bx + 2, by), line(bx - 2, by + BAR, bx + 2, by + BAR),
             text(0, -1.5, f"{BAR:.0f} mm", f'transform="translate({bx:.3f},{PAGE_H / 2}) rotate(-90)"')]
    page.append(text(PAGE_W / 2, y0 - 20, f"TV Slider enclosure label, {w:g} x {h:g} mm, version {REVISION}. "
                                          "Print at 100 % and check the scale bars."))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{PAGE_W}mm" height="{PAGE_H}mm" '
            f'viewBox="0 0 {PAGE_W} {PAGE_H}">\n' + "\n".join(page) +
            f'\n<svg x="{x0:.3f}" y="{y0:.3f}" width="{w}" height="{h}" viewBox="{x} {y} {w} {h}">{body}</svg>\n</svg>\n')


def rsvg(*args, svg=None):
    subprocess.run(["rsvg-convert", *map(str, args)], input=svg.encode() if svg else None, check=True)


def picture(path, background="none"):
    """The label by itself as a PNG at PNG_DPI."""
    rsvg("-d", PNG_DPI, "-p", PNG_DPI, "-b", background, "-o", path, LABEL)


def main():
    OUT.mkdir(exist_ok=True)
    body, box = read_label()
    rsvg("-f", "pdf", "-o", OUT / "enclosure_label.pdf", svg=sheet(body, box))
    picture(OUT / "enclosure_label.png")
    print(f"label {box[2]:g} x {box[3]:g} mm -> {OUT / 'enclosure_label.pdf'}")


if __name__ == "__main__":
    main()
