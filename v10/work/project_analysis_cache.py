"""Locate cached native CAD load projections without starting the geometry kernel."""
import hashlib
from pathlib import Path

import cad_history
import projects


def load_receipt(pid, revision):
    file=cad_history.review_folder(pid,revision)/'loadcases.json'
    return file.read_bytes() if file.is_file() else b''


def preview_path(pid, revision, receipt, pose='riding'):
    root=Path(__file__).resolve().parents[1]
    sources=(root/'work/project_analysis.py',root/'work/feature_cad.py',root/'work/joint_model.py',
             root/'page/analysis_geometry.py',root/'page/assembly_pdf.py',Path(__file__))
    digest=hashlib.sha256(receipt+pose.encode())
    digest.update((root/'work/project_positions.py').read_bytes())
    for source in sources:digest.update(source.read_bytes())
    import cad_engine
    digest.update(cad_engine.stamp().encode())          # (made by another engine: projected again)
    return projects.ROOT/'guides'/pid/str(revision)/digest.hexdigest()[:16]/'analysis.json'
