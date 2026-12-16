"""Profile-derived dimensions distinguish an open circular entry, a convex nose and a closed bore."""
from pathlib import Path
import sys
import cadquery as cq
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
from blank_topology import profile_centres


def block(w,d,xy):return cq.Solid.makeBox(w,d,2,(*xy,0))
def circle(r,xy):return cq.Solid.makeCylinder(r,2,(*xy,0))
plate=block(40,30,(0,0)).cut(circle(5,(20,20))).cut(block(4,15,(18,20))).cut(circle(2,(6,6))).clean()
for shape in (plate,plate.rotate((0,0,0),(0,0,1),37)):
    records=profile_centres(shape)
    assert len(records)==2
    slot=next(row for row in records if row['kind']=='perimeter')
    assert abs(slot['radiusMm']-5)<1e-6 and abs(slot['throatMm']-4)<1e-6 and not slot['reference']
    assert abs(next(row for row in records if row['kind']=='bore')['radiusMm']-2)<1e-6
nose=block(4,15,(18,0)).fuse(circle(5,(20,15))).clean()
assert profile_centres(nose)==[]
# A square-bottomed notch cannot acquire a reference radius.
assert profile_centres(block(40,30,(0,0)).cut(block(8,12,(16,18))).clean())==[]
# Every line and arc must lie on machine Z=0 even when the generating solid is elevated.
from project_drawing import blank_section
import tempfile
import ezdxf
with tempfile.TemporaryDirectory() as output:
    path=Path(output)/'shop.dxf'
    cq.exporters.export(blank_section(plate.translate((0,0,9))),str(path))
    drawing=ezdxf.readfile(path)
    assert drawing.units==4
    for entity in drawing.modelspace():
        pts=([entity.dxf.start,entity.dxf.end] if entity.dxftype()=='LINE' else [entity.dxf.center])
        assert all(abs(p.z)<1e-8 for p in pts)
    rebuilt=cq.importers.importDXF(str(path)).wires().toPending().extrude(2).val()
    diff=sum(s.Volume() for shape in (rebuilt.cut(plate),plate.cut(rebuilt)) for s in shape.Solids())
    assert diff<1e-6
print('PASS rotated round seat, closed bore, convex and square-bottom control geometries.')
