"""Native 3D features: placements on any face or axis, revolve, sweep, shell, patterns, mirror,
combine and edge selections that survive edits, saved and rebuilt through the revision store."""
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cadquery as cq
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    import cad_history as cad
    import feature_cad
    import projects

    def solid(db,pid,key,rid=None):
        _,doc=cad.rev(db,pid,rid)
        job=cad.resolve(doc['parts'],[key])[key]
        return feature_cad.make(dict(job,frame=cad.IDENTITY))

    def close(a,b,tol=1e-6):
        assert abs(a-b)<=tol*max(1,abs(b)),(a,b)

    def faces(shape,kind):
        return [f for f in shape.Faces() if f.geomType()==kind]

    projects.initialize()
    block=dict(id='blank',type='block',args=dict(width=40,depth=50,height=40))
    with projects.database() as db:
        pid=projects.create(db,'3D features')
        rev=0

        def commit(key,features,**extra):
            nonlocal rev
            rev=cad.commit(db,pid,dict(base=rev,component=key,message='Save '+key,definition=dict(name=key,tip=len(features),features=features,**extra)),'Check')
            return solid(db,pid,key)

        def save(key,features):
            # Validated and resolved exactly as a commit does, then built in this process by the same kernel.
            part=dict(id=key,name=key,policy='parametric',features=features,tip=len(features),frame=cad.IDENTITY,mates=[],moves=[])
            cad.check_features(part)
            return feature_cad.make(cad.resolve({key:part},[key])[key])

        def refused(key,features,words,saved=False):
            try:(commit if saved else save)(key,features)
            except ValueError as exc:assert words in str(exc),exc
            else:raise AssertionError(key+' was admitted')

        # 1. A Ø31.8 bar bore along X through a clamp block is one true cylinder, not stepped prisms.
        clamp=commit('clamp',[block,dict(id='bar-bore',type='hole',plane=dict(face='+X'),args=dict(x=25,y=20,diameter=31.8))])
        bores=faces(clamp,'CYLINDER')
        assert len(bores)==1 and len(clamp.Faces())==7,[f.geomType() for f in clamp.Faces()]
        cylinder=BRepAdaptor_Surface(bores[0].wrapped).Cylinder()
        close(cylinder.Radius(),15.9)
        axis=cylinder.Axis().Direction();location=cylinder.Axis().Location()
        assert abs(abs(axis.X())-1)<1e-12 and abs(location.Y()-25)<1e-9 and abs(location.Z()-20)<1e-9
        close(clamp.Volume(),40*50*40-math.pi*15.9**2*40)

        # 2. Holes, bosses, counterbores, countersinks, pads and pockets on other faces and axes.
        boss=save('side-boss',[block,dict(id='pin',type='boss',plane=dict(face='-Y'),args=dict(x=10,y=12,diameter=5,height=8))])
        close(boss.Volume(),80000+math.pi*2.5**2*8);assert abs(boss.BoundingBox().ymin+8)<1e-6
        pin=BRepAdaptor_Surface(faces(boss,'CYLINDER')[0].wrapped).Cylinder()
        assert abs(abs(pin.Axis().Direction().Y())-1)<1e-12 and abs(pin.Location().X()-10)<1e-9 and abs(pin.Location().Z()-12)<1e-9
        close(save('pocket',[block,dict(id='window',type='pocket',plane=dict(face='+Y'),args=dict(depth=3,rings=[[[5,2],[25,2],[25,12],[5,12]]]))]).Volume(),80000-20*10*3)
        stepped=[block,dict(id='riser',type='boss',args=dict(x=30,y=40,diameter=8,height=10,top=True))]
        blind=save('blind',stepped+[dict(id='m5',type='hole',plane=dict(face='+Z',near=[10,10,40]),thread='M5x0.8',args=dict(x=10,y=10,diameter=4.2,depth=10))])
        close(blind.Volume(),80000+math.pi*16*10-math.pi*2.1**2*10)
        assert abs(blind.BoundingBox().zmax-50)<1e-9   # the hole started on the plate face at Z40, not the riser top at Z50
        close(save('cbore',[block,dict(id='cb',type='counterbore',plane=dict(face='+X'),args=dict(x=25,y=20,diameter=10,depth=5))]).Volume(),80000-math.pi*25*5)
        sink=save('csink',[block,dict(id='cs',type='countersink',plane=dict(face='-X'),args=dict(x=25,y=20,diameter=10,depth=3)),
                           dict(id='h',type='hole',plane=dict(face='-X'),args=dict(x=25,y=20,diameter=4))])
        cone=BRepAdaptor_Surface(faces(sink,'CONE')[0].wrapped).Cone()
        assert abs(abs(cone.Axis().Direction().X())-1)<1e-12 and abs(abs(math.degrees(cone.SemiAngle()))-45)<1e-9
        tab=save('tab',[block,dict(id='tab',type='pad',plane=dict(face='+X'),args=dict(height=5,rings=[[[10,5],[40,5],[40,15],[10,15]]]))])
        close(tab.Volume(),81500);assert abs(tab.BoundingBox().xmax-45)<1e-9
        shaft=save('shaft',[dict(id='rod',type='cylinder',plane=dict(origin=[0,0,0],normal='+X'),args=dict(diameter=8,height=40))])
        b=shaft.BoundingBox();assert abs(b.xlen-40)<1e-9 and abs(b.ylen-8)<1e-9 and abs(b.zlen-8)<1e-9

        # 3. Equivalence with the original schema: a plane on the +Z face is the old top hole.
        old=save('legacy-hole',[block,dict(id='h',type='hole',args=dict(x=12,y=7,diameter=6))])
        new=save('plane-hole',[block,dict(id='h',type='hole',plane=dict(face='+Z'),args=dict(x=12,y=7,diameter=6))])
        close(old.Volume(),new.Volume(),1e-12)
        assert [round(v,9) for v in old.BoundingBox().__dict__.values() if isinstance(v,float)]==[round(v,9) for v in new.BoundingBox().__dict__.values() if isinstance(v,float)]

        # 4. Revolve (with a groove) and sweep.
        profile=[[[0,0],[6,0],[6,20],[4,20],[4,35],[0,35]]]
        turned=save('turned',[dict(id='body',type='revolve',plane=dict(origin=[0,0,0],normal='+X'),args=dict(rings=profile)),
                              dict(id='groove',type='revolve',op='cut',plane=dict(origin=[0,0,0],normal='+X'),args=dict(rings=[[[5,8],[7,8],[7,9.2],[5,9.2]]]))])
        close(turned.Volume(),math.pi*(36*20+16*15)-math.pi*(36-25)*1.2)
        b=turned.BoundingBox();assert abs(b.xlen-35)<1e-9 and abs(b.ylen-12)<1e-9
        assert len(faces(turned,'CYLINDER'))>=3 and all(abs(abs(BRepAdaptor_Surface(f.wrapped).Cylinder().Axis().Direction().X())-1)<1e-12 for f in faces(turned,'CYLINDER'))
        wire=save('wire',[dict(id='rod',type='sweep',path=[[0,0,0],[0,0,30],[40,0,30]],args=dict(diameter=4,bendRadius=8))])
        close(wire.Volume(),math.pi*4*((30-8)+(40-8)+math.pi/2*8),1e-6)
        assert len(faces(wire,'TORUS'))==1

        # 5. Shell, open and closed.
        close(save('cup',[block,dict(id='hollow',type='shell',faces=[dict(face='+Z')],args=dict(thickness=2))]).Volume(),80000-36*46*38)
        close(save('box',[block,dict(id='hollow',type='shell',faces=[],args=dict(thickness=2))]).Volume(),80000-36*46*36)

        # 6. Linear and circular patterns, a pattern of a pattern, mirror of features and of the body.
        row=save('row',[block,dict(id='h1',type='hole',args=dict(x=5,y=5,diameter=3)),
                        dict(id='row',type='linear_pattern',of=['h1'],direction='+X',args=dict(count=4,spacing=10)),
                        dict(id='grid',type='linear_pattern',of=['row'],direction='+Y',args=dict(count=3,spacing=15))])
        close(row.Volume(),80000-12*math.pi*1.5**2*40);assert len(faces(row,'CYLINDER'))==12
        flange=save('flange',[dict(id='disc',type='cylinder',args=dict(diameter=60,height=8)),
                              dict(id='bolt',type='hole',plane=dict(face='+Z'),args=dict(x=22,y=0,diameter=5)),
                              dict(id='pcd',type='circular_pattern',of=['bolt'],axis=dict(origin=[0,0,0],direction='+Z'),args=dict(count=6,angle=60))])
        close(flange.Volume(),math.pi*900*8-6*math.pi*6.25*8)
        centres=sorted(round(math.degrees(math.atan2(c.Location().Y(),c.Location().X())))%360 for c in
                       (BRepAdaptor_Surface(f.wrapped).Cylinder() for f in faces(flange,'CYLINDER')) if abs(c.Radius()-2.5)<1e-9)
        assert centres==[0,60,120,180,240,300],centres
        close(save('mirror',[block,dict(id='pin',type='boss',plane=dict(face='+Z'),args=dict(x=8,y=10,diameter=5,height=8)),
                             dict(id='twin',type='mirror',of=['pin'],plane=dict(origin=[20,0,0],normal='+X'))]).Volume(),80000+2*math.pi*6.25*8)
        close(save('halves',[block,dict(id='other-half',type='mirror',plane=dict(face='+X'))]).Volume(),160000)

        # 7. Combine with a placed box and with another component in its assembly position.
        close(save('slot',[block,dict(id='slot',type='combine',op='cut',tool=dict(shape='box'),plane=dict(face='+Z'),args=dict(x=20,y=25,width=6,depth=30,height=4))]).Volume(),80000-6*30*4)
        commit('bar',[dict(id='tube',type='cylinder',plane=dict(origin=[-10,25,20],normal='+X'),args=dict(diameter=20,height=60))])
        seat=commit('seat',[block,dict(id='tube-seat',type='combine',op='cut',tool=dict(part='bar'))])
        close(seat.Volume(),80000-math.pi*100*40)
        # moving the tool component rebuilds the seat
        rev=cad.commit(db,pid,dict(base=rev,component='bar',message='Lower the bar',definition=dict(placement=dict(origin=[0,0,-5]))),'Check')
        moved=BRepAdaptor_Surface(faces(solid(db,pid,'seat'),'CYLINDER')[0].wrapped).Cylinder()
        assert abs(moved.Location().Z()-15)<1e-9 and abs(moved.Radius()-10)<1e-9

        # 8. Fillets and chamfers that follow the feature they name when a dimension changes.
        rounded=commit('rounded',[block,dict(id='bar-bore',type='hole',plane=dict(face='+X'),args=dict(x=25,y=20,diameter=31.8)),
                                dict(id='edge-round',type='fillet',edges=[dict(feature='bar-bore',rim=True)],args=dict(size=1))])
        assert len(faces(rounded,'TORUS'))==2
        rev=cad.commit(db,pid,dict(base=rev,component='rounded',message='Smaller bore',edit=dict(kind='parameter',feature='bar-bore',field='diameter',value=25.4)),'Check')
        edited=solid(db,pid,'rounded')
        tori=[BRepAdaptor_Surface(f.wrapped).Torus() for f in faces(edited,'TORUS')]
        assert len(tori)==2 and all(abs(t.MajorRadius()-(12.7+1))<1e-6 and abs(t.MinorRadius()-1)<1e-9 for t in tori)
        chamfered=save('chamfered',[block,dict(id='lead',type='chamfer',edges=[dict(near=[40,0,20]),dict(parallel='Z',within=dict(min=[-1,49,-1],max=[41,51,41]))],args=dict(size=1))])
        close(chamfered.Volume(),80000-3*0.5*40)

        # 9. Errors name the rule, so the agent fixes the edit in one try.
        refused('bad-key',[block,dict(id='h',type='hole',plnae=dict(face='+X'),args=dict(x=1,y=1,diameter=2))],'does not take plnae')
        refused('bad-first',[dict(id='b',type='block',plane=dict(face='+X'),args=dict(width=1,depth=1,height=1))],'no solid to select a face')
        refused('bad-of',[block,dict(id='p',type='linear_pattern',of=['later'],direction='+X',args=dict(count=2,spacing=5)),
                          dict(id='later',type='hole',args=dict(x=1,y=1,diameter=1))],'not an earlier feature')
        refused('bad-count',[block,dict(id='h',type='hole',args=dict(x=5,y=5,diameter=2)),dict(id='p',type='linear_pattern',of=['h'],direction='+X',args=dict(count=2.5,spacing=5))],'whole number')
        refused('miss',[block,dict(id='h',type='hole',plane=dict(origin=[100,100,100],normal='+Z'),args=dict(diameter=2))],'misses the solid',saved=True)
        refused('self-tool',[block,dict(id='c',type='combine',op='cut',tool=dict(part='self-tool'))],'another existing component',saved=True)
        # Two islands in one pad: the second ring is a cut-out that removes nothing (the r776 clamp saddles lost one side this way).
        refused('islands',[block,dict(id='bands',type='pad',args=dict(height=2,top=True,rings=[[[0,0],[10,0],[10,50],[0,50]],[[30,0],[40,0],[40,50],[30,50]]]))],
                'ring 2 lies wholly outside ring 1',saved=True)
        commit('window-pad',[block,dict(id='frame',type='pad',args=dict(height=2,top=True,rings=[[[0,0],[40,0],[40,50],[0,50]],[[10,10],[30,10],[30,40],[10,40]]]))])
        assert cad.rev(db,pid)[0]==rev

        # 10. Every example the agent is shown builds as given, alone on the stated base and composed.
        import copy
        import feature_schema
        ex=feature_schema.GUIDE['examples']
        needs={'linearPattern':['tappedHole'],'circularPattern':['vent'],'mirror':['sideBoss'],'filletEdges':['crossBore']}
        trees={k:[ex['base']]+[ex[n] for n in needs.get(k,[])]+[ex[k]] for k in
               ('crossBore','sideBoss','tappedHole','pocket','linearPattern','vent','circularPattern','mirror','mirrorBody','cutBox','shell','filletEdges')}
        trees.update(composed=[ex[k] for k in ('base','crossBore','sideBoss','tappedHole','pocket','linearPattern','vent','circularPattern','mirror','cutBox','filletEdges','mirrorBody')],
                     shaft=[ex['axisCylinder'],ex['chamferNear']],turned=[ex['revolve'],ex['groove']],wire=[ex['sweep']])
        for name,tree in trees.items():
            assert save('example-'+name,copy.deepcopy(tree)).isValid(),name
    print('3D features verified: true X bore (cylinder face), faces ±X/±Y/±Z and near-face selection, revolve and groove, sweep, '
          'shell, linear, circular and nested patterns, mirror, combine with a box and a moving component, rim fillet after an edit, '
          'chamfer selectors, and readable refusals.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA']=temp
        os.environ.setdefault('BOARD_WORK_EVENTS',str(Path(temp)/'events.jsonl'))
        run()
