"""Run a component's CadQuery script in a sandbox and return its validated solid.

Layers, each enough to stop the obvious escapes on its own:
1. The source is parsed and only imports of cadquery, math and numpy, ordinary names and
   non-dunder attributes are admitted (check_source, also run when the edit is saved).
2. A fresh interpreter (-I, minimal environment) runs it with restricted builtins and an audit
   hook that refuses network, processes, ctypes and any file opened outside the libraries and
   the one temporary output directory.
3. On macOS the interpreter runs under sandbox-exec: no network, no fork or exec, writes only in
   the output directory, reads only system, Homebrew and CAD-environment files.
4. Resource limits: CPU seconds, no child processes, output file size, open files, and a wall
   clock and memory watchdog in the parent (macOS ignores RLIMIT_AS).
The parent reloads the BREP and accepts only one valid, closed, positive-volume solid in mm.
This file is also the child program: the parent passes its own text to python -I -c."""
import ast
import json
import math
import os
import sys

ALLOWED_MODULES = {'cadquery', 'math', 'numpy'}
BLOCKED_NAMES = {'__import__', 'eval', 'exec', 'compile', 'open', 'globals', 'locals', 'vars', 'getattr', 'setattr',
                 'delattr', 'input', 'breakpoint', 'help', 'exit', 'quit', 'memoryview', 'super', 'classmethod',
                 'staticmethod', 'property', '__builtins__', '__loader__', '__spec__'}
# Attribute names that lead to files, processes, interpreters or the network.
BLOCKED_ATTRIBUTES = {'os', 'sys', 'subprocess', 'socket', 'shutil', 'ctypes', 'builtins', 'importlib', 'io', 'pathlib',
                      'tempfile', 'pickle', 'marshal', 'urllib', 'http', 'signal', 'threading', 'multiprocessing',
                      'resource', 'gc', 'inspect', 'code', 'codeop', 'pty', 'posix', 'fcntl', 'mmap', 'select',
                      'asyncio', 'ssl', 'sqlite3', 'zipfile', 'tarfile', 'webbrowser', 'glob', 'exporters',
                      'importers', 'save', 'load', 'open', 'system', 'popen', 'environ', 'f_globals', 'f_locals',
                      'gi_frame', 'cr_frame', 'f_back', 'tb_frame', 'ctypeslib', 'lib', 'distutils', 'testing', 'f2py',
                      'DataSource', 'fromfile', 'tofile', 'memmap', 'loadtxt', 'savetxt', 'genfromtxt', 'savez',
                      'savez_compressed', 'show_config', 'toVtkPolyData', 'vis', 'occ_impl'}
LIMITS = dict(cpu=30, wall=60, memoryMb=2048, outputMb=64, faces=20000)


def check_source(source, params=()):
    """Reject a script before it runs, with the line and the reason, so the agent can fix it."""
    if not isinstance(source, str) or not 0 < len(source) <= 20000:
        raise ValueError('A script is CadQuery Python up to 20000 characters.')
    try:
        tree = ast.parse(source, '<script>', 'exec')
    except SyntaxError as exc:
        raise ValueError(f'Script line {exc.lineno}: {exc.msg}.') from None
    nodes = list(ast.walk(tree))
    if len(nodes) > 20000:
        raise ValueError('The script is too large; keep it under 20000 syntax nodes.')
    assigned = False

    def refuse(node, why):
        raise ValueError(f'Script line {getattr(node, "lineno", "?")}: {why} Only cadquery (cq), math and numpy (np) are available, '
                         'without files, processes, the network or dunder attributes.')
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name not in ALLOWED_MODULES:
                    refuse(node, f'import {alias.name} is not allowed.')
        elif isinstance(node, ast.ImportFrom):
            if node.level or node.module not in ALLOWED_MODULES or any(a.name == '*' for a in node.names):
                refuse(node, f'from {node.module or "."} import ... is not allowed (no star imports).')
            for alias in node.names:
                if alias.name.startswith('_') or alias.name in BLOCKED_ATTRIBUTES:
                    refuse(node, f'from {node.module} import {alias.name} is not allowed.')
        elif isinstance(node, ast.Name):
            if node.id in BLOCKED_NAMES or node.id.startswith('__'):
                refuse(node, f'the name {node.id} is not allowed.')
            if node.id == 'result' and isinstance(node.ctx, ast.Store):
                assigned = True
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith('_') or node.attr in BLOCKED_ATTRIBUTES or node.attr.startswith(('export', 'import')):
                refuse(node, f'the attribute .{node.attr} is not allowed.')
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith('__'):
                refuse(node, f'the name {node.name} is not allowed.')
            if isinstance(node, ast.AsyncFunctionDef):
                refuse(node, 'async code is not allowed.')
        elif isinstance(node, ast.arg) and node.arg.startswith('__'):
            refuse(node, f'the argument {node.arg} is not allowed.')
        elif isinstance(node, ast.keyword) and node.arg and node.arg.startswith('__'):
            refuse(node, f'the keyword {node.arg} is not allowed.')
        elif isinstance(node, (ast.Global, ast.Nonlocal, ast.AsyncWith, ast.AsyncFor, ast.Await)):
            refuse(node, 'global, nonlocal and async statements are not allowed.')
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and '__' in node.value and '{' in node.value:
            refuse(node, 'format strings may not name dunder attributes.')
        elif isinstance(node, ast.Assign) or isinstance(node, ast.AnnAssign) or isinstance(node, ast.AugAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for sub in ast.walk(target):
                    if isinstance(sub, ast.Name) and sub.id == 'result':
                        assigned = True
    if not assigned:
        raise ValueError('The script must assign result (a cq.Workplane or Solid in mm).')
    return tree


# ----------------------------------------------------------------------------------------------
# Parent side: runs in the CAD environment (cadquery available).

def cache_key(source, params):
    import hashlib
    runner = hashlib.sha256(open(__file__, 'rb').read()).hexdigest()
    payload = json.dumps(dict(source=source, params=params, runner=runner), sort_keys=True, allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def cache_folder():
    try:
        import projects
        return projects.ROOT / 'cad-scripts'
    except Exception:
        return None


def solid(source, params, *, limits=None, cache=True):
    """The validated cq.Solid that the script assigns to result."""
    import cadquery as cq
    check_source(source, params)
    params = {k: int(v) if float(v).is_integer() and abs(v) < 2 ** 53 else float(v) for k, v in params.items()}   # counts stay whole numbers
    folder = cache_folder() if cache else None
    key = cache_key(source, params)
    if folder is not None:
        cached = folder / key[:2] / (key + '.brep')
        if cached.is_file():
            try:
                return validated(cq.Shape.importBrep(str(cached)))
            except Exception:
                cached.unlink(missing_ok=True)
    import shutil
    brep = run(source, params, limits=limits)
    try:
        shape = validated(cq.Shape.importBrep(brep['path']))
        if folder is not None:
            import tempfile
            from pathlib import Path
            target = folder / key[:2] / (key + '.brep')
            target.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=target.parent, delete=False, suffix='.part') as tmp:
                tmp.write(Path(brep['path']).read_bytes())
            os.replace(tmp.name, target)
    finally:
        shutil.rmtree(brep['folder'], ignore_errors=True)
    return shape


def validated(shape, faces_limit=None):
    """One valid, closed solid with positive volume, sized like a part in millimetres."""
    import cadquery as cq
    from OCP.BRep import BRep_Tool
    solids = shape.Solids()
    if len(solids) != 1:
        raise ValueError(f'The script result must be one solid; it has {len(solids)}. Union the bodies or keep one.')
    body = solids[0]
    if not body.isValid():
        raise ValueError('The script result is not a valid solid (self-intersecting or broken faces).')
    if any(not BRep_Tool.IsClosed_s(shell.wrapped) for shell in body.Shells()):
        raise ValueError('The script result is not closed: it has open shell edges.')
    if len(body.Faces()) > (faces_limit or LIMITS['faces']):
        raise ValueError('The script result has more than 20000 faces.')
    volume = body.Volume()
    if volume < 0:
        body = cq.Solid(body.wrapped.Reversed())
        volume = -volume
    box = body.BoundingBox()
    size = max(box.xlen, box.ylen, box.zlen)
    if not all(map(math.isfinite, (volume, box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax))) or volume <= 1e-6:
        raise ValueError('The script result has no volume.')
    if size < 0.5:
        raise ValueError(f'The script result is only {size:.4g} mm across: model in millimetres.')
    if size > 10000 or max(abs(v) for v in (box.xmin, box.xmax, box.ymin, box.ymax, box.zmin, box.zmax)) > 100000:
        raise ValueError(f'The script result spans {size:.6g} mm: model in millimetres near the origin.')
    return body


def interpreter():
    """The interpreter binary and its environment. A macOS framework build's bin/python only re-launches
    Python.app with posix_spawn, which the sandbox forbids; the launcher variable keeps the venv."""
    app = os.path.join(sys.base_prefix, 'Resources', 'Python.app', 'Contents', 'MacOS', 'Python')
    if sys.platform == 'darwin' and os.path.isfile(app):
        return app, {'__PYVENV_LAUNCHER__': sys.executable}
    return sys.executable, {}


def seatbelt(folder):
    """A Seatbelt profile: no network, no new processes, writes in folder only, system and CAD reads only."""
    def real(p):
        return os.path.realpath(p).replace('\\', '\\\\').replace('"', '\\"')
    reads = {'/System', '/usr', '/bin', '/opt/homebrew', '/private/var/db', '/private/etc', '/dev', '/Library/Frameworks',
             '/Library/Preferences', '/Library/Apple', real(sys.prefix), real(sys.base_prefix), real(sys.exec_prefix),
             real(os.path.dirname(os.path.realpath(sys.executable))), real(folder)}
    import cadquery, numpy, OCP
    for module in (cadquery, numpy, OCP):
        reads.add(real(os.path.dirname(os.path.dirname(module.__file__))))
    allow = ' '.join(f'(subpath "{p}")' for p in sorted(reads))
    executables = ' '.join(f'(literal "{p}")' for p in sorted({real(interpreter()[0]), os.path.abspath(interpreter()[0])}))
    return (f'(version 1)(allow default)(deny network*)(deny process-fork)'
            f'(deny process-exec*)(allow process-exec {executables})'
            f'(deny file-write*)(allow file-write* (subpath "{real(folder)}"))(allow file-write-data (literal "/dev/null"))'
            f'(deny file-read-data)(allow file-read-data (literal "/") {allow})')


def footprint(pid):
    """Physical memory charged to the process, in bytes, or None."""
    if sys.platform == 'darwin':
        import ctypes
        class Usage(ctypes.Structure):
            _fields_ = [('uuid', ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in (
                'user', 'system', 'idle', 'interrupt', 'pageins', 'wired', 'resident', 'footprint', 'start', 'exit')]
        try:
            lib = ctypes.CDLL('/usr/lib/libproc.dylib')
            usage = Usage()
            if lib.proc_pid_rusage(int(pid), 0, ctypes.byref(usage)) == 0:
                return usage.footprint
        except OSError:
            return None
        return None
    try:
        with open(f'/proc/{pid}/status') as status:
            for line in status:
                if line.startswith('VmRSS:'):
                    return int(line.split()[1]) * 1024
    except OSError:
        return None


def run(source, params, *, limits=None, screen=True):
    """Execute the script in a fresh sandboxed interpreter; return the folder and BREP path it wrote.
    screen=False skips the source check inside the child: only the fixtures use it, to prove the runtime
    layers on their own; the kernel always screens."""
    import resource
    import signal
    import subprocess
    import tempfile
    import threading
    import time
    from pathlib import Path
    limit = dict(LIMITS, **(limits or {}))
    folder = Path(tempfile.mkdtemp(prefix='cad-script-')).resolve()
    out = folder / 'result.brep'
    fonts = Path.home() / '.cache' / 'ezdxf' / 'font_manager_cache.json'
    if fonts.is_file():   # cadquery imports ezdxf, which would rescan the system fonts without its cache
        (folder / 'ezdxf').mkdir()
        (folder / 'ezdxf' / fonts.name).write_bytes(fonts.read_bytes())

    def restrict():
        os.setsid()
        for name, value in (('RLIMIT_CPU', (limit['cpu'], limit['cpu'] + 1)), ('RLIMIT_FSIZE', (limit['outputMb'] << 20,) * 2),
                            ('RLIMIT_NOFILE', (256, 256)), ('RLIMIT_CORE', (0, 0)),
                            ('RLIMIT_AS', ((limit['memoryMb'] + 1024) << 20,) * 2)):
            try:
                resource.setrlimit(getattr(resource, name), value)
            except (ValueError, OSError, AttributeError):
                pass  # macOS refuses address-space limits; the watchdog applies the memory limit there.
        if sys.platform == 'darwin':
            resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))  # no child processes for this user from here on
    binary, launcher = interpreter()
    child = [binary, '-I', '-c', Path(__file__).read_text(), '--child']
    if sys.platform == 'darwin' and Path('/usr/bin/sandbox-exec').is_file():
        child = ['/usr/bin/sandbox-exec', '-p', seatbelt(folder)] + child
    env = {'PATH': '/usr/bin:/bin', 'HOME': str(folder), 'TMPDIR': str(folder), 'XDG_CACHE_HOME': str(folder),
           'MPLCONFIGDIR': str(folder), 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1',
           'PYTHONDONTWRITEBYTECODE': '1', 'LANG': 'C.UTF-8', 'CAD_SCRIPT_OUT': str(folder), **launcher}
    proc = subprocess.Popen(child, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env, cwd=str(folder), preexec_fn=restrict)
    killed = []

    def watch():
        while proc.poll() is None:
            used = footprint(proc.pid)
            if used is not None and used > limit['memoryMb'] << 20:
                killed.append('memory')
                os.killpg(proc.pid, signal.SIGKILL)
                return
            time.sleep(.02)
    threading.Thread(target=watch, daemon=True).start()
    try:
        stdout, stderr = proc.communicate(json.dumps(dict(source=source, params=params, screen=screen)).encode(), timeout=limit['wall'])
    except subprocess.TimeoutExpired:
        killed.append('time')
        os.killpg(proc.pid, signal.SIGKILL)
        proc.communicate()
        stdout, stderr = b'', b''
    problem = None
    if killed and killed[0] == 'memory':
        problem = f"The script exceeded its {limit['memoryMb']} MB memory limit and was stopped."
    elif killed:
        problem = f"The script exceeded its {limit['wall']} s time limit and was stopped."
    elif proc.returncode in (-signal.SIGXCPU, -signal.SIGKILL, 128 + signal.SIGXCPU):
        problem = f"The script exceeded its {limit['cpu']} s CPU limit and was stopped."
    elif proc.returncode or not out.is_file():
        lines = stderr.decode(errors='replace').strip().splitlines()
        message = next((l for l in reversed(lines) if l.startswith('SCRIPT ERROR ')), None)
        detail = message[13:] if message else (lines[-1] if lines else f'exit status {proc.returncode}')
        problem = 'The script failed: ' + detail[:500]
    if problem:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
        raise ValueError(problem)
    return dict(folder=str(folder), path=str(out), log=stdout.decode(errors='replace')[-2000:])


# ----------------------------------------------------------------------------------------------
# Child side: python -I -c <this file> --child, under the restrictions above.

def child():
    request = json.loads(sys.stdin.read())
    folder = os.environ['CAD_SCRIPT_OUT']
    import io
    import traceback
    import cadquery as cq
    import numpy as np
    tree = check_source(request['source']) if request.get('screen', True) else ast.parse(request['source'])
    code = compile(tree, '<script>', 'exec')
    allowed_reads = tuple(os.path.realpath(p) + os.sep for p in {
        sys.prefix, sys.base_prefix, sys.exec_prefix, os.path.dirname(os.path.dirname(cq.__file__)),
        os.path.dirname(os.path.dirname(np.__file__)), '/System', '/usr/lib', '/usr/share', '/private/var/db', '/dev', folder})
    folder_real = os.path.realpath(folder) + os.sep
    blocked = ('socket.', 'subprocess.', 'os.system', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.fork', 'os.forkpty',
               'os.kill', 'os.killpg', 'os.remove', 'os.unlink', 'os.rename', 'os.replace', 'os.rmdir', 'os.mkdir',
               'os.chmod', 'os.chown', 'os.link', 'os.symlink', 'os.truncate', 'os.putenv', 'os.unsetenv', 'os.chdir',
               'os.listdir', 'os.scandir', 'os.walk', 'os.startfile', 'os.setuid', 'ctypes.', 'shutil.', 'glob.',
               'urllib.', 'http.', 'ftplib.', 'smtplib.', 'webbrowser.', 'sqlite3.', 'pty.', 'resource.setrlimit',
               'sys.addaudithook', 'sys.settrace', 'sys.setprofile', 'gc.get_objects', 'gc.get_referrers',
               'gc.get_referents', 'pickle.find_class', 'mmap.', 'fcntl.', 'syslog.', 'msvcrt.', 'winreg.',
               'cpython.PyInterpreterState')
    # Modules a script has no business loading, even indirectly through a library.
    forbidden = {'socket', '_socket', 'ssl', '_ssl', 'subprocess', '_posixsubprocess', 'ctypes', '_ctypes', 'multiprocessing',
                 'urllib', 'http', 'ftplib', 'smtplib', 'webbrowser', 'sqlite3', '_sqlite3', 'pty', 'shutil', 'tempfile', 'glob',
                 'asyncio', 'select', 'selectors', 'mmap', 'fcntl', 'pickle', '_pickle', 'marshal', 'requests', 'httpx'}
    writing = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND

    def hook(event, args):
        if event == 'open':
            path, mode, flags = (list(args) + [None, None, None])[:3]
            if isinstance(path, int) or path is None:
                return
            real = os.path.realpath(os.fsdecode(path))
            write = (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & writing)
            if write and not real.startswith(folder_real):
                raise PermissionError('The script may not write files.')
            if not write and not (real + os.sep).startswith(allowed_reads) and not real.startswith(allowed_reads) and real != '/dev/urandom':
                raise PermissionError('The script may not read files.')
        elif event == 'import':
            if args and str(args[0]).split('.')[0] in forbidden:
                raise PermissionError(f'The script may not load {args[0]}.')
        elif event.startswith(blocked):
            raise PermissionError(f'The script may not use {event}.')
    sys.addaudithook(hook)

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if level or name not in ALLOWED_MODULES:
            raise ImportError(f'import {name} is not allowed in a script.')
        return __import__(name, globals, locals, fromlist, level)
    import builtins
    safe = {k: getattr(builtins, k) for k in (
        'abs', 'all', 'any', 'bool', 'dict', 'divmod', 'enumerate', 'filter', 'float', 'frozenset', 'int', 'isinstance',
        'issubclass', 'iter', 'len', 'list', 'map', 'max', 'min', 'next', 'pow', 'range', 'repr', 'reversed', 'round',
        'set', 'slice', 'sorted', 'str', 'sum', 'tuple', 'type', 'zip', 'complex', 'chr', 'ord', 'hash', 'id', 'callable', 'format',
        'ArithmeticError', 'AssertionError', 'AttributeError', 'BaseException', 'Exception', 'ImportError', 'IndexError', 'KeyError', 'LookupError', 'MemoryError', 'OSError', 'PermissionError', 'RecursionError',
        'NotImplementedError', 'OverflowError', 'RuntimeError', 'StopIteration', 'TypeError', 'ValueError',
        'ZeroDivisionError', 'True', 'False', 'None')}
    log = io.StringIO()
    safe['print'] = lambda *a, **k: print(*a, file=log)
    safe['__import__'] = guarded_import
    params = dict(request['params'])
    scope = dict(params, __builtins__=safe, cq=cq, math=math, np=np, params=dict(params), __name__='script')
    try:
        exec(code, scope)
        result = scope.get('result')
        if isinstance(result, cq.Workplane):
            shapes = [v for v in result.vals() if isinstance(v, cq.Shape)]
            result = shapes[0] if len(shapes) == 1 else cq.Compound.makeCompound(shapes) if shapes else None
        if not isinstance(result, cq.Shape):
            raise TypeError('result must be a cq.Workplane or cq.Shape holding one solid.')
        result.exportBrep(os.path.join(folder, 'result.brep'))
    except BaseException as exc:
        frames = [f for f in traceback.extract_tb(exc.__traceback__) if f.filename == '<script>']
        where = f'line {frames[-1].lineno}: ' if frames else ''
        sys.stderr.write('SCRIPT ERROR ' + where + type(exc).__name__ + ': ' + str(exc)[:400] + '\n')
        sys.stderr.flush()
        os._exit(2)
    sys.stdout.write(log.getvalue()[-2000:])
    sys.stdout.flush()
    os._exit(0)


if __name__ == '__main__' and sys.argv[1:] == ['--child']:
    child()
