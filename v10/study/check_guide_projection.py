"""Printed step directions remain in the CAD world frame and the model's vertical stays up."""
from pathlib import Path
import sys
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
from assembly_pdf import projection_axes

for camera in ([34,24],[0,90],[90,0],[-45,-21]):
    y_up,z_up=(projection_axes(camera,axis) for axis in ('Y','Z'))
    assert np.allclose(y_up[:,2],z_up[:,2])
    for axes,pole in ((y_up,[0,1,0]),(z_up,[0,0,1])):
        assert np.allclose(axes.T@axes,np.eye(3))
        right,down,_=pole@axes
        assert abs(right)<1e-8 and down<1e-8
print('PASS guide projection for both CAD coordinate systems and pole-aligned views.')
