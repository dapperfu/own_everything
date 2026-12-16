"""Return a bounded visual reference belonging to one project, on demand."""
import base64
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import cad_history
import projects


def visual(db,pid,eid,seconds=0.,language=None):
    row=db.execute("SELECT mime,content FROM entry WHERE id=? AND project=? AND kind='media'",(eid,pid)).fetchone()
    if not row:
        raise LookupError('Reference missing from this project.')
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<=seconds<=86400:
        raise ValueError('Enter the frame time in seconds.')
    original=projects.ROOT/'media'/eid
    with tempfile.TemporaryDirectory() as tmp:
        output=Path(tmp)/'frame.jpg'
        if row['mime'].startswith('image/'):
            if sys.platform=='darwin':
                command=['/usr/bin/sips','-s','format','jpeg','-s','formatOptions','78','-Z','960',str(original),'--out',str(output)]
            else:
                command=[cad_history.cad_python(),__file__,'image',str(original),str(output)]
        elif shutil.which('ffmpeg'):
            command=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-ss',str(seconds),'-i',str(original),'-frames:v','1','-vf',
                     'scale=960:960:force_original_aspect_ratio=decrease','-q:v','4',str(output)]
        elif sys.platform=='darwin':
            # AVFoundation dispatches some containers by extension. The project
            # store deliberately uses opaque, extensionless media IDs.
            suffix={'video/mp4':'.mp4','video/quicktime':'.mov','video/webm':'.webm',
                    'video/x-m4v':'.m4v','video/3gpp':'.3gp'}.get(row['mime'].split(';')[0],'.mov')
            movie=Path(tmp)/('recording'+suffix)
            movie.symlink_to(original.resolve())
            command=None
        else:
            raise ValueError('Install FFmpeg on the dashboard host to inspect video frames.')
        frame_error=None
        frame_at=seconds
        try:
            apple_frame=command is None
            if apple_frame:
                from media_native import helper
                command=[helper('video_frame'),str(movie),str(output),str(seconds)]
            result=subprocess.run(command,capture_output=True,timeout=60)
            if result.returncode or not output.is_file() or not 0<output.stat().st_size<=4_000_000:
                raise ValueError('Could not decode this reference frame. Choose a timestamp inside the recording.')
            if apple_frame:
                frame_at=round(float(result.stdout.strip()),3)
        except subprocess.TimeoutExpired:
            frame_error='The frame decoder timed out. Try a nearby video timestamp.'
        except (OSError,ValueError) as exc:
            frame_error=str(exc) if isinstance(exc,ValueError) else 'The local reference decoder is unavailable.'
        video=row['mime'].startswith('video/')
        caption=row['content']+' · '+(str(frame_at)+' s' if video else 'image')
        content=[{'type':'text','text':caption}]
        if frame_error:
            if not video:
                raise ValueError(frame_error)
            content[0]['text']+=' · Frame unavailable. '+frame_error
        else:
            content.append({'type':'image','data':base64.b64encode(output.read_bytes()).decode(),'mimeType':'image/jpeg'})
        if video:
            from project_narration import narration
            transcript=narration(pid,eid,original,row['mime'],seconds,language)
            if frame_error and transcript['status']!='transcribed':
                raise ValueError(frame_error+' Audio status: '+transcript['status'])
            content.append({'type':'text','text':'Local automatic transcript · '+json.dumps(transcript,ensure_ascii=False)})
        return {'content':content}


if __name__=='__main__' and sys.argv[1]=='image':
    from PIL import Image,ImageOps
    with Image.open(sys.argv[2]) as photo:
        photo=ImageOps.exif_transpose(photo)
        photo.thumbnail((960,960))
        photo.convert('RGB').save(sys.argv[3],quality=78)
