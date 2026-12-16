"""Reuse a guide only when its mesh, CAD, recipe, notes and geometry tools match."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import tempfile

from assembly8 import board_assembly
from assembly_clearance import Clearance
from assembly_fits import describe_fits, describe_tools

HERE=Path(__file__).resolve().parent


def compiled_guide(parts, meshes, blob, holes, notes, design, cleared):
    stamp=hashlib.sha256(blob)
    for name in ('assembly8.py','assembly_ops.py','assembly_clearance.py','assembly_fits.py','assembly_sweep.py','assembly_pose.py',
                 'assembly_cache.py','assembly_access.py','assembly_torque_tool.py'):
        stamp.update((HERE/name).read_bytes())
    from inspect import getsource
    from assembly_pdf import load_meshes
    stamp.update(getsource(load_meshes).encode())
    # Part IDs, transforms, clearance roles and dimensional data also affect placement.
    versions=[version(k) for k in ('cadquery','cadquery-ocp','numpy','numba')]
    stamp.update(json.dumps([parts,holes,notes,design,versions],sort_keys=True).encode())
    # (10 Dec, final fix round) the tools list: the guide prints it, and its tools' envelopes are what the tool checks model (a changed list reused the old plan)
    try:
        import sourcing8
        stamp.update(json.dumps(sourcing8.TOOLS,sort_keys=True,default=str).encode())
    except ImportError:
        pass
    from assembly8 import example_edition          # (12 Dec) the example's edition chooses the kits whose guides are made
    stamp.update(json.dumps(example_edition().load(),sort_keys=True).encode())
    key=stamp.hexdigest()
    directory=HERE.parent/'cad'/'cache'
    directory.mkdir(exist_ok=True,parents=True)
    file=directory/'assembly-plan.json'
    if file.exists():
        try:
            saved=json.loads(file.read_text())
            if saved['inputs']==key:
                return dict(saved['plan'],cleared=bool(cleared))
        except (ValueError,KeyError):
            pass
    check=Clearance(meshes,parts,holes)
    plan=board_assembly(parts,notes,design,cleared,check)
    describe_fits(plan,parts)
    describe_tools(plan,parts)
    with tempfile.NamedTemporaryFile(mode='w',dir=directory,delete=False) as handle:
        temp=Path(handle.name)
        try:
            json.dump(dict(inputs=key,plan=plan),handle,allow_nan=False)
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    temp.replace(file)
    return plan
