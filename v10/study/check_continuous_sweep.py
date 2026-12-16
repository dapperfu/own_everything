"""Regression for transverse extraction and a collision between evenly spaced samples."""
from pathlib import Path
import sys
import cadquery as cq

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
from assembly_sweep import boundary_sweep, distance_proof, path_proof


def run():
    # A horizontal pin lifts through an open socket in a cheek plate.
    plate=cq.Workplane('XY').rect(32,40).extrude(4).val()
    seat=cq.Solid.makeCylinder(7.9,6,cq.Vector(0,0,-1))
    throat=cq.Solid.makeBox(8.4,22,6,cq.Vector(-4.2,0,-1))
    cheek=plate.cut(seat.fuse(throat)).clean()
    pin=cq.Solid.makeCylinder(3,30,cq.Vector(0,0,-12))
    travel=[0,75,0]
    assert boundary_sweep(pin,travel) and boundary_sweep(cheek,travel)
    assert path_proof(pin,cheek,travel,{},'pin','cheek')['status']=='clear'
    assert path_proof(pin.translate((2,0,0)),cheek,travel,{},'pin','cheek')['status']=='interference'
    # A cylinder starts in tangent contact with a closed slot floor. It can lift
    # into the slot, but travelling in the opposite direction enters material.
    sheet=cq.Solid.makeBox(30,40,4,cq.Vector(-15,-10,0))
    cut=cq.Solid.makeBox(6,23,6,cq.Vector(-3,0,-1))
    guide=sheet.cut(cut)
    lift=cq.Solid.makeCylinder(2.5,20,cq.Vector(0,2.5,-8))
    assert path_proof(lift,guide,[0,16,0],{},'pin','guide')['status']=='clear'
    assert path_proof(lift,guide,[0,-1,0],{},'pin','guide')['status']=='interference'
    # A tangent face sliding in a different plane need not spend a subdivision budget.
    left=cq.Solid.makeBox(20,20,20);right=left.translate((20,0,0))
    assert path_proof(left,right,[0,15,0],{},'left','right')['status']=='clear'
    narrowed=right.translate((-.005,0,0))
    assert path_proof(left,narrowed,[0,15,0],{},'left','right')['status']=='interference'
    # Two tiny spheres collide near 17.3 mm on an otherwise clear 100 mm stroke.
    ball=cq.Workplane('XY').sphere(.055).val()
    stop=ball.translate((17.3,0,0))
    narrow=path_proof(ball,stop,[100,0,0],{},'ball','stop')
    assert narrow['status']=='interference' and abs(narrow['atFraction']-.173)<.0011,narrow
    assert distance_proof(ball,stop,[100,0,0],max_intervals=1)['status']=='unverified'
    print('Continuous clearance certified a transverse axle, caught an off-center rod and sub-millimetre mid-stroke collision, and preserved an unresolved budget.')


if __name__=='__main__':run()
