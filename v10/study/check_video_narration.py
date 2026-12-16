"""Check project scoping, cache/window behavior, and optionally an actual spoken and silent video."""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run(spoken=None,silent=None,quiet=None,late=None,expected_words=()):
    import projects as p
    import project_media as media
    import project_narration as speech
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Spoken dimensions')
        other=p.create(db,'Other fixture')
        entry=p.uid()
        shape=p.ROOT/'media'/entry
        shape.write_bytes(b'fixture')
        p.entry(db,pid,entry,'media','Reference.mp4','video/mp4',7)
        try:
            media.visual(db,other,entry)
        except LookupError:
            pass
        else:
            raise AssertionError('Another project read a reference.')
        def chunk(_movie,_tmp,at,language,_model):
            return {'status':'transcribed','start':max(0,at-2),'end':min(90,at+47),'duration':90,
                    'language':language or 'en', 'segments':[{'start':at+1,'end':at+2,'text':'64 millimeters'}]}
        with patch.object(speech.platform,'system',return_value='Linux'),patch.object(speech,'whisper_window',side_effect=chunk) as backend:
            a=speech.narration(pid,entry,shape,'video/mp4',0)
            b=speech.narration(pid,entry,shape,'video/mp4',37.1)
            assert a==b and backend.call_count==1 and a['nextSeconds']==45 and a['sourceEntry']==entry
            b=speech.narration(pid,entry,shape,'video/mp4',45)
            assert b['segments'][0]['start']==46 and 'nextSeconds' not in b
            speech.narration(pid,entry,shape,'video/mp4',0,'es-MX')
            assert backend.call_count==3
            shape.write_bytes(b'changed source')
            speech.narration(pid,entry,shape,'video/mp4',0)
            assert backend.call_count==4
        # A failed frame must preserve independently usable audio and return a
        # project-level diagnostic if both media channels are unavailable.
        failure=subprocess.TimeoutExpired('decoder',60)
        with patch.object(media.shutil,'which',return_value='/usr/bin/ffmpeg'), \
             patch.object(media.subprocess,'run',side_effect=failure), \
             patch.object(speech,'narration',return_value={'status':'transcribed','segments':[{'text':'64 millimeters'}]}) as result:
            partial=media.visual(db,pid,entry)['content']
            assert [x['type'] for x in partial]==['text','text']
            assert 'Frame unavailable' in partial[0]['text'] and '64 millimeters' in partial[1]['text']
            result.return_value={'status':'no-audio','segments':[]}
            try:
                media.visual(db,pid,entry)
            except ValueError as exc:
                assert 'no-audio' in str(exc) and '/usr/' not in str(exc)
            else:
                raise AssertionError('The reference contained no usable media.')
        for src,expected,when in [(spoken,'transcribed',0),(silent,'no-audio',0),(quiet,'no-speech',0),(late,'transcribed',45)]:
            if src is None:continue
            eid=p.uid()
            shutil.copyfile(src,p.ROOT/'media'/eid)
            p.entry(db,pid,eid,'media',src.name,'video/mp4',src.stat().st_size)
            bundle=media.visual(db,pid,eid,when)
            assert [c['type'] for c in bundle['content']]==['text','image','text']
            result=json.loads(bundle['content'][-1]['text'].split(' · ',1)[1])
            assert result['status']==expected and result['sourceEntry']==eid
            if expected=='transcribed':
                assert all(0<=s['start']<=s['end']<=result['duration'] for s in result['segments'])
                assert result['segments']
                spoken_text=' '.join(s['text'] for s in result['segments'])
                for expression in expected_words:
                    assert re.search(expression,spoken_text,re.IGNORECASE), (expression,spoken_text)
                if when:
                    assert all(s['start']>=when-2 for s in result['segments'])
                    earlier=media.visual(db,pid,eid,0)
                    earlier=json.loads(earlier['content'][-1]['text'].split(' · ',1)[1])
                    assert earlier['status']=='no-speech' and earlier['nextSeconds']==when
            print(expected,result)
    print('Project-owned frames, speech windows, timestamps, optional language and cache isolation passed.')


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--spoken',type=Path)
    args.add_argument('--silent-video',type=Path)
    args.add_argument('--quiet-audio',type=Path,help='Video with a silent audio track.')
    args.add_argument('--late-video',type=Path,help='Video with speech only after 47 seconds.')
    args.add_argument('--expect',action='append',default=[],help='Expression the transcribed speech must contain.')
    options=args.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ['BOARD_WORK_EVENTS']=str(Path(tmp)/'events.jsonl')
        run(options.spoken,options.silent_video,options.quiet_audio,options.late_video,options.expect)
