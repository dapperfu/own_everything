"""Summarize what was actually checked on a native component and its joints."""
import json

import cad_history as cad
from project_checks import clearance_evidence


def report(db,pid,rid,key):
    revision,doc=cad.rev(db,pid,rid)
    parts=doc['parts']
    if key not in parts:raise LookupError('Component missing in this revision.')
    clearances=[]
    for (a,b,pose),result,current,checked in clearance_evidence(db,pid,revision,parts,key):
        other=b if key==a else a
        clearances.append(dict(part=other,name=parts[other]['name'],pose=pose,revision=checked,
                               current=current,minimumMm=result['minimumMm'],distanceMm=result['distanceMm'],
                               overlapMm3=result['overlapMm3'],meetsMinimum=result['meetsMinimum'],status=result['status']))
    folder,receipt=cad.assembly_cache(pid,revision)
    guide=folder/'viewer.json'
    related=bool(cad.assembly_neighbors(parts)[key])
    steps=[]
    if guide.is_file():
        viewer=json.loads(guide.read_bytes())
        if viewer.get('revision')!=revision:raise ValueError('Assembly guide revision mismatch.')
        sections=viewer.get('story',{}).get('variants',{}).get('project',[])
        for chapter,section in enumerate(sections,1):
            for number,step in enumerate(section.get('ops',[]),1):
                ids=set(step['ids'])|set(step.get('context',[]))
                for hit in step.get('fitEvidence',[]):
                    ids.update((hit.get('moving'),hit.get('obstacle')))
                for check in step.get('toolChecks',[]):ids.update(check.get('blockedBy',[]))
                if key not in ids:continue
                hold=step.get('holdCue') or step.get('accessHold') or step.get('fitMessage') or ''
                steps.append(dict(chapter=chapter,step=number,title=step.get('pick') or section['title'],
                                  hold=hold,mode=step['mode']))
        assembly='reviewed' if steps else 'unassigned' if related else 'none'
    else:
        assembly='pending' if related or receipt else 'none'
    return dict(project=pid,revision=revision,part=key,clearances=clearances,steps=steps,assembly=assembly)
