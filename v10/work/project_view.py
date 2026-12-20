"""Load a project's saved geometry into the shared Own Everything CAD workspace."""

import argparse
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile

import cad_history as cad
import joint_model
import projects
import project_positions
import project_rules
from print_beds import is_additive

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'page'))
from viewer_mesh import mesh_record
from material_appearance import project_part_color

IDENTITY = base64.b64encode(struct.pack('<12f', 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0)).decode()


def pack(meshes, parts, *, appearance=None):
    max_coord = max((abs(dimension) for mesh in meshes for point in mesh['v'] for dimension in point), default=1.)
    quantum = max(.025, max_coord / 32760)
    blob = bytearray()
    records = []
    for geo in meshes:
        if not geo['f']:
            continue
        key = geo['id']
        part = parts.get(key, {})
        name = part.get('name') or key.replace('-', ' ').capitalize()
        size = sorted((max(dim) - min(dim) for dim in zip(*geo['v'])), reverse=True)
        attributes = (appearance or {}).get(key, part)
        group = attributes.get('group','Components')
        color = attributes.get('color',[.67,.70,.74])
        role = project_rules.role(part) if part else 'made'          # (10 Dec) a reference object is a ghost in every view
        if role == 'reference':group = 'Reference objects'
        records.append(dict(id=key, name=name, body='project', bom=part.get('instanceOf',key), group=group, color=color, role=role,
                            naturalColor=project_part_color(part, attributes),drawingAvailable=role != 'reference' and bool(part.get('tip') and part.get('features')),
                            additive=role != 'reference' and is_additive((part.get('manufacturing') or {}).get('process')),
                            gh=part.get('mesh', '')[:16], policy=part.get('policy'), fit=part.get('fit'), sz=size, mesh=mesh_record(blob, geo, quantum, edges=True)))
        if part.get('instanceOf'):records[-1]['instanceOf']=part['instanceOf']
        if records[-1]['drawingAvailable']:          # (14 Dec, after review) a DXF exactly when its drawing embeds one (project_drawing: sketch pads or
            feats=part.get('features')[:part.get('tip')] or []          # pockets, a profile base, a laser route): its link never 404s for a bought
            process=(part.get('manufacturing') or {}).get('process') or ''          # screw or a sheet-sawn plywood block
            from manufacturers import route
            records[-1]['dxfAvailable']=any(f.get('type') in ('pad','pocket') for f in feats) or (feats and feats[0].get('type')=='profile') or (
                not records[-1]['additive'] and route(process)=='laser')
        records[-1]['familyName']=parts.get(part.get('instanceOf',key),{}).get('name',name)
        records[-1].update({name:part[name] for name in ('mat','kit','rear','mass_g') if name in part})
        if part.get('manufacturing'):
            records[-1]['manufacturing'] = {field:value for field,value in part['manufacturing'].items() if field!='provenance'}
    return dict(qs=quantum, protos={}, parts=records), base64.b64encode(gzip.compress(blob, 3, mtime=0)).decode()



def stress_runs(folder, pid, revision, parts):
    """Adapt revision-bound solver results to the dashboard's standard part and load-case tables."""
    path = folder / 'stress_results.json'
    if not path.is_file():
        return {}
    report = json.loads(path.read_bytes())
    meshes = report['meshes']
    if (report['project'] != pid or report['revision'] != revision or not meshes
            or any(key not in parts or parts[key]['mesh'] != value for key, value in meshes.items())):
        return {}
    runs = {}
    for half, cases in report['runs'].items():
        if half not in ('front', 'rear', 'plain') or not cases:
            raise ValueError('Unrecognized stress result group')
        rows, summary, names = {}, [], set()
        for case in cases:
            name = case['name']
            if not isinstance(name, str) or not name.strip() or name in names or not case['parts']:
                raise ValueError('Invalid or duplicate solver case')
            names.add(name)
            margins = []
            for part, result in case['parts'].items():
                peak, limit, required = (result[k] for k in ('peak_MPa', 'yield_MPa', 'required'))
                if part not in meshes or not all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in (peak,limit,required)):
                    raise ValueError('Invalid solver stress result')
                safety = limit / peak
                rows.setdefault(part, []).append([name, safety, required, safety >= required, result.get('at','')])
                margins.append((safety / required, part))
            margin, weakest = min(margins)
            summary.append([name, margin >= 1., margin, weakest])
        for values in rows.values():
            values.sort(key=lambda row: row[1] / row[2])
        runs[half] = dict(ok=True, why='', names=sorted(rows), n=len(summary), nc=len(summary),
                          good=sum(row[1] for row in summary), cases=summary, caseNames=[row[0] for row in summary],
                          rows=rows, fails={key:values for key,values in rows.items() if not all(row[3] for row in values)},
                          ocases=[], old=[], maps=False, t=report['solved'])
    return runs


def model_up_axis(pid,doc,folder):
    """Native XY sketches extrude along +Z. Legacy board archives use +Y."""
    if pid==projects.BOARD:return 'Y'
    return doc.get('upAxis') or ('Y' if doc.get('attached_export') or doc.get('release') or (folder/'motion.json').is_file() else 'Z')


def still(bodies):
    """the page's kinematics for parts that stay where they are drawn: one identity frame per body, no sequence, no joints"""
    frame = base64.b64encode(struct.pack('<12f', 1, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0) * len(bodies)).decode()
    return dict(XH=0, Y0=0, W=100, bodies=list(bodies), seq=frame, steer=frame, steerFrom=0, steerStep=1, steps=[], mech=[], joints=[],
                fold=[0], tilt=[0], LEAN={'tilt': 0})


def served_positions(doc, axes):
    """the named positions with the server pose each one is (riding, or position-i-j: every value is one of its joint's stations)"""
    return [dict(p, pose=project_positions.position_id(axes, [p['joints'].get(a['id'], a['reference']) for a in axes]))
            for p in joint_model.positions_of(doc)]


def document(db, pid, wanted, pose):
    project = projects.project(db, pid)
    revision, doc = cad.rev(db, pid, wanted)
    head = cad.revisions(db, pid)
    info = cad.design_review(pid, revision, doc)
    if pose not in info['poses']:
        raise ValueError('This revision has no requested position.')
    folder = cad.review_folder(pid, revision)
    appearance_file = folder / 'appearance.json'
    appearance = json.loads(appearance_file.read_text()) if appearance_file.is_file() else {}
    meshes = json.loads(gzip.decompress(cad.project_scene(db, pid, revision, pose)))
    view_parts=dict(doc['parts'])
    extra_bodies={}
    model, packed = pack(meshes, view_parts, appearance=appearance)
    kin = still(['project'])
    motion = folder / 'motion.json'
    if pose == 'riding' and motion.is_file():
        saved = json.loads(motion.read_text())
        groups, sequence = dict(saved['bodies'],**extra_bodies), saved['kin']
        ids = {part['id'] for part in model['parts']}
        framed, bodies = 'fold' in sequence or 'joints' not in sequence, sequence['bodies']
        frames = len(sequence['fold']) if framed else 1
        if (set(groups) != ids or not frames or (framed and len(sequence['tilt']) != frames)
                or len(set(bodies)) != len(bodies) or set(groups.values()) - set(bodies)):
            raise ValueError('Saved motion does not match the components in this revision.')
        if framed:
            stride = len(bodies) * 12 * 4
            timeline = base64.b64decode(sequence['seq'], validate=True)
            steering = base64.b64decode(sequence['steer'], validate=True)
            if not stride or len(timeline) != frames * stride or not steering or len(steering) % stride:
                raise ValueError('Saved motion has an incomplete transform sequence.')
        if 'joints' in sequence:          # (18 Dec: an export's joints; one without frames is served still, with its joints beside)
            try:joint_model.validate_model(sequence)
            except (KeyError, TypeError, IndexError) as exc:raise ValueError('Saved motion has incomplete joints.') from exc
        for part in model['parts']:
            part['body'] = groups[part['id']]
        kin = sequence if framed else dict(still(bodies), **{k: sequence[k] for k in ('joints', 'positions', 'motions', 'springs', 'base') if k in sequence})
    revisions = [{k: row[k] for k in ('id', 'message')} for row in reversed(head)]
    up_axis=model_up_axis(pid,doc,folder)
    from cut_stock import group_cuts, group_sheets
    from wiring_guide import summary as wiring_summary
    wiring=wiring_summary(folder/'wiring')
    if wiring:project['wiring']=wiring          # (9 Dec) this revision's wiring solve: its wires to cut and its files
    project.update(linearStock=group_cuts(doc['parts']),sheetStock=group_sheets(doc['parts']),navigation=cad.navigation(db,pid,head[0]['id'] if head else 0),upAxis=up_axis,revision=revision, head=head[0]['id'] if head else 0, history=revisions, pose=pose, poses=info['poses'], adjustments=info['adjustments'],
                   joints=joint_model.of(doc), positions=served_positions(doc, info['adjustments']),
                   drafter=info['drafter'], working=bool(doc.get('working')))
    review = dict(confirm=[], design=f'r{revision}', status=dict(ok=False, open=[], plain=True), loads={}, evidence={},
                  runs=stress_runs(folder, pid, revision, doc['parts']), maps=[], lines=[], plines=[], made={}, pi={}, how={})
    data = dict(project=project, parts=model, kin=kin, review=review)
    return dict(data=data, mesh=packed, stress='')



def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project')
    parser.add_argument('revision', type=int)
    parser.add_argument('pose')
    args = parser.parse_args()
    folder = projects.ROOT / 'workspaces' / args.project
    folder.mkdir(parents=True, exist_ok=True)
    paths = (Path(__file__), ROOT / 'page' / 'viewer_mesh.py', ROOT / 'page' / 'material_appearance.py', ROOT / 'work' / 'cad_history.py', ROOT / 'work' / 'project_positions.py', ROOT / 'work' / 'joint_model.py', ROOT / 'work' / 'cut_stock.py', ROOT / 'work' / 'project_rules.py', ROOT / 'page' / 'wiring_guide.py')
    source_stamp = hashlib.sha256(b''.join(p.read_bytes() for p in paths)).hexdigest()[:12]
    file = folder / 'document.json'
    with projects.guide_lock(file):
        with projects.database() as db:
            rid, doc = cad.rev(db, args.project, args.revision)
            head, _ = cad.rev(db, args.project)
            review = cad.design_review(args.project, rid, doc)
            if args.pose not in review['poses']:raise ValueError('This revision has no requested position.')
            review_path = cad.review_folder(args.project, rid) / (args.pose + '.json.gz')
            info = json.dumps(review, sort_keys=True) + '/name/' + projects.project(db, args.project)['name']          # (13 Dec: the page carries the project's name: renamed, a new page)
            if review_path.is_file():
                book = review_path.stat()
                info += f'/{book.st_mtime_ns}/{book.st_size}'
            for name in ('appearance.json','motion.json','stress_results.json','wiring/result.json'):
                attachment = cad.review_folder(args.project, rid) / name
                if attachment.is_file():
                    info += f'/{name}/{attachment.stat().st_mtime_ns}/{attachment.stat().st_size}'
            revision_stamp = hashlib.sha256(info.encode()).hexdigest()[:12]
            file = folder / f'{rid}-{head}-{args.pose}-{source_stamp}-{revision_stamp}.json'
            if not file.exists():
                payload = document(db, args.project, rid, args.pose)
                with tempfile.NamedTemporaryFile(dir=folder, delete=False) as out:
                    temp = Path(out.name)
                    try:
                        out.write(cad.encode(payload))
                        out.close()
                        temp.replace(file)
                    finally:
                        temp.unlink(missing_ok=True)
    print(file)


if __name__ == '__main__':
    run()
