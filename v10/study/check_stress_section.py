"""Integrate an affine stress field on an aligned interface and an oblique polygon."""
from pathlib import Path
import sys
import numpy as np
from skfem import MeshTet,Basis,ElementTetP2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
from stress_section import section_result

mesh=MeshTet.init_tensor(np.arange(3),np.arange(3),np.arange(3))
q=Basis(mesh,ElementTetP2(),intorder=2).global_coordinates()
stress=np.zeros((3,3,*q.shape[1:]))
for i in range(3):stress[i,i]=1+q[0]+2*q[1]+3*q[2]
for a,b,area in [([0,1,1],[2,1,1],4),([0,0,0],[2,2,2],3*np.sqrt(3))]:
    result=section_result(mesh,q,stress,np.array(a),np.array(b))
    assert np.isclose(result['areaMm2'],area)
    assert np.isclose(result['meanNormalMPa'],7)
    assert np.allclose(result['resultantN'],np.array(result['normal'])*area*7)
print('Mesh-aligned and oblique sections reproduce exact integrated area and affine normal stress.')
