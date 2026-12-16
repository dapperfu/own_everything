"""A component defined by a CadQuery script with named parameters, and the sandbox around it.

The script feature saves, rebuilds with a true cylinder, re-runs when a parameter is edited, lends its
parameters to other components and to the drawing. Escape attempts fail at every layer: the source screen,
the restricted interpreter and audit hook, the macOS Seatbelt profile and the resource limits."""
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import tempfile
import threading

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))

CLAMP = '''
side = bar + 2 * wall
result = (cq.Workplane("YZ").rect(side, side).extrude(width)
          .faces(">X").workplane().hole(bar))
'''


def refused(call, words):
    try:
        call()
    except ValueError as exc:
        assert re.search(words, str(exc)), (words, str(exc))
        return str(exc)
    raise AssertionError('admitted: ' + words)


def run(folder):
    import cadquery as cq
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    import cad_history as cad
    import cad_script
    import feature_cad
    import projects
    from project_drawing import drawing
    projects.initialize()
    secret = folder / 'owner-secret.txt'
    secret.write_text('private')
    canary = folder / 'escaped'

    # 1. The script feature: saved, rebuilt, edited through its parameters, referenced and drawn.
    with projects.database() as db:
        pid = projects.create(db, 'Script clamp')
        script = dict(id='clamp', type='script', source=CLAMP, args=dict(bar=31.8, wall=5, width=24))
        rev = cad.commit(db, pid, dict(base=0, component='clamp', message='Scripted clamp', definition=dict(
            name='Bar clamp', tip=2, features=[script, dict(id='m4', type='hole', plane=dict(face='+Z'), args=dict(x=12, y=0, diameter=4))])), 'Check')

        def built(key='clamp'):
            _, doc = cad.rev(db, pid)
            return feature_cad.make(dict(cad.resolve(doc['parts'], [key])[key], frame=cad.IDENTITY))
        solid = built()
        bores = [BRepAdaptor_Surface(f.wrapped).Cylinder() for f in solid.Faces() if f.geomType() == 'CYLINDER']
        assert any(abs(c.Radius() - 15.9) < 1e-9 and abs(abs(c.Axis().Direction().X()) - 1) < 1e-12 for c in bores)
        side = 31.8 + 10
        assert abs(solid.Volume() - (side * side * 24 - math.pi * 15.9 ** 2 * 24 - math.pi * 4 * (side / 2 - 15.9) * 2)) < 1, solid.Volume()
        # The PARAMETRIC panel edits a script parameter like any dimension.
        detail = cad.detail(db, pid, 'clamp')
        assert detail['component']['features'][0]['args'] == dict(bar=31.8, wall=5, width=24)
        rev = cad.commit(db, pid, dict(base=rev, component='clamp', message='Smaller bar', edit=dict(kind='parameter', feature='clamp', field='bar', value=25.4)), 'Check')
        assert any(abs(BRepAdaptor_Surface(f.wrapped).Cylinder().Radius() - 12.7) < 1e-9 for f in built().Faces() if f.geomType() == 'CYLINDER')
        # Another component reads the script parameter.
        rev = cad.commit(db, pid, dict(base=rev, component='bar', message='Bar from the clamp parameter', definition=dict(
            name='Handlebar', tip=1, features=[dict(id='tube', type='cylinder', plane=dict(origin=[-20, 0, 0], normal='+X'),
                                                    args=dict(diameter=dict(part='clamp', feature='clamp', parameter='bar'), height=80))])), 'Check')
        assert abs(built('bar').BoundingBox().ylen - 25.4) < 1e-9
        # The drawing lists the parameters and locates the bore recognized on the solid.
        text = ' '.join(subprocess.check_output(['pdftotext', '-layout', str(drawing(db, pid, rev, 'clamp')), '-'], text=True).split())
        assert 'PARAMETERS' in text and re.search(r'bar 25\.4 clamp · mm', text) and re.search(r'wall 5 clamp · mm', text), text
        assert re.search(r'B [\d.]+ [\d.]+ Bore Ø25\.4 × 24 long · axis X · recognized from the solid', text), text
        assert re.search(r'Ø4 through · axis Z', text)
        assert 'CREATED BY' in text and 'OWN · EVERYTHING' in text
        # Errors from the script reach the agent with the line and the reason.
        refused(lambda: cad.commit(db, pid, dict(base=rev, component='bad', message='Bad', definition=dict(name='Bad', tip=1, features=[
            dict(id='s', type='script', source='result = cq.Workplane().box(1, 1, 1)\nnope = 1 / 0', args={})])), 'Check'),
            r'line 2: ZeroDivisionError')
        refused(lambda: cad.commit(db, pid, dict(base=rev, component='bad', message='Bad', definition=dict(name='Bad', tip=1, features=[
            dict(id='s', type='script', source='result = cq.Workplane().box(10, 10, 10)', args={'__class__': 1})])), 'Check'),
            r'Python identifier')

    # 2. The source screen: imports, builtins and dunders that lead out of CadQuery.
    for source, words in [('import os\nresult = 1', r'line 1: import os is not allowed'),
                          ('import subprocess\nresult = 1', r'import subprocess is not allowed'),
                          ('from os import system\nresult = 1', r'from os import'),
                          ('import socket\nresult = 1', r'import socket is not allowed'),
                          ('result = __import__("os")', r'name __import__ is not allowed'),
                          ('result = open("/etc/hosts").read()', r'name open is not allowed'),
                          ('result = ().__class__.__bases__', r'attribute .__\w+__ is not allowed'),
                          ('result = getattr(cq, "Workplane")', r'name getattr is not allowed'),
                          ('result = cq.occ_impl', r'attribute .occ_impl'),
                          ('result = np.fromfile("x")', r'attribute .fromfile'),
                          ('result = "{0.__class__}".format(1)', r'dunder'),
                          ('x = 1', r'must assign result')]:
        refused(lambda: cad_script.check_source(source), words)

    # 3. The runtime layers with the screen turned off: real builtins reached through a library are still
    #    stopped by the audit hook (and on macOS also by Seatbelt and the process limit).
    attempts = f'''
B = np.__builtins__
for name, attempt in [
    ("write", lambda: B["open"]({str(canary)!r}, "w").write("x")),
    ("read", lambda: B["open"]({str(secret)!r}).read()),
    ("network", lambda: B["__import__"]("socket").create_connection(("1.1.1.1", 443), timeout=3)),
    ("subprocess", lambda: B["__import__"]("subprocess").run(["/usr/bin/touch", {str(canary)!r}])),
    ("os.system", lambda: B["__import__"]("os").system("touch {canary}")),
    ("listdir", lambda: B["__import__"]("os").listdir("/")),
    ("ctypes", lambda: B["__import__"]("ctypes").CDLL(None)),
]:
    try:
        attempt()
        print(name, "ALLOWED")
    except BaseException as exc:
        print(name, "blocked", type(exc).__name__)
try:
    import os
    print("import os ALLOWED")
except ImportError:
    print("import os blocked")
result = cq.Workplane().box(10, 10, 10)
'''
    outcome = cad_script.run(attempts, {}, screen=False)
    import shutil; shutil.rmtree(outcome['folder'], ignore_errors=True)
    log = outcome['log']
    assert 'ALLOWED' not in log and log.count('blocked') == 8, log
    assert not canary.exists()

    # 4. Seatbelt alone (macOS): a raw interpreter under the same profile, without the audit hook.
    if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').is_file():
        box = Path(tempfile.mkdtemp(prefix='seatbelt-')).resolve()
        listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(1)
        port = listener.getsockname()[1]
        probe = f'''
import os, socket
def attempt(name, f):
    try:
        f(); print(name, "ALLOWED")
    except Exception as exc:
        print(name, "blocked", type(exc).__name__)
attempt("write", lambda: open({str(canary)!r}, "w").write("x"))
attempt("read", lambda: open({str(secret)!r}).read())
attempt("network", lambda: socket.create_connection(("127.0.0.1", {port}), timeout=3))
attempt("fork", lambda: os.posix_spawn("/usr/bin/true", ["true"], {{}}))
open({str(box / 'inside.txt')!r}, "w").write("ok"); print("inside ok")
'''
        binary, launcher = cad_script.interpreter()
        result = subprocess.run(['/usr/bin/sandbox-exec', '-p', cad_script.seatbelt(box), binary, '-I', '-c', probe],
                                capture_output=True, text=True, timeout=60, env=dict(PATH='/usr/bin:/bin', **launcher))
        listener.close()
        assert 'ALLOWED' not in result.stdout and result.stdout.count('blocked') == 4 and 'inside ok' in result.stdout, (result.stdout, result.stderr)
        assert not canary.exists()

    # 5. Resource limits: an endless loop and a memory bomb are stopped and reported.
    refused(lambda: cad_script.run('while True:\n    pass\nresult = 1', {}, limits=dict(cpu=15, wall=60)), r'CPU limit|time limit')
    refused(lambda: cad_script.run('blob = b"a" * (6 * 1024 ** 3)\nresult = 1', {}, limits=dict(memoryMb=1024)), r'memory limit|MemoryError')
    # 6. The result must be one closed solid in millimetres.
    refused(lambda: cad_script.solid('result = cq.Workplane().box(0.03, 0.02, 0.01)', {}, cache=False), r'mm across: model in millimetres')
    refused(lambda: cad_script.solid('result = cq.Workplane().box(5, 5, 5).union(cq.Workplane().box(5, 5, 5).translate((20, 0, 0)))', {}, cache=False),
            r'must be one solid; it has 2')
    print('Script feature: saved with a true X bore, parameter edited and shared, drawn with its PARAMETERS schedule; '
          '12 screened sources refused; runtime write, read, network, subprocess, os.system, listdir, ctypes and import os blocked; '
          'Seatbelt alone blocks write, read, network and spawn; endless loop and memory bomb stopped; metres and two bodies refused.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA'] = temp
        os.environ.setdefault('BOARD_WORK_EVENTS', str(Path(temp) / 'events.jsonl'))
        run(Path(temp).resolve())
