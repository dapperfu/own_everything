"""Pack indexed CAD geometry for the shared WebGL viewer."""

import numpy as np


def feature_segments(coords, faces, areas):
    """Keep crease and boundary segments in a mesh without kernel edge records."""
    vertices, weld = np.unique(coords, axis=0, return_inverse=True)
    triangles = weld.reshape(-1)[faces]
    pairs = triangles[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    pairs.sort(axis=1)
    order = np.lexsort((pairs[:, 1], pairs[:, 0]))
    pairs = pairs[order]
    starts = np.r_[0, np.flatnonzero(np.any(pairs[1:] != pairs[:-1], axis=1)) + 1]
    counts = np.diff(np.r_[starts, len(pairs)])
    crease = counts != 2
    adjacent = starts[~crease]
    normals = areas / np.maximum(np.linalg.norm(areas, axis=1)[:, None], 1e-12)
    dots = np.einsum('ij,ij->i', normals[order[adjacent] // 3], normals[order[adjacent+1] // 3])
    crease[~crease] = dots < .87
    edges = pairs[starts[crease]]
    return vertices[edges[edges[:, 0] != edges[:, 1]]]


def mesh_record(blob, shape, quantum, *, edges=False):
    points = np.asarray(shape['v'], dtype=float)
    faces = np.asarray(shape['f'], dtype=int)
    coords = np.rint(points / quantum)
    if np.abs(coords).max() > 32767:
        raise ValueError('The edited solid exceeds the board viewer coordinate range.')
    coords = coords.astype('<i2')
    normals = np.zeros_like(points)
    tri = points[faces]
    areas = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for column in faces.T:
        np.add.at(normals, column, areas)
    normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-12)
    start = len(blob)
    big = len(points) > 65535
    arrays = [coords, (normals * 127).round().astype('i1'), faces.astype('<u4' if big else '<u2')]
    count = 0
    if edges:
        segments = feature_segments(coords, faces, areas)
        count = len(segments)
        arrays.extend([np.full(count, 2, dtype='<u2'), segments])
    for array in arrays:
        blob.extend(array.tobytes())
        blob.extend(bytes(-len(blob) % 4))
    return dict(off=start, nv=len(points), nt=len(faces), big=big, ne=count, nep=2*count)
