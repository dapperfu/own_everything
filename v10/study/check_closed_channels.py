"""Measure rotated closed cut channels from DXF, exclude open/recessed material, and count model instances."""
from pathlib import Path
import tempfile
import sys

import ezdxf
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'work'),str(ROOT/'page')]
from profile_sheet import CutLayout, landscape_blank, clockwise
from project_drawing import model_family


def main():
    contour=np.array([(0,3),(8,3),(8,0),(10,0),(10,5),(2,5),
                      (2,13),(8,13),(8,10),(10,10),(10,15),(0,15)],dtype=float)
    angle=np.deg2rad(28)
    rotation=np.array([[np.cos(angle),-np.sin(angle)],[np.sin(angle),np.cos(angle)]])
    def map_points(points):
        return np.asarray(points)@rotation.T+[-21,12]
    with tempfile.TemporaryDirectory() as work:
        for reverse in [False,True]:
            dxf=ezdxf.new()
            space=dxf.modelspace()
            # Outer perimeter has the same narrow teeth as the through channel.
            # These teeth are on the outside and must not enter the channel register.
            outline=[(-8,-8),(26,-8),(26,26),(25,26),(25,18),(22,18),(22,26),
                     (18,26),(18,18),(15,18),(15,26),(-8,26)]
            space.add_lwpolyline(map_points(outline),close=True)
            points=list(contour)
            points.insert(3,(9,0))
            space.add_lwpolyline(map_points(points[::-1] if reverse else points),close=True)
            space.add_lwpolyline(map_points([(16,0),(19,0),(19,12),(16,12)]),close=True)
            space.add_circle(map_points([13,15]),radius=1)
            path=Path(work)/'fixture.dxf'
            dxf.saveas(path)
            layout=CutLayout(path)
            assert len(layout.channels)==1
            ch=layout.channels[0]
            assert len(ch.ends)==2
            expected=map_points([[9,0],[9,10]])
            assert all(any(np.linalg.norm(end.center-pt)<.00003 and abs(end.width-2)<.00003 for end in ch.ends)
                       for pt in expected)
            assert ch.passage and abs(np.linalg.norm(ch.passage[1]-ch.passage[0])-2)<.00003
        stock=ezdxf.new()
        model=stock.modelspace()
        model.add_lwpolyline([(-7,45),(8,45),(8,220),(-7,220)],close=True)
        model.add_circle((.5,63),radius=2)
        path=Path(work)/'long.dxf'
        stock.saveas(path)
        source=CutLayout(path)
        view=landscape_blank(source)
        assert np.allclose(view.hi-view.lo,[175,15]) and np.allclose(source.hi-source.lo,[15,175])
        hole=next(e for e in view.edges if e.kind=='CIRCLE')
        assert np.allclose(hole.center,clockwise(source.lo+[7.5,18]))
        assert np.allclose(clockwise(source.lo),[view.lo[0],view.hi[1]])
    parts={'base':{'tip':1},'second':{'tip':1,'instanceOf':'base'},'spare':{'tip':1},
           'rolled-back':{'tip':0,'instanceOf':'base'}}
    assert model_family(parts,'base')==model_family(parts,'second')==dict(familyId='base',modelQuantity=2)
    assert model_family(parts,'spare')['modelQuantity']==1
    del parts['second']
    assert model_family(parts,'base')['modelQuantity']==1
    print('Rotated and reversed channels, split end edges, measured passage and revision family counts verified.')


if __name__=='__main__':
    main()
