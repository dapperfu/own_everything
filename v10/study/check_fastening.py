"""Station-level tightening, two-sided drive, keyed preload and unsupported envelopes."""
from pathlib import Path
import math
import sys
import cadquery as cq
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'work'),str(ROOT/'page')]
from assembly_access import ToolSpace
from feature_cad import make
from native_fastening import Fastening,hex_seat
from cad_history import IDENTITY,validate_tool


def regular(af):
    return [[af/math.sqrt(3)*math.cos(math.radians(30+60*i)),
             af/math.sqrt(3)*math.sin(math.radians(30+60*i))] for i in range(6)]


def main():
    purchase={'purchase':{'mpn':'fixture'}}
    def kernel(fs,z=0):
        frame=np.eye(4);frame[2,3]=z
        return dict(features=[dict(type=t,args=a) for t,a in fs],frame=frame.tolist(),tip=len(fs))
    ring=kernel([('profile',dict(rings=[regular(8)],height=4)),('hole',dict(x=0,y=0,diameter=5))])
    screw=kernel([('cylinder',dict(diameter=5,height=15)),('boss',dict(x=0,y=0,top=False,diameter=8,height=4))],-9)
    base=kernel([('block',dict(width=30,depth=30,height=3))],-20)
    toolspec=dict(face=[0,0,-4],axis=[0,0,-1],diameter=4,length=75,hexMm=3,handleDiameter=20)
    nutjoint=dict(part='screw',retention='fixed',axis=[0,0,1])
    screwjoint=dict(part='frame',retention='fixed',axis=[0,0,-1],tool=toolspec)
    parts={'frame':dict(name='Support'),'screw':dict(name='Socket cap screw',manufacturing=purchase,mates=[screwjoint]),
           'nut':dict(name='Locknut',manufacturing=purchase,mates=[nutjoint])}
    resolved={'frame':base,'nut':ring,'screw':screw}
    shapes={k:make(v) for k,v in resolved.items()}
    fast=Fastening(parts,resolved,shapes,{'screw':screwjoint,'nut':nutjoint})
    space=ToolSpace(shapes)
    def step(k,installed,fast=fast):
        joint=parts[k]['mates'][0];op={}
        fast.verify(k,joint,space,set(installed),op)
        fast.finish(k,joint,op,space,set(installed))
        return op
    assert step('screw',['frame'])['fasteningMode']=='insert'
    op=step('nut',['screw'])
    assert 'toolHold' not in op and not op.get('accessHold'),op
    assert len(op['toolChecks'])==2 and op['toolChecks'][1]['role']=='counterhold'
    assert op['toolChecks'][0]['hexMm']==8 and all(c['straightApproach'] for c in op['toolChecks'])
    # (9 Dec, the kart's axle) a counterhold slid in from the side on the screw head, below the nut: the two envelopes lie in
    # separate slabs across the fastener axis, so they cannot meet; one at the nut's own height still needs a joint check
    side=dict(face=[4,0,-2],axis=[1,0,0],diameter=4,length=75,handleDiameter=8)          # (screw frame: the head's flank)
    nutjoint['counterhold']=dict(part='screw',tool=side)
    op=step('nut',['screw'])
    assert not op.get('toolHold') and not op.get('accessHold') and op['toolChecks'][1]['role']=='counterhold',op
    nutjoint['counterhold']=dict(part='screw',tool=dict(side,face=[20,0,11]))          # (beside the nut, 20 mm out)
    assert 'simultaneous clearance' in step('nut',['screw'])['toolHold']
    del nutjoint['counterhold']
    screwjoint['tool']=dict(toolspec)
    del screwjoint['tool']['handleDiameter']
    assert 'counterhold handle diameter' in step('nut',['screw'])['toolHold']
    screwjoint['tool']=toolspec
    nutjoint['counterhold']=dict(part='frame',tool=toolspec)
    assert 'Fit the opposing' in step('nut',['screw'])['toolHold']
    del nutjoint['counterhold'];del screwjoint['tool']
    assert 'mating screw for its counterhold' in step('nut',['screw'])['toolHold']
    parts['screw']['mates'][0]['tool']=toolspec
    pocket=kernel([('profile',dict(rings=[[[-9,-9],[9,-9],[9,9],[-9,9]],regular(8.15)],height=5))])
    shapes['frame']=make(pocket)
    nutjoint.update(part='frame',retention='preload')
    fast=Fastening(parts,dict(resolved,frame=pocket),shapes,{'nut':nutjoint})
    op=step('nut',['frame'],fast)
    assert op['fasteningMode']=='capture' and not op.get('toolChecks') and 'toolHold' not in op
    holes=kernel([('profile',dict(rings=[[[-9,-9],[9,-9],[9,9],[-9,9]]],height=5)),('hole',dict(x=0,y=0,diameter=10))])
    shapes['frame']=make(holes)
    fast=Fastening(parts,dict(resolved,frame=holes),shapes,{'nut':nutjoint})
    assert 'keyed seat' in step('nut',['frame'],fast)['toolHold']
    unsupported=kernel([('cylinder',dict(diameter=8,height=3)),('hole',dict(x=0,y=0,diameter=5))])
    assert hex_seat(unsupported) is None
    nutjoint.update(part='screw',retention='fixed')
    fast=Fastening(parts,dict(resolved,nut=unsupported),shapes,{'nut':nutjoint})
    assert 'Specify the drive face' in step('nut',['screw'],fast)['toolHold']
    # (9 Dec) a glued ply: bonded, no tool and no hold; a washer whose mate says 'capture' is still just a washer.
    glued=dict(part='frame',retention='fixed',axis=[0,0,1],fastening='bond')
    lam=dict(parts,ply=dict(name='Axle block ply (18 mm birch)',mates=[glued]),washer=dict(name='Washer DIN 9021 M20, outboard',manufacturing=purchase,
             mates=[dict(part='frame',retention='fixed',axis=[0,0,1],fastening='capture')]))
    fast=Fastening(lam,dict(resolved,ply=base,washer=ring),dict(shapes,ply=make(base),washer=make(ring)),{'ply':glued,'washer':lam['washer']['mates'][0]})
    bonded={};fast.finish('ply',glued,bonded,space,{'frame'})
    assert bonded['fasteningMode']=='bond' and 'Glue' in bonded['fasteningCue'] and 'toolHold' not in bonded, bonded
    plain={};fast.finish('washer',lam['washer']['mates'][0],plain,space,{'frame'})
    assert plain=={}, plain
    # a bearing slid on by hand is fitted by hand, no hold; a screw said to be 'hand' still needs its fitting described
    slid=dict(part='frame',retention='fixed',axis=[0,0,1],fastening='hand')
    mixed=dict(lam,bearing=dict(name='SKF 6204-2RSH',manufacturing=purchase,mates=[slid]),handscrew=dict(name='Hex bolt M8',manufacturing=purchase,mates=[dict(slid)]))
    fast=Fastening(mixed,dict(resolved,bearing=ring,handscrew=screw),dict(shapes,bearing=make(ring),handscrew=make(screw)),{'bearing':slid,'handscrew':mixed['handscrew']['mates'][0]})
    byhand={};fast.finish('bearing',slid,byhand,space,{'frame'})
    assert byhand=={'fasteningMode':'hand','fasteningCue':'Fit it by hand.'}, byhand
    vague={};fast.finish('handscrew',mixed['handscrew']['mates'][0],vague,space,{'frame'})
    assert 'hand-operated fitting' in vague['toolHold'], vague
    # (9 Dec) an M24 nut (36 mm hex, no measured deep socket of that size) on an open plate takes a ring spanner, swing checked.
    # (10 Dec: the 30 mm hex of this case's first version now has its measured deep socket, STAHLWILLE 51 on a 1/2-inch drive.)
    from native_fastening import check_tool
    plate=kernel([('block',dict(width=120,depth=120,height=5))],-5)
    for af,bore in ((36,24),(30,20)):
        big=kernel([('profile',dict(rings=[regular(af)],height=16)),('hole',dict(x=60,y=60,diameter=bore))])
        big['features'][0]['args']['rings']=[[[x+60,y+60] for x,y in regular(af)]]
        roomy=ToolSpace({'plate':make(plate),'nut':make(big)})
        check,reason=check_tool(roomy,{'plate'},'nut',dict(face=[60,60,16],axis=[0,0,1],hexMm=af,socketEngagement=12,length=150),IDENTITY,{'plate':dict(name='Plate')})
        if af==36:
            assert not reason and check['tool']=='ring spanner' and check['hexMm']==36 and 'No measured deep socket' in check['socketBlocked'], (check,reason)
        else:
            assert not reason and check['tool']=='deep socket' and check['model']=='STAHLWILLE 51 30' and check['outerDiameterMm']==39.7, (check,reason)
    try:validate_tool(dict(toolspec,axis=[0,0,0]))
    except ValueError:pass
    else:raise AssertionError('Invalid counterhold axis accepted')
    print('Tools, simultaneous opposing access, insertion/capture and missing specifications verified.')


if __name__=='__main__':main()
