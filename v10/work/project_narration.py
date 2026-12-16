"""Read one timestamped window of a project's video with a local speech engine."""
import hashlib
import json
import locale
import math
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
import wave

import projects

WINDOW = 45
VERSION = 1
SUFFIX = {'video/mp4':'.mp4','video/quicktime':'.mov','video/webm':'.webm','video/x-m4v':'.m4v',
          'video/3gpp':'.3gp'}


def whisper_window(movie, tmp, at, language, model):
    if not shutil.which('ffprobe') or not shutil.which('ffmpeg'):
        return {'status':'unavailable','detail':'FFmpeg and ffprobe are required for local video audio decoding.'}
    probe = subprocess.run(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
                            '-show_entries','format=duration:stream=index,codec_type:stream_tags=language',
                            '-of','json',str(movie)],capture_output=True,check=True,timeout=30)
    info = json.loads(probe.stdout)
    duration = float(info['format']['duration'])
    if not math.isfinite(duration) or duration<=at:
        raise ValueError('Enter a time before the end of the video.')
    start, end = max(0,at-2), min(duration,at+WINDOW+2)
    result = dict(start=start,end=end,duration=duration,segments=[])
    track = next((s for s in info['streams'] if s['codec_type']=='audio'),None)
    if track is None:
        return dict(result,status='no-audio')
    if not model or not model.is_file() or not shutil.which('whisper-cli'):
        return dict(result,status='unavailable',
                    detail='Configure a local whisper.cpp model with CAD_WHISPER_MODEL and install whisper-cli.')
    wav = tmp/'clip.wav'
    subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-ss',str(start),
                    '-i',str(movie),'-map','0:'+str(track['index']),'-t',str(end-start),'-vn','-sn','-dn',
                    '-ar','16000','-ac','1','-c:a','pcm_s16le',str(wav)],check=True,capture_output=True,timeout=90)
    with wave.open(str(wav),'rb') as audio:
        if not any(audio.readframes(audio.getnframes())):
            return dict(result,status='no-speech')
    # Whisper accepts two-letter codes. Its auto mode also handles an untagged movie.
    requested = language.replace('_','-').split('-')[0].lower() if language else 'auto'
    out = tmp/'words'
    subprocess.run(['whisper-cli','-m',str(model),'-f',str(wav),'-l',requested,'-oj','-of',str(out)],
                   check=True,capture_output=True,timeout=180)
    words = json.loads(out.with_suffix('.json').read_bytes())
    for line in words.get('transcription',[]):
        text = line['text'].strip()
        if text:
            result['segments'].append(dict(start=start+line['offsets']['from']/1000,
                                           end=min(end,start+line['offsets']['to']/1000),text=text))
    return dict(result,status='transcribed' if result['segments'] else 'no-speech',
                language=words.get('result',{}).get('language'),languageSource='requested' if language else 'audio detection')


def narration(pid, eid, movie, mime, seconds, language=None):
    if language is not None and (not isinstance(language,str) or not re.fullmatch(r'[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8}){0,3}',language)):
        raise ValueError('Use a language code such as en-US or es.')
    at = int(seconds//WINDOW)*WINDOW
    model_file = os.environ.get('CAD_WHISPER_MODEL')
    model = Path(model_file).expanduser() if model_file else None
    use_apple = platform.system()=='Darwin' and int(platform.mac_ver()[0].split('.')[0])>=26 and not model
    engine = 'Apple SpeechTranscriber' if use_apple else 'whisper.cpp'
    model_stamp = (str(model),model.stat().st_mtime_ns) if model and model.is_file() else None
    source = movie.stat()
    key = hashlib.sha256(json.dumps([VERSION,eid,source.st_size,source.st_mtime_ns,at,language,locale.getlocale(),
                                     engine,platform.release(),model_stamp]).encode()).hexdigest()
    folder = projects.ROOT/'workspaces'/pid/'narration'
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    file = folder/(key+'.json')
    with projects.guide_lock(file):
        if file.is_file():
            try:
                return json.loads(file.read_bytes())
            except (OSError,ValueError):
                pass
        with tempfile.TemporaryDirectory() as name:
            tmp=Path(name)
            clip=tmp/('recording'+SUFFIX.get(mime.split(';')[0],'.mov'));clip.symlink_to(movie.resolve())
            try:
                if use_apple:
                    from media_native import helper
                    proc=subprocess.run([helper('video_narration'),str(clip),str(tmp/'audio.m4a'),str(at),
                                         language or ''],capture_output=True,check=True,timeout=180)
                    result=json.loads(proc.stdout)
                else:
                    result=whisper_window(clip,tmp,at,language,model)
            except (OSError,subprocess.SubprocessError,ValueError,KeyError):
                result=dict(status='unavailable',detail='The local speech engine could not decode this interval.')
        result.update(sourceEntry=eid,engine=engine)
        if isinstance(result.get('duration'),(int,float)) and at+WINDOW<result['duration']:
            result['nextSeconds']=at+WINDOW
        for line in result.get('segments',[]):
            line['start']=round(line['start'],3)
            line['end']=round(line['end'],3)
        if result['status'] in ('no-audio','no-speech','transcribed'):
            with tempfile.NamedTemporaryFile(dir=folder,delete=False,mode='w') as stream:
                json.dump(result,stream,ensure_ascii=False)
                output=Path(stream.name)
            output.replace(file)
        return result
