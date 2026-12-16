"""Render a project card from the exact CAD scene stored with its revision."""
import gzip
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageFilter

import cad_history as cad
import projects
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'page'))
from assembly_pdf import paint
from material_appearance import natural_color
from project_view import model_up_axis


def render(db, pid, revision, output):
    _, doc = cad.rev(db, pid, revision)
    folder = cad.review_folder(pid, revision)
    appearance = folder / 'appearance.json'
    styles = json.loads(appearance.read_bytes()) if appearance.is_file() else {}
    if pid == projects.BOARD:
        # The published personal model displays the frame rear and its own kit.
        import re
        page = projects.ROOT / 'guides' / 'releases' / doc['signature'] / 'page.html'
        source = page.read_text()
        start = re.search(r'window\.BOARD\s*=\s*(?=\{)', source).end()
        data = json.JSONDecoder().raw_decode(source, start)[0]
        styles = {part['id']: part for part in data['parts']['parts']}
    scene = json.loads(gzip.decompress(cad.project_scene(db, pid, revision, 'riding')))
    yaw, pitch = np.deg2rad([36, 22])
    eye = np.array([np.cos(yaw)*np.cos(pitch), np.sin(pitch), np.sin(yaw)*np.cos(pitch)])
    up=[0,1,0]
    if model_up_axis(pid,doc,folder)=='Z':
        eye=np.array([eye[0],-eye[2],eye[1]])
        up=[0,0,1]
    right = np.cross(up, eye)
    right /= np.linalg.norm(right)
    axes = np.stack((right, -np.cross(eye, right), eye)).T
    meshes = []
    for shape in scene:
        if not shape['f']:
            continue
        style = styles.get(shape['id'], doc['parts'].get(shape['id'], {}))
        if pid == projects.BOARD and (style.get('kit') == 'public' or style.get('rear') == 'plain'):
            continue
        points = np.asarray(shape['v'], dtype=float) @ axes
        faces = np.asarray(shape['f'], dtype=np.int64)
        part = doc['parts'].get(shape['id'], {})
        color = np.asarray(natural_color(part, style, board=pid == projects.BOARD or bool(part.get('source_id') and part.get('mat'))), dtype=float)
        meshes.append((points, faces, np.clip(color[:3], 0, 1)*255))
    if not meshes:
        raise LookupError('This revision has no visible solids.')
    width, height = 720, 440
    lo = np.min([p.min(axis=0) for p, _, _ in meshes], axis=0)
    hi = np.max([p.max(axis=0) for p, _, _ in meshes], axis=0)
    scale = min((width-48)/max(1e-9, hi[0]-lo[0]), (height-40)/max(1e-9, hi[1]-lo[1]))
    canvas = np.full((height, width, 3), 249, dtype=np.uint8)
    depth = np.full((height, width), -np.inf)
    owners = np.full((height, width), -1, dtype=np.int32)
    for index, (points, faces, color) in enumerate(meshes):
        screen = (points-(lo+hi)/2)*scale + [width/2, height/2, 0]
        paint(canvas, depth, owners, index, screen, faces, color)
    image = Image.fromarray(canvas)
    image.save(output, format='PNG', optimize=True)


if __name__ == '__main__':
    with projects.database() as connection:
        render(connection, sys.argv[1], int(sys.argv[2]), sys.argv[3])
