"""Rebuild a thicker board rail in a temporary project store and verify the working guide.

Its fixture is the board's own release (check_builder.py --include-board): the CAD bundle v10/cad/cache/board-history.zip (built
locally, not in git; a worktree needs a copy from the main checkout) and the published page v10/FOLDING_BOARD_V9_FINAL.html of the
same design. When the two disagree the release archive is never made and the guide cannot be derived (10 Dec 2026: "The published
assembly source for this revision is unavailable."): the check says which design each one holds before it runs."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def fixture():
    """the board release this check needs: the CAD bundle and the published page of the same design -> the design"""
    bundle,page=ROOT/'cad/cache/board-history.zip',ROOT/'FOLDING_BOARD_V9_FINAL.html'
    if not bundle.is_file():
        raise SystemExit('FIXTURE MISSING: '+str(bundle)+' (the board CAD export; copy it from the main checkout into a worktree).')
    with zipfile.ZipFile(bundle) as z:
        release=json.loads(z.read('project.json')).get('release')
    shown=set(re.findall(rb'"design":"([0-9a-f]{16})"',page.read_bytes()))
    if {release.encode()}!=shown:
        raise SystemExit('FIXTURE MISMATCH: the CAD bundle is release %s, the published page shows %s. Publish the page for this release '
                         '(page/build8.py) or export the CAD again, then rerun.' % (release,', '.join(s.decode() for s in sorted(shown)) or 'no design'))
    return release


def run():
    import cad_history as cad
    import projects as p
    from board_draft import derive,revision_page,DATA,BINARY
    p.initialize()
    with p.database() as db:
        cad.import_board(db);db.commit();n,published=cad.rev(db,p.BOARD)
        rail=published['parts']['rail_rr'];feature=rail['features'][0]
        r=cad.commit(db,p.BOARD,dict(base=n,component='rail_rr',edit=dict(kind='parameter',feature=feature['id'],field='height',value=feature['args']['height']+.2),message='Check a thicker rail'),'Fixture CAD')
        db.commit()
        source,start,_,data,binary,meshes=derive(db,r,'mine-frame')
        plan=data['assembly'];guide=plan['story']['variants']['mine-frame']
        assert plan['projectRevision']==r and plan['cleared'] is False
        held=[op for chapter in guide for op in chapter['ops'] if 'CAD change' in op.get('fitMessage','')]
        assert held and all(not op.get('offset') and 'rail_rr' in op['fitMessage'] for op in held)
        assert any(op.get('offset') for chapter in guide for op in chapter['ops'])
        assert len(meshes['rail_rr'][0])==len(cad.detail(db,p.BOARD,'rail_rr',r)['geometry']['v'])
        archive=json.JSONDecoder().raw_decode(source[start:])[0]['assembly']['story']['variants']['mine-frame']
        assert [s['title'] for s in guide]==[s['title'] for s in archive]
        rendered=revision_page(source,data,binary)
        assert '<figure id="as-detail"' in rendered
        assert (ROOT/'page'/'review8.js').read_text() in rendered
        assert json.JSONDecoder().raw_decode(rendered[DATA.search(rendered).end():])[0]['assembly']['projectRevision']==r
        import base64,gzip
        assert gzip.decompress(base64.b64decode(BINARY.search(rendered)[2]))==binary
        assert cad.rev(db,p.BOARD,n)[1]['parts']['rail_rr']==rail
        print(len(held),'fittings need new evidence. Working guide and archived published rail checked.')


if __name__=='__main__':
    design=fixture()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ.setdefault('BOARD_WORK_EVENTS',os.path.join(tmp,'events.jsonl'))          # (never the live activity log)
        run()
    print('Board release', design)
