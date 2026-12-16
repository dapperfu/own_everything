"""Existing surface hardware remains visible on its receiver in a PDF step."""
from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
from assembly_pdf import illustration

def panel(x, left, right, bottom, top):
    points=np.array([[x,left,bottom],[x,right,bottom],[x,right,top],[x,left,top]],dtype=float)
    return points,np.array([[0,1,2],[0,2,3]],dtype=np.int32),[150,160,165]

class DepthTest(unittest.TestCase):
    def test_stack_and_occluded_incoming_part(self):
        # Looking along -X: earlier hardware sits in front of a plate. A
        # separate guard conceals the incoming item. The buried end of a new
        # plug is physically inside the receiver and must remain concealed.
        scene={'plate':panel(0,-20,0,-15,15),'prior':panel(3,-9,-3,-5,5),
               'guard':panel(0,0,20,-15,15),'incoming':panel(-3,4,9,-4,4),
               'behind':panel(-4,-2,-1,-5,5),'plug':panel(-3,-16,-11,-4,4)}
        op=dict(ids=['incoming','plug'],context=['plate'],mode='place',camera=[0,0])
        box=[-5,-22,-17,5,22,17]
        op['frame']=box
        def render(ids,locator=False):
            return np.asarray(illustration(scene,op,ids,box,size=(220,180),up_axis='Z',locate=locator))
        full=render(list(scene))
        without=lambda k,locator=False: render([id for id in scene if id!=k],locator)
        self.assertGreater(np.count_nonzero(np.any(full!=without('prior'),axis=-1)),250)
        self.assertTrue(np.array_equal(without('behind'),full))
        self.assertTrue(np.array_equal(without('plug'),full))
        orange=(full[:,:,0]>full[:,:,1]*1.8)&(full[:,:,1]>full[:,:,2]*1.5)
        self.assertGreater(orange.sum(),100)
        locator=render(list(scene),True)
        self.assertTrue(np.array_equal(locator,without('incoming',True)))
        self.assertTrue(np.array_equal(full,render(list(reversed(scene)))))

    def test_projected_station_and_compact_joint_are_centered(self):
        scene={'deck':panel(0,100,180,25,75),'sleeve':panel(3,154,177,28,49)}
        # A local CAD detail crop near the sleeve must not shift a whole
        # printable tray into the top margin or shrink a projected overview.
        frame=[-10,150,29,14,177,49]
        op=dict(ids=['sleeve'],context=['deck'],mode='place',camera=[0,0],frame=frame,offset=[0,11,30],
                arrows=[[[3,177,67],[3,166,37]]])
        for start in (False,True):
            for mode in ('station','joint'):
                im=np.asarray(illustration(scene,op,list(scene),frame,start,size=(320,240),up_axis='Z',framing=mode))
                y,x=np.nonzero(np.any(im!=249,axis=2))
                self.assertGreater(min(x.min(),319-x.max(),y.min(),239-y.max()),7)
                self.assertLess(abs(x.min()-(319-x.max())),4)
                self.assertLess(abs(y.min()-(239-y.max())),4)
                self.assertGreater(max((x.max()-x.min())/320,(y.max()-y.min())/240),.85)
        # An explicit matched-scale bench or inspection crop intentionally
        # samples only the local patch, independent of how large the plate is.
        cropped=np.asarray(illustration(scene,op,list(scene),frame,size=(320,240),up_axis='Z',framing='crop'))
        self.assertTrue(np.any(cropped[0]!=249) or np.any(cropped[-1]!=249))

    def test_small_joint_and_remote_receiver(self):
        scene={'rail':panel(0,-300,300,-8,8),'nut':panel(2,20,26,-3,3)}
        frame=[-4,-300,-8,4,300,8]
        op=dict(ids=['nut'],context=['rail'],mode='place',camera=[0,0],frame=frame)
        def orange(mode):
            im=np.asarray(illustration(scene,op,list(scene),frame,size=(320,240),up_axis='Z',framing=mode)).astype(float)
            mask=(im[:,:,0]>im[:,:,1]*1.8)&(im[:,:,1]>im[:,:,2]*1.5)
            y,x=np.nonzero(mask);return x,y
        x,y=orange('joint');xs,ys=orange('station')
        self.assertGreater(np.ptp(x),55)
        self.assertGreater(min(x.min(),319-x.max(),y.min(),239-y.max()),8)
        self.assertLess(np.ptp(xs),8)

if __name__=='__main__':unittest.main()
