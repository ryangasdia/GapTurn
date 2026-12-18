"""Generate the fixture in millimeters with CadQuery. The print files sit flat at z=0."""

import argparse
import math
from pathlib import Path

import cadquery as cq

PITCH = 54.0
TILE = 25.0
CLEARANCE = 0.35
POST = 21.0
GAPS = (1.10, 1.40)


def plate(width, length, height, z=0, radius=0):
    part = cq.Workplane("XY", origin=(0, 0, z)).box(
        width, length, height, centered=(True, True, False)
    )
    return part.edges("|Z").fillet(radius) if radius else part


def cylinder(diameter, z, height):
    return cq.Workplane("XY", origin=(0, 0, z)).circle(diameter / 2).extrude(height)


def hexagon(across_flats, z, height):
    diameter = across_flats / math.cos(math.pi / 6)
    return cq.Workplane("XY", origin=(0, 0, z)).polygon(6, diameter).extrude(height)


def pocket(part, x, base):
    """Cut one copper recess, the outward lead notch and two M4 through holes."""
    side = -1 if x < 0 else 1
    z = 5 if base else 6
    width = TILE + 2 * CLEARANCE
    part = part.cut(plate(width, width, 7, z).translate((x, 0, 0)))
    part = part.cut(plate(30, 7, 8, z).translate((x + side * 21, 0, 0)))
    for y in (-POST, POST):
        part = part.cut(cylinder(4.6, -1, 12).translate((x, y, 0)))
        if base:
            part = part.cut(hexagon(7.6, -1, 5.2).translate((x, y, 0)))
    return part


def guide(centers, wide=False):
    """The eight separate stop tiles set the gaps. The card just locates them."""
    card = plate(46 + max(centers) - min(centers), 31, 0.8, radius=3)
    for x in centers:
        card = card.cut(plate(16, 16, 3, -1, 1).translate((x, 0, 0)))
        for dx in (-10.45, 10.45):
            for y in (-10.45, 10.45):
                card = card.cut(plate(3.4, 3.4, 3, -1).translate((x + dx, y, 0)))
        tab = x + (18.5 if x >= 0 else -18.5)
        for y in ((-3, 3) if wide or x > 0 else (0,)):
            card = card.cut(cylinder(3.2, -1, 3).translate((tab, y, 0)))
    if len(centers) == 2:
        card = card.cut(plate(12, 18, 3, -1, 3))
    return card


def gauge():
    width = TILE + 2 * CLEARANCE
    part = plate(47, 36, 6, radius=3)
    part = part.cut(plate(width, width, 8, -1).translate((-6, 0, 0)))
    part = part.cut(cylinder(4.6, -1, 9).translate((15, 9, 0)))
    return part.cut(plate(3.4, 3.4, 9, -1).translate((15, -9, 0)))


def build(revision, out, flipped=False):
    centers = [0] if revision == 1 else [-PITCH / 2, PITCH / 2]
    out.mkdir(parents=True, exist_ok=True)
    (out / "print").mkdir(exist_ok=True)
    assembly = cq.Assembly(name="GapTurn")
    solids = {}

    def save(name, part):
        if flipped:
            return
        assert abs(part.val().BoundingBox().zmin) < 1e-5
        cq.exporters.export(part, str(out / "print" / (name + ".stl")),
                            tolerance=0.01, angularTolerance=0.10)
        cq.exporters.export(part, str(out / (name + ".step")))

    def add(name, part, rgb, x=0, y=0, z=0):
        shape = part.translate((x, y, z))
        assert shape.val().isValid() and len(shape.solids().vals()) == 1
        color = cq.Color(*(int(rgb[i:i+2], 16) / 255 for i in (0, 2, 4)))
        assembly.add(shape, name=name, color=color)
        solids[name] = shape.val()

    base = plate(58 + max(centers) - min(centers), 56, 10, radius=5)
    for x in centers:
        base = pocket(base, x, True)
    if revision > 1:
        base = base.cut(plate(12, 39, 13, -1, 4))
    save("base", base)
    add("base", base, "14384a")

    if revision == 3:
        save("fit_gauge", gauge())
        card = guide(centers)
        save("reversal_card", card)
        if flipped:
            card = card.rotate((0, 0, 0), (0, 0, 1), 180)
        add("card", card, "ff8037", z=15)

    for i, x in enumerate(centers):
        tag = "LR"[i] if revision > 1 else "S"
        sign = -1 if x < 0 else 1
        gap = GAPS[1 - i if flipped else i]
        # Cut in assembly coordinates, then center the lid for printing.
        blank = plate(36, 54, 10, radius=5).translate((x, 0, 0))
        lid = pocket(blank, x, False).translate((-x, 0, 0))
        save("cap_" + tag, lid)
        lid = lid.rotate((0, 0, 0), (1, 0, 0), 180)
        add("cap_" + tag, lid, "13a497", x, z=31 + gap)

        if revision < 3:
            card = guide([0], wide=(i == 1))
            save("guide_" + tag, card)
            add("guide_" + tag, card, "ff8037", x, z=15)

        for j in (-1, 1):
            for k in (-1, 1):
                add(f"{tag}_stop_{j}_{k}", plate(3, 3, gap), "dce6dc",
                    x + j * 10.45, k * 10.45, 15)
            # M4 fasteners use cylindrical thread envelopes.
            bolt = cylinder(4, 4.2, 35).union(hexagon(7, 1, 3.2))
            washer = cylinder(10, 31 + gap, 0.8).cut(cylinder(4.4, 30, 5))
            nut = cylinder(10, 31.8 + gap, 5).cut(cylinder(4, 31, 10))
            add(f"{tag}_bolt_{j}", bolt, "a5b8c4", x, j * POST)
            add(f"{tag}_washer_{j}", washer, "a5b8c4", x, j * POST)
            add(f"{tag}_nut_{j}", nut, "263342", x, j * POST)

        for label, z in (("cool", 5), ("warm", 15 + gap)):
            add(f"{tag}_{label}", plate(TILE, TILE, 10, radius=0.2), "d16c39", x, z=z)
            bead = plate(1.5, 2.2, 2, radius=0.45)
            add(f"{tag}_{label}_ntc", bead, "263342", x + sign * 13.25, z=z + 4)
        add(tag + "_coupon", plate(12, 12, gap, radius=0.25), "dce6dc", x, z=15)

    check_fit(solids)
    path = out / ("assembly_B.step" if flipped else "assembly.step")
    assembly.export(str(path))
    imported = cq.importers.importStep(str(path)).solids().vals()
    assert len(imported) == len(solids) and all(s.isValid() for s in imported)
    print(path, len(imported), "solids")


def check_fit(solids):
    """Skip disjoint bounding boxes before doing the expensive intersections."""
    parts = list(solids.items())
    for i, (name, first) in enumerate(parts):
        for other, second in parts[i+1:]:
            a, b = first.BoundingBox(), second.BoundingBox()
            overlaps = [min(getattr(a, d+"max"), getattr(b, d+"max"))
                        - max(getattr(a, d+"min"), getattr(b, d+"min")) for d in "xyz"]
            if min(overlaps) > 1e-6:
                assert first.intersect(second).Volume() < 1e-6, (name, other)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--out", type=Path, default=Path("build/cad"))
    args = parser.parse_args()
    folder = args.out / f"v{args.revision}"
    build(args.revision, folder)
    if args.revision == 3:
        build(3, folder, flipped=True)
