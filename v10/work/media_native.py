"""Compile trusted dashboard media helpers once, independently of video decoding."""
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import tempfile

import projects

SOURCES = {'video_frame', 'video_narration'}


def helper(name):
    if name not in SOURCES:
        raise ValueError('Unknown media helper.')
    src = Path(__file__).with_name(name+'.swift')
    cache = projects.ROOT/'native-media'
    cache.mkdir(mode=0o700,parents=True,exist_ok=True)
    # Include the selected command-line toolchain. A replaced compiler or SDK
    # should never inherit a binary built against its predecessor.
    try:
        version = subprocess.run(['/usr/bin/swiftc','--version'],capture_output=True,check=True,timeout=20).stdout
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError('Install the Xcode command line tools on the dashboard for local video decoding.') from exc
    identity = b'\0'.join((src.read_bytes(),version,platform.release().encode(),platform.machine().encode()))
    binary = cache/(name+'-'+hashlib.sha256(identity).hexdigest()[:20])
    if binary.is_file():
        return str(binary)
    with projects.guide_lock(cache/'compile'):
        if not binary.is_file():
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                target = Path(tmp)/name
                try:
                    subprocess.run(['/usr/bin/swiftc','-module-cache-path',str(cache/'modules'),str(src),'-o',str(target)],
                                   capture_output=True,check=True,timeout=300)
                except subprocess.TimeoutExpired as exc:
                    raise ValueError('The local video decoder is still initializing. Retry the reference.') from exc
                except (OSError,subprocess.CalledProcessError) as exc:
                    raise ValueError('The dashboard could not build its local video decoder. Check the installed Xcode command line tools.') from exc
                target.chmod(0o700)
                os.replace(target,binary)
    return str(binary)
