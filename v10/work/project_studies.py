"""Small revision-bound result manifests; meshes are loaded only for a selected study."""
import json
from pathlib import Path
import re
from urllib.parse import urlencode

import cad_history as cad


def folder(pid, revision):
    return cad.review_folder(pid, revision)/'component-studies'


def summaries(pid, revision, parts):
    studies=[]
    for file in sorted(folder(pid,revision).glob('*/result.json')):
        item=json.loads(file.read_bytes())
        if (item['project']!=pid or item['revision']!=revision or item['id']!=file.parent.name
                or item['mesh']!=parts.get(item['part'],{}).get('mesh')):
            continue
        # A study of several parts holds only while every one of them keeps its solved geometry.
        if any(parts.get(key,{}).get('mesh')!=mesh for key,mesh in item.get('partMeshes',{}).items()):
            continue
        studies.append(dict(item,fieldUrl=f'/p/{pid}/history/stress?'+urlencode({'rev':revision,'study':item['id']})))
    return studies


def field(db,pid,revision,study):
    if not re.fullmatch('[a-f0-9]{64}',study):raise ValueError('Invalid component study.')
    rid,doc=cad.rev(db,pid,revision)
    if not any(s['id']==study for s in summaries(pid,rid,doc['parts'])):
        raise LookupError('The selected stress field does not belong to this CAD revision.')
    return (folder(pid,rid)/study/'field.json').read_bytes()

# Only quantities actually recorded in a saved solver output are available to hand checks.
METRICS={'peakMPa':('MPa','peakMPa'), 'maxDisplacementMm':('mm','displacementMm'),
         'meanLoadedAlongForceMm':('mm','meanLoadedAlongForceMm'), 'midplaneMeanNormalMPa':('MPa','section.meanNormalMPa'),
         'midplaneAreaMm2':('mm2','section.areaMm2')}


def recorded_metric(pid,revision,parts,study,metric):
    if not isinstance(study,str) or not re.fullmatch('[a-f0-9]{64}',study) or metric not in METRICS:
        raise ValueError('Choose an available saved study and metric.')
    selected=next((x for x in summaries(pid,revision,parts) if x['id']==study),None)
    if not selected:raise ValueError('The selected study does not belong to this CAD revision.')
    unit,path=METRICS[metric];value=selected
    for field in path.split('.'):
        value=value.get(field) if isinstance(value,dict) else None
    if value is None:raise ValueError('This study did not record that metric. Re-run the study for this revision.')
    return selected['part'],value,unit
