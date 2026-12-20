"""Read mesh data from a saved Own Everything export into native project history."""
import base64
import gzip
import hashlib
import json
import re
import struct
import tempfile
import sys
from pathlib import Path

import cad_history as cad
import joint_model
import projects

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'page'))
from material_appearance import natural_color


def document(raw):
    start = re.search(rb'<script>window\.BOARD\s*=\s*', raw)
    blob = re.search(rb'<script id="meshdata" type="application/octet-stream">([^<]*)</script>', raw)
    if not start or not blob:
        return None
    data, _ = json.JSONDecoder().raw_decode(raw[start.end():].decode('utf-8'))
    packed = gzip.decompress(base64.b64decode(blob[1], validate=True))
    if not isinstance(data,dict) or not isinstance(data.get('parts'),dict) or 'kin' not in data:
        return None
    model = data['parts']
    quantum = cad.scalar(model['qs'])
    if quantum <= 0:
        raise ValueError('The export has an invalid mesh scale.')
    parts = {}
    geometry = {}
    bodies = {}
    for item in model['parts']:
        source_id = item['id']
        if not isinstance(source_id,str):raise ValueError('Invalid source component ID.')
        key = source_id if cad.ID.fullmatch(source_id) else 'import-'+hashlib.sha256(source_id.encode()).hexdigest()[:24]
        if key in parts:
            raise ValueError('A component occurs twice in the saved export.')
        record = model['protos'][item['proto']] if item.get('proto') else item['mesh']
        off, nv, nt = (record[k] for k in ('off','nv','nt'))
        if any(type(n) is not int or n < 0 for n in (off,nv,nt)) or not nv or not nt:
            raise ValueError('The export contains an invalid component mesh.')
        face_offset = ((off + 6*nv + 3)//4*4 + 3*nv + 3)//4*4
        width = 4 if record['big'] else 2
        if face_offset + nt*3*width > len(packed):
            raise ValueError('A component mesh is incomplete.')
        positions = struct.iter_unpack('<3h', packed[off:off+nv*6])
        vertices = [[x*quantum for x in point] for point in positions]
        if item.get('proto'):
            matrix=[cad.scalar(x) for x in item['m']]
            if len(matrix)!=12:
                raise ValueError('A repeated component has an invalid placement.')
            vertices=[[sum(row[i]*v[i] for i in range(3))+row[3] for row in
                       (matrix[:4],matrix[4:8],matrix[8:])] for v in vertices]
        indices=packed[face_offset:face_offset+nt*3*width]
        faces=list(struct.iter_unpack('<3I' if width==4 else '<3H',indices))
        if any(max(triangle)>=nv for triangle in faces):
            raise ValueError('A component contains an invalid triangle.')
        geometry[key]=dict(v=vertices,f=faces)
        bodies[key]=item['body']
        parts[key]=dict(id=key,source_id=source_id,name=item.get('name') or source_id,group=item.get('group') or 'Components',
                        naturalColor=natural_color(item, board=not data.get('project')), color=item.get('color') or [.67,.70,.74],policy='source model',fit='Imported geometry',
                        features=[],tip=0,frame=cad.IDENTITY,mates=[],moves=[])
        parts[key].update({k:item[k] for k in ('mat','kit','rear','mass_g') if k in item})
    if not parts:return None
    kin = data['kin']
    names = kin['bodies']
    framed = 'fold' in kin or 'joints' not in kin          # (18 Dec: an export may carry joints beside its frames, or joints only)
    frames = len(kin['fold']) if framed else 1
    if (not isinstance(names, list) or not names or not all(isinstance(n,str) for n in names)
            or len(set(names)) != len(names) or set(bodies.values()) - set(names)
            or not frames or (framed and len(kin['tilt']) != frames)):
        raise ValueError('The export motion does not match the saved meshes.')
    if framed:
        stride = 48 * len(names)
        sequence = base64.b64decode(kin['seq'], validate=True)
        steer = base64.b64decode(kin['steer'], validate=True)
        if len(sequence) != stride * frames or not steer or len(steer) % stride:
            raise ValueError('A saved motion sequence is incomplete.')
    if 'joints' in kin:
        joint_model.validate_model(kin)
    project=data.get('project') or {}
    up_axis=project.get('upAxis','Y')
    if up_axis not in ('Y','Z'):
        raise ValueError('The export has an unsupported up axis.')
    return parts, geometry, dict(bodies=bodies, kin=kin, upAxis=up_axis)


def import_if_needed(db,pid,source):
    # A subsequent upload may update the preceding import. Native edits always take precedence.
    head,previous=cad.rev(db,pid)
    if head and (not previous.get('attached_export') or db.execute(
            'SELECT actor FROM cad_revision WHERE project=? AND id=?',(pid,head)).fetchone()[0]!='CAD import'):
        return head
    raw=Path(source).read_bytes()
    signature=hashlib.sha256(raw).hexdigest()
    if previous.get('attached_export')==signature:return head
    try:
        doc=document(raw)
    except (KeyError,IndexError,TypeError,OverflowError,UnicodeError,struct.error,OSError) as exc:
        raise ValueError('The attached CAD export contains incomplete document data.') from exc
    if doc is None:return head
    parts,geometry,motion=doc
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    latest,_=cad.rev(db,pid)
    if latest!=head:return latest
    current=cad.append(db,pid,head,dict(parts=parts,working=True,release='',attached_export=signature,upAxis=motion['upAxis']),
                       'CAD import','Import the attached CAD model',set(parts)|set(previous['parts']),geometry)
    folder=cad.review_folder(pid,current)
    folder.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as out:
        temporary=Path(out.name)
        try:
            out.write(cad.encode(motion));out.close();temporary.replace(folder/'motion.json')
        finally:
            temporary.unlink(missing_ok=True)
    return current
