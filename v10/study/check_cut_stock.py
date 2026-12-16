"""Reconcile CAD occurrences, exact-fit bar ends, kerf and linked stock dimension edits."""
from pathlib import Path
import copy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
import cut_stock


def run():
    source=dict(kind='material',label='Test merchant',url='https://supplier.example.org/threaded-stock',
                linearStock=dict(sku='M5 A2',lengthMm=1000,kerfMm=2,endLossMm=2,feature='blank',parameter='height'))
    lengths=[200,200,200,148,148,120,120,120]
    def part(i,length):
        return dict(id=str(i),name='Axle '+str(i),tip=1,features=[dict(id='blank',type='cylinder',args=dict(diameter=5,height=length))],
                    manufacturing=dict(orderSource=copy.deepcopy(source)))
    parts={str(i):part(i,v) for i,v in enumerate(lengths)}
    cut_stock.validate(source['linearStock'])
    plan=cut_stock.group_cuts(parts)[0]
    assert len(plan['bars'])==2 and not plan['issues']
    assert sorted(c['part'] for bar in plan['bars'] for c in bar['cuts'])==sorted(parts)
    for bar in plan['bars']:
        assert 4+sum(c['lengthMm']+c['kerfMm'] for c in bar['cuts'])+bar['offcutMm']==1000
    assert cut_stock.group_cuts({})==[]
    former=copy.deepcopy(parts['0'])
    former['manufacturing'].update(process='Hand saw from threaded stock',purchase=dict(mpn='Test M5'))
    former['manufacturing']['orderSource'].pop('linearStock')
    assert cut_stock.group_cuts({'former':former})[0]['issues']
    former['manufacturing']['process']='Laser cut sheet stock'
    assert cut_stock.group_cuts({'plate':former})==[]
    parts['0']['features'][0]['args']['height']=997
    hold=cut_stock.group_cuts(parts)[0];assert hold['issues'] and not hold['bars']
    parts['0']['features'][0]['args']['height']=996
    exact=cut_stock.group_cuts(parts)[0];assert exact['bars'][0]['offcutMm']==0 and exact['bars'][0]['cuts'][0]['kerfMm']==0
    parts['0']['features'][0]['args']['height']={'part':'1','feature':'blank','parameter':'height','scale':2}
    ref=cut_stock.group_cuts(parts)[0];assert ref['bars'][0]['cuts'][0]['lengthMm']==400
    parts['1']['manufacturing']['orderSource']['linearStock']['sku']='M5 plated'
    assert len(cut_stock.group_cuts(parts))==2
    parts['2']['manufacturing']['orderSource'].pop('linearStock')
    assert all(group['issues'] and not group['bars'] for group in cut_stock.group_cuts(parts))
    del parts['2']
    parts['0']['manufacturing']['orderSource']['linearStock']['parameter']='wrongLength'
    assert any('active blank-length parameter' in i for g in cut_stock.group_cuts(parts) for i in g['issues'])
    for invalid in [dict(kerfMm=-2),dict(sku=''),dict(endLossMm=500),dict(lengthMm=float('inf'))]:
        try:cut_stock.validate(dict(source['linearStock'],**invalid))
        except ValueError:pass
        else:raise AssertionError(invalid)
    print('Shared retail stock, exact-fit cuts, variable kerf, trim, parametric edits, mixed variants and unresolved lengths verified.')


if __name__=='__main__':run()
