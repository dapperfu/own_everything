"""One authoritative recipe must survive every step from CAD to a portable job."""
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
import cad_history as cad
import fdm_recipe as recipe
import print_beds
import projects
import workshop
import workshop_http

class Response:
    command='GET'
    def _send(self,status,body,mime,headers):return status,body,mime,headers

class RecipeTest(unittest.TestCase):
    def test_requirements_and_existing_archived_drawing(self):
        spec=dict(face='-Z',preset='Functional',reason='Rest the base on the bed.')
        note='Start with 0.20 mm layers, 0.45 mm line width, 4 perimeters, 6 top/bottom layers, 20% gyroid. Gauge the 2 mm base before installation.'
        legacy=recipe.drawing_notes([note,"Use Bed A’s PETG settings, 100% scale, and inspect the first layer.",
                                   "Must use at least 8 walls at the lugs.","Reject 4 perimeters if the lugs crack."],spec)
        self.assertIn('5 walls, 6/6 top/bottom layers, 40% gyroid',' '.join(legacy))
        self.assertNotIn('Start with',' '.join(legacy));self.assertNotIn('Bed A',' '.join(legacy))
        self.assertIn('Gauge the 2 mm base',' '.join(legacy))
        self.assertIn('Must use at least 8 walls',' '.join(legacy))
        self.assertIn('Reject 4 perimeters',' '.join(legacy))
        self.assertIn('initial layer use the selected Cura profile',' '.join(legacy))
        self.assertEqual(recipe.process_checks(["Lugs must have at least 8 walls."],recipe.fields('Functional',.4)),["Lugs must have at least 8 walls."])
        self.assertEqual(recipe.process_checks(["Lugs must have at least 4 walls."],recipe.fields('Functional',.4)),[])
        self.assertEqual(recipe.process_checks(["Must use 0.2 mm layers."],recipe.fields('Functional',None)),["Must use 0.2 mm layers."])
        note="The infill must use 40% cubic."
        self.assertEqual(recipe.process_checks([note],recipe.fields('Functional',.4)),[note])
        note="Required infill is 30 to 40 percent."
        self.assertEqual(recipe.process_checks([note],recipe.fields('Functional',.4)),[note])
        self.assertEqual(recipe.process_checks(["Do not exceed 6 walls."],recipe.fields('Functional',.4)),[])
        for bad in ({'top_layers':3.5},{'wall_line_count':False},{'speed':90},{'infill_pattern':[]},{'layer_height':float('nan')}):
            with self.assertRaises(ValueError):cad.validate_manufacturing({'print':dict(spec,overrides=bad)})
        self.assertIsNone(recipe.fields('Functional')['layer_height'])
        self.assertIsNone(recipe.fields('Functional')['line_width'])

    def test_custom_drawings_grouped_bed_manifest_and_cura_request(self):
        with tempfile.TemporaryDirectory() as path:
            self.addCleanup(setattr,projects,'ROOT',projects.ROOT)
            projects.ROOT=Path(path);projects.initialize()
            with projects.database() as db:
                workshop.schema(db);pid=projects.create(db,'Recipe verification');rid=0
                expected=dict(layer_height=.2,line_width=.45,wall_line_count=4,top_layers=6,bottom_layers=6,
                              infill_sparse_density=20,infill_pattern='gyroid')
                for k,overrides in [('sample',expected),('duplicate',dict(expected)),('standard',{})]:
                    setup=dict(face='-Z',preset='Functional',reason='Print flat.',overrides=overrides)
                    spec=dict(material='PETG',process='FDM',print=setup)
                    definition=dict(name=k,features=[dict(id='blank',type='block',args=dict(width=16,depth=12,height=6))],
                                    tip=1,manufacturing=spec)
                    rid=cad.commit(db,pid,dict(base=rid,component=k,message=k,definition=definition),'Builder')
                machine=dict(name='Local printer',driver='moonraker',url='192.168.1.25:7125',
                             profiles={'PETG':'petg'},volume=[120,120,120],origin='corner',nozzle=.4,clearance=3,
                             key='must-not-leak',version=0)
                workshop.setup(db,'machine',machine);selected=workshop.machines(db)[0]
                workshop.save(db,'project/'+pid,0,dict(enabled=True,printer=selected['id']))
                workshop.setup(db,'engine',dict(enabled=True,url='http://127.0.0.1:8000',version=0))
                state,items,printer=workshop.prepare(db,pid,rid,'mine')
                self.assertEqual(len(state['beds']),2)
                index=next(i for i,b in enumerate(state['beds']) if b['placed'][0]['id']!='standard')
                bed=state['beds'][index];self.assertEqual({p['id'] for p in bed['placed']},{'sample','duplicate'})
                self.assertEqual(bed['recipe'],expected)
                default=state['beds'][1-index]['recipe']
                self.assertEqual((default['layer_height'],default['line_width'],default['wall_line_count'],default['infill_sparse_density']),(.18,.4,5,40))
                self.assertIn('0.2 mm layers, 0.45 mm line width, 4 walls',' '.join(recipe.drawing_notes([],setup|{'overrides':expected})))
                query=dict(rev=[str(rid)],kit=['mine'],stamp=[bed['stamp']])
                status,body,mime,headers=workshop_http.project(Response(),db,pid,'manufacturing/bed.zip',query,'',True)
                self.assertEqual((status,mime),(200,'application/zip'));self.assertIn('attachment',headers['Content-Disposition'])
                with zipfile.ZipFile(io.BytesIO(body)) as z:
                    manifest=z.read('setup.json');setup_file=json.loads(manifest);mesh=z.read('bed.stl')
                    self.assertEqual(setup_file['recipe'],expected);self.assertEqual(setup_file['profile'],'petg')
                    self.assertTrue(all(x not in manifest for x in (b'must-not-leak',b'192.168.1.25')))
                    self.assertEqual(len(mesh),84+50*struct.unpack_from('<I',mesh,80)[0])
                with patch.object(workshop.dev,'profile_check',return_value='petg'),patch.object(workshop.dev,'request',return_value={'job_id':'local-test'}) as send:
                    workshop.slice_bed(db,pid,dict(bed=index,stamp=bed['stamp']),state,items,printer)
                    args=send.call_args.args
                    self.assertEqual(args[1:3],('/slice/start','POST'))
                    # (12 Dec) and the printer's own start G-code run as its profile wrote it: the API comments out bed levelling unless told
                    self.assertEqual(args[3],{'profile_id':'petg',**expected,'run_bed_autocalibration':'false'})
                    # (15 Dec) the slicer gets the package's model with four particles at the plate's bottom corners first (print_beds.anchors:
                    # its centring then moves nothing); the package a shop downloads has none
                    sent=args[4][2];n=struct.unpack_from('<I',mesh,80)[0];W,D=printer['volume'][:2]
                    self.assertEqual(args[4][:2],('model','bed.stl'));self.assertEqual(struct.unpack_from('<I',sent,80)[0],n+16)
                    self.assertEqual((sent[:80],sent[84+16*50:]),(mesh[:80],mesh[84:]))
                    tips=[struct.unpack_from('<12f',sent,84+50*t)[3:] for t in range(16)]
                    self.assertTrue(all(min(abs(x-c) for c in (0,W))<1 and min(abs(y-c) for c in (0,D))<1 and 0<=z<=.0501 for v in tips for x,y,z in zip(v[0::3],v[1::3],v[2::3])),tips[:2])
                # An HTTP outage can recover in place. A lost remote job must allow a new slice.
                jid=db.execute("SELECT id FROM workshop_job WHERE project=?", (pid,)).fetchone()[0]
                with patch.object(workshop.dev,'request',side_effect=workshop.dev.DeviceResponseError(503)):
                    with self.assertRaises(workshop.dev.DeviceResponseError):workshop.poll(db,pid,jid)
                self.assertEqual(workshop.jobrow(db,pid,jid)['state'],'slicing')
                with patch.object(workshop.dev,'request',side_effect=workshop.dev.DeviceResponseError(404)):
                    self.assertEqual(workshop.poll(db,pid,jid)['state'],'failed')
                with patch.object(workshop.dev,'profile_check',return_value='petg'),patch.object(workshop.dev,'request',return_value={'job_id':'local-retry'}):
                    retry=workshop.slice_bed(db,pid,dict(bed=index,stamp=bed['stamp']),state,items,printer)
                    self.assertNotEqual(retry['id'],jid)
                # Once handed to a shop, the old package stays available after an owner's recipe changes.
                old_setup=json.loads(manifest)
                with patch.object(workshop,'prepare',side_effect=AssertionError('Historical download consulted the live printer')):
                    _,pinned,_,_=workshop_http.project(Response(),db,pid,'manufacturing/bed.zip',query,'',True)
                with zipfile.ZipFile(io.BytesIO(pinned)) as z:
                    self.assertEqual(json.loads(z.read('setup.json')),old_setup);self.assertEqual(z.read('bed.stl'),mesh)
                self.assertIsNone(workshop.exported_bed(db,'different-project',rid,'mine',bed['stamp']))
                self.assertIsNone(workshop.exported_bed(db,pid,rid,'public',bed['stamp']))
                with self.assertRaises(LookupError):
                    workshop_http.project(Response(),db,pid,'manufacturing/bed.zip',dict(query,stamp=['stale']),'',True)
                rows,plans=print_beds.plan(db,items,{},dict(volume=[120,120,120],nozzle=None,clearance=3,profiles={'PETG':''}))
                self.assertIsNone(next(p for p in plans if p['placed'][0]['id']=='standard')['recipe']['layer_height'])
                items['standard']['processNotes']=["Must use at least 8 walls for the cover."]
                blocked,_=print_beds.plan(db,items,{},printer)
                self.assertIn('8 walls',next(r for r in blocked if r['id']=='standard')['reason'])
                manual,manual_plans=print_beds.plan(db,items,{'parts':{'sample':{'preset':'Standard'}}},printer)
                revised=next(r for r in manual if r['id']=='sample')
                # (20 Dec) a load-bearing part (Functional): Standard's own values (3 walls, 25 %), never under the design's (4 walls of 0.45 mm:
                # 1.8 mm, so 5 of Standard's 0.4 mm lines; 6 top layers)
                self.assertEqual(tuple(revised['recipe'][k] for k in ('wall_line_count','infill_sparse_density','top_layers')),(5,25,6))
                # (its bed: printed as Standard, its floor named by the design's own load-bearing preset)
                held=next(b for b in manual_plans if any(q['id']=='sample' for q in b['placed']))
                self.assertEqual((held['preset'],held.get('floorPreset')),('Standard','Functional'))
                items['sample'].update(designFace='+X',filamentColor='#443322',hold='First article required')
                def prototype_choice(**choice):
                    prefs={'parts':{'sample':dict(prototype=True,**choice)}}
                    rows,beds=print_beds.plan(db,items,prefs,dict(printer,profiles={'PETG':'p','PLA':'q'}))
                    return next(r for r in rows if r['id']=='sample'),next(b for b in beds if b['prototype'])
                sample,native=prototype_choice(material='PETG')
                self.assertTrue(sample['hold'])          # (20 Dec: a prototype's row says its design is on hold: the part dialog reads it)
                self.assertEqual((sample['face'],sample['filamentColor'],sample['recipe']),('+X','#443322',expected))
                self.assertEqual(native['placed'][0]['face'],'+X')
                explicit,_=prototype_choice(material='PETG',face='-Z')
                self.assertEqual(explicit['face'],'-Z')
                surrogate,other=prototype_choice(material='PLA')
                self.assertEqual((surrogate['face'],surrogate['filamentColor'],surrogate['overrides']),('auto','',{}))
                self.assertEqual(other['recipe'],default)
                # A chosen preset replaces the authored starting values.
                self.assertFalse(revised['overrides'])

if __name__=='__main__':unittest.main()
