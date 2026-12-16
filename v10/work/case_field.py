"""Pack one solver surface file for the WebGL viewer using the CAD environment."""
from io import BytesIO
import json
import sys
import numpy as np


def pack(archive,quantum):
    blob=bytearray();records=[]
    with np.load(BytesIO(archive),allow_pickle=False) as data:
        for part in sorted({key.split('__')[0] for key in data.files}):
            vertices=data[part+'__p'].astype(float);faces=data[part+'__t'];stress=data[part+'__s']
            if not len(faces):continue
            positions=np.rint(vertices/quantum)
            if np.abs(positions).max()>32767:raise ValueError('Surface exceeds the viewer coordinate range.')
            big=len(vertices)>65535
            records.append(dict(part=part,off=len(blob),nv=len(vertices),nt=len(faces),big=big))
            for arr in (positions.astype('<i2'),np.rint(np.clip(stress.astype(float),0,1)*255).astype('u1'),faces.astype('<u4' if big else '<u2')):
                buf=arr.tobytes();blob.extend(buf);blob.extend(bytes(-len(buf)%4))
    header=json.dumps(records).encode()
    header+=b' '*(-len(header)%4)
    return len(header).to_bytes(4,'little')+header+blob


if __name__=='__main__':
    sys.stdout.buffer.write(pack(sys.stdin.buffer.read(),float(sys.argv[1])))
