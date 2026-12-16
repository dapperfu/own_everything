"""Read engineering evidence for the selected project and its saved CAD history."""
from functools import lru_cache
import json
import math
from urllib.parse import urlencode

import common as work
import projects


CALCULATION_FIELDS = ('revision','title','expression','value','unit','inputs','parts')
CHECK_FIELDS = {
    'field-of-view': ('sensor','opticalFrame','targetFrame','horizontalDeg','verticalDeg','depthMm','checkedParts','originMm','targetCornersMm','obstructions','targetPlane','excluded'),
    'support-stability': ('supportHullMm','pointsMm','pullPointMm','massKg','gravityMomentNm','appliedMomentNm','tipMarginNm','tipFactor','tugN','minFrictionRequired','frictionLowerBound','frictionBasis','massInputs','assumptions','contacts'),
}


RESULT_PARAMS={'calculation':'calc','load-case':'load','field-of-view':'check','support-stability':'check'}


def result_url(pid,trace,job_id):
    query={'rev':trace['revision']}
    if trace.get('pose','riding')!='riding':query['pose']=trace['pose']
    return f'/p/{pid}/?'+urlencode(query)+'#'+urlencode({'ws':'analysis',RESULT_PARAMS[trace['kind']]:job_id})


def result_label(trace):
    label=trace.get('title') or trace.get('case') or 'Engineering result'
    if trace['kind']=='load-case':
        ref=trace.get('aboutMm') or [0,0,0]
        if any(ref):label+=' · moment about ['+', '.join(format(n,'g') for n in ref)+'] mm'
    return label+' · R'+str(trace['revision'])


@lru_cache(maxsize=24)
def _earlier_links(pid,directory,stamp):
    # Atomic job updates replace directory entries. Cache small link metadata between polls.
    grouped={}
    for job in reversed(work.job_list(directory=directory)):
        trace=job.get('geometryCheck');parent=job.get('parent') or ''
        if (job.get('state')!='done' or not isinstance(trace,dict) or trace.get('kind') not in ('calculation','load-case')
                or trace.get('revision')!=job.get('revision') or type(trace.get('revision')) is not int
                or not isinstance(parent,str) or not parent.startswith('chat-') or not parent[5:].isdecimal()):continue
        grouped.setdefault(int(parent[5:]),[]).append(dict(href=result_url(pid,trace,job['id']),label=result_label(trace)))
    return grouped


def complete_legacy_links(pid,messages):
    if pid==projects.BOARD:return
    directory=projects.ROOT/'workspaces'/pid/'work'/'jobs'
    try:stamp=directory.stat().st_mtime_ns
    except FileNotFoundError:return
    grouped=_earlier_links(pid,directory,stamp)
    for mid,message in messages.items():
        links=grouped.get(mid)
        if not links:continue
        saved=message.setdefault('artifacts',[])
        known={item['href'] for item in saved}
        saved.extend(item for item in links if item['href'] not in known)



def evidence(db, pid, revision):
    # A revision number alone cannot establish that an earlier result lies on this branch.
    rows = db.execute("""WITH RECURSIVE lineage(id,parent) AS (
        SELECT id,parent FROM cad_revision WHERE project=? AND id=?
        UNION SELECT r.id,r.parent FROM cad_revision r JOIN lineage l ON r.id=l.parent WHERE r.project=?
    ) SELECT id FROM lineage""",(pid,revision,pid))
    allowed = {0, *(row['id'] for row in rows)}
    directory = projects.ROOT / 'workspaces' / pid / 'work' / 'jobs'
    seen = {}
    calculations = []
    checks = []
    loads = []
    for job in work.job_list(directory=directory):
        row = job.get('geometryCheck')
        if job.get('state') != 'done' or not isinstance(row,dict) or row.get('kind') not in RESULT_PARAMS:
            continue
        if row.get('revision') != job.get('revision') or row.get('revision') not in allowed:
            continue
        # Identical calculation titles can represent distinct assumptions, even on one revision.
        if row['kind'] == 'calculation':
            identity = json.dumps(row,sort_keys=True)
            if identity in seen:
                seen[identity].setdefault('aliases',[]).append(job['id'])
                continue
            item=dict(id=job['id'], **{k:row[k] for k in CALCULATION_FIELDS})
            if row.get('pose'):item['pose']=row['pose']
            seen[identity]=item;calculations.append(item)
        elif row['kind']=='load-case':
            fields=('revision','case','complete','aboutMm','resultantN','momentNm','applied')
            if row['revision']==revision and all(key in row for key in fields):
                loads.append(dict(id=job['id'],pose=row.get('pose','riding'),unresolved=row.get('unresolved',[]),
                                  **{k:row[k] for k in fields}))
        else:
            fields = ('kind','title','revision','pose','parts','status', *CHECK_FIELDS[row['kind']])
            checks.append(dict(recordId=job['id'], **{k:row[k] for k in fields if k in row}))
    return calculations, checks, loads


def calculations(db, pid, revision):
    return evidence(db,pid,revision)[0]


def balance(loads, about_mm):
    forces=[[],[],[]]
    moments=[[],[],[]]
    for load in loads:
        x,y,z = [coordinate-origin for coordinate,origin in zip(load['at'],about_mm)]
        fx,fy,fz = load['force']
        for axis,component in zip(forces,(fx,fy,fz)):
            axis.append(component)
        # Keep the two signed products separate for compensated summation.
        for axis,terms in zip(moments,((y*fz,-z*fy),(z*fx,-x*fz),(x*fy,-y*fx))):
            axis.extend(terms)
    return dict(resultantN=[math.fsum(axis) for axis in forces],
                momentNm=[math.fsum(axis)/1000 for axis in moments], aboutMm=about_mm)


def mechanics(cases, missing):
    return {case:dict(balance(loads,[0,0,0]),complete=not missing.get(case)) for case,loads in cases.items()}


def compare_owner_readings(db,pid,records):
    inputs=[item for record in records for item in record['inputs'] if isinstance(item.get('measurement'),str)]
    if not inputs:return
    current={row['id']:row for row in db.execute(
        'SELECT id,revision,value,answer_unit FROM question WHERE project=? AND value IS NOT NULL',(pid,))}
    for item in inputs:
        ref=item['measurement'].split(':')
        if len(ref)!=3 or ref[0]!='measurement' or not ref[2].isdecimal():continue
        row=current.get(ref[1])
        if row and row['revision']>int(ref[2]):
            item['newerReading']=dict(revision=row['revision'],value=row['value'],unit=row['answer_unit'])



def panel(db, pid, revision, preview):
    head = db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0] or 0
    questions = []
    if revision == head:
        questions = [dict(row) for row in db.execute(
            'SELECT id,title FROM question WHERE project=? AND value IS NULL ORDER BY created DESC',(pid,))]
    recorded, checks, loads = evidence(db,pid,revision)
    compare_owner_readings(db,pid,recorded)
    return dict(preview, revision=revision, calculations=recorded, geometryChecks=checks, loadChecks=loads, questions=questions,
                mechanics=mechanics(preview['cases'],preview['missing']))
