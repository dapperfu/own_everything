"""Render a review shell around revision-specific CAD, analysis and assembly data."""
import json
from pathlib import Path
import re
from material_appearance import natural_color

HERE = Path(__file__).resolve().parent
RATES = HERE.parent / 'work' / 'currency_rates.json'          # (12 Dec) data of the server, not a page source: found from this file, never from HERE (a test points HERE at a copy of the page sources)
SHELL_FILES =('review8.html', 'review8.js', 'work8.js', 'qr8.js', 'workbench8.css','measurements.js','downloads.js','analysis-view.js','cad-timeline.js','cad-timeline.css','cad-views.js','cad-views.css','review-image.js','project-brief.js','project-brief.css','approvals.js','approvals.css','questions.js','questions.css','turns.js','turns.css','dialogs.js','dialogs.css','compute.js','compute.css','wiring.js','wiring.css','settings.js','settings.css','wiring-real.js','wiring-real.css','load-edit.js','load-edit.css','mfg-table.js','mfg-table.css','restart.js','ui-kit.js')


def ecb_rates():
    """(12 Dec) the ECB reference rates Manufacturing converts prices with (v10/work/currency_rates.json), for the page opened from a file"""
    d = json.loads(RATES.read_text())
    return json.dumps({k: d[k] for k in ('date', 'source', 'perEUR')}, separators=(',', ':')).replace('<', '\\u003c')


def shell_template(fonts, *, assembly_only=False, read=None):
    """The dashboard shell from the current page sources. The document slots ({{APPEARANCE}}, {{TITLE}}, {{DATA}}, {{MESH}}, {{STRESS}}) stay open.
    read(name): a page source's text; the dashboard's server passes page_sources.read_text (13 Dec: while its code is stale, the sources it started with)"""
    read = read or (lambda name: (HERE / name).read_text())
    template, viewer, work, qr, css, measurements, downloads, analysis, timeline, timeline_css, views, views_css, review_image, brief_js, brief_css, approvals_js, approvals_css, questions_js, questions_css, turns_js, turns_css, dialogs_js, dialogs_css, compute_js, compute_css, wiring_js, wiring_css, settings_js, settings_css, wiring_real_js, wiring_real_css, load_edit_js, load_edit_css, mfg_js, mfg_css, restart_js, ui_kit = (read(name) for name in SHELL_FILES)
    mfg_js = mfg_js.replace('/*ECB_RATES*/null', ecb_rates())          # (12 Dec) Manufacturing's bill of materials: the page opened from a file converts with these rates
    task_ui = downloads+'\n'+work.replace('/* shared-qr */', qr).replace('/* shared-restart */', restart_js)          # (13 Dec: restart.js, the Projects page's too)
    slots = {
        '{{UIKIT}}': ui_kit,          # (15 Dec: the one design file, right after the page's markup: it draws the page's icons before its data loads)
        '{{VIEWER}}': dialogs_js+'\n'+settings_js+'\n'+analysis+'\n'+timeline+'\n'+views+'\n'+review_image+'\n'+mfg_js+'\n'+viewer+'\n'+wiring_js+'\n'+wiring_real_js,          # (11 Dec: the guide's Electronics: schematic and electrical steps)
        '{{WORK}}': '' if assembly_only else measurements+'\n'+task_ui+'\n'+brief_js+'\n'+questions_js+'\n'+turns_js+'\n'+approvals_js+'\n'+compute_js+'\n'+load_edit_js,          # (9 Dec: the approvals queue with the owner's questions; a turn's live progress)
        '/*FONTS*/': fonts, '/*WORKBENCH*/': css+'\n'+timeline_css+'\n'+views_css+'\n'+brief_css+'\n'+approvals_css+'\n'+questions_css+'\n'+turns_css+'\n'+dialogs_css+'\n'+settings_css+'\n'+compute_css+'\n'+wiring_css+'\n'+wiring_real_css+'\n'+load_edit_css+'\n'+mfg_css,
    }
    return re.sub('|'.join(map(re.escape, slots)), lambda match: slots[match[0]], template)


def review_page(title, data, mesh, stress, fonts, *, assembly_only=False):
    # Keep the exported CAD and solver inputs byte-stable. Only the viewer consumes these swatches.
    native = {p['id']:natural_color(p, board=not data.get('project')) for p in data['parts']['parts']}
    project = data.get('project') or {}
    palette = dict(project=project.get('id', 'folding-board'), revision=project.get('revision'),
                   design=data['review'].get('design'), signature=(data.get('assembly') or {}).get('cadSignature'),
                   colors=native)
    slots = {
        '{{APPEARANCE}}': json.dumps(palette, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c'),
        '{{TITLE}}': title, '{{DATA}}': json.dumps(data, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c'),
        '{{MESH}}': mesh, '{{STRESS}}': stress,
    }
    # One pass: a document field can never be read as a slot of the shell.
    return re.sub('|'.join(map(re.escape, slots)), lambda match: slots[match[0]], shell_template(fonts, assembly_only=assembly_only))
