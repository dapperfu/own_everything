"""Measure the binary STLs inside downloaded workshop bed ZIPs against their setup files."""
import argparse
import json
from pathlib import Path
import struct
from zipfile import ZipFile

import numpy as np


TRIANGLE = np.dtype([("normal", "<f4", (3,)), ("vertices", "<f4", (3, 3)), ("attribute", "<u2")])
EPSILON = 0.002  # mm, for packed float32 vertices and rounded placement dimensions


def check(path):
    with ZipFile(path) as archive:
        setup = json.loads(archive.read("setup.json"))
        mesh = archive.read("bed.stl")
    if len(mesh) < 84:
        raise ValueError(f"{path}: missing binary STL header")
    count = struct.unpack_from("<I", mesh, 80)[0]
    if not count or len(mesh) != 84 + count * TRIANGLE.itemsize:
        raise ValueError(f"{path}: incomplete binary STL")
    points = np.frombuffer(mesh, dtype=TRIANGLE, count=count, offset=84)["vertices"]
    if not np.isfinite(points).all() or setup["units"] != "mm":
        raise ValueError(f"{path}: invalid vertices or units")
    triangle_min, triangle_max = points.min(axis=1), points.max(axis=1)
    owners = np.zeros(count, dtype=np.int32)
    volume = np.asarray(setup["machine"]["volume"], dtype=float)
    clearance = float(setup["machine"]["clearance"])
    if (volume.shape != (3,) or not np.isfinite(volume).all() or np.any(volume <= 0)
            or not np.isfinite(clearance) or clearance < 0):
        raise ValueError(f"{path}: invalid machine envelope or clearance")
    boxes = []
    items = set()
    for part in setup["placed"]:
        key = (part["id"], part["copy"])
        low = np.array([part["x"], part["y"], 0.])
        high = low + [part["w"], part["d"], part["h"]]
        if key in items or not np.isfinite([low, high]).all() or np.any(high <= low):
            raise ValueError(f"{path}: invalid placement for {key}")
        if (np.any(low[:2] < clearance - EPSILON) or np.any(high[:2] > volume[:2] - clearance + EPSILON)
                or high[2] > volume[2] + EPSILON):
            raise ValueError(f"{path}: {key} exceeds the machine envelope or bed margin")
        for other_low, other_high in boxes:
            separation = np.maximum(low[:2] - other_high[:2], other_low[:2] - high[:2])
            if separation.max() < clearance - EPSILON:
                raise ValueError(f"{path}: insufficient clearance beside {key}")
        inside = ((triangle_min >= low - EPSILON) & (triangle_max <= high + EPSILON)).all(axis=1)
        if not inside.any():
            raise ValueError(f"{path}: {key} has no STL geometry")
        actual_min, actual_max = triangle_min[inside].min(axis=0), triangle_max[inside].max(axis=0)
        if not (np.allclose(actual_min, low, atol=EPSILON, rtol=0)
                and np.allclose(actual_max, high, atol=EPSILON, rtol=0)):
            raise ValueError(f"{path}: geometry extents do not match {key}")
        owners += inside
        boxes.append((low, high))
        items.add(key)
    if np.any(owners != 1):
        raise ValueError(f"{path}: STL triangles fall outside a placement or belong to two placements")
    return setup, items, count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packages", nargs="+", type=Path, help="Bed ZIPs downloaded for a single revision and kit")
    args = parser.parse_args()
    seen = set()
    run = None
    for path in args.packages:
        setup, placed, triangles = check(path)
        key = (setup["project"], setup["revision"], setup["kit"])
        if run is not None and run != key:
            parser.error("Choose bed packages from the same project, revision and kit")
        if seen & placed:
            parser.error(f"Duplicated component copies across beds: {sorted(seen & placed)}")
        run = key
        seen.update(placed)
        print(f"{path.name}: {len(placed)} placements, {triangles} triangles, {setup['material']}")
    print(f"Verified {len(seen)} placed copies on {len(args.packages)} bed(s) at revision {run[1]}.")


if __name__ == "__main__":
    main()
