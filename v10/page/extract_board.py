"""Export named cable data and actual bay solids from the supplied V9 checkout."""
import argparse
import json
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', type=Path)
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    sys.path[:0] = [str(args.stage / 'model'), str(args.stage / 'study')]
    import cad8
    import cad8_bay as bay
    import cad8_public as public
    from design_hash import design_hash
    capture(cad8.build(),bay,public,design_hash(),args.out)


def capture(assembled,bay,public,cad,out):
    parts = {p.id:p for p in assembled if p.shape is not None}
    print('CAD', cad, flush=True)
    for kit in ('mine', 'public'):
        folder = out / kit
        folder.mkdir(parents=True, exist_ok=True)
        rear = {k:p.shape for k,p in parts.items() if p.body == 'rear' and (kit == 'mine' or not public.mine(p))}
        rows = [dict(r, id='w_'+r['id'], allow=parts['w_'+r['id']].allow) for r in bay.WIRES
                if kit == 'mine' or 'w_'+r['id'] in rear]
        if kit == 'public':
            rear.update(public.parts(), bayf=bay.front_panel(public=True).shape)
            for r in public.harness():
                if r['pts']:
                    rows.append(r)
                else:
                    rear[r['id']] = r['shape']
        wires = [{k:v for k,v in r.items() if k != 'shape'} for r in rows if r.get('pts')]
        wire_ids = {r['id'] for r in wires}
        boxes = {}
        for k, shape in rear.items():
            bb = shape.BoundingBox()
            if k in wire_ids or bb.xmax < 285 or bb.xmin > 510 or bb.ymin > 167 or bb.ymax < 62:
                continue
            boxes[k] = [[round(getattr(bb, axis+end),4) for axis in 'xyz'] for end in ('min','max')]
            shape.exportBrep(str(folder/(k+'.brep')))
        data = dict(revision=cad,kit=kit,wires=wires,boxes=boxes)
        (folder/'network.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
        print(kit,len(wires),len(boxes),flush=True)


if __name__ == '__main__':
    main()
