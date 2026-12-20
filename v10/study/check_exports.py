"""A project's whole model and one part as STEP, STL, 3MF and GLB, read back by other readers than the writers.

The model: a clamp block with a bore (its colour from the revision's appearance, a name with a diameter sign), a bar,
a washer placed twice (one master, one occurrence), a part saved only as triangles (an imported cube) and a
reference object (fit and clearance only).
1. STEP re-imports with one solid per exported part, each with its volume; the occurrences carry the part ids, the
   products the part names (one product for the two washers) and the clamp its colour; the reference is not in it.
2. STL is watertight with the solids' volume; 'fine' keeps the facets within 0.01 mm of a round surface, 'standard'
   within 0.05 mm, measured on the bar.
3. 3MF is a valid package (content types, relationship, millimetres) with one closed object per part, its name and
   its colour, each in the build.
4. GLB is valid glTF 2.0 binary: one node and mesh per part, metres, the project's Z up turned to glTF's +Y up, each
   part's colour as a linear base colour, every vertex normal on the outer side of its triangle (round faces too);
   trimesh reads the same parts.
5. One part comes in its own frame; a reference part and the board are refused; the same request is made once.
6. The dashboard's route sends the file as an attachment with its type.
7. An imported mesh that is open and one wound inside out: the 3MF build references model objects only, each enclosing
   a positive volume; the open mesh is left out of 3MF and STEP with why; STL, 3MF and GLB turn the inside-out one to
   face out."""
import gzip
import io
import json
import math
from pathlib import Path
import re
import struct
import sys
from urllib.parse import urlparse
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))

CORE = '{http://schemas.microsoft.com/3dmanufacturing/core/2015/02}'
CLAMP_RED = [0.73, 0.13, 0.11]


def edges_paired(triangles):
    """Every directed edge once, and its reverse once: a closed, consistently wound surface."""
    seen = {}
    for a, b, c in triangles:
        for edge in ((a, b), (b, c), (c, a)):
            seen[edge] = seen.get(edge, 0) + 1
    return all(n == 1 for n in seen.values()) and all((b, a) in seen for a, b in seen)


def signed_volume(points, triangles):
    p = np.asarray(points, float)[np.asarray(triangles)]
    return float(np.einsum('ij,ij->i', p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6)


def read_stl(path):
    data = Path(path).read_bytes()
    count = struct.unpack('<I', data[80:84])[0]
    assert len(data) == 84 + 50 * count, 'the binary STL length matches its triangle count'
    assert not data[:5].lower().startswith(b'solid'), 'a binary STL header must not read as ASCII'
    block = np.frombuffer(data, np.uint8, 50 * count, 84).reshape(count, 50)          # (50 bytes a triangle)
    floats = np.ascontiguousarray(block[:, :48]).view('<f4').astype(float)          # (its normal, then its three corners)
    return floats[:, 3:].reshape(count, 3, 3), floats[:, :3]


def read_3mf(path):
    with zipfile.ZipFile(path) as package:
        names = set(package.namelist())
        assert {'[Content_Types].xml', '_rels/.rels', '3D/3dmodel.model'} <= names, names
        types = ET.fromstring(package.read('[Content_Types].xml'))
        assert any(t.get('Extension') == 'model' and t.get('ContentType') == 'application/vnd.ms-package.3dmanufacturing-3dmodel+xml' for t in types), 'model content type'
        rels = ET.fromstring(package.read('_rels/.rels'))
        assert any(r.get('Target') == '/3D/3dmodel.model' and r.get('Type') == 'http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel' for r in rels), 'start part'
        model = ET.fromstring(package.read('3D/3dmodel.model'))
    assert model.tag == CORE + 'model' and model.get('unit') == 'millimeter', (model.tag, model.get('unit'))
    bases = [b for b in model.iter(CORE + 'base')]
    objects = []
    for o in model.iter(CORE + 'object'):
        points = [[float(v.get(k)) for k in 'xyz'] for v in o.iter(CORE + 'vertex')]
        triangles = [[int(t.get(k)) for k in ('v1', 'v2', 'v3')] for t in o.iter(CORE + 'triangle')]
        colour = bases[int(o.get('pindex'))].get('displaycolor')
        objects.append(dict(id=o.get('id'), name=o.get('name'), type=o.get('type'), colour=colour, points=points, triangles=triangles))
    items = [i.get('objectid') for i in model.iter(CORE + 'item')]
    return objects, items


def read_glb(path):          # (the reader of the checks: every header, chunk and accessor bound checked, then each part's mesh)
    glb = Path(path).read_bytes()
    magic, version, total = struct.unpack('<III', glb[:12])
    assert magic == 0x46546C67 and version == 2 and total == len(glb), (hex(magic), version, total, len(glb))
    json_len, json_tag = struct.unpack('<II', glb[12:20])
    assert json_tag == 0x4E4F534A and json_len % 4 == 0, 'the JSON chunk first, 4-byte aligned'
    bin_at = 20 + json_len
    scene = json.loads(glb[20:bin_at])
    bin_len, bin_tag = struct.unpack('<II', glb[bin_at:bin_at + 8])
    assert bin_tag == 0x004E4942 and bin_len % 4 == 0 and bin_at + 8 + bin_len == len(glb), 'then the binary chunk'
    payload = glb[bin_at + 8:]
    assert scene['asset']['version'] == '2.0' and scene['buffers'][0]['byteLength'] <= len(payload)

    def accessor(index):
        acc = scene['accessors'][index]
        span = scene['bufferViews'][acc['bufferView']]
        width = {'VEC3': 3, 'SCALAR': 1}[acc['type']]
        dtype = {5126: '<f4', 5125: '<u4'}[acc['componentType']]          # (glTF's FLOAT and UNSIGNED_INT)
        assert span['byteOffset'] % 4 == 0 and span['byteOffset'] + span['byteLength'] <= len(payload)
        rows = np.frombuffer(payload, dtype, acc['count'] * width, span['byteOffset']).reshape(acc['count'], width)
        if 'min' in acc:
            assert np.allclose(rows.min(0), acc['min']) and np.allclose(rows.max(0), acc['max']), 'accessor bounds'
        return rows
    parts = []
    for node in scene['nodes'][1:]:
        primitive = scene['meshes'][node['mesh']]['primitives'][0]
        points = accessor(primitive['attributes']['POSITION'])
        normals = accessor(primitive['attributes']['NORMAL'])
        indices = accessor(primitive['indices']).reshape(-1, 3)
        assert indices.max() < len(points) and np.allclose(np.linalg.norm(normals, axis=1), 1, atol=1e-3)
        material = scene['materials'][primitive['material']]
        parts.append(dict(id=node['extras']['id'], name=node['name'], points=points.astype(float), triangles=indices,
                          normals=normals.astype(float), colour=material['pbrMetallicRoughness']['baseColorFactor']))
    return scene, parts


def inward(part):
    """The share of a part's triangles with a vertex normal on the inner side of the triangle (its winding faces out)."""
    corners = part['points'][part['triangles']]
    facing = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    real = np.linalg.norm(facing, axis=1) > 1e-15          # (a triangle with no area has no side)
    agree = np.einsum('tij,tj->ti', part['normals'][part['triangles']], facing) > 0
    return float(1 - agree[real].all(1).mean())


def run():
    import cadquery as cq
    import trimesh
    from unittest import mock
    import cad_history as cad
    import feature_cad
    import project_export as X
    import project_http as http
    import projects

    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Export check')
        rev = cad.commit(db, pid, dict(base=0, component='clamp', message='Clamp', definition=dict(name='Clamp Ø32 block', tip=2, features=[
            dict(id='blank', type='block', args=dict(width=40, depth=50, height=40)),
            dict(id='bore', type='hole', plane=dict(face='+X'), args=dict(x=25, y=20, diameter=31.8))])), 'Check')
        rev = cad.commit(db, pid, dict(base=rev, component='bar', message='Bar', definition=dict(name='Handlebar', tip=1, features=[
            dict(id='tube', type='cylinder', plane=dict(origin=[-30, 150, 20], normal='+X'), args=dict(diameter=31.8, height=100))])), 'Check')
        rev = cad.commit(db, pid, dict(base=rev, component='washer-1', message='Washer', definition=dict(name='Washer', tip=2, features=[
            dict(id='disc', type='cylinder', args=dict(diameter=12, height=2)),
            dict(id='hole', type='hole', args=dict(x=0, y=0, diameter=6.4))], placement=dict(origin=[0, 300, 0]))), 'Check')
        rev = cad.commit(db, pid, dict(base=rev, component='washer-2', message='Second washer', definition=dict(
            instanceOf='washer-1', placement=dict(origin=[60, 300, 0]))), 'Check')
        rev = cad.commit(db, pid, dict(base=rev, component='phantom', message='Phantom', definition=dict(name='Phone (reference)', role='reference', tip=1, features=[
            dict(id='body', type='block', args=dict(width=70, depth=10, height=150))], placement=dict(origin=[0, -200, 0]))), 'Check')
        head, doc = cad.rev(db, pid)
        # A 10 mm cube: its four bottom corners counter-clockwise seen from above, then the four top ones over them; each
        # face wound counter-clockwise seen from outside (the bottom, the top, then the four sides in turn).
        ring = [(200, 0), (210, 0), (210, 10), (200, 10)]
        corners = [[x, y, 0] for x, y in ring] + [[x, y, 10] for x, y in ring]
        cube = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7]] + [
            side for i, j in zip(range(4), (1, 2, 3, 0)) for side in ([i, j, j + 4], [i, j + 4, i + 4])]
        doc['parts']['cube'] = dict(id='cube', name='Imported cube', features=[], tip=0, frame=cad.IDENTITY, mates=[], moves=[],
                                    policy='source model', fit='Imported geometry', role='bought')
        rev = cad.append(db, pid, head, doc, 'Check', 'Imported cube', ['cube'], {'cube': dict(v=corners, f=cube)})
        db.commit()
        _, doc = cad.rev(db, pid, rev)
    folder = cad.review_folder(pid, rev)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'appearance.json').write_text(json.dumps({'clamp': {'naturalColor': CLAMP_RED}}))
    exported = [k for k in doc['parts'] if k != 'phantom']          # (a saved revision keeps its parts in id order)
    assert sorted(exported) == ['bar', 'clamp', 'cube', 'washer-1', 'washer-2'], exported
    native = [k for k in exported if k != 'cube']
    jobs = cad.resolve(doc['parts'], native)
    solids = {k: feature_cad.make(jobs[k]) for k in native}
    volumes = {k: s.Volume() for k, s in solids.items()}
    volumes['cube'] = 1000.0
    total = sum(volumes.values())

    def made(fmt, part='', quality='standard'):
        with projects.database() as db:
            return X.export(db, pid, rev, fmt, part, quality)

    # 1. STEP: solids, volumes, names, colours, one product for the repeated washer, no reference object.
    step = made('step')
    reread = cq.importers.importStep(str(step)).solids().vals()
    assert len(reread) == 5, len(reread)
    assert sorted(round(s.Volume(), 6) for s in reread) == sorted(round(v, 6) for v in volumes.values()), (
        sorted(s.Volume() for s in reread), sorted(volumes.values()))
    text = step.read_text(encoding='latin-1')
    assert 'AP242' in re.search(r'FILE_SCHEMA\s*\(\(\s*\'([^\']*)', text)[1], 'STEP AP242'
    assert 'SI_UNIT(.MILLI.,.METRE.)' in text.replace(' ', ''), 'millimetres'
    products = re.findall(r"PRODUCT\('([^']*)'", text)
    assert sorted(products) == sorted(['Export check - revision %d' % rev, 'Clamp D32 block', 'Handlebar', 'Washer', 'Imported cube']), products
    assert len(re.findall(r'NEXT_ASSEMBLY_USAGE_OCCURRENCE', text)) == 5, 'five occurrences of four products'
    assembly = cq.Assembly.importStep(str(step))
    children = {c.name: c for c in assembly.children}
    assert set(children) == set(exported), sorted(children)
    clamp_colour = children['clamp'].color.toTuple()[:3]
    assert np.allclose(clamp_colour, CLAMP_RED, atol=2e-3), clamp_colour
    world = {c.name: c.toCompound().BoundingBox() for c in assembly.children}
    for key in ('clamp', 'bar', 'washer-2'):
        box = solids[key].BoundingBox()
        assert np.allclose([world[key].xmin, world[key].ymin, world[key].zmax], [box.xmin, box.ymin, box.zmax], atol=1e-6), (key, world[key].__dict__)
    assert 'phantom' not in children and 'Phone' not in text
    listed = X.manifest(step)
    assert [p['id'] for p in listed['parts']] == exported and not listed['leftOut'] and listed['products'] == 4, listed
    print('STEP: 5 solids with their volumes, AP242 in mm, products named (one Washer used twice), the clamp in its colour, no reference')

    # 2. STL: watertight, the solids' volume, the chord of each quality measured on the bar.
    stl = made('stl')
    corners_, normals_ = read_stl(stl)
    mesh = trimesh.load(str(stl))
    assert mesh.is_watertight and mesh.is_winding_consistent, 'the STL closes every part'
    assert abs(mesh.volume - total) / total < 0.006 and abs(signed_volume(corners_.reshape(-1, 3), np.arange(len(corners_) * 3).reshape(-1, 3)) - mesh.volume) < 1, (mesh.volume, total)
    facing = np.cross(corners_[:, 1] - corners_[:, 0], corners_[:, 2] - corners_[:, 0])
    assert (np.einsum('ij,ij->i', facing, normals_) >= 0).all(), 'each normal agrees with its winding'
    spans = {}
    for quality, chord in (('standard', 0.05), ('fine', 0.01)):
        bar, facing_ = read_stl(made('stl', 'bar', quality))
        radius = np.hypot(bar[:, :, 1] - 150, bar[:, :, 2] - 20)
        side = bar[(np.abs(radius - 15.9) < 1e-4).all(1) & (np.abs(facing_[:, 0]) < 0.5)]          # (the round surface: corners on it, facing across the axis, not the end discs)
        middles = (side + side[:, [1, 2, 0]]) / 2
        gap = 15.9 - np.hypot(middles[:, :, 1] - 150, middles[:, :, 2] - 20).min()
        assert len(side) and gap <= chord * 1.05, (quality, gap, chord)
        spans[quality] = (gap, len(bar))
        part = trimesh.load(str(made('stl', 'bar', quality)))
        assert part.is_watertight and abs(part.volume - volumes['bar']) / volumes['bar'] < (0.004 if quality == 'standard' else 0.0008), (quality, part.volume)
    assert spans['fine'][1] > spans['standard'][1] and spans['fine'][0] < spans['standard'][0], spans
    print('STL: watertight, volume within 0.6 %% of the solids; the bar\'s facets within %.4f mm (standard) and %.4f mm (fine) of its surface'
          % (spans['standard'][0], spans['fine'][0]))

    # 3. 3MF: the package, millimetres, one closed object per part with its name and colour, each built once.
    objects, items = read_3mf(made('3mf'))
    named = {'bar': 'Handlebar', 'clamp': 'Clamp Ø32 block', 'cube': 'Imported cube', 'washer-1': 'Washer', 'washer-2': 'Washer'}
    assert [o['name'] for o in objects] == [named[k] for k in exported], [o['name'] for o in objects]
    assert sorted(items) == sorted(o['id'] for o in objects), 'every object in the build'
    for o, key in zip(objects, exported):
        assert o['type'] == 'model' and edges_paired(o['triangles']), (key, 'a closed object')
        assert abs(signed_volume(o['points'], o['triangles']) - volumes[key]) / volumes[key] < 0.01, (key, signed_volume(o['points'], o['triangles']))
    red = '#' + ''.join('%02X' % round(c * 255) for c in CLAMP_RED) + 'FF'
    assert objects[exported.index('clamp')]['colour'] == red, objects[exported.index('clamp')]['colour']
    print('3MF: package and millimetres; 5 closed objects with names, colours and volumes; all in the build')

    # 4. GLB: structure, metres, +Y up, colours; trimesh reads the same parts.
    glb = made('glb')
    document, parts = read_glb(glb)
    assert [p['id'] for p in parts] == exported and document['nodes'][0]['children'] == [1, 2, 3, 4, 5]
    clamp = parts[exported.index('clamp')]
    box = solids['clamp'].BoundingBox()
    assert np.allclose(clamp['points'].min(0), [box.xmin / 1000, box.zmin / 1000, -box.ymax / 1000], atol=1e-5), clamp['points'].min(0)
    assert np.allclose(clamp['points'].max(0), [box.xmax / 1000, box.zmax / 1000, -box.ymin / 1000], atol=1e-5), clamp['points'].max(0)
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in CLAMP_RED]
    assert np.allclose(clamp['colour'][:3], linear, atol=1e-6) and clamp['colour'][3] == 1, clamp['colour']
    wrong = {p['id']: inward(p) for p in parts}
    assert not any(wrong.values()), ('vertex normals on the inner side of their triangles', wrong)
    scene = trimesh.load(str(glb))
    assert len(scene.geometry) == 5 and {'Clamp Ø32 block', 'Handlebar', 'Imported cube'} <= set(scene.geometry) | {g.metadata.get('name') for g in scene.geometry.values()}, list(scene.geometry)
    assert np.allclose(scene.bounds[0], np.min([p['points'].min(0) for p in parts], 0), atol=1e-6)
    print('GLB: glTF 2.0 binary with 5 nodes and meshes, metres, Z up turned to +Y up, linear base colours, every normal on its triangle\'s outer side; trimesh reads 5 parts')

    # 5. One part in its own frame; refusals; one file per request.
    own = cq.importers.importStep(str(made('step', 'washer-2'))).solids().vals()
    local = feature_cad.make(dict(jobs['washer-2'], frame=cad.IDENTITY)).BoundingBox()
    assert len(own) == 1 and abs(own[0].Volume() - volumes['washer-2']) < 1e-6
    assert np.allclose([own[0].BoundingBox().xmin, own[0].BoundingBox().ymin], [local.xmin, local.ymin], atol=1e-6), 'the occurrence in the part\'s own frame'
    for call, words in ((lambda: made('stl', 'phantom'), 'reference object'), (lambda: made('obj'), 'step, stl, 3mf or glb'),
                        (lambda: made('stl', '', 'rough'), 'standard or fine')):
        try:
            call()
        except ValueError as exc:
            assert words in str(exc), (words, str(exc))
        else:
            raise AssertionError('admitted: ' + words)
    with projects.database() as db:
        try:
            X.export(db, projects.BOARD, None, 'stl')
        except ValueError as exc:
            assert 'release' in str(exc), str(exc)
        else:
            raise AssertionError('the board is exported here')
    first = made('3mf')
    stamp = first.stat().st_mtime_ns
    assert made('3mf') == first and first.stat().st_mtime_ns == stamp, 'the same request is made once'
    assert made('stl', '', 'fine') != made('stl'), 'each quality is its own file'
    with mock.patch('cad_engine.versions', return_value={'cadquery': '99', 'OCP': '99'}):
        assert made('3mf') != first, 'another CAD engine makes the file again'
    print('one part in its own frame; a reference, an unknown format or quality and the board refused; one file per request and engine')

    # 6. The dashboard's route: the file as an attachment with its type.
    class Request:
        command = 'GET'
        headers = {}

        def __init__(self):
            self.wfile, self.status, self.sent, self.payload = io.BytesIO(), None, {}, None

        def _device(self):
            return True

        def _lan(self):
            return False

        def _send(self, status, body, *args, **kwargs):
            self.status, self.payload = status, body
            return status

        def send_response(self, status):
            self.status = status

        def send_header(self, key, value):
            self.sent[key] = value

        def end_headers(self):
            pass
    request = Request()
    http.dispatch(request, urlparse(f'/p/{pid}/history/export.stl?rev={rev}&part=bar&quality=fine'), 'check-secret', None)
    fine = made('stl', 'bar', 'fine')
    assert request.status == 200 and request.wfile.getvalue() == fine.read_bytes(), (request.status, request.payload)
    assert request.sent['Content-Type'] == 'model/stl' and request.sent['Content-Disposition'] == f'attachment; filename="bar-r{rev}.stl"', request.sent
    assert request.sent['Content-Length'] == str(fine.stat().st_size)
    refused = Request()
    http.dispatch(refused, urlparse(f'/p/{pid}/history/export.glb?part=phantom'), 'check-secret', None)
    assert refused.status == 400 and 'reference object' in refused.payload['error'], (refused.status, refused.payload)
    print('route: /history/export.stl sends the file with its type and name; a reference part answers 400 with why')

    # 7. An open imported mesh (a square sheet) and a closed one wound inside out (the cube's triangles reversed).
    with projects.database() as db:
        head, later = cad.rev(db, pid, rev)
        for key, name in (('sheet', 'Imported sheet'), ('inside', 'Inside-out cube')):
            later['parts'][key] = dict(id=key, name=name, features=[], tip=0, frame=cad.IDENTITY, mates=[], moves=[],
                                       policy='source model', fit='Imported geometry', role='bought')
        rev2 = cad.append(db, pid, head, later, 'Check', 'Imported sheet and inside-out cube', ['sheet', 'inside'], {
            'sheet': dict(v=[[300, 0, 0], [320, 0, 0], [320, 20, 0], [300, 20, 0]], f=[[0, 1, 2], [0, 2, 3]]),
            'inside': dict(v=[[x + 400, y, z] for x, y, z in corners], f=[[a, c, b] for a, b, c in cube])})
        db.commit()

    def made2(fmt, part=''):
        with projects.database() as db:
            return X.export(db, pid, rev2, fmt, part)
    package = made2('3mf')
    objects, items = read_3mf(package)
    models = {o['id']: o for o in objects if o['type'] in (None, 'model')}
    assert items and set(items) <= set(models), ('the build references model objects only', items, [(o['id'], o['type']) for o in objects])
    for o in models.values():
        volume = signed_volume(o['points'], o['triangles'])
        assert edges_paired(o['triangles']) and volume > 0, (o['name'], 'a model object encloses a positive volume', volume)
    assert sorted(o['name'] for o in objects) == sorted(list(named.values()) + ['Inside-out cube']), [o['name'] for o in objects]
    box = next(o for o in objects if o['name'] == 'Inside-out cube')
    assert abs(signed_volume(box['points'], box['triangles']) - 1000) < 1e-6, 'the inside-out cube turned to face out'
    listed = X.manifest(package)
    assert [x['id'] for x in listed['leftOut']] == ['sheet'] and 'close' in listed['leftOut'][0]['why'], listed['leftOut']
    assert 'sheet' not in [p['id'] for p in listed['parts']] and 'inside' in [p['id'] for p in listed['parts']], listed['parts']
    step2 = made2('step')
    assert len(cq.importers.importStep(str(step2)).solids().vals()) == 6 and [x['id'] for x in X.manifest(step2)['leftOut']] == ['sheet']
    facets, _ = read_stl(made2('stl', 'inside'))
    assert abs(signed_volume(facets.reshape(-1, 3), np.arange(len(facets) * 3).reshape(-1, 3)) - 1000) < 1e-3, 'the STL faces out too'
    _, parts2 = read_glb(made2('glb'))
    wrong = {p['id']: inward(p) for p in parts2}
    assert len(parts2) == 7 and not any(wrong.values()), wrong
    print('open and inside-out meshes: the 3MF builds 6 closed model objects of positive volume, the open sheet left out with why '
          '(and out of STEP); the inside-out cube faces out in 3MF, STL and GLB')


if __name__ == '__main__':
    run()
    print('PASS check_exports')
