"""Export a saved revision of a project, the whole model or one part, as STEP, STL, 3MF or GLB. Runs in the CAD Python.

STEP keeps the exact solids, each with its part's name and colour: an assembly with one product per distinct part,
placed once per occurrence, so a repeated screw is one part used several times. STL, 3MF and GLB are triangle meshes
cut from those solids at a chosen chord (QUALITY): 'standard' to look at and for ordinary prints, 'fine' for printed
fits. The whole model is in the project's assembly coordinates; one part is in its own frame, the frame of its
drawing's STEP. Reference objects, modelled only for fit and clearance, are never exported: they are never made or
drawn either. A part saved only as triangles (an imported model) goes into STL and GLB as it is (turned to face out
when it closes a volume inside out), and into 3MF, and into STEP as a faceted solid, when its triangles close a volume;
otherwise the manifest beside the file names it as left out of that format.

The formats: STEP AP242 (ISO 10303-242) in millimetres; binary STL in millimetres; 3MF (the 3MF Consortium's core
specification) in millimetres, one object per part with its name and display colour; GLB (Khronos glTF 2.0) in metres
with +Y up, one node and mesh per part with its name and colour.

Command line (the dashboard's route): project_export.py <project> <revision> <step|stl|3mf|glb> [<part id>] [standard|fine]
prints the path of the file, made once and kept per revision, request, code and CAD engine."""
import hashlib
import html
import io
import json
from pathlib import Path
import re
import struct
import sys
import tempfile
import zipfile
import zlib

import numpy as np

import cad_history as cad
import kernel_log
import projects as P
import project_rules

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'page'))
from material_appearance import project_part_color

FORMATS = ('step', 'stl', '3mf', 'glb')
# The largest distance between the triangles and the true surface (mm) and the largest turn between neighbouring
# facets (rad). 'fine' keeps the chord at a tenth of a 0.1 mm printed clearance, so a printed hole or pin keeps its
# fit; 'standard' at 0.05 mm is finer than a print layer or a screen shows on most parts.
QUALITY = {'standard': (0.05, 0.2), 'fine': (0.01, 0.1)}
TRIANGLE_LIMIT = 6_000_000          # (about 300 MB of STL: past it the whole model is asked for one part at a time)
FACETED_LIMIT = 20_000          # (the triangles of a mesh-only part that STEP turns into a faceted solid)
CODE = [Path(__file__)] + [ROOT / name for name in ('work/feature_cad.py', 'work/cad_history.py', 'work/feature_schema.py', 'work/cad_script.py',
                                                    'work/project_rules.py', 'work/project_view.py', 'page/material_appearance.py', 'model/cadlib.py')]
BOARD_REFUSAL = ('The board\'s CAD files come from its release (its STEP, DXF and STL are written with the design); '
                 'these exports are for projects built in the builder.')


# ------------------------------------------------------------------------------------------------
# What is exported: each part with its name, colour, placement and geometry

def stored_mesh(db, digest):
    row = db.execute('SELECT payload FROM cad_asset WHERE hash=?', (digest,)).fetchone() if digest else None
    geometry = json.loads(zlib.decompress(row[0])) if row else {}
    if not geometry.get('f'):
        return None
    return np.asarray(geometry['v'], float), np.asarray(geometry['f'], np.int64)


def components(db, pid, rid, doc, key):
    """(the parts to export, the parts left out with why). A part: id, name, colour (sRGB 0..1), frame (4x4, its
    placement in the assembly), and either solid (a cq.Solid in the part's frame) or mesh (points and triangles in it)."""
    import feature_cad
    parts = doc['parts']
    if key:
        if key not in parts:
            raise LookupError('Component missing in this revision.')
        if project_rules.role(parts[key]) == 'reference':
            raise ValueError(key + ' is a reference object (fit and clearance only): it is never made, so it has no export.')
        chosen = [key]
    else:
        chosen = [k for k, part in parts.items() if project_rules.role(part) != 'reference']
    if not chosen:
        raise ValueError('This revision has no part to export yet.')
    style = cad.review_folder(pid, rid) / 'appearance.json'
    appearance = json.loads(style.read_text()) if style.is_file() else {}
    jobs = cad.resolve(parts, chosen)
    made, items, left = {}, [], []
    for k in chosen:
        part, job = parts[k], jobs[k]
        frame = np.asarray(job['frame'], float)
        item = dict(id=k, name=str(part.get('name') or k), frame=frame,
                    color=[float(c) for c in project_part_color(part, appearance.get(k, part))])
        if part.get('tip') and part.get('features'):
            geometry = hashlib.sha256(cad.encode([job['features'], job['tip']])).hexdigest()
            if geometry not in made:
                made[geometry] = feature_cad.make(dict(job, frame=cad.IDENTITY), part=k)
            item.update(geometry=geometry, solid=made[geometry])
        else:
            mesh = stored_mesh(db, part.get('mesh'))
            if mesh is None:
                left.append(dict(id=k, name=item['name'], why='no geometry in this revision'))
                continue
            points, triangles = mesh
            rotation, origin = frame[:3, :3], frame[:3, 3]
            item.update(geometry=part['mesh'], mesh=((points - origin) @ np.linalg.inv(rotation).T, triangles))
        items.append(item)
    if not items:
        raise ValueError('Nothing in this revision has geometry to export yet.')
    return items, left


def moved(frame, points, normals=None):
    rotation, origin = frame[:3, :3], frame[:3, 3]
    return points @ rotation.T + origin, (None if normals is None else normals @ rotation.T)


# ------------------------------------------------------------------------------------------------
# Triangles cut from a solid at an absolute chord (CadQuery's own tessellate takes a chord relative to each edge)

def solid_triangles(solid, chord, angle):
    """Per face: points (n, 3), unit normals from the true surface (n, 3) and triangles (m, 3) wound outwards."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepLib import BRepLib_ToolTriangulatedShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.BRepTools import BRepTools
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location
    BRepTools.Clean_s(solid.wrapped)
    BRepMesh_IncrementalMesh(solid.wrapped, chord, False, angle, True)
    faces = []
    for face in solid.Faces():
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(face.wrapped, loc)
        if tri is None:
            raise kernel_log.attach(kernel_log.geometry_failure('A face of the solid could not be meshed.', 'meshing', 'null'), shapes=dict(solid=solid))
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(face.wrapped, tri)
        trsf = loc.Transformation()
        nb = tri.NbNodes()
        pts, nrm = np.empty((nb, 3)), np.empty((nb, 3))
        for i in range(1, nb + 1):
            p, d = tri.Node(i).Transformed(trsf), tri.Normal(i).Transformed(trsf)
            pts[i - 1] = (p.X(), p.Y(), p.Z())
            nrm[i - 1] = (d.X(), d.Y(), d.Z())
        tt = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)], np.int64).reshape(-1, 3) - 1
        # The triangles' order and the surface's own normals both follow the surface's parameters, whatever side of the solid the
        # face bounds: a reversed face turns both to face out. (A sum of normals cannot tell: round a bar or a bore it is near zero.)
        if face.wrapped.Orientation() == TopAbs_REVERSED:
            tt = tt[:, [0, 2, 1]]
            nrm = -nrm
        faces.append((pts, nrm, tt))
    return faces


def joined(faces):
    """One mesh from per-face pieces: (points, normals, triangles)."""
    offset, points, normals, triangles = 0, [], [], []
    for p, n, t in faces:
        points.append(p); normals.append(n); triangles.append(t + offset); offset += len(p)
    return np.concatenate(points), np.concatenate(normals), np.concatenate(triangles)


def shared_corners(points, triangles):
    """The mesh with one point where several pieces hold a copy of it (each face of a solid has its own copy of the
    points on its edges): (points, triangles). Points equal to a millionth of a millimetre are one. A triangle left
    with two corners on one point has no area and goes."""
    rounded = np.round(points, 6)
    order = np.lexsort(rounded.T[::-1])          # (sorted by x, then y, then z: equal points side by side)
    ranked = rounded[order]
    starts = np.ones(len(ranked), bool)
    starts[1:] = (ranked[1:] != ranked[:-1]).any(axis=1)
    number = np.empty(len(ranked), np.int64)
    number[order] = np.cumsum(starts) - 1
    corners = number[triangles]
    whole = (np.diff(np.sort(corners, axis=1), axis=1) > 0).all(axis=1)
    return ranked[starts], corners[whole]


def closed(triangles):
    """Every edge is met once in each direction: the triangles enclose a volume."""
    if not len(triangles):
        return False
    edges = np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]])
    forward = {tuple(e) for e in edges.tolist()}
    return len(forward) == len(edges) and all((b, a) in forward for a, b in forward)


def pieces(triangles):
    """How many separate pieces a closed mesh is (closed() holds): its triangles joined across their edges. A part of two bodies is
    two, and so is a hollow part (its outside and its inside)."""
    edges = np.sort(np.concatenate([triangles[:, [0, 1]], triangles[:, [1, 2]], triangles[:, [2, 0]]]), axis=1)
    owner = np.tile(np.arange(len(triangles)), 3)
    order = np.lexsort(edges.T[::-1])          # (each edge twice, side by side: the two triangles that meet on it)
    root = list(range(len(triangles)))

    def top(i):
        while root[i] != i:
            root[i] = root[root[i]]
            i = root[i]
        return i
    for a, b in owner[order].reshape(-1, 2).tolist():
        root[top(a)] = top(b)
    return len({top(i) for i in range(len(triangles))})


def signed_volume(points, triangles):
    """The volume the triangles enclose (mm³): negative when a closed mesh is wound inside out."""
    corners = points[triangles]
    return float(np.einsum('ij,ij->i', corners[:, 0], np.cross(corners[:, 1], corners[:, 2])).sum() / 6)


def part_meshes(items, quality, whole):
    """Each exported part as triangles in the export's frame (the assembly, or the part's own):
    dict(id, name, color, points, normals, triangles). Solids shared by several parts are meshed once."""
    chord, angle = QUALITY[quality]
    cut, out, count = {}, [], 0
    for item in items:
        if 'solid' in item:
            if item['geometry'] not in cut:
                cut[item['geometry']] = joined(solid_triangles(item['solid'], chord, angle))
            points, normals, triangles = cut[item['geometry']]
        else:
            points, triangles = item['mesh']
            if closed(shared_corners(points, triangles)[1]) and signed_volume(points, triangles) < 0:
                triangles = triangles[:, ::-1]          # (a closed mesh wound inside out: turned to face out, as STEP's faceted solid is)
            # A point's normal: the normals of the triangles around it, each as long as twice its triangle's area.
            corners = points[triangles]
            facing = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            around = triangles.reshape(-1)
            normals = np.column_stack([np.bincount(around, np.repeat(facing[:, axis], 3), len(points)) for axis in range(3)])
            normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        if whole:
            points, normals = moved(item['frame'], points, normals)
        count += len(triangles)
        if count > TRIANGLE_LIMIT:
            raise ValueError(f'The {quality} mesh of the whole model has more than {TRIANGLE_LIMIT:,} triangles: export one part at a time, or the standard mesh.')
        out.append(dict(id=item['id'], name=item['name'], color=item['color'], points=points, normals=normals, triangles=triangles,
                        native='solid' in item))
    return out


# ------------------------------------------------------------------------------------------------
# Writers

def plain(text):
    """A STEP name in plain ASCII: readers disagree on other characters (a middle dot came back as two)."""
    import unicodedata
    text = str(text)
    for symbol, word in (('·', '-'), ('Ø', 'D'), ('ø', 'd'), ('×', 'x'), ('°', ' deg'), ('–', '-'), ('—', '-'), ('±', '+/-'), ('µ', 'u')):
        text = text.replace(symbol, word)
    return unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().strip() or 'part'


def write_step(items, path, title, whole):
    """An assembly of products with names and colours (XCAF), written as STEP AP242 in millimetres."""
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.Interface import Interface_Static
    from OCP.Quantity import Quantity_Color, Quantity_TypeOfColor
    from OCP.STEPCAFControl import STEPCAFControl_Writer
    from OCP.STEPControl import STEPControl_StepModelType
    from OCP.TCollection import TCollection_ExtendedString
    from OCP.TDataStd import TDataStd_Name
    from OCP.TDocStd import TDocStd_Document
    from OCP.TopLoc import TopLoc_Location
    from OCP.XCAFApp import XCAFApp_Application
    from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool
    from OCP.gp import gp_Trsf
    document = TDocStd_Document(TCollection_ExtendedString('XmlXCAF'))
    XCAFApp_Application.GetApplication_s().InitDocument(document)
    shapes = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    colours = XCAFDoc_DocumentTool.ColorTool_s(document.Main())
    shapes.SetAutoNaming_s(False)

    def named(label, text):
        TDataStd_Name.Set_s(label, TCollection_ExtendedString(plain(text)))
        return label
    top = named(shapes.NewShape(), title)
    products, left = {}, []
    for item in items:
        solid = item.get('solid') or faceted(*item['mesh'])
        if solid is None:
            left.append(dict(id=item['id'], name=item['name'], why='its triangles do not close a volume (or are too many) for a STEP solid'))
            continue
        # A product holds the shape without its location: a located shape would become a nameless, colourless
        # sub-assembly. The location moves into the occurrence's placement instead.
        own = solid.wrapped.Location().Transformation()
        product = products.get((item['geometry'], item['name'], tuple(item['color'])))
        if product is None:
            product = named(shapes.AddShape(solid.wrapped.Located(TopLoc_Location()), False), item['name'])
            colours.SetColor(product, Quantity_Color(*item['color'], Quantity_TypeOfColor.Quantity_TOC_sRGB), XCAFDoc_ColorType.XCAFDoc_ColorSurf)
            products[item['geometry'], item['name'], tuple(item['color'])] = product
        place = gp_Trsf()
        if whole:
            place.SetValues(*[float(v) for row in item['frame'][:3] for v in row])
        place.Multiply(own)
        named(shapes.AddComponent(top, product, TopLoc_Location(place)), item['id'])
    if not products:
        raise ValueError('Nothing here has a solid STEP can hold: ' + '; '.join(x['id'] + ', ' + x['why'] for x in left))
    shapes.UpdateAssemblies()
    writer = STEPCAFControl_Writer()          # (made first: it sets up the STEP parameters the lines below choose)
    for name, value in (('write.step.schema', 'AP242DIS'), ('xstep.cascade.unit', 'MM'), ('write.step.unit', 'MM')):
        if not Interface_Static.SetCVal_s(name, value):
            raise kernel_log.geometry_failure('The STEP writer refused ' + name + '.', 'export STEP', 'not done')
    writer.SetColorMode(True)
    writer.SetNameMode(True)
    if (not writer.Transfer(document, STEPControl_StepModelType.STEPControl_AsIs)
            or writer.Write(str(path)) != IFSelect_ReturnStatus.IFSelect_RetDone):
        raise kernel_log.attach(kernel_log.geometry_failure('The STEP file could not be written.', 'export STEP', 'not done'),
                                shapes={item['id']: item['solid'] for item in items if item.get('solid') is not None})
    return dict(products=len(products), occurrences=len(items) - len(left)), left


def faceted(points, triangles):
    """A solid bounded by the triangles of a closed mesh (a faceted STEP body), or None."""
    import cadquery as cq
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
    from OCP.TopAbs import TopAbs_SHELL
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopoDS import TopoDS
    from OCP.gp import gp_Pnt
    points, triangles = shared_corners(points, triangles)
    if len(triangles) > FACETED_LIMIT or not closed(triangles):
        return None
    sewing = BRepBuilderAPI_Sewing(1e-6)
    corners = [gp_Pnt(*map(float, p)) for p in points]
    for a, b, c in triangles.tolist():
        polygon = BRepBuilderAPI_MakePolygon(corners[a], corners[b], corners[c], True)
        if polygon.IsDone():
            face = BRepBuilderAPI_MakeFace(polygon.Wire(), True)
            if face.IsDone():
                sewing.Add(face.Face())
    sewing.Perform()
    explorer, shells = TopExp_Explorer(sewing.SewedShape(), TopAbs_SHELL), []
    while explorer.More():
        shells.append(TopoDS.Shell_s(explorer.Current()))
        explorer.Next()
    # The kernel's failure is where its sewing disagrees with a sound mesh (each triangle wider than the sewing's tolerance): not one
    # shell for each piece, or one piece that makes no valid solid. (A part of several bodies, or a hollow one, sews into several shells,
    # and is left out; a triangle with no area is the mesh's fault.)
    span = points[triangles]
    doubled = np.linalg.norm(np.cross(span[:, 1] - span[:, 0], span[:, 2] - span[:, 0]), axis=1)
    judged = bool((doubled > 1e-6 * np.linalg.norm(span - np.roll(span, 1, axis=1), axis=2).max(axis=1)).all())
    count = pieces(triangles) if judged else None
    if judged and len(shells) != count:
        kernel_log.record(kernel_log.geometry_failure('A closed mesh in %d pieces sewed into %d shells.' % (count, len(shells)), 'export STEP',
                                                      'null' if not shells else 'invalid'), inputs=dict(points=points, triangles=triangles))
    if len(shells) != 1:
        return None
    solid = cq.Solid(BRepBuilderAPI_MakeSolid(shells[0]).Solid())
    if solid.Volume() < 0:
        solid = cq.Solid(solid.wrapped.Reversed())
    if not (solid.isValid() and solid.Volume() > 0):
        if judged and count == 1:
            kernel_log.record(kernel_log.geometry_failure('A closed mesh sewed into no valid solid.', 'export STEP', 'empty' if solid.isValid() else 'invalid'),
                              inputs=dict(points=points, triangles=triangles))
        return None
    return solid


STL_TRIANGLE = 50          # (bytes a triangle takes in a binary STL: 12 little-endian floats, then a 2-byte count left at 0)


def write_stl(meshes, path, header):
    """Binary STL in millimetres: every part's triangles in one file. The file starts with 80 bytes of free text and
    the number of triangles; each triangle is its unit normal, its three corners and two zero bytes."""
    with open(path, 'wb') as out:
        out.write(struct.pack('<80sI', header.encode('ascii', 'replace'), sum(len(m['triangles']) for m in meshes)))
        for mesh in meshes:
            a, b, c = (mesh['points'][mesh['triangles'][:, k]] for k in range(3))
            normal = np.cross(b - a, c - a)
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
            floats = np.hstack([normal, a, b, c]).astype('<f4')
            block = np.zeros((len(floats), STL_TRIANGLE), np.uint8)
            block[:, :48] = floats.view(np.uint8)
            out.write(block.tobytes())


def hex_colour(rgb):
    return '#' + ''.join('%02X' % max(0, min(255, round(c * 255))) for c in rgb)


# The package around a 3MF model (Open Packaging Conventions): which content type each file extension holds, and the
# relationship that points a reader at the model part.
OPC_TYPES = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">\n'
             ' <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>\n'
             ' <Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>\n'
             '</Types>\n')
OPC_START = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">\n'
             ' <Relationship Id="start" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel" Target="/3D/3dmodel.model"/>\n'
             '</Relationships>\n')
MODEL_PART = '3D/3dmodel.model'
VERTEX_ROW = '     <vertex x="%.5f" y="%.5f" z="%.5f"/>\n'
TRIANGLE_ROW = '     <triangle v1="%d" v2="%d" v3="%d"/>\n'


def tag(name, *pairs, empty=False):
    """An XML start tag (an empty element when empty), attributes in the order given, each value escaped for double quotes."""
    attributes = ''.join(' %s="%s"' % (key, html.escape(str(value), quote=True)) for key, value in pairs)
    return '<%s%s%s>' % (name, attributes, '/' if empty else '')


def write_3mf(meshes, path, title):
    """3MF core: one object per part (its name, its colour from one base material group), each in the build once.
    Returns (what was written, the parts left out with why). The build holds model objects only, and a model object
    encloses a volume: an open mesh is left out, as STEP leaves it out (part_meshes has turned a closed one outwards).
    The model is streamed into its zip entry, part by part, so a large one is never held whole as text."""
    kept, left = [], []
    for mesh in meshes:
        points, triangles = shared_corners(mesh['points'], mesh['triangles'])
        if closed(triangles):
            kept.append((mesh, points, triangles))
        else:
            left.append(dict(id=mesh['id'], name=mesh['name'], why='its triangles do not close a volume, and a 3MF build holds closed objects only'))
    if not kept:
        raise ValueError('Nothing here closes a volume a 3MF can hold: ' + '; '.join(x['id'] + ', ' + x['why'] for x in left))
    colours = len(kept) + 1          # the parts are objects 1 to n; their colour group takes the next id
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as package:
        package.writestr('[Content_Types].xml', OPC_TYPES)
        package.writestr('_rels/.rels', OPC_START)
        with package.open(MODEL_PART, 'w') as entry, io.TextIOWrapper(entry, encoding='utf-8', newline='\n') as out:
            out.write('<?xml version="1.0" encoding="UTF-8"?>\n')
            out.write(tag('model', ('xmlns', 'http://schemas.microsoft.com/3dmanufacturing/core/2015/02'), ('unit', 'millimeter'),
                          ('xml:lang', 'en-US')) + '\n')
            for key, value in (('Title', title), ('Application', 'Own Everything builder')):
                out.write(' ' + tag('metadata', ('name', key)) + html.escape(value, quote=False) + '</metadata>\n')
            out.write(' <resources>\n  ' + tag('basematerials', ('id', colours)) + '\n')
            out.writelines('   ' + tag('base', ('name', mesh['name']), ('displaycolor', hex_colour(mesh['color']) + 'FF'), empty=True) + '\n'
                           for mesh, _, _ in kept)
            out.write('  </basematerials>\n')
            for number, (mesh, points, triangles) in enumerate(kept, 1):
                out.write('  ' + tag('object', ('id', number), ('name', mesh['name']), ('type', 'model'), ('pid', colours), ('pindex', number - 1))
                          + '\n   <mesh>\n    <vertices>\n')
                out.writelines(VERTEX_ROW % tuple(row) for row in points.tolist())
                out.write('    </vertices>\n    <triangles>\n')
                out.writelines(TRIANGLE_ROW % tuple(row) for row in triangles.tolist())
                out.write('    </triangles>\n   </mesh>\n  </object>\n')
            out.write(' </resources>\n <build>\n')
            out.writelines('  ' + tag('item', ('objectid', number), empty=True) + '\n' for number in range(1, len(kept) + 1))
            out.write(' </build>\n</model>\n')
    return dict(objects=len(kept)), left


def linear(c):
    """sRGB to the linear values glTF's base colour holds."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


# The GLB container: a header (the bytes 'glTF', the container version 2 and the file's length), then two chunks, each its
# length, its kind and its bytes: the scene description as JSON (padded with spaces), then the binary arrays (with zeros).
# Every chunk and every array in the binary one starts at a multiple of 4 bytes.
GLB_HEADER, GLB_CHUNK = struct.Struct('<4sII'), struct.Struct('<I4s')
VERTEX_DATA, INDEX_DATA, FLOAT32, UINT32, TRIANGLES = 34962, 34963, 5126, 5125, 4          # (glTF's numbers for them)
# A part's look in the file: no metal, and a roughness that gives the highlight the page draws (review8.js lights with a
# Blinn-Phong exponent of 40; as a microfacet width, alpha = sqrt(2 / (40 + 2)), and glTF's roughness is sqrt(alpha)).
ROUGHNESS = round((2 / (40 + 2)) ** 0.25, 2)


def to_word(size):
    """The next multiple of 4 bytes from size."""
    return size + (4 - size % 4) % 4


def write_glb(meshes, path, title, up):
    """glTF 2.0 binary: metres, +Y up; a root node named after the model, one node, mesh and material per part."""
    turn = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float) if up == 'Z' else np.eye(3)          # (a Z-up model turned to +Y up)
    # Part n's arrays are numbers 3n (its points in metres), 3n + 1 (their normals) and 3n + 2 (its triangles' corners).
    arrays = []
    for mesh in meshes:
        arrays.append((np.ascontiguousarray(mesh['points'] @ turn.T * 0.001, '<f4'), VERTEX_DATA, FLOAT32, 'VEC3'))
        arrays.append((np.ascontiguousarray(mesh['normals'] @ turn.T, '<f4'), VERTEX_DATA, FLOAT32, 'VEC3'))
        arrays.append((np.ascontiguousarray(mesh['triangles'].reshape(-1), '<u4'), INDEX_DATA, UINT32, 'SCALAR'))
    # Where each array sits in the binary chunk, all known before a byte is written.
    places = np.cumsum([0] + [to_word(array.nbytes) for array, *_ in arrays]).tolist()
    binary_size = places.pop()
    accessors = [dict(bufferView=n, type=kind, componentType=component, count=len(array))
                 for n, (array, _, component, kind) in enumerate(arrays)]
    for n in range(0, len(arrays), 3):          # (glTF asks a position array for its bounds)
        accessors[n].update(min=arrays[n][0].min(0).tolist(), max=arrays[n][0].max(0).tolist())
    gltf = {
        'asset': {'generator': 'Own Everything builder', 'version': '2.0'},
        'buffers': [{'byteLength': binary_size}],
        'bufferViews': [{'buffer': 0, 'byteOffset': place, 'byteLength': array.nbytes, 'target': target}
                        for (array, target, *_), place in zip(arrays, places)],
        'accessors': accessors,
        'materials': [{'name': mesh['name'], 'pbrMetallicRoughness': {
            'baseColorFactor': [linear(c) for c in mesh['color']] + [1.0], 'metallicFactor': 0.0, 'roughnessFactor': ROUGHNESS}}
            for mesh in meshes],
        'meshes': [{'name': mesh['name'], 'primitives': [{'mode': TRIANGLES, 'material': n, 'indices': 3 * n + 2,
                                                          'attributes': {'POSITION': 3 * n, 'NORMAL': 3 * n + 1}}]}
                   for n, mesh in enumerate(meshes)],
        'nodes': [{'name': title, 'children': [n + 1 for n in range(len(meshes))]}]
                 + [{'name': mesh['name'], 'mesh': n, 'extras': {'id': mesh['id']}} for n, mesh in enumerate(meshes)],
        'scenes': [{'nodes': [0], 'name': title}],
        'scene': 0,
    }
    description = json.dumps(gltf).encode()          # (ASCII, other characters escaped: any name a revision holds is valid UTF-8 here)
    description = description.ljust(to_word(len(description)), b' ')
    file_size = GLB_HEADER.size + GLB_CHUNK.size + len(description) + GLB_CHUNK.size + binary_size
    with open(path, 'wb') as out:
        out.write(GLB_HEADER.pack(b'glTF', 2, file_size))
        out.write(GLB_CHUNK.pack(len(description), b'JSON'))
        out.write(description)
        out.write(GLB_CHUNK.pack(binary_size, b'BIN\0'))
        for (array, *_), place, following in zip(arrays, places, places[1:] + [binary_size]):
            out.write(array.tobytes())
            out.write(bytes(following - place - array.nbytes))          # (zeros up to the next array's place)


# ------------------------------------------------------------------------------------------------
# The export, made once per revision, request, code and engine

def slug(text):
    return re.sub(r'[^A-Za-z0-9_-]+', '-', str(text)).strip('-')[:60] or 'model'


@kernel_log.watched('export', project='pid', revision='revision', part='key')
def export(db, pid, revision, fmt, key='', quality='standard'):
    """The path of the exported file (made now, or kept from an earlier identical request)."""
    import cad_engine
    fmt, key, quality = str(fmt).lower(), str(key or ''), str(quality or 'standard')
    if fmt not in FORMATS:
        raise ValueError('Choose the format step, stl, 3mf or glb.')
    if quality not in QUALITY:
        raise ValueError('Choose the mesh quality standard or fine.')
    if pid == P.BOARD:
        raise ValueError(BOARD_REFUSAL)
    rid, doc = cad.rev(db, pid, revision)
    if not rid:
        raise ValueError('Save a CAD revision before exporting it.')
    if key and key not in doc['parts']:
        raise LookupError('Component missing in this revision.')
    title = P.project(db, pid)['name']
    style = cad.review_folder(pid, rid) / 'appearance.json'
    request = cad.encode([fmt, key, '' if fmt == 'step' else quality, title])
    stamp = hashlib.sha256(b''.join(p.read_bytes() for p in CODE) + cad_engine.local_stamp().encode() + request
                           + (style.read_bytes() if style.is_file() else b'')).hexdigest()[:16]
    path = P.ROOT / 'guides' / pid / str(rid) / 'exports' / stamp / f'{slug(key or title)}-r{rid}.{fmt}'
    path.parent.mkdir(parents=True, exist_ok=True)
    with P.guide_lock(path):
        if path.exists():
            return path
        items, left = components(db, pid, rid, doc, key)
        whole = not key
        label = f'{title} · revision {rid}' if whole else f'{items[0]["name"]} ({key}) · {title} · revision {rid}'
        manifest = dict(project=pid, revision=rid, format=fmt, part=key or None, frame='assembly' if whole else 'part',
                        engine=cad_engine.local_stamp(), parts=[dict(id=i['id'], name=i['name']) for i in items])
        with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.' + fmt, delete=False) as out:
            temporary = Path(out.name)
        try:
            if fmt == 'step':
                written, unsolid = write_step(items, temporary, label, whole)
                manifest.update(written)
                left += unsolid
            else:
                meshes = part_meshes(items, quality, whole)
                chord, angle = QUALITY[quality]
                manifest.update(quality=quality, chordMm=chord, angleRad=angle, triangles=sum(len(m['triangles']) for m in meshes))
                if fmt == 'stl':
                    write_stl(meshes, temporary, f'binary STL, millimetres, {label}'.replace('·', '-'))
                elif fmt == '3mf':
                    written, unclosed = write_3mf(meshes, temporary, label)
                    manifest.update(written)
                    left += unclosed
                else:
                    from project_view import model_up_axis
                    up = model_up_axis(pid, doc, cad.review_folder(pid, rid))
                    write_glb(meshes, temporary, label, up)
                    manifest.update(sourceUp=up)
            manifest['leftOut'] = left
            manifest['parts'] = [p for p in manifest['parts'] if p['id'] not in {x['id'] for x in left}]
            path.with_suffix('.json').write_text(json.dumps(manifest, indent=1))
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    return path


def manifest(path):
    """What an export holds: its parts, what was left out and why, the mesh's chord and the engine."""
    return json.loads(Path(path).with_suffix('.json').read_text())


if __name__ == '__main__':
    try:
        pid, revision, fmt, *rest = sys.argv[1:]
        with P.database() as db:
            print(export(db, pid, int(revision), fmt, *(rest[:2])))
    except (ValueError, LookupError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
