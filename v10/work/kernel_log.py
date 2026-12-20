"""kernel_log.py — every failure of the CAD kernel, logged in this copy of the builder and nowhere else (the standard library and cad_engine
only, Python 3.9 or newer).

A kernel failure is an exception the CAD kernel raises (an OCCT exception through OCP, or a CadQuery or mesher error that says a shape could
not be made, read or written), or a wrong result our own checks find after an operation that raised nothing (geometry_failure: an invalid
solid, a null shape, a zero or non-finite volume, a writer that did not finish, a boolean given a broken solid), or a CAD worker stopped by a
crash signal. An error in Python code (a NameError or a TypeError, in our code or in an agent's script) is not one, and neither is a request
the builder refuses.

<data>/kernel-failures/ (<data>: the builder's local data folder, by common.DATA's rule; git ignores it and no release copies it)
  failures.jsonl   one failure a line {v, id, t, time, engine {cadquery, OCP}, engineStamp, system {os, machine, python}, operation (one of
                   OPERATIONS), during (what the builder was doing), error {type, message, shown, silent}, where {module, function, line,
                   kernel, scriptLine}, project, revision, part, feature {index, id, type}, signature, input, shapes {name: file}}
  inputs/          the failing input, kept so that the failure can be made again after the project changes: <hash>.json (the component's
                   resolved features, an agent's script and its parameters, a worker's job), <hash>.brep (the shapes an operation was given)
                   and a file the kernel could not read (a STEP), as it was
  crashes/         a CAD worker's crash note while it watches (see Crashes below)
The signature hashes the operation, the error type, the message with its numbers and paths taken out, and the engine: one failure gives one
signature wherever it happens, and another engine starts new ones. Past LIMIT_BYTES the log keeps its NEWEST records and the first record of
each signature; past INPUTS_BYTES the input copies used longest ago go (a record may then name a copy that is gone). Writers lock the
folder, so CAD workers append at once. Nothing here opens a connection, and record() never raises: a failure of the log never stops a CAD
run.

Hooks: watch() and watched() around a CAD worker's kernel work (they also keep its crash note); record() where a failure is caught and
handled; attach() on the way up (the feature, the component, an agent's script, the shapes); note() for what a whole job reproduces from;
geometry_failure() where our check finds a wrong result (the same ValueError, marked); child_env() in a process that starts a CAD worker (what
the work is on).

A later report (not built): the person's agent asks before it drafts anything. One issue per signature, its title '<operation>: <error type>:
<message without numbers or paths>' and the signature (repeats from other people join that issue), its body the engine, the system, how
often and since when, the kernel call and the shrunk reproduction. Shrinking runs on the person's computer: rebuild the input to the failing
operation and keep only its operands (inputs/*.brep); drop each feature, face and edge the failure does not need, one at a time, keeping a
removal only while the same signature still fails; then put plain primitives at rounded sizes in place of what is left, again only while it
still fails. Only that minimal shape or script and the fields above would leave the computer: never the project, its names or other parts."""
import contextvars
import faulthandler
import functools
import hashlib
import inspect
import json
import os
import re
import signal
import sys
import time
import traceback

try:
    import fcntl
except ImportError:          # (Windows: no lock; each record is still one write to a file opened for appending)
    fcntl = None

WORK = os.path.dirname(os.path.abspath(__file__)); V10 = os.path.dirname(WORK); REPO = os.path.dirname(V10)
THIS = os.path.realpath(__file__); OURS = os.path.realpath(V10) + os.sep
FOLDER = 'kernel-failures'; LOG = 'failures.jsonl'; INPUTS = 'inputs'; CRASH_NOTES = 'crashes'
VERSION = 1
LIMIT_BYTES = 4 << 20          # past this size the log keeps only its NEWEST records and the first record of each signature
NEWEST = 500
FIRSTS = 500
INPUT_BYTES = 1 << 20          # one input copy at most (a larger one is not kept: the record's input is then null)
SHAPE_BYTES = 8 << 20          # one shape's BREP at most
SHAPES = 8          # shapes kept for one record
INPUTS_BYTES = 256 << 20          # the input copies together: past it the copies used longest ago go first
STALE = 3600.          # s after which a half-written copy (a writer stopped while it wrote) goes
NOTE_BYTES = 256 << 10          # the noted inputs a crash note holds at most (larger: the crash's record has the context only)
TEXT = 600          # characters kept of a message
LOCK_WAIT = 10.          # s a writer waits for another; then it appends unlocked and leaves the size cap to the next writer
CONTEXT = 'BOARD_KERNEL_CONTEXT'          # what a CAD worker works on, set by the process that starts it (child_env)
CONTEXT_FIELDS = ('project', 'revision', 'part')

OPERATIONS = ('boolean cut', 'boolean fuse', 'boolean common', 'fillet', 'chamfer', 'shell', 'offset', 'sweep', 'loft', 'extrude', 'revolve',
              'import', 'export STEP', 'export STL', 'export 3MF', 'export GLB', 'export DXF', 'meshing', 'hidden-line drawing', 'validity check',
              'null or empty result', 'other')
PROBLEMS = {'invalid': 'InvalidResult', 'null': 'NullResult', 'empty': 'EmptyResult', 'not finite': 'NotFiniteResult', 'not done': 'NotDone',
            'broken input': 'BrokenInput'}
# Errors of Python code: never a kernel failure, whoever's code raised them.
PYTHON_ERRORS = frozenset((
    'NameError', 'UnboundLocalError', 'TypeError', 'AttributeError', 'SyntaxError', 'IndentationError', 'TabError', 'ImportError',
    'ModuleNotFoundError', 'KeyError', 'IndexError', 'LookupError', 'ZeroDivisionError', 'AssertionError', 'RecursionError', 'StopIteration',
    'NotImplementedError', 'PermissionError', 'UnicodeError', 'UnicodeDecodeError', 'UnicodeEncodeError', 'MemoryError', 'OverflowError',
    'FileNotFoundError', 'JSONDecodeError', 'KeyboardInterrupt', 'SystemExit'))
OCCT_TYPE = re.compile(r'^(?:[A-Z][A-Za-z0-9]*|gp)_[A-Z]\w*$')          # OCCT's Package_Class: Standard_Failure, StdFail_NotDone, gp_VectorWithNullMagnitude
KERNEL_WORDS = re.compile(r'command not done|BRep_API|Null TopoDS_Shape|StdFail_|Standard_[A-Z]|TopoDS_|BOPAlgo_|BRepAlgo|BRepBuilderAPI_|BRepFill'
                          r'|BRepOffset|BRepSweep_|BRepMesh|HLRBRep|STEP [Ff]ile could not be loaded|Error reading STEP file|Could not import'
                          r'|B-spline \w+ failed|Failed fillet at vertex|Cannot chamfer at this location')
# The sandboxed script runner (cad_script.py) reports in words only: its child's error and its own checks of the result.
SCRIPT_FAILED = re.compile(r'^The script failed: (?:line (\d+): )?([A-Za-z_][\w.]*): (.*)$', re.S)
SCRIPT_EXIT = re.compile(r'^The script failed: exit status (-?\d+)')
SCRIPT_RESULTS = ((re.compile(r'^The script result is not a valid solid'), 'validity check', 'invalid'),
                  (re.compile(r'^The script result is not closed'), 'validity check', 'invalid'),
                  (re.compile(r'^The script result has no volume'), 'null or empty result', 'empty'))
# The call that failed, by the frames it went through ('<module>:<function>', the innermost first); then by the kernel's own words.
CALLS = tuple((re.compile(p), op) for p, op in (
    (r':(fillet|fillet2D|_fillet\w*)$', 'fillet'), (r':(chamfer|chamfer2D|_chamfer\w*)$', 'chamfer'),
    (r':(cut|cutBlind|cutThruAll|cutEach)$', 'boolean cut'), (r':(fuse|union)$', 'boolean fuse'), (r':intersect$', 'boolean common'),
    (r':(shell|hollow|makeThickSolid)$', 'shell'), (r':(offset|offset2D|offset3D|makeOffset\w*)$', 'offset'),
    (r':(sweep|sweep_multi|makeSweep)$|^feature_cad:(swept|path_wire)$', 'sweep'), (r':(loft|makeLoft)$', 'loft'),
    (r':(importStep|importBrep|importStl|importDXF|_importDXF|importShapes)$', 'import'),
    (r':(extrude|extrudeLinear|_extrude\w*|twistExtrude|extrudeLinearWithRotation)$|^feature_cad:prism$', 'extrude'),
    (r':(revolve|_revolve\w*)$|^feature_cad:revolved$', 'revolve'),
    (r':exportStep$|^project_export:write_step$', 'export STEP'), (r':exportStl$|^project_export:write_stl$', 'export STL'),
    (r'^project_export:write_3mf$', 'export 3MF'), (r'^project_export:write_glb$', 'export GLB'), (r'exporters\.dxf:|:exportDXF$', 'export DXF'),
    (r':(tessellate|toVtkPolyData)$|^project_export:(solid_triangles|part_meshes)$|^feature_cad:mesh$|^gmsh:|^stress_mesh:', 'meshing'),
    (r'^part_drawing:projection$', 'hidden-line drawing'), (r':(isValid|validated)$|^feature_cad:placed_solid$', 'validity check')))
WORDS = tuple((re.compile(p), op) for p, op in (
    (r'BRepSweep_Translation|MakePrism|LocOpe_Prism', 'extrude'), (r'BRepSweep_Rotation|MakeRevol', 'revolve'),
    (r'MakePipe|BRepFill_Pipe', 'sweep'), (r'ThruSections|BRepFill_Generator', 'loft'), (r'MakeFillet|ChFi3d|Failed fillet', 'fillet'),
    (r'MakeChamfer|Cannot chamfer', 'chamfer'), (r'MakeThickSolid|BRepOffset', 'shell'), (r'BRepAlgoAPI_Cut', 'boolean cut'),
    (r'BRepAlgoAPI_Fuse', 'boolean fuse'), (r'BRepAlgoAPI_Common', 'boolean common'),
    (r'STEP [Ff]ile could not be loaded|Error reading STEP file|Could not import', 'import'), (r'BRepMesh|Triangulation', 'meshing'),
    (r'HLRBRep', 'hidden-line drawing')))
SCRIPT_CALLS = re.compile(r'\.(fillet|chamfer|cut|cutBlind|cutThruAll|union|intersect|shell|offset2D|sweep|loft|extrude|twistExtrude|revolve)\(')
SCRIPT_OPS = {'fillet': 'fillet', 'chamfer': 'chamfer', 'cut': 'boolean cut', 'cutBlind': 'boolean cut', 'cutThruAll': 'boolean cut',
              'union': 'boolean fuse', 'intersect': 'boolean common', 'shell': 'shell', 'offset2D': 'offset', 'sweep': 'sweep', 'loft': 'loft',
              'extrude': 'extrude', 'twistExtrude': 'extrude', 'revolve': 'revolve'}
FEATURES = {'hole': 'boolean cut', 'counterbore': 'boolean cut', 'countersink': 'boolean cut', 'pocket': 'boolean cut', 'boss': 'boolean fuse',
            'pad': 'boolean fuse', 'fillet': 'fillet', 'chamfer': 'chamfer', 'shell': 'shell', 'sweep': 'sweep', 'revolve': 'revolve',
            'profile': 'extrude'}
CRASHES = {getattr(signal, n): n for n in ('SIGSEGV', 'SIGBUS', 'SIGABRT', 'SIGILL', 'SIGFPE') if hasattr(signal, n)}
FAULTS = {'Segmentation fault': 'SIGSEGV', 'Bus error': 'SIGBUS', 'Aborted': 'SIGABRT', 'Floating-point exception': 'SIGFPE',
          'Floating point exception': 'SIGFPE', 'Illegal instruction': 'SIGILL'}          # (faulthandler's words for them)

_STACK = contextvars.ContextVar('kernel_log_watch', default=())
_SEEN = set()          # (exceptions logged that take no attribute)
_NOTE = []          # (this process's crash note while a watch is open)
_COLLECTED = []          # (crash notes looked at once a process)


def geometry_failure(message, operation=None, problem='invalid', words=None):
    """The error to raise when our own check finds a wrong result after a kernel operation that raised nothing: the same ValueError as
    before (its type and message are what the person and the agent see), marked so that the log records it as a kernel failure: operation
    is the one that made the result, problem one of PROBLEMS, words what the log keeps as its message when the message names the person's
    parts (repeats then share a signature)."""
    exc = ValueError(message)
    exc._kernel_geometry = dict(operation=operation, problem=problem, words=words)
    return exc


class KernelCrash(RuntimeError):
    """A CAD worker stopped by a crash signal, as its crash note tells (_collect)."""


# ------------------------------------------------------------------------------------------------
# Where the log is

def data_folder():
    """The builder's local data folder, by common.DATA's rule (BOARD_WORK_DATA, else the main checkout's v10/work/data in a git worktree,
    else this checkout's), without importing common, which loads the modules the dashboard talks to the network with."""
    given = os.environ.get('BOARD_WORK_DATA')
    if given:
        return given
    main, git = WORK, os.path.join(REPO, '.git')
    if os.path.isfile(git):
        try:
            with open(git) as f:
                found = re.match(r'gitdir:\s*(.+)', f.read().strip())
            gitdir = os.path.normpath(os.path.join(REPO, found.group(1).strip()))
            if os.path.basename(os.path.dirname(gitdir)) == 'worktrees' and os.path.basename(os.path.dirname(os.path.dirname(gitdir))) == '.git':
                other = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(gitdir))), 'v10', 'work')
                if os.path.isdir(other):
                    main = other
        except (OSError, AttributeError):
            pass
    return os.path.join(main, 'data')


def folder():
    return os.path.join(data_folder(), FOLDER)


def log_path():
    return os.path.join(folder(), LOG)


def read(limit=None):
    """The records, oldest first (a line that does not read is skipped), after the crashes of processes that are gone are recorded."""
    _collect()
    out = []
    try:
        with open(log_path(), 'rb') as f:
            lines = f.read().splitlines()
    except OSError:
        return out
    for line in lines[-limit:] if limit else lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            out.append(item)
    return out


# ------------------------------------------------------------------------------------------------
# What a failure is

def _chain(exc):
    """exc and its causes, the outermost first."""
    out, seen = [], set()
    while exc is not None and id(exc) not in seen and len(out) < 16:
        seen.add(id(exc))
        out.append(exc)
        exc = exc.__cause__ if exc.__cause__ is not None else exc.__context__
    return out


def _crash(number):
    return CRASHES.get(-number if number < 0 else number - 128 if number > 128 else None)


def _kernel(exc):
    """{type, message, silent, operation?, scriptLine?} when exc is a kernel failure, else None."""
    name, text = type(exc).__name__, str(exc)
    marked = getattr(exc, '_kernel_geometry', None)
    if isinstance(marked, dict):
        return dict(type=PROBLEMS.get(marked.get('problem'), 'InvalidResult'), message=marked.get('words') or text, silent=True,
                    operation=marked.get('operation'))
    if isinstance(exc, KernelCrash):
        return dict(type='Crash', message=text, silent=False)
    if name in PYTHON_ERRORS:
        return None
    if (type(exc).__module__ or '').split('.')[0] == 'OCP' or OCCT_TYPE.match(name):
        return dict(type=name, message=text, silent=False)
    if isinstance(exc, ValueError):
        stopped = SCRIPT_EXIT.match(text)
        if stopped:
            crash = _crash(int(stopped.group(1)))
            return dict(type='Crash', message='The script stopped on %s.' % crash, silent=False) if crash else None
        failed = SCRIPT_FAILED.match(text)
        if failed:
            line, kind, message = failed.groups()
            if kind in PYTHON_ERRORS or not (OCCT_TYPE.match(kind) or KERNEL_WORDS.search(message)):
                return None
            return dict(type=kind, message=message, silent=False, scriptLine=int(line) if line else None)
        for pattern, operation, problem in SCRIPT_RESULTS:
            if pattern.match(text):
                return dict(type=PROBLEMS[problem], message=text, silent=True, operation=operation)
    # By where it was raised: the mesher's own code (it raises plain exceptions), or the kernel's library code in the kernel's words. Never
    # by words alone: our own code quotes them when it refuses or reports.
    frames = _frames(exc)
    raised = frames[-1].filename if frames else ''
    if _library(raised) and (_module(raised).split('.')[0] == 'gmsh' or KERNEL_WORDS.search(text)):
        return dict(type=name, message=text, silent=False)
    return None


def _frames(exc):
    """exc's frames, the innermost last (a crash's from its note)."""
    given = getattr(exc, '_kernel_frames', None)
    if given is not None:
        return list(given)
    try:
        return list(traceback.extract_tb(exc.__traceback__)) if exc.__traceback__ is not None else []
    except Exception:
        return []


def _ours(filename):
    if not filename or filename.startswith('<'):          # (<string>, <script>: code with no file)
        return False
    real = os.path.realpath(filename)
    return real.startswith(OURS) and real != THIS


def _library(filename):
    """A frame of the kernel's or another library's code (not ours, not this log's, not code with no file)."""
    return bool(filename) and not filename.startswith('<') and not _ours(filename) and os.path.realpath(filename) != THIS


def _module(filename):
    """A frame's module: ours by its file's name, a library's dotted from its package folder (no folder of this computer)."""
    path = (filename or '').replace('\\', '/')
    for mark in ('/site-packages/', '/dist-packages/'):
        if mark in path:
            name = path.split(mark, 1)[1]
            name = name[:-3] if name.endswith('.py') else name
            name = name[:-9] if name.endswith('/__init__') else name
            return name.replace('/', '.')
    return os.path.splitext(os.path.basename(path))[0]


def _call(frames):
    for frame in reversed(frames):
        if os.path.realpath(frame.filename or '') == THIS:
            continue
        name = '%s:%s' % (_module(frame.filename), frame.name)
        for pattern, operation in CALLS:
            if pattern.search(name):
                return operation
    return None


def _where(chain, root, found):
    frames = _frames(root)
    ours = [f for f in frames if _ours(f.filename)]
    for exc in chain:
        if ours:
            break
        ours = [f for f in _frames(exc) if _ours(f.filename)]
    if not ours and not isinstance(root, KernelCrash):          # (a wrong result recorded where it was found, never raised)
        ours = [f for f in traceback.extract_stack() if _ours(f.filename)]
    where = {}
    if ours:
        where.update(module=_module(ours[-1].filename), function=ours[-1].name, line=ours[-1].lineno)
    library = [f for f in frames if _library(f.filename)]
    if library and library[-1] is frames[-1]:          # (raised in the kernel's library: the call it failed in)
        where['kernel'] = '%s:%s' % (_module(library[-1].filename), library[-1].name)
    line = found.get('scriptLine') or next((f.lineno for f in reversed(frames) if f.filename == '<script>'), None)
    if line:
        where['scriptLine'] = line
    return where


def _attached(chain):
    """What attach() put on the chain, the innermost value of each name first."""
    out = dict(inputs={}, shapes={})
    for exc in reversed(chain):
        given = getattr(exc, '_kernel_attached', None)
        if not isinstance(given, dict):
            continue
        for key, value in given.items():
            if key in ('inputs', 'shapes'):
                for name, item in value.items():
                    out[key].setdefault(name, item)
            else:
                out.setdefault(key, value)
    return out


def _operation(found, chain, root, attached, script, default):
    if found.get('operation'):
        return found['operation']
    for exc in [root] + [e for e in chain if e is not root]:
        operation = _call(_frames(exc))
        if operation:
            return operation
    for pattern, operation in WORDS:
        if pattern.search(found['message']):
            return operation
    line = found.get('scriptLine')
    if line and isinstance(script, str):
        lines = script.splitlines()
        calls = SCRIPT_CALLS.findall(lines[line - 1]) if 0 < line <= len(lines) else []
        if calls:
            return SCRIPT_OPS[calls[-1]]
    kind = (attached.get('feature') or {}).get('type') if isinstance(attached.get('feature'), dict) else None
    if kind in FEATURES:
        return FEATURES[kind]
    if default in OPERATIONS:
        return default
    if 'Null TopoDS_Shape' in found['message']:
        return 'null or empty result'
    return 'other'


def pattern(message):
    """A message without its numbers, paths and addresses: what repeats of one failure share."""
    text = re.sub(r'(?:[A-Za-z]:)?(?:[\\/][\w.@~+-]+){2,}[\\/]?', '<path>', str(message or ''))
    text = re.sub(r'0x[0-9A-Fa-f]+', '<hex>', text)
    text = re.sub(r'\d+(?:\.\d+)?(?:[eE][-+]?\d+)?', '<n>', text)
    return ' '.join(text.split())[:TEXT]


def signature(operation, kind, message, stamp):
    """The same failure on the same engine: the same 16 hex digits."""
    data = json.dumps([operation, kind, pattern(message), stamp], ensure_ascii=False)
    return hashlib.sha256(data.encode('utf-8')).hexdigest()[:16]


def engine():
    """({module: version}, stamp) of the CAD engine, from cad_engine: this interpreter's when the kernel is loaded here, else the CAD Python's
    (cad_engine keeps that answer for the life of the process)."""
    try:
        import cad_engine
        python = sys.executable if 'OCP' in sys.modules or 'cadquery' in sys.modules else None
        return cad_engine.versions(python), cad_engine.stamp(python)
    except Exception:
        return {}, 'unknown'


def _system():
    try:
        u = os.uname()
        system, machine = '%s %s' % (u.sysname, u.release), u.machine
    except AttributeError:
        system, machine = sys.platform, ''
    return dict(os=system, machine=machine, python='%d.%d.%d' % tuple(sys.version_info[:3]))


def _plain(value, depth=0):
    """value as JSON data (arrays as lists; anything else by its repr)."""
    if depth > 40:
        return None
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, dict):
        return {str(k): _plain(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v, depth + 1) for v in value]
    if isinstance(value, (set, frozenset)):
        return [_plain(v, depth + 1) for v in sorted(value, key=repr)]
    if isinstance(value, os.PathLike):
        return os.fspath(value)
    if hasattr(value, 'tolist'):
        try:
            return _plain(value.tolist(), depth + 1)
        except Exception:
            pass
    return repr(value)[:TEXT]


def _context():
    """What the work is on: the starting process's (child_env), then each watch() around this call, the innermost last."""
    found = {}
    try:
        given = json.loads(os.environ.get(CONTEXT) or '{}')
        if isinstance(given, dict):
            found.update((k, given[k]) for k in CONTEXT_FIELDS if given.get(k) is not None)
    except ValueError:
        pass
    for during, context, _ in _STACK.get():
        found.update(context)
        found['during'] = during
    return found


def _noted():
    found = {}
    for _, _, notes in _STACK.get():
        found.update(notes)
    return found


def _logged(exc):
    return bool(getattr(exc, '_kernel_logged', False)) or id(exc) in _SEEN


def _mark(exc):
    try:
        exc._kernel_logged = True
    except Exception:
        _SEEN.add(id(exc))


# ------------------------------------------------------------------------------------------------
# The hooks

def attach(exc, *, feature=None, part=None, inputs=None, shapes=None):
    """Put what makes a failure reproducible on an exception on its way up: the feature that failed, the part, inputs (data, kept as JSON)
    and shapes (cq shapes, kept as BREP, or files such as a STEP, kept as they are). The innermost value of each name wins. Returns exc;
    never raises."""
    try:
        given = exc.__dict__.setdefault('_kernel_attached', dict(inputs={}, shapes={}))
        if feature is not None:
            given.setdefault('feature', feature)
        if part is not None:
            given.setdefault('part', part)
        for key, value in (('inputs', inputs), ('shapes', shapes)):
            for name, item in (value or {}).items():
                given[key].setdefault(name, item)
    except Exception:
        pass
    return exc


def record(exc, *, during=None, operation=None, project=None, revision=None, part=None, inputs=None, shapes=None, feature=None, kernel=False):
    """Log exc when it is a kernel failure (kernel=True: the caller knows it came from a kernel call, so only Python errors are left out).
    operation is the caller's guess, used when the frames and the words name none. Returns the record, or None (not a kernel failure, logged
    already, or not written). Never raises."""
    try:
        _collect()
        return _record(exc, during, operation, dict(project=project, revision=revision, part=part), inputs, shapes, feature, kernel)
    except Exception:
        return None


def _record(exc, during, default, given, inputs, shapes, feature, forced, context=None, when=None):
    if not isinstance(exc, BaseException):
        return None
    chain = _chain(exc)
    if any(_logged(e) for e in chain):
        return None
    root = found = None
    for item in reversed(chain):          # (the innermost kernel failure is the cause)
        found = _kernel(item)
        if found:
            root = item
            break
    if not found and forced and type(exc).__name__ not in PYTHON_ERRORS:
        root, found = exc, dict(type=type(exc).__name__, message=str(exc), silent=False)
    if not found:
        return None
    attached = _attached(chain)
    context = dict(context) if isinstance(context, dict) else _context()
    for key, value in given.items():
        if value is not None:
            context[key] = value
    if attached.get('part') is not None and given.get('part') is None:
        context['part'] = attached['part']
    kept_inputs = attached['inputs'] or (inputs if isinstance(inputs, dict) else {} if inputs is None else dict(value=inputs)) or _noted()
    kept_shapes = dict(shapes or {})
    kept_shapes.update(attached['shapes'])
    script = kept_inputs.get('script') if isinstance(kept_inputs, dict) else None
    operation = _operation(found, chain, root, attached, script, default)
    versions, stamp = engine()
    now = when or time.time()
    revision = context.get('revision')
    try:
        revision = int(revision) if revision is not None else None
    except (TypeError, ValueError):
        revision = str(revision)[:40]
    rec = dict(
        v=VERSION, id='%x-%s' % (int(now * 1000), os.urandom(4).hex()), t=round(now, 3),
        time=time.strftime('%Y-%m-%dT%H:%M:%S%z', time.localtime(now)), engine=versions, engineStamp=stamp, system=_system(),
        operation=operation, during=during or context.get('during'),
        error=dict(type=found['type'], message=str(found['message'])[:TEXT], shown=str(exc)[:TEXT], silent=found['silent']),
        where=_where(chain, root, found),
        project=None if context.get('project') is None else str(context['project'])[:120], revision=revision,
        part=None if context.get('part') is None else str(context['part'])[:120],
        feature=_plain(feature if feature is not None else attached.get('feature')),
        signature=signature(operation, found['type'], found['message'], stamp), input=None, shapes=None)
    for item in chain:
        _mark(item)
    _append(rec, kept_inputs, kept_shapes)
    return rec


class watch:
    """with watch('<what the builder does>', project=..., revision=..., part=...): a kernel failure that leaves the block is recorded, then
    goes on up unchanged (another watch or record() further up does not record it again)."""

    def __init__(self, during, **context):
        self.entry = (during, {k: v for k, v in context.items() if v is not None}, {})
        self.token = None

    def __enter__(self):
        try:          # (nothing here may stop the work it watches)
            self.token = _STACK.set(_STACK.get() + (self.entry,))
            if not _COLLECTED:
                _COLLECTED.append(True)
                _collect()
            _arm()
        except Exception:
            pass
        return self

    def __exit__(self, kind, exc, tb):
        try:          # (nor change what leaves it)
            if isinstance(exc, Exception):
                record(exc)
            if self.token is not None:
                _STACK.reset(self.token)
            if _STACK.get():
                _arm()
            else:
                _disarm()
        except Exception:
            pass
        return False


def watched(during, **fields):
    """A decorator: watch(during) around every call. fields map a record field (project, revision, part) to the argument holding it, or to
    '<argument>.<key>' of a dict argument."""
    def wrap(function):
        try:
            parameters = inspect.signature(function)
        except (TypeError, ValueError):
            parameters = None

        @functools.wraps(function)
        def call(*args, **kwargs):
            context = {}
            try:
                bound = parameters.bind_partial(*args, **kwargs).arguments
                for field, name in fields.items():
                    head, _, key = name.partition('.')
                    value = bound.get(head)
                    context[field] = value.get(key) if key and isinstance(value, dict) else None if key else value
            except Exception:
                context = {}
            with watch(during, **context):
                return function(*args, **kwargs)
        call.kernel_watch = during
        return call
    return wrap


def note(**inputs):
    """What reproduces a failure inside the innermost watch (a worker that builds its own features, a job): kept if a failure is recorded
    with nothing more precise attached, or if a crash stops the process. Never raises."""
    try:
        stack = _STACK.get()
        if stack:
            stack[-1][2].update((k, v) for k, v in inputs.items() if v is not None)
            _arm()
    except Exception:
        pass


def child_env(env=None, **context):
    """The environment for a CAD worker this process starts: env (default this process's) and what the work is on, for its records."""
    out = dict(os.environ if env is None else env)
    try:
        found = _context()
        found.update((k, v) for k, v in context.items() if v is not None)
        out[CONTEXT] = json.dumps({k: found[k] for k in CONTEXT_FIELDS if found.get(k) is not None}, default=str)
    except Exception:
        pass
    return out


# ------------------------------------------------------------------------------------------------
# Crashes: a crash signal stops the process before any except runs. While a watch is open the process keeps a crash note,
# <folder>/crashes/<pid>-<random>.txt: a JSON line (what the work is on, and the noted inputs when small), then, if a crash signal
# stops it, Python's own report of where it was (faulthandler). The note goes when the last watch closes; a note left by a process
# that is gone becomes a record the next time a CAD worker watches, records or reads the log.

def _arm():
    """Open or rewrite this process's crash note for the innermost watch. Never raises."""
    try:
        if not _NOTE:
            if faulthandler.is_enabled():          # (someone else's report: it stays theirs)
                return
            root = os.path.join(folder(), CRASH_NOTES)
            os.makedirs(root, mode=0o700, exist_ok=True)
            note = open(os.path.join(root, '%d-%s.txt' % (os.getpid(), os.urandom(4).hex())), 'w+', encoding='utf-8')
            faulthandler.enable(file=note, all_threads=False)
            _NOTE.append(note)
        head = dict(context=_context(), t=time.time())
        inputs = json.dumps(_plain(_noted()), ensure_ascii=False, separators=(',', ':'))
        if len(inputs) <= NOTE_BYTES:
            head['inputs'] = inputs
        note = _NOTE[0]
        note.seek(0)
        note.truncate()
        note.write(json.dumps(head, ensure_ascii=False, default=str) + '\n')
        note.flush()
    except Exception:
        pass


def _disarm():
    try:
        if _NOTE:
            note = _NOTE.pop()
            faulthandler.disable()
            note.close()
            os.unlink(note.name)
    except Exception:
        pass


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _collect():
    """Record the crashes in the notes of processes that are gone; a note with no crash report (its process ended another way) goes.
    Never raises."""
    try:
        root = os.path.join(folder(), CRASH_NOTES)
        names = sorted(os.listdir(root))
    except OSError:
        return
    for name in names:
        try:
            pid = int(name.split('-', 1)[0])
            if not name.endswith('.txt') or pid == os.getpid() or _alive(pid):
                continue
            path = os.path.join(root, name)
            claimed = '%s.%d.claimed' % (path, os.getpid())
            os.rename(path, claimed)          # (one collector only)
            when = os.path.getmtime(claimed)
            with open(claimed, encoding='utf-8', errors='replace') as f:
                head, _, report = f.read().partition('\n')
            os.unlink(claimed)
            fault = re.search(r'Fatal Python error: ([^\n]+)', report)
            if not fault:
                continue
            head = json.loads(head or '{}')
            kind = fault.group(1).strip()
            crash = KernelCrash('The CAD worker stopped on %s.' % FAULTS.get(kind, kind))
            crash._kernel_frames = [traceback.FrameSummary(file, int(line), function, line=None) for file, line, function
                                    in reversed(re.findall(r'File "([^"]+)", line (\d+) in (\S+)', report))]
            inputs = json.loads(head['inputs']) if isinstance(head.get('inputs'), str) else None
            _record(crash, None, None, {}, inputs, None, None, False, context=head.get('context') or {}, when=when)
        except Exception:
            continue


# ------------------------------------------------------------------------------------------------
# Writing, under the folder's lock

class _Lock:
    def __init__(self, root):
        self.fd = os.open(os.path.join(root, '.lock'), os.O_RDWR | os.O_CREAT, 0o600)
        self.held = False

    def __enter__(self):
        if fcntl is None:
            return self
        deadline = time.monotonic() + LOCK_WAIT
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self.held = True
                return self
            except BlockingIOError:
                if time.monotonic() > deadline:
                    return self
                time.sleep(.01)
            except OSError:
                return self

    def __exit__(self, *exc):
        try:
            if self.held:
                fcntl.flock(self.fd, fcntl.LOCK_UN)
        finally:
            os.close(self.fd)
        return False


def _write_new(path, data):
    stage = '%s.%s.part' % (path, os.urandom(4).hex())
    try:
        with open(stage, 'wb') as f:
            f.write(data)
        os.replace(stage, path)
    finally:
        if os.path.exists(stage):
            os.unlink(stage)


def _keep_input(root, value):
    try:
        data = json.dumps(_plain(value), sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    except (TypeError, ValueError):
        return None
    if len(data) > INPUT_BYTES:
        return None
    name = hashlib.sha256(data).hexdigest()[:24] + '.json'
    path = os.path.join(root, INPUTS, name)
    if os.path.exists(path):
        os.utime(path)
    else:
        _write_new(path, data)
    return INPUTS + '/' + name


def _keep_shapes(root, shapes):
    """Each shape as a file: a cq shape written as BREP, a file (a STEP that would not read) copied as it is."""
    kept = {}
    for name, shape in list(shapes.items())[:SHAPES]:
        given = isinstance(shape, (str, os.PathLike))
        if not given and not callable(getattr(shape, 'exportBrep', None)):
            continue
        suffix = re.sub(r'[^a-z0-9.]', '', os.path.splitext(os.fspath(shape))[1].lower())[:8] if given else '.brep'
        stage = os.path.join(root, INPUTS, '.%s%s.part' % (os.urandom(6).hex(), suffix))
        try:
            if given:
                if not 0 < os.path.getsize(shape) <= SHAPE_BYTES:
                    continue
                with open(shape, 'rb') as source, open(stage, 'wb') as out:
                    for block in iter(lambda: source.read(1 << 20), b''):
                        out.write(block)
            else:
                shape.exportBrep(stage)
            size = os.path.getsize(stage)
            if not 0 < size <= SHAPE_BYTES:
                continue
            digest = hashlib.sha256()
            with open(stage, 'rb') as f:
                for block in iter(lambda: f.read(1 << 20), b''):
                    digest.update(block)
            target = os.path.join(root, INPUTS, digest.hexdigest()[:24] + suffix)
            if os.path.exists(target):
                os.utime(target)
            else:
                os.replace(stage, target)
            kept[str(name)] = INPUTS + '/' + os.path.basename(target)
        except Exception:
            continue
        finally:
            if os.path.exists(stage):
                os.unlink(stage)
    return kept or None


def _append(rec, inputs, shapes):
    root = folder()
    os.makedirs(os.path.join(root, INPUTS), mode=0o700, exist_ok=True)
    with _Lock(root) as lock:
        if inputs:
            rec['input'] = _keep_input(root, inputs)
        if shapes:
            rec['shapes'] = _keep_shapes(root, shapes)
        line = (json.dumps(rec, ensure_ascii=False, separators=(',', ':'), default=str) + '\n').encode('utf-8')
        path = os.path.join(root, LOG)
        fd = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            end = os.fstat(fd).st_size
            if end:
                os.lseek(fd, end - 1, os.SEEK_SET)          # (the write still goes to the end: the file is open for appending)
                if os.read(fd, 1) != b'\n':          # (a line cut short, by a full disk or a writer stopped in its write: this one starts its own)
                    line = b'\n' + line
            os.write(fd, line)          # (one write of the whole line: appenders never interleave inside a line)
        finally:
            os.close(fd)
        if lock.held:
            if os.path.getsize(path) > LIMIT_BYTES:
                _compact(root)
            elif (inputs or shapes) and _copied(root) > INPUTS_BYTES:
                _prune(root)


def _copied(root):
    """The bytes the input copies take."""
    total = 0
    with os.scandir(os.path.join(root, INPUTS)) as found:
        for entry in found:
            if entry.is_file(follow_symlinks=False):
                total += entry.stat(follow_symlinks=False).st_size
    return total


def _prune(root, named=None):
    """Drop the input copies no record names (named: what the records name; None: every copy is named), a copy left half-written
    for STALE seconds, and past INPUTS_BYTES the copies used longest ago (each copy's time is when a record last kept it)."""
    files, now = [], time.time()
    with os.scandir(os.path.join(root, INPUTS)) as found:
        entries = [e for e in found if e.is_file(follow_symlinks=False)]
    for entry in entries:
        info = entry.stat(follow_symlinks=False)
        if entry.name.startswith('.'):          # (a copy being written: its writer removes it, unless it stopped while writing)
            if now - info.st_mtime > STALE:
                os.unlink(entry.path)
        elif named is not None and INPUTS + '/' + entry.name not in named:
            os.unlink(entry.path)
        else:
            files.append((info.st_mtime, info.st_size, entry.path))
    total = sum(size for _, size, _ in files)
    for _, size, path in sorted(files):
        if total <= INPUTS_BYTES:
            break
        os.unlink(path)
        total -= size


def _compact(root):
    """Keep the newest records and the first record of each signature (the signatures seen most recently first), each group within a
    quarter of LIMIT_BYTES, then drop the input copies no record names and, past INPUTS_BYTES, the copies used longest ago."""
    path = os.path.join(root, LOG)
    with open(path, 'rb') as f:
        lines = f.read().splitlines()
    rows = []
    for raw in lines:
        try:
            item = json.loads(raw)
        except ValueError:
            continue
        if isinstance(item, dict):
            rows.append((item, raw))
    budget, keep, used = LIMIT_BYTES // 4, set(), 0
    for i in range(len(rows) - 1, -1, -1):
        if len(keep) >= NEWEST or used + len(rows[i][1]) + 1 > budget:
            break
        keep.add(i)
        used += len(rows[i][1]) + 1
    first, last = {}, {}
    for i, (item, _) in enumerate(rows):
        first.setdefault(item.get('signature'), i)
        last[item.get('signature')] = i
    used = count = 0
    for sig in sorted(first, key=lambda s: -last[s]):
        if count >= FIRSTS:
            break
        i = first[sig]
        if i not in keep:
            if used + len(rows[i][1]) + 1 > budget:
                continue
            keep.add(i)
            used += len(rows[i][1]) + 1
        count += 1
    kept = [rows[i] for i in sorted(keep)]
    _write_new(path, b''.join(raw + b'\n' for _, raw in kept))
    named = set()
    for item, _ in kept:
        named.add(item.get('input'))
        named.update((item.get('shapes') or {}).values())
    _prune(root, named)
