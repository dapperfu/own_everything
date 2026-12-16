"""Reopen a saved project's actual dashboard downloads and compare STEP and viewer volumes."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

import cadquery as cq
import numpy as np


def fetch(base, route, revision, **query):
    address=base+'history/'+route+'?'+urlencode(dict(rev=revision,**query))
    guide=route=='manual.pdf'
    request=Request(address,headers={'Prefer':'respond-async'} if guide else {})
    deadline=time.monotonic()+31*60
    while True:
        with urlopen(request,timeout=300) as response:
            payload=response.read()
            if response.headers.get('Content-Encoding')=='gzip':
                payload=gzip.decompress(payload)
            if guide and response.status==202:
                progress=json.loads(payload)
                if time.monotonic()>=deadline:
                    raise TimeoutError('Assembly guide is still '+str(progress.get('state','pending'))+'.')
                pause=float(response.headers.get('Retry-After','2'))
            elif route.endswith('.pdf'):
                if response.headers.get_content_type()!='application/pdf' or not payload.startswith(b'%PDF-'):
                    raise ValueError('The link did not return a PDF.')
                return payload
            else:
                return json.loads(payload)
        time.sleep(min(max(pause,1),10))


def pdf_pages(path):
    info=subprocess.check_output(['pdfinfo',str(path)],text=True,timeout=40)
    match=re.search(r'^Pages:\s*(\d+)',info,re.M)
    if not match or int(match[1])<1:
        raise ValueError('The PDF has no readable pages.')
    return int(match[1])


def drawing_solid(pdf, step):
    attachments=subprocess.check_output(['pdfdetach','-list',str(pdf)],text=True,timeout=40)
    indices=re.findall(r'^\s*(\d+):\s+.+\.(?:step|stp)\s*$',attachments,re.I|re.M)
    if len(indices)!=1:
        raise ValueError(f'Expected one component STEP attachment, found {len(indices)}.')
    subprocess.run(['pdfdetach','-save',indices[0],'-o',str(step),str(pdf)],check=True,timeout=60)
    shape=cq.importers.importStep(str(step)).val()
    if not shape.Solids() or not shape.isValid() or shape.Volume()<=0 or shape.Area()<=0:
        raise ValueError('The STEP attachment is missing a valid solid.')
    return shape


def enclosed_mesh_volume(mesh):
    vertices=np.asarray(mesh['v'],dtype=float)
    faces=np.asarray(mesh['f'])
    if (vertices.ndim!=2 or vertices.shape[1]!=3 or not np.isfinite(vertices).all() or faces.ndim!=2
            or faces.shape[1]!=3 or not len(faces) or faces.dtype.kind not in 'iu'
            or faces.min()<0 or faces.max()>=len(vertices)):
        raise ValueError('Invalid viewer triangulation.')
    a,b,c=(vertices-vertices.mean(axis=0))[faces].transpose(1,0,2)
    volume=abs(math.fsum(np.einsum('ij,ij->i',a,np.cross(b,c))))/6
    if volume==0:raise ValueError('Viewer mesh has zero enclosed volume.')
    return volume


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project',help='Dashboard project URL, such as http://localhost:8765/p/PROJECT_ID/')
    parser.add_argument('--revision',type=int,required=True)
    parser.add_argument('--pose',default='riding',help='Saved operating position. The default is the native reference position.')
    parser.add_argument('--part',action='append',help='Select a component ID. Repeat to select more.')
    parser.add_argument('--assembly',action='store_true',help='Also download the assembly manual.')
    parser.add_argument('--max-equivalent-error-mm',type=float,default=.12,
                        help='Flag |STEP minus viewer volume| divided by STEP surface area above this length.')
    args=parser.parse_args()
    base=args.project.rstrip('/')+'/'
    url=urlsplit(base)
    if url.scheme not in ('http','https') or not url.netloc or not re.fullmatch(r'/p/[^/]+/',url.path) or url.query or url.fragment:
        parser.error('Supply the project workspace URL without query parameters.')
    if args.revision<=0 or not math.isfinite(args.max_equivalent_error_mm) or args.max_equivalent_error_mm<0:
        parser.error('Choose a positive revision and a nonnegative finite comparison threshold.')
    state=fetch(base,'state',args.revision)
    if state['revision']!=args.revision:
        raise ValueError('The dashboard returned a different revision.')
    names={c['id'] for c in state['components']}
    wanted=set(args.part) if args.part else names
    if not wanted or not wanted<=names:
        parser.error('The selection is empty or contains an unknown component ID.')
    meshes={m['id']:m for m in fetch(base,'scene',args.revision,pose=args.pose)}
    failed=[]
    with tempfile.TemporaryDirectory() as temp:
        pdf=Path(temp)/'sheet.pdf'
        step=Path(temp)/'component.step'
        for part in sorted(wanted):
            try:
                if part not in meshes:raise ValueError('Missing from the 3D scene in this position.')
                pdf.write_bytes(fetch(base,'drawing.pdf',args.revision,part=part))
                pages=pdf_pages(pdf)
                shape=drawing_solid(pdf,step)
                actual=enclosed_mesh_volume(meshes[part])
                difference=abs(actual-shape.Volume())/shape.Area()
                print(f'{part}: {pages} pages, STEP {shape.Volume():.3f} mm³, viewer {actual:.3f} mm³, equivalent difference {difference:.5g} mm')
                if difference>args.max_equivalent_error_mm:
                    raise ValueError('The volume discrepancy exceeds the comparison threshold.')
            except Exception as error:
                failed.append(part);print(f'FAIL {part}: {error}')
        if args.assembly:
            pdf.write_bytes(fetch(base,'manual.pdf',args.revision))
            print(f'Assembly pages: {pdf_pages(pdf)}')
    if failed:raise SystemExit(f'{len(failed)} of {len(wanted)} drawings failed verification.')
    print(f'Verified {len(wanted)} part downloads for revision {args.revision}, pose {args.pose}.')


if __name__=='__main__':
    main()
