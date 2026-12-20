"""The CAD engine that makes the shapes: the CadQuery and OCP versions of the CAD Python.

Every cache of shapes, meshes, drawings or measurements made by the kernel keys on stamp(), so a change of engine
(a new CadQuery or OCP, or another CAD Python in the local settings) makes them again instead of serving what the
previous engine made. The versions are read from the installed packages' metadata, without importing the kernel
(which takes seconds). Another interpreter runs this file to answer; its answer is kept for the life of this
process and asked again when its site-packages folder changes (an install or an upgrade adds and removes folders
there)."""
import json
import os
from pathlib import Path
import subprocess
import sys

MODULES = ('cadquery', 'OCP')          # the import names; their distributions are looked up (OCP ships as cadquery-ocp)
KNOWN = {'cadquery': ('cadquery',), 'OCP': ('cadquery-ocp', 'ocp')}          # (where Python cannot map a module to its distribution)
_ASKED = {}          # interpreter -> (its site-packages folder, that folder's change time, versions)


def _version(module):
    from importlib import metadata, util
    for name in KNOWN[module]:          # (the usual names first: a lookup by name takes under a millisecond, a scan of every package 0.2 s)
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    try:
        names = metadata.packages_distributions().get(module) or ()
    except AttributeError:          # (Python before 3.10)
        names = ()
    for name in names:
        try:
            return metadata.version(name)
        except metadata.PackageNotFoundError:
            pass
    spec = util.find_spec(module)          # (installed without metadata: the module's own file stands for its build)
    if spec and spec.origin and os.path.isfile(spec.origin):
        info = os.stat(spec.origin)
        return 'file %d %d' % (info.st_size, info.st_mtime_ns)
    return None


def local():
    """{module: version} of this interpreter; a module that is not installed is None."""
    return {module: _version(module) for module in MODULES}


def _folder_stamp(folder):
    try:
        return os.stat(folder).st_mtime_ns
    except OSError:
        return None


def versions(python=None):
    """{module: version} of the CAD Python (local settings), or of the interpreter given."""
    if python is None:          # (the CAD Python as cad_history.cad_python() picks it, read without the CAD history's own imports)
        import local_settings
        python = local_settings.cad_python()
        if not os.path.isfile(python):
            python = sys.executable
    target = os.path.abspath(python)
    if target == os.path.abspath(sys.executable):
        return local()
    known = _ASKED.get(target)
    if known and _folder_stamp(known[0]) == known[1]:          # (a folder that does not exist yet stays None until an install makes it)
        return known[2]
    try:          # (asked as the CAD workers run it, no flags and the same environment: packages it reaches through the user's site
                  # folder or PYTHONPATH count for both, so the keys made here and in the workers agree)
        done = subprocess.run([target, str(Path(__file__).resolve()), '--answer'], capture_output=True, timeout=60)
        answer = json.loads(done.stdout) if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        answer = None
    if not isinstance(answer, dict) or not isinstance(answer.get('versions'), dict):
        return {module: None for module in MODULES}          # (not kept: asked again next time)
    found = {module: answer['versions'].get(module) for module in MODULES}
    _ASKED[target] = (answer.get('folder'), _folder_stamp(answer.get('folder') or ''), found)
    return found


def stamp(python=None):
    """'cadquery 2.8.0 · OCP 7.9.3.1.1': goes into every key of a cache of what the kernel made."""
    found = versions(python)
    return ' · '.join(f'{module} {found.get(module) or "missing"}' for module in MODULES)


def local_stamp():
    """stamp() of this interpreter: for a cache filled and read inside the CAD Python itself."""
    return stamp(sys.executable)


if __name__ == '__main__':
    if sys.argv[1:] == ['--answer']:          # (another interpreter's question: its versions and where its packages live)
        import sysconfig
        print(json.dumps(dict(versions=local(), folder=sysconfig.get_paths()['purelib'])))
    else:
        print(stamp(sys.argv[1] if len(sys.argv) > 1 else None))
