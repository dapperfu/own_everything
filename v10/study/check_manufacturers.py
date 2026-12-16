"""Regression cases for shop geography, driven CAD dimensions and delivered pricing."""
import os
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import manufacturers as m
    import projects as p
    import workshop as w
    import project_checks
    p.initialize()
    by={s['id']:s for s in m.directory()}
    assert len(by)>=4
    business=by['247tailorsteel']
    assert m.buyer_eligibility(business,{})['status']=='needs-buyer'
    assert m.buyer_eligibility(business,{'buyerType':'individual'})['status']=='ineligible'
    assert m.buyer_eligibility(business,{'buyerType':'business'})['url']==business['sources']['buyer-registration']['url']
    fallback={k:v for k,v in business.items() if k!='buyerEligibility'}
    assert m.buyer_eligibility(fallback,{'buyerType':'business'})['status']=='unverified'
    both=dict(fallback,buyerEligibility=dict(sourceId='buyer-registration',accepted=['business','individual']))
    assert m.buyer_eligibility(m.validate(both),{})['status']=='eligible'
    for policy in [None,{},dict(sourceId='missing',accepted=['business']),dict(sourceId='buyer-registration',accepted=['individual','individual']),
                   dict(sourceId='buyer-registration',accepted=['unknown']),dict(sourceId='buyer-registration',accepted=[])]:
        try:m.validate(dict(business,buyerEligibility=policy))
        except ValueError:pass
        else:raise AssertionError(policy)
    laser = by['laserboost']
    coupon = dict(process='laser', material='EN AW-5754-H111', thicknessMm=3,
                  metrics=dict(holeDiameterMm=2.5,holeWebMm=2.1,edgeWebMm=2.1))
    assert m.stock_status(laser['capabilities'][0],coupon)=='Listed stock'
    assert m.stock_status(laser['capabilities'][0],dict(coupon,material='EN AW-5754-H22'))=='Verify exact material'
    assert m.stock_status(laser['capabilities'][0],dict(coupon,thicknessMm=7))=='Thickness outside listing'
    for buyer in ('individual','business','unspecified'):
        assert m.buyer_eligibility(laser,{'buyerType':buyer})['status']=='eligible'
    for margin,expected in [(0,'Pass'),(-.01,'Outside rule'),(.01,'Pass')]:
        checks = m.verify_rules(laser,dict(coupon,metrics={key:value+margin for key,value in coupon['metrics'].items()}))
        assert [row['state'] for row in checks if row['state']!='Review']==[expected]*3
    assert m.coverage(laser,m.destination(dict(country='DE'))) and not m.coverage(laser,m.destination(dict(country='US')))
    german=by['laserteile4you']
    assert m.buyer_eligibility(german,{'buyerType':'individual'})['status']=='eligible'
    assert m.coverage(german,m.destination(dict(country='DE',postcode='10115'))) and not m.coverage(german,m.destination(dict(country='AT')))
    cap=german['capabilities'][0]
    assert m.stock_status(cap,dict(material='EN AW-5754-H111',thicknessMm=3))=='Listed stock'
    assert m.stock_status(cap,dict(material='EN AW-5754-H111',thicknessMm=3.1))=='Thickness outside listing'
    assert m.stock_status(cap,dict(material='EN AW-5754-H22',thicknessMm=3))=='Verify exact material'
    supplier = by['dynamic-parts']
    bend = next(cap for cap in supplier['capabilities'] if cap['process']=='bend')
    assert all(m.coverage(supplier, m.destination(dict(country=c))) for c in ('DE','NL','IT','CH'))
    assert not m.coverage(supplier, m.destination(dict(country='AT')))
    trial = dict(process='bend', material='s355mc', thicknessMm=3, conditions=['bend90'],
                 metrics=dict(flangeMm=14.5, holeDiameterMm=1.5, edgeWebMm=.6))
    assert m.stock_status(bend,trial)=='Listed stock'
    assert m.stock_status(bend,dict(trial,thicknessMm=2))=='Thickness outside listing'
    assert m.stock_status(bend,dict(trial,material='DC01',thicknessMm=2))=='Listed stock'
    assert m.stock_status(bend,dict(trial,material='EN AW-5754-H111'))=='Verify exact material'
    for distance,expected in [(14.49,'Outside rule'),(14.5,'Pass')]:
        rules=m.verify_rules(supplier,dict(trial,metrics=dict(flangeMm=distance)))
        matches=[r for r in rules if r['id'].endswith('-flange')]
        assert len(matches)==1 and matches[0]['state']==expected
    local=dict(by['sendcutsend'], delivery=dict(source='delivery',regions=[dict(country='US',subdivisions=['US-GA'])]))
    m.validate(local)
    assert m.coverage(local,m.destination(dict(country='US',subdivision='US-GA')))
    assert not m.coverage(local,m.destination(dict(country='GE')))
    assert not m.coverage(local,m.destination(dict(country='US',subdivision='US-NY')))
    assert m.coverage(local,m.destination(dict(country='US')))=='Set subdivision'
    for bad in (dict(country='US',subdivision='GE'),dict(country='XY'),dict(country='DE',buyerType='company'),dict(country='',postcode='10115')):
        try:m.destination(bad)
        except ValueError:pass
        else:raise AssertionError(bad)
    assert not m.coverage(by['sendcutsend'],m.destination(dict(country='DE')))
    # Round-trip an actual PDF, including its original bytes and searchable text.
    from io import BytesIO
    import hashlib
    from matplotlib.figure import Figure
    from unittest.mock import patch
    import supplier_guides
    buffer=BytesIO()
    sheet=Figure(figsize=(3,2))
    sheet.text(.05,.5,'Minimum bore diameter 4.0 mm')
    sheet.savefig(buffer,format='pdf')
    source=Path(os.environ['BOARD_WORK_DATA'])/'shop.pdf'
    source.write_bytes(buffer.getvalue())
    drawing=dict(by['jlccnc']['sources']['sheet'],format='pdf',sha256=hashlib.sha256(source.read_bytes()).hexdigest())
    record=dict(by['jlccnc'],sources=dict(by['jlccnc']['sources'],sheet=drawing))
    m.validate(record)
    with patch.object(m,'directory',return_value=[record]):
        ref,original,txt=supplier_guides.files('jlccnc','sheet')
        import public_document
        with patch.object(public_document,'read',return_value=(200,drawing['url'],b'changed','application/pdf')) as remote:
            missing=supplier_guides.excerpt('jlccnc','sheet','bore')
            assert not missing['archived'] and 'changed' in missing['reason'] and not original.is_file() and not txt.is_file()
        with patch.object(public_document,'read',return_value=(200,drawing['url'],source.read_bytes(),'application/pdf')) as remote:
            assert supplier_guides.excerpt('jlccnc','sheet','bore')['archived']
            supplier_guides.ensure('jlccnc','sheet')
            assert remote.call_count==1
        mirror=Path(os.environ['BOARD_WORK_DATA'])/'shared-guides'
        mirror.mkdir()
        (mirror/original.name).write_bytes(source.read_bytes())
        original.unlink()
        assert txt.is_file() and not supplier_guides.archived('jlccnc','sheet')
        with patch.dict(os.environ,BOARD_SUPPLIER_GUIDE_ARCHIVE=str(mirror)),patch.object(public_document,'read',side_effect=AssertionError('unexpected network')):
            assert supplier_guides.excerpt('jlccnc','sheet','bore')['archived']
        supplier_guides.install('jlccnc','sheet',source)
        assert original.suffix=='.pdf' and original.read_bytes()==source.read_bytes()
        assert '4.0 mm' in txt.read_text()
        assert 'Minimum bore' in supplier_guides.excerpt('jlccnc','sheet','bore')['lines'][0]['text']
        source.write_bytes(b'changed')
        try:supplier_guides.install('jlccnc','sheet',source)
        except ValueError:pass
        else:raise AssertionError('Changed manufacturer drawing was accepted.')
    with p.database() as db:
        pid=p.create(db,'Milled test fixture')
        w.schema(db)
        dest=m.destination(dict(country='DE',postcode='10115'))
        w.save(db,'ship-to/'+pid,0,dest)
        part=dict(name='Laser cut strap',features=[
            dict(id='sheet',type='block',args=dict(width=40,depth=30,height=3)),
            dict(id='hole',type='hole',args=dict(x=8,y=10,diameter=1.1)),
            dict(id='hole2',type='hole',diameterTolerance=dict(lower=0,upper=.021,operation='ream'),args=dict(x=20,y=10,diameter=dict(part='strap',feature='hole',parameter='diameter')))],
            tip=3,manufacturing=dict(material='5052-H32',process='Laser cutting'))
        payload=dict(base=0,component='strap',message='Cut a strap from sheet',definition=part)
        rid=cad.commit(db,pid,payload,'Test')
        def state():return m.stores(db,pid,rid,'mine','frame','laser','strap')
        s=state()
        assert {'jlccnc','247tailorsteel','pcbway','dynamic-parts'} <= {shop['id'] for shop in s['providers']}
        # (11 Dec) Manufacturing's suppliers panel: the supplier picked for a method, and the ones the owner adds (https site, the processes it takes)
        # (11 Dec 22:10) the default is Agent decides: a ranked pick until the agent picks
        assert (s['choice']['mode'],s['choice']['by'],s['choice']['version'])==('agent','ranking',0) and s['choice']['provider'] and s['ownProviders']==[] and s['ownVersion']==0
        c=m.save_choice(db,pid,dict(process='laser',provider='pcbway',version=0))
        assert (c['mode'],c['provider'],c['version'])==('owner','pcbway',1)
        for bad in [dict(process='printing',provider='pcbway',version=1),dict(process='laser',provider='nobody',version=1),dict(process='laser',provider=3,version=1)]:
            try:m.save_choice(db,pid,bad)
            except ValueError:pass
            else:raise AssertionError(bad)
        try:m.save_choice(db,pid,dict(process='laser',provider='jlccnc',version=0))
        except p.Conflict:pass
        else:raise AssertionError('A stale pick was saved.')
        for bad in [dict(name='',url='https://x.example',processes=['laser']),dict(name='Shop',url='http://x.example',processes=['laser']),
                    dict(name='Shop',url='https://localhost',processes=['laser']),dict(name='Shop',url='https://x.example',processes=['printing']),
                    dict(name='Shop',url='https://x.example',processes=[])]:
            try:m.save_own(db,pid,dict(version=0,add=bad))
            except ValueError:pass
            else:raise AssertionError(bad)
        own=m.save_own(db,pid,dict(version=0,add=dict(name='Local laser shop',url='https://laser.example/order',processes=['bend','laser'],note=' pick-up ')))
        shop=own['items'][0]
        assert own['version']==1 and shop['processes']==['laser','bend'] and shop['note']=='pick-up' and shop['id'].startswith('own-')
        assert [x['id'] for x in state()['ownProviders']]==[shop['id']] and not m.stores(db,pid,rid,'mine','frame','cnc')['ownProviders']
        assert m.save_choice(db,pid,dict(process='laser',provider=shop['id'],version=1))['provider']==shop['id']
        assert m.save_own(db,pid,dict(version=1,remove=shop['id']))['items']==[] and state()['ownProviders']==[]
        try:m.save_own(db,pid,dict(version=2,remove=shop['id']))
        except ValueError:pass
        else:raise AssertionError('A removed supplier was removed twice.')
        m.save_choice(db,pid,dict(process='laser',provider='',version=2))
        jlc=next(shop for shop in s['providers'] if shop['id']=='jlccnc')
        assert jlc['stock']=='Verify exact material'
        assert jlc['rules'][0]['state']=='Review' and s['parts'][0]['metrics']=={}
        part['features'][2]['diameterTolerance']['pilotDiameter']=1.0
        rid=cad.commit(db,pid,dict(base=rid,component='strap',message='Specify initial laser pilot',definition=part),'Test')
        scoped=state()
        jlc=next(shop for shop in scoped['providers'] if shop['id']=='jlccnc')
        assert (jlc['rules'][0]['state'],jlc['rules'][0]['limitMm'])==('Outside rule',1.5)
        assert scoped['parts'][0]['metrics']=={'holeDiameterMm':1.,'holeWebMm':10.95,'edgeWebMm':7.45}
        assert m.stock_status(by['sendcutsend']['capabilities'][0],s['parts'][0])=='Thickness outside listing'
        part['features'][0]['args']['height']=3
        part['features'][1]['args']['diameter']=3
        part['features'][2]['diameterTolerance']['pilotDiameter']=2.8
        r=cad.commit(db,pid,dict(base=rid,component='strap',message='Drill for production',definition=part), 'Test')
        rid=r
        def quotes(payload=None,quantity=2):return m.quote_data(db,pid,state(),'mine','frame','strap',quantity,'EUR',payload)
        bores=state()['parts'][0]['finishedBores']
        assert bores==[dict(feature='hole2',operation='ream',minimumMm=3,maximumMm=3.021,pilotDiameterMm=2.8)]
        for tolerance in [dict(lower=.03,upper=.01,operation='ream'),dict(lower=-4,upper=0,operation='ream'),dict(lower=0,upper=.01,operation='ream',pilotDiameter=3),dict(lower=0,upper=.01,operation='inspect',pilotDiameter=2.8)]:
            try:cad.diameter_limits(dict(id='bore',type='hole',diameterTolerance=tolerance),3)
            except ValueError:pass
            else:raise AssertionError('Invalid finished diameter accepted')
        scope=quotes()['scope']
        payload=dict(scope=scope,provider='pcbway',evidence='shop test quotation A',amount=31,validUntil='2099-12-01',exact=True,landed=True,kind='firm',version=0)
        # A firm, landed price alone does not establish buyer eligibility.
        assert not quotes(payload)['lowest']
        payload.update(buyerConfirmed=True,version=1)
        assert quotes(payload)['lowest']==['pcbway']
        assert m.context(db,pid)['buyerEligibility']['pcbway']['quote']=='shop test quotation A'
        import bom_tasks
        assert m.fabrication_policy(db,pid)['editable'] and not m.fabrication_policy(db,p.BOARD)['editable']
        m.save_policy(db,pid,dict(version=0,milling=False,finishBores=False))
        assert m.methods(db,pid)['off']==['cnc'], '(14 Dec) a policy posted with milling switches CNC milling, its one control'
        blocked=quotes()
        assert blocked['policyIssues'] and not blocked['lowest'] and any(s['quote'] for s in blocked['providers'])
        assert any(it['key']=='cad-fabrication-strap' and it['automatic'] for it in bom_tasks.get(db,pid,None,'mine')['items'])
        assert m.stores(db,pid,None,'mine','frame','cnc')['policyIssues']==['This project excludes CNC milling.']
        m.save_policy(db,pid,dict(version=1,milling=True,finishBores=True))
        assert not quotes()['policyIssues'] and quotes()['lowest']==['pcbway']
        # (14 Dec) a method switched off (its card's switch, the agent): its suppliers name the component asked, its quotes are not comparable
        switched=m.save_method(db,pid,dict(version=m.methods(db,pid)['version'],off='laser'))
        assert quotes()['policyIssues']==['Laser cut strap: this project excludes laser cutting (its switch in Manufacturing is off).'] and not quotes()['lowest']
        assert m.stores(db,pid,None,'mine','frame','laser')['policyIssues']==['This project excludes laser cutting (its switch in Manufacturing is off).']
        m.save_method(db,pid,dict(version=switched['version'],on='laser'))
        assert not quotes()['policyIssues'] and quotes()['lowest']==['pcbway']
        other=dict(payload,provider='jlccnc',kind='estimate',amount=10,exact=False,version=0)
        assert quotes(other)['lowest']==['pcbway']
        for version,fields in enumerate([{'landed':False},{'exact':False},{'validUntil':'2000-01-01'}],2):
            assert not quotes(dict(payload,version=version,**fields))['lowest']
        assert quotes(dict(payload,version=5))['lowest']==['pcbway']
        unsupported=state()
        next(shop for shop in unsupported['providers'] if shop['id']=='pcbway')['stock']='Thickness outside listing'
        assert not m.quote_data(db,pid,unsupported,'mine','frame','strap',2,'EUR')['lowest']
        assert not quotes(quantity=3)['lowest']
        w.save(db,'ship-to/'+pid,1,m.destination(dict(country='DE',postcode='80331')))
        assert not quotes()['lowest']
        rr,rows=m.parts(db,pid,0,'mine','frame')
        assert (rr,rows)==(0,[])
        geo=project_checks.calculate(db,pid,rid,dict(part='strap',anchor='bounds-center'),dict(part='strap',anchor='vertex:0'),[0,10,0])
        assert geo['distanceMm']>0 and abs(geo['momentNm'][1])<1e-10
        curved = dict(name='Round test coupon',features=[
            dict(id='outline',type='profile',args=dict(height=2,rings=[[[0,0],[20,0],[20,15],[0,15]]])),
            dict(id='cut',type='hole',args=dict(x=4,y=8,diameter=3))],tip=2,
            manufacturing=dict(material='5052-H32',process='Laser cutting'))
        new=cad.commit(db,pid,dict(base=rid,component='coupon',message='Measure cut edge',definition=curved),'Test')
        coupon=next(row for row in m.parts(db,pid,new,'mine','frame')[1] if row['id']=='coupon')
        assert abs(coupon['metrics']['edgeWebMm']-2.5)<1e-6
        curve_with_slot=dict(curved,features=[dict(id='outline',type='profile',args=dict(height=2,rings=[
            [[0,0],[40,0],[40,25],[0,25]],[[10,5],[16,5],[16,18],[10,18]]])),
            dict(id='cut',type='hole',args=dict(x=8,y=10,diameter=3))])
        newest=cad.commit(db,pid,dict(base=new,component='slotted',message='Measure adjacent opening',definition=curve_with_slot),'Test')
        slotted=next(row for row in m.parts(db,pid,newest,'mine','frame')[1] if row['id']=='slotted')
        assert abs(slotted['metrics']['holeWebMm']-.5)<1e-6 and abs(slotted['metrics']['edgeWebMm']-5)<1e-6
        profile_only=dict(curve_with_slot,tip=1,features=[dict(id='outline',type='profile',args=dict(height=2,rings=[
            [[0,0],[40,0],[40,25],[0,25]],[[10,5],[16,5],[16,18],[10,18]],[[16.35,6],[20,6],[20,11],[16.35,11]]]))])
        final=cad.commit(db,pid,dict(base=newest,component='blank',message='Measure two cutouts',definition=profile_only),'Test')
        blank=next(row for row in m.parts(db,pid,final,'mine','frame')[1] if row['id']=='blank')
        assert abs(blank['metrics']['holeWebMm']-.35)<1e-6 and abs(blank['metrics']['edgeWebMm']-5)<1e-6
        disc=dict(name='Laser cut disc',features=[
            dict(id='stock',type='cylinder',args=dict(height=2,diameter=20)),
            dict(id='through',type='hole',args=dict(x=6,y=0,diameter=3)),
            dict(id='sink',type='countersink',args=dict(x=6,y=0,diameter=5,depth=1,top=True))],
            tip=3,manufacturing=dict(material='5052-H32',process='Laser cutting'))
        disc_rev=cad.commit(db,pid,dict(base=final,component='disc',message='Laser cut disc with countersink',definition=disc),'Test')
        row=next(row for row in m.parts(db,pid,disc_rev,'mine','frame')[1] if row['id']=='disc')
        assert row['thicknessMm']==2 and row['metrics']==dict(holeDiameterMm=3,edgeWebMm=2.5)
        disc['features'][-1]['args']['x']=-3
        blind=cad.commit(db,pid,dict(base=disc_rev,component='disc',message='Separate blind recess',definition=disc),'Test')
        row=next(row for row in m.parts(db,pid,blind,'mine','frame')[1] if row['id']=='disc')
        assert row['metrics']=={}
        # A circle reaching a pre-cut neck creates part of the outer perimeter.
        # Its side flanks are not negative material ligaments or a third bore.
        open_slot=dict(name='Open profile test',tip=4,manufacturing=dict(material='5052-H32',process='Laser cutting'),features=[
            dict(id='sheet',type='profile',args=dict(height=2,rings=[[
                [0,0],[40,0],[40,30],[22,30],[22,20],[18,20],[18,30],[0,30]]])),
            dict(id='one',type='hole',args=dict(x=6,y=6,diameter=4)),
            dict(id='two',type='hole',args=dict(x=34,y=6,diameter=4)),
            dict(id='seat',type='hole',args=dict(x=20,y=20,diameter=8))])
        keyrev=cad.commit(db,pid,dict(base=blind,component='plate',message='Cut joined perimeter',definition=open_slot),'Test')
        row=next(row for row in m.parts(db,pid,keyrev,'mine','frame')[1] if row['id']=='plate')
        assert row['metrics']==dict(edgeWebMm=4.,holeWebMm=24.,holeDiameterMm=4.)
        stored=cad.rev(db,pid,keyrev)[1]['parts']['plate']['fabricationMetrics']
        assert stored['cuts'][-1]==dict(kind='perimeter',radiusMm=4.,throatMm=4.)
        assert not row.get('topologyIssues')
        # A claimed reamed bore opens into this perimeter, even though its pilot remains closed.
        open_slot['features'][-1].update(args=dict(x=13.5,y=20,diameter=10),diameterTolerance=dict(
            lower=0,upper=.02,operation='ream',pilotDiameter=3))
        finish=cad.commit(db,pid,dict(base=keyrev,component='plate',message='Detect open finished bore',definition=open_slot),'Test')
        row=next(row for row in m.parts(db,pid,finish,'mine','frame')[1] if row['id']=='plate')
        stored=cad.rev(db,pid,finish)[1]['parts']['plate']['fabricationMetrics']
        assert stored['cuts'][-1]['kind']=='bore' and stored['finishedCuts'][-1]['kind']=='perimeter'
        assert row['metrics']['holeDiameterMm']==3 and row['topologyIssues']
        expected=[a for a in bom_tasks.get(db,pid,finish,'mine')['items'] if a['key']=='cad-bore-plate']
        assert len(expected)==1 and expected[0]['automatic'] and 'closed bore' in expected[0]['evidence']
        # Existing revisions with obsolete signed circle estimates are remeasured without mutating their snapshot.
        older=cad.rev(db,pid,keyrev)[1]
        older['parts']['plate']['fabricationMetrics']={'edgeWebMm':-4}
        with patch.object(cad,'rev',return_value=(keyrev,older)):
            rebuilt=next(row for row in m.parts(db,pid,keyrev,'mine','frame')[1] if row['id']=='plate')
            assert rebuilt['metrics']==dict(edgeWebMm=4.,holeWebMm=24.,holeDiameterMm=4.)
            with patch.object(cad,'kernel',side_effect=AssertionError('historical results should be cached')):
                again=m.parts(db,pid,keyrev,'mine','frame')[1]
            assert older['parts']['plate']['fabricationMetrics']=={'edgeWebMm':-4}
        from bom_tasks import get as bom
        assert 'cad-laser-blank-disc' in {a['key'] for a in bom(db,pid,blind,'mine')['items']}
        assert 'cad-laser-blank-disc' not in {a['key'] for a in bom(db,pid,disc_rev,'mine')['items']}
        with patch.object(m,'directory',return_value=[local]):
            for seq,area,listed,pending in [(2,'',[],[local['id']]),(3,'US-GA',[local['id']],[]),(4,'US-NY',[],[])]:
                w.save(db,'ship-to/'+pid,seq,m.destination(dict(country='US',subdivision=area)))
                context=m.context(db,pid)
                assert context['providers']==listed and context['needsSubdivision']==pending
        # Legacy destination and historical quote scopes survive a settings upgrade.
        other_pid=p.create(db,'Customer-specific laser procurement')
        legacy=dict(country='DE',subdivision='DE-BE',postcode='10115')
        w.save(db,'ship-to/'+other_pid,0,legacy)
        _,unknown=m.location(db,other_pid)
        assert unknown==dict(legacy,buyerType='unspecified')
        assert m.quote_scope(other_pid,rid,'mine','frame',part,legacy,1)==m.quote_scope(other_pid,rid,'mine','frame',part,unknown,1)
        candidate=dict(name='Buyer test sheet',features=[dict(id='sheet',type='block',args=dict(width=40,depth=30,height=3))],
                       tip=1,manufacturing=dict(material='EN AW-5754-H111',process='Laser cutting',supplier=business['id']))
        first=cad.commit(db,other_pid,dict(base=0,component='plate',message='Cut one side',definition=candidate),'Test')
        second=cad.commit(db,other_pid,dict(base=first,component='other',message='Cut second side',definition=candidate),'Test')
        def buying_as(data):
            return m.save_destination(db,other_pid,dict(version=m.location(db,other_pid)[0],**data))
        def offer():
            return m.stores(db,other_pid,second,'mine','frame','laser','plate')
        def holds():
            return [x for x in bom_tasks.get(db,other_pid,second,'mine')['items'] if x['key'].startswith('cad-buyer-')]
        def offer_price(payload=None):
            return m.quote_data(db,other_pid,offer(),'mine','frame','plate',1,'EUR',payload)
        assert offer()['providers'] and len(holds())==1 and holds()[0]['url']==business['sources']['buyer-registration']['url']
        trial_quote=dict(scope=offer_price()['scope'],provider=business['id'],evidence='test quote',amount=20,
                         validUntil='2099-12-01',exact=True,landed=True,kind='firm',buyerConfirmed=True,version=0)
        assert not offer_price(trial_quote)['lowest']
        assert buying_as({'buyerType':'individual'})==dict(legacy,buyerType='individual')
        assert business['id'] not in {x['id'] for x in offer()['providers']} and 'Select a shop' in holds()[0]['task']
        excluded=offer()['excludedProviders']
        assert any(x['id']==business['id'] and x['buyer']['status']=='ineligible' for x in excluded)
        try:offer_price(dict(trial_quote,scope=offer_price()['scope']))
        except ValueError:pass
        else:raise AssertionError('Excluded shop accepted a price')
        assert business['id'] not in m.context(db,other_pid)['providers']
        assert buying_as({'buyerType':'business'})==dict(legacy,buyerType='business') and not holds()
        assert buying_as({'postcode':'10117'})['buyerType']=='business'
        moved=buying_as({'country':'NL'})
        assert moved==dict(country='NL',subdivision='',postcode='',buyerType='business')
        import projects
        try:m.save_destination(db,other_pid,dict(version=0,buyerType='individual'))
        except projects.Conflict:pass
        else:raise AssertionError('A stale client overwrote the project buyer')
        blank=p.create(db,'Unlocated buyer')
        assert m.save_destination(db,blank,dict(version=0,buyerType='individual'))==dict(country='',subdivision='',postcode='',buyerType='individual')
    print('PASS region restrictions, exact stock, driven geometry, drawing rules, quote expiry/scope, CAD anchors.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ['BOARD_SUPPLIER_CATALOG']='fallback'          # (12 Dec) the makers' rules as the builder ships them (suppliers/, the same files as the
        run()                                                    # suppliers repository's): offline, never the network
