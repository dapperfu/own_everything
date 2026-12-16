"""Regression for the project Analysis panel's revision lineage, records, and force balance."""
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
import projects
from project_analysis_records import calculations, mechanics, panel


class AnalysisPanel(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        replacement=patch.object(projects,'ROOT',self.root)
        replacement.start()
        self.addCleanup(replacement.stop)
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        self.db.executescript("""
        CREATE TABLE cad_revision(id INTEGER PRIMARY KEY,parent INTEGER,project TEXT);
        INSERT INTO cad_revision VALUES(1,0,'a'),(2,1,'a'),(3,1,'a'),(4,3,'a'),(5,0,'b');
        CREATE TABLE question(id TEXT,project TEXT,title TEXT,value REAL,created REAL);
        INSERT INTO question VALUES('mine','a','Diameter',NULL,0),('theirs','b','Private question',NULL,0),('answered','a','Width',4,0);
        """)
        for pid,rev in [('a',0),('a',1),('a',2),('a',3),('a',4),('b',5)]:
            folder=self.root/'workspaces'/pid/'work/jobs';folder.mkdir(parents=True,exist_ok=True)
            record=dict(kind='calculation',revision=rev,title='T',value=rev,unit='N',expression='f',inputs=[dict(name='f',value=rev,unit='N',basis='Owner load')],parts=[])
            job=dict(geometryCheck=record,revision=rev,id='job-'+str(rev),state='done',updated=rev)
            (folder/f'{rev}.json').write_text(json.dumps(job))
        (folder/'unrelated.json').write_text(json.dumps(dict(id='unrelated',state='done',geometryCheck=None)))

    def test_scoped_evidence(self):
        data=panel(self.db,'a',4,dict(cases={},missing={},studies=[]))
        self.assertEqual([x['revision'] for x in data['calculations']],[4,3,1,0])
        self.assertEqual(data['questions'],[{'id':'mine','title':'Diameter'}])
        self.assertEqual(panel(self.db,'a',1,dict(cases={},missing={}))['questions'],[])
        self.assertEqual([r['revision'] for r in calculations(self.db,'a',0)],[0])
        self.assertEqual([r['revision'] for r in calculations(self.db,'b',5)],[5])

    def test_geometry_checks_use_exact_project_lineage_and_known_result_fields(self):
        for pid,rev,kind in [('a',1,'support-stability'),('a',2,'field-of-view'),
                             ('a',4,'field-of-view'),('b',5,'support-stability')]:
            folder=self.root/'workspaces'/pid/'work/jobs'
            check=dict(kind=kind,title=kind,revision=rev,pose='service',parts=['fixture'],
                       status='conditional' if kind=='support-stability' else 'obstructed',privatePath='/fixture/source',
                       depthMm=120,tipMarginNm=.45,frictionBasis='Measured static test',
                       massInputs=[dict(parts=['base'],massKg=[.15,.18],basis='Owner scale')])
            job=dict(geometryCheck=check,revision=rev,state='done',updated=rev,id='geometry-'+str(rev))
            (folder/f'geo-{rev}.json').write_text(json.dumps(job))
        rows=panel(self.db,'a',4,dict(cases={},missing={}))['geometryChecks']
        self.assertEqual([(r['kind'],r['revision']) for r in rows],[('field-of-view',4),('support-stability',1)])
        self.assertEqual(rows[0]['recordId'],'geometry-4')
        self.assertEqual(rows[0]['depthMm'],120)
        self.assertNotIn('privatePath',rows[0])
        self.assertNotIn('massInputs',rows[0])
        self.assertEqual(rows[1]['massInputs'][0]['basis'],'Owner scale')
        self.assertEqual(rows[1]['frictionBasis'],'Measured static test')
        self.assertNotIn('depthMm',rows[1])
        self.assertEqual(panel(self.db,'a',0,dict(cases={},missing={}))['geometryChecks'],[])

    def test_world_force_moment_and_partial_case(self):
        loads=[dict(at=[0,100,0],force=[10,0,0]),dict(at=[0,0,100],force=[0,20,0])]
        cases={'complete':loads,'partial':loads[:1],'unresolved':[]}
        result=mechanics(cases,{'partial':['part +Z'],'unresolved':['part +X']})
        self.assertEqual(result['complete'],dict(resultantN=[10,20,0],momentNm=[-2,0,-1],aboutMm=[0,0,0],complete=True))
        self.assertFalse(result['partial']['complete'])
        self.assertFalse(result['unresolved']['complete'])

if __name__=='__main__':unittest.main()
