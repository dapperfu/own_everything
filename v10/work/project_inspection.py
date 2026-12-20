"""Read back the actual drawing/assembly PDF and return one page to the project agent."""
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urlencode

import cad_history as cad
import kernel_log
import projects


def poppler(name, *args, timeout=60):
    binary=shutil.which(name)
    if not binary and sys.platform=='darwin':
        # LaunchAgents may omit Homebrew's bin directory from their PATH.
        binary=shutil.which(name,path='/opt/homebrew/bin:/usr/local/bin')
    if not binary:
        raise ValueError(f'Install Poppler on the dashboard host for PDF inspection ({name}).')
    result=subprocess.run([binary,*map(str,args)],capture_output=True,timeout=timeout)
    if result.returncode:
        raise ValueError(f'{name} could not read this PDF.')
    return result.stdout


@kernel_log.watched('drawing check', project='pid', revision='revision', part='component')
def inspect(pid, revision, kind, component, page, *, retry=False, wait=120):          # (9 Dec: a 110-part guide takes minutes; the agent re-asks)
    if type(revision) is not int or revision<=0 or type(page) is not int or page<1:
        raise ValueError('Choose a saved revision and a page number starting at 1.')
    import cadquery as cq
    with projects.database() as db:
        rid,doc=cad.rev(db,pid,revision)
        if kind=='drawing':
            if component not in doc['parts']:raise ValueError('Select a component from this revision.')
            from project_drawing import drawing
            file=cad.published_drawing(db,pid,doc,component) or drawing(db,pid,rid,component)
            url=f'/p/{pid}/history/drawing.pdf?'+urlencode({'rev':rid,'part':component})
        elif kind=='assembly':
            if pid==projects.BOARD:raise ValueError('Open the board’s revision-bound engineering assembly review.')
            from guide_jobs import request
            url=f'/p/{pid}/history/manual.pdf?'+urlencode({'rev':rid})
            status,file=request(pid,rid,'pdf',wait=wait,retry=retry)
            if status['state']=='failed':
                raise ValueError(status.get('error','Assembly export failed.')+' Retry the export with retry=true after reviewing the failure.')
            if file is None:
                info=dict(status,project=pid,revision=rid,page=page,url=url,inspected=False,
                          next='Call inspect_export again with this same revision and page to read the completed PDF.')
                return dict(content=[dict(type='text',text=json.dumps(info))],
                            summary='Assembly PDF '+status['state']+'. Page inspection pending.')
        else:raise ValueError('Choose drawing or assembly.')
    pdf_info=poppler('pdfinfo',file)
    pages=int(re.search(rb'^Pages:\s*(\d+)',pdf_info,re.M)[1])
    if page>pages:raise ValueError(f'This PDF has {pages} pages.')
    info=dict(project=pid,revision=rid,url=url,inspected=True,pages=pages,page=page,paper=re.search(rb'^Page size:\s*(.+)$',pdf_info,re.M)[1].decode().strip(),sha256=hashlib.sha256(file.read_bytes()).hexdigest(),attachments=[])
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        for record in poppler('pdfdetach','-list',file).decode().splitlines()[1:]:
            index,name=record.split(': ',1)
            item={'name':name};info['attachments'].append(item)
            ext=Path(name).suffix.lower()
            if ext in ('.step','.stp') and kind=='drawing':
                saved=tmp/'fabrication.step'
                poppler('pdfdetach','-save',int(index),'-o',saved,file)
                try:solid=cq.importers.importStep(str(saved)).val();box=solid.BoundingBox()
                except Exception as exc:          # (recorded here, while the drawing's STEP is still in its temporary folder)
                    kernel_log.record(exc,operation='import',shapes=dict(step=saved));raise
                from sheet_bends import bends
                item.update(solids=len(solid.Solids()),valid=solid.isValid(),sizeMm=[round(n,4) for n in (box.xlen,box.ylen,box.zlen)],volumeMm3=round(solid.Volume(),4),
                            bends=bends(solid))
            elif ext=='.dxf' and kind=='drawing':
                import ezdxf
                from ezdxf import bbox
                saved=tmp/'fabrication.dxf';poppler('pdfdetach','-save',int(index),'-o',saved,file)
                doc=ezdxf.readfile(saved);bounds=bbox.extents(doc.modelspace())
                item.update(unitCode=doc.units,span=[round(float(n),4) for n in bounds.size][:2],
                            circularFeatures=[dict(x=round(c.dxf.center.x,4),y=round(c.dxf.center.y,4),diameter=round(2*c.dxf.radius,4))
                                              for c in list(doc.modelspace().query('CIRCLE'))[:128]])
        poppler('pdftoppm','-scale-to','1300','-jpeg','-singlefile','-f',page,'-l',page,file,tmp/'sheet')
        picture=(tmp/'sheet.jpg').read_bytes()
    return {'content':[{'type':'text','text':json.dumps(info,ensure_ascii=False)},
                       {'type':'image','mimeType':'image/jpeg','data':base64.b64encode(picture).decode()}]}


if __name__=='__main__':
    pid,rev,kind,part,page,*options=sys.argv[1:]
    print(json.dumps(inspect(pid,int(rev),kind,part,int(page),retry=options==['retry']),separators=(',',':')))
