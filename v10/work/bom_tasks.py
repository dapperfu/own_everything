"""BOM actions from order rows, CAD manufacturing holds and unanswered measurements."""

import csv
import hashlib
import json
from pathlib import Path
import cad_history as CAD
import projects as P
from print_beds import ORDER, order_list


def assembly_actions(db,pid,rid,parts,build,latest_only=False):
    guide_url=f'/p/{pid}/?rev={rid}#ws=assembly'
    def outside(key,name):
        return ('assembly-scope-'+key,name,'Confirm this component stays loose',
                'No assembly step includes this component. Place it in a step or record why it is supplied separately.',guide_url)
    if not any(c.get('tip') and (c.get('placement',{}).get('parent') or c.get('mates')) for c in parts.values()) and not (CAD.review_folder(pid,rid)/'assembly_steps.json').is_file():
        # A standalone part has no assembly. Multiple independent native solids may be a kit of spares.
        separate=CAD.outside_assembly(db,parts)
        return ([outside(c['id'],c['name']) for c in separate] if len(separate)>1 else []),False
    folder,_=CAD.assembly_cache(pid,rid)
    def pending(reason,active=True):
        return [('cad-assembly-review','Assembly','Check assembly access and fit',reason,
                 f'/p/{pid}/?rev={rid}#ws=assembly')],active
    file=folder/'viewer.json'
    if not file.is_file():
        if not build:return pending('The assembly check for this revision is pending.')
        from guide_jobs import request
        status,result=request(pid,rid,'viewer',wait=30,latest_only=latest_only)
        if status['state']=='superseded':return pending('A newer revision is available. Open this revision’s Assembly tab to check its fit.',False)
        if result is None:return pending(status.get('error') or 'Checking the assembly fit and tool access for this revision.',status['state'] in ('queued','building'))
        file=result
    result=json.loads(file.read_bytes())
    rows=[outside(part['id'],part['name']) for part in result.get('unassignedParts',[])]
    for chapter,section in enumerate(result.get('story',{}).get('variants',{}).get('project',[]),1):
        for step,card in enumerate(section['ops'],1):
            evidence=list(dict.fromkeys(x for x in (card.get('holdCue'),card.get('accessHold')) if x))
            if not evidence:continue
            label=', '.join(parts[k]['name'] for k in card['ids'] if k in parts)
            key=f'cad-assembly-{chapter}-{step}'
            task='Check tightening and counterhold access' if card.get('toolHold') else 'Review assembly fit and access'
            rows.append((key,label or section['title'],task,' '.join(evidence),
                         f'/p/{pid}/?rev={rid}#ws=assembly&chapter={chapter}&step={step}'))
    return rows,False


def attach_pdf(db,pid,revision,kit,task,file,title):
    """Attach the exact bytes to an existing task on a saved revision. Repeating an attachment is idempotent."""
    if type(revision) is not int or revision<0 or kit not in ('mine','public'):
        raise ValueError('Specify a CAD revision and kit.')
    title=P.clean(title,100,'a document title')
    view=get(db,pid,revision,kit,check_assembly=task.startswith('cad-assembly-'))
    if view['revision']!=revision or not any(row['key']==task for row in view['items']):
        raise LookupError('This BOM task does not exist on the selected revision and kit.')
    with Path(file).open('rb') as stream:
        data=stream.read(32*1024**2+1)
    if len(data)>32*1024**2 or not data.startswith(b'%PDF-') or b'%%EOF' not in data[-1024:]:
        raise ValueError('Choose a complete PDF up to 32 MiB.')
    digest=hashlib.sha256(data).hexdigest()
    db.execute('INSERT OR IGNORE INTO review_pdf(digest,content) VALUES (?,?)',(digest,data))
    db.execute('INSERT INTO bom_document(project,revision,task,kit,digest,title) VALUES (?,?,?,?,?,?) '
               'ON CONFLICT(project,revision,kit,task,digest) DO UPDATE SET title=excluded.title',
               (pid,revision,task,kit,digest,title))
    return dict(project=pid,revision=revision,task=task,kit=kit,sha256=digest)


def pdf_for_project(db,pid,revision,kit,digest):
    row=db.execute('SELECT f.content FROM review_pdf f JOIN bom_document d ON d.digest=f.digest '
                   'WHERE d.project=? AND d.revision=? AND d.kit=? AND f.digest=? LIMIT 1',
                   (pid,revision,kit,digest)).fetchone()
    if row is None:raise LookupError('The requested review PDF is unavailable on this project revision.')
    return row[0]


def get(db, pid, revision, kit, *, check_assembly=False, requested_rear=None, latest_only=False):
    import workshop as W

    rid, doc = CAD.rev(db, pid, revision)
    actions = []
    pending_assembly = False

    def add(key, part, task, evidence, url="", *, comparison=None):
        actions.append(dict(key=key, part=part, task=task, evidence=evidence, url=url))
        if comparison:
            actions[-1]["comparison"] = comparison

    if pid == P.BOARD and not doc.get('working'):
        data = json.loads(Path(__file__).with_name('board_supply_evidence.json').read_text())
        for entry in data:
            if kit in entry['kits'] and doc.get('release') in entry.get('releases', ['8c301bbeeef8e56a']):
                add(*entry['row'], comparison=entry.get('comparison'))
    if pid == P.BOARD and doc.get('release') == '8c301bbeeef8e56a' and not doc.get('working'):
        # These findings depend on physical evidence or a changed, requalified CAD revision.
        add("wheel-loads","Wheel bearings and axles","Qualify the wheel and axle stack",
            "The 2.74 kN front and 2.91 kN rear reactions exceed the checked 6200 bearing’s 2.39 kN static rating. The proposed 3201 stack changes the hub, axle and spacer geometry.")
        add("hinge-release","Order-file mismatch","Replace both handed hinge files and verify every exported seat",
            "The order STEP has 15.0 mm countersinks. The shared drawing calls for 17.9 mm. The tested candidate uses separate left and right leaves and a matched-stack alignment specification.")
        add("quote-scope","JLCCNC estimate","Match material temper, grade and operations before comparing cost",
            "The archived quote covers 15 kinds from a previous CAD revision. The listed 5052 was O temper and the price omitted 16 pressed-in nuts. Freight and a lower subtotal do not qualify that basket.",
            "/p/folding-board/manufacturing/quote-history")
        with order_list(doc.get("release", "")).open(encoding="utf-8-sig", newline="") as f:          # (12 Dec: else the review package's; a missing list says how to make it)
            rows = [
                r
                for r in csv.DictReader(f)
                if r["Quantity"].isdigit()
                and int(r["Quantity"]) > 0
                and (kit == "public" or "public kit only" != r["Kit"])
            ]
        for label, test, task in [
            (
                "Nested metal panels",
                lambda r: r["Part"].startswith("PANEL_"),
                "Obtain firm prices for the nested panels",
            ),
            (
                "PA12 printing",
                lambda r: r["Kind"].startswith("3D print"),
                "Price the outsourced SLS or MJF parts",
            ),
            (
                "Purchased spacers",
                lambda r: (
                    r["Part"].startswith("sleeve") and "(est)" in r["Price in EUR (how known)"]
                ),
                "Confirm exact steel sizes, tolerances and delivered price",
            ),
        ]:
            group = [r for r in rows if test(r)]
            if group:
                explanation = ", ".join(r["Part"] for r in group)
                add(
                    "order-" + group[0]["Part"],
                    label,
                    task,
                    explanation
                    + " · "
                    + (
                        "PCBWay returned an engineer RFQ. Panel prices in the order list are estimates."
                        if label == "Nested metal panels"
                        else "The order list has no firm supplier price."
                    ),
                    "/p/folding-board/manufacturing/quote-history"
                    if label == "Nested metal panels"
                    else "",
                )
        exceptions = ORDER / "2 PCBWay bent parts" / "PCBWay - please confirm.txt"
        if exceptions.is_file():
            add(
                "fabrication",
                "Metal fabrication",
                "Review the drawing exceptions with the fabricator",
                "The fabrication packet lists the features requiring confirmation.",
                "/p/folding-board/manufacturing/fabrication-checks",
            )
    if pid == P.BOARD and doc.get("release") == "8c301bbeeef8e56a" and doc.get("working"):
        add("baseline-release","V9 order release","Requalify the working revision before ordering",
            "The source order files have unresolved wheel loads, handed hinge seats, assembly fits and supplier scope. A CAD edit starts a new revision. Attach matching engineering results and rebuild the order files from it.")
    if pid == P.BOARD and 'pub_carrier' in doc['parts']:
        add("baseline-release","Board assembly and procurement","Requalify the prior release findings",
            "Review the wheel and axle rating, handed hinge seats, deck attachments, assembly access and vendor scope against this revision. The prior release review contains the individual findings.",
            f"/p/{pid}/bom?rev=2&kit={kit}")
        checked_steps = set()
        for component in doc['parts'].values():
            for move in component.get('moves', []):
                variant = move.get('variant', '')
                key = (variant, move.get('section'), move.get('step'))
                if requested_rear and variant != f'{kit}-{requested_rear}':continue
                if not move.get('hold') or not variant.startswith(kit + '-') or key in checked_steps:
                    continue
                checked_steps.add(key)
                rear = variant.split('-', 1)[1]
                add(f"cad-assembly-{variant}-{key[1]}-{key[2]}", component['name'].split(' (')[0],
                    "Verify assembly fit and access", move['hold'],
                    f"/p/{pid}/?rev={rid}#ws=assembly&kit={kit}&rear={rear}&chapter={key[1]}&step={key[2]}")
        add("cad-carrier-fit","Convertible front panel","Test the physical carrier and seal",
            "Check gasket compression, retaining-ring seating and pull-out, key torque and actual gloved grip clearance. Water-test with power disconnected. Verify assembly on both the public and personal conversion panels.")
        add("cad-metal-quote","Cut and bent parts","Review shop exceptions for this revision",
            "Confirm the drawing requirements for each formed part before accepting a quote.",
            f"/p/{pid}/manufacturing/fabrication-checks?rev={rid}")
        release=doc.get('release','')
        evidence={}
        if not doc.get('working') and len(release)==16 and all(c in '0123456789abcdef' for c in release):
            file=ORDER/'reviews'/release/'review_evidence.json'
            if file.is_file():
                report=json.loads(file.read_text())
                if report.get('design')==release:evidence=report
        if evidence.get('handFindings'):
            add("cad-load-calculations","Frame calculations","Resolve the failed design checks",
                " · ".join(evidence['handFindings']))
        if kit == "public":
            if evidence.get('panelFindings'):
                add("cad-front-bends","Public front panel","Confirm bend-adjacent features with the fabricator",
                    " · ".join(evidence['panelFindings']))
            if evidence.get('harnessCrossings') or evidence.get('cableProblems'):
                add("cad-harness-routing","Public battery harness","Verify harness layering and retention",
                    f"The drawing has {evidence['harnessCrossings']} overlapping wire pairs. Verify the installed order, safe separation, strain relief and removal path on a sample. "
                    + " ".join(evidence.get('cableProblems',[])))
            add("cad-charge-system","Public charger and battery","Qualify the complete charging system before connection",
                "Verify the supplier cell limits, calibrated load profile, pack-side voltage over taper, BMS behaviour and independent pinout. Factory boost is 57.6 V. The design target at the pack is 49.8 V.")
    if pid != P.BOARD:
        rows,pending_assembly=assembly_actions(db,pid,rid,doc['parts'],check_assembly,latest_only) if rid else ([],False)
        for row in rows:add(*row)
        from print_beds import catalog, plan

        caps = W.builder_context(db, pid)
        printers = W.machines(db)
        selected = next(
            (m for m in printers if m["id"] == caps.get("selected")),
            printers[0] if len(printers) == 1 else None,
        )
        # (14 Dec) when the beds are planned on that workshop printer (project/<pid>.enabled: a printer's page opened; off with 3D printing's switch),
        # as before the switch: printingEnabled is the switch itself now
        if W.config(db, "project/" + pid, {})[1].get("enabled") and selected:
            _, items = catalog(db, pid, revision, kit)
            rows, _ = plan(db, items, {"parts": {k: {"selected": False} for k in items}}, selected)
            for row in rows:
                if row["reason"] in ("Filament unavailable", "Exceeds build volume"):
                    add(
                        "route-" + row["id"],
                        row["name"],
                        "Choose an external process or another printer",
                        row["reason"]
                        + " on "
                        + selected["name"]
                        + ". Specified material: "
                        + row["specified"],
                    )
    from manufacturers import fabrication_policy, policy_issues, parts as manufacturing_parts
    policy=fabrication_policy(db,pid)
    check_bores=pid!=P.BOARD and any(any(f.get('diameterTolerance') for f in p.get('features',[])[:p.get('tip',0)])
                                        for p in doc['parts'].values())
    if not policy['milling'] or not policy['finishBores'] or check_bores:
        for part in manufacturing_parts(db,pid,rid,kit,'frame')[1]:
            issues=policy_issues(policy,part['process'],part.get('finishedBores',[]))
            if issues:add('cad-fabrication-'+part['id'],part['name'],'Revise the manufacturing route',' '.join(issues))
            if part.get('topologyIssues'):
                add('cad-bore-'+part['id'],part['name'],'Restore the specified closed bore',
                    ' '.join(part['topologyIssues']),f"/p/{pid}/history?rev={rid}&part={part['id']}")
    from manufacturers import route, coverage, directory, location, buyer_eligibility, buyer_receipts
    vendors = {v['id']: v for v in directory()}
    destination = location(db,pid)[1]
    receipts = buyer_receipts(db,pid,destination)
    buyer_holds = {}
    method_choice = None
    import project_rules
    references = project_rules.references(doc["parts"]) if pid != P.BOARD else set()
    for key, p in doc["parts"].items():
        if key in references:continue          # (10 Dec) a reference object is never made or bought: no route, shop or purchase task
        spec=p.get("manufacturing") or {}
        if pid!=P.BOARD:
            process=spec.get("process","").lower()
            purchase=spec.get("purchase") or {}
            if route(process)=='laser':
                open_bores=[f['id'] for f in p.get('features',[])[:p.get('tip',0)]
                            if f.get('diameterTolerance',{}).get('operation') in ('ream','drill','bore','grind')
                            and 'pilotDiameter' not in f['diameterTolerance']]
                if open_bores:
                    add('cad-pilot-'+key,p['name'],'Set the pre-cut bore size',
                        'The laser DXF needs an agreed pilot diameter before finishing: '+', '.join(open_bores)+'.',
                        f'/p/{pid}/history?rev={rid}&part={key}')
                elif p.get('tip') and p.get('features'):
                    active=p['features'][:p['tip']]
                    resolved=CAD.resolve(doc['parts'],[key])[key]['features']
                    if CAD.laser_cuts(resolved,active) is None:
                        add('cad-laser-blank-'+key,p['name'],'Define the laser-cut profile',
                            'The active features need a separate cutting and finishing plan. The part drawing has no laser DXF.',
                            f'/p/{pid}/history?rev={rid}&part={key}')
            if not process and not purchase:
                add("cad-process-"+key,p["name"],"Choose how to make or buy this part","Record the fabrication process or the purchased part number.")
            if process in ("buy","purchased","catalog") and not purchase:
                add("cad-purchase-"+key,p["name"],"Identify the purchasable part","Record the manufacturer, exact part number and catalog page on the CAD component.")
            if purchase:
                from purchase_documents import purchase_requirements,model_features
                for source,issue in purchase_requirements(pid,purchase,lambda:model_features(db,doc,key)[0]):
                    task={'catalog':'cad-source-','drawing':'cad-drawing-source-','cad':'cad-model-source-'}[source]+key
                    label={'catalog':'catalog dimensions','cad':'supplier CAD model','drawing':'supplier drawing'}[source]
                    add(task,p['name'],'Check the '+label,issue,purchase[source])
            if route(process) and not spec.get("supplier"):
                if method_choice is None:          # (11 Dec 22:10) the method's supplier from Manufacturing (agent's, ranked or the owner's) makes it
                    from manufacturers import choices as method_choices
                    try:method_choice=method_choices(db,pid,rid,kit,'frame')['methods']
                    except (ValueError,LookupError):method_choice={}
                if not (method_choice.get(route(process)) or {}).get("provider"):
                    add("cad-route-"+key,p["name"],"Select a manufacturer","Compare shops for the specified process, material and delivery destination.")
            if route(process) and spec.get("supplier"):
                vendor=vendors.get(spec["supplier"])
                dest=destination
                if not vendor or not any(cap["process"]==route(process) for cap in vendor["capabilities"]) or not dest["country"] or coverage(vendor,dest) in ("","Set subdivision","Set destination"):
                    add("cad-route-"+key,p["name"],"Verify the manufacturing route","Check the selected shop’s process and delivery coverage against the project destination.")
        vendor = vendors.get(spec.get('supplier'))
        if vendor and route(spec.get('process','')):
            buyer = buyer_eligibility(vendor,destination,receipts)
            if buyer['status'] != 'eligible':
                buyer_holds.setdefault(vendor['id'],[vendor,buyer,[]])[2].append(p['name'].split(' (')[0])
        hold = (p.get("manufacturing") or {}).get("hold")
        if hold:
            add("hold-" + key, p["name"].split(" (")[0], "Resolve the fabrication hold", hold)
    for vendor, buyer, names in buyer_holds.values():
        actions_by_status = {
            'needs-buyer': 'Set the project buyer or select another shop',
            'ineligible': 'Select a shop that accepts this buyer',
            'unverified': 'Verify the shop accepts the project buyer',
        }
        add('cad-buyer-'+vendor['id'],vendor['name'],actions_by_status[buyer['status']],
            buyer['label']+'. '+', '.join(names)+'.',buyer['url'] or '')
    if pid != P.BOARD:
        # Shop links and suppliers against the delivery country: marketplaces, shops that do not deliver there or do
        # not sell to this buyer, and terms to read before ordering (minimum order, made to order, import charges).
        from manufacturers import sourcing_actions
        for row in sourcing_actions(doc["parts"], destination):
            add(*row)
    for r in db.execute(
        "SELECT id,title,unit FROM question WHERE project=? AND value IS NULL", (pid,)
    ):
        if pid == P.BOARD and kit == "public" and "controller mounting" in r["title"].lower():
            continue
        controller = pid == P.BOARD and "controller mounting" in r["title"].lower()
        evidence = (
            "Measured case: 57.50 × 45.75 × 19 mm. The inspection sheet proposes 28 mm between two lid screws. Compare the actual controller with the 1:1 overlay."
            if controller
            else r["unit"] or "Measurement requested"
        )
        add(
            "measurement-" + r["id"],
            r["title"],
            "Provide measurement",
            evidence,
            "/p/folding-board/manufacturing/controller-inspection.pdf" if controller else "",
        )

    from project_checks import clearance_tasks,motion_tasks,adjustment_tasks
    if pid!=P.BOARD:
        # Older snapshots lack the rebuild receipt. Revalidate their real anchors
        # on explicit review and reuse it on subsequent BOM visits.
        old=[k for k,p in doc['parts'].items() if p.get('loads') and 'loadAnchorIssues' not in p]
        legacy={}
        if old:
            from project_analysis_cache import preview_path,load_receipt
            audit=preview_path(pid,rid,load_receipt(pid,rid)).with_name('load-anchors.json')
            if audit.is_file():legacy=json.loads(audit.read_bytes())
            elif check_assembly:
                import subprocess
                runner=Path(__file__).with_name('project_analysis.py')
                check=subprocess.run([CAD.cad_python(),str(runner),pid,'anchors',str(rid)],capture_output=True,timeout=140)
                if check.returncode==0:legacy=json.loads(check.stdout)
        for k,part in doc['parts'].items():
            issues=part.get('loadAnchorIssues',legacy.get(k))
            if issues or (issues is None and part.get('loads')):
                missing=', '.join(dict.fromkeys(issues or []))
                add('cad-load-'+k,part['name'],'Verify the load application',
                    'No CAD surface at the selected anchor for '+missing+'.' if missing else 'Run the load-anchor check for this saved revision.')
        for key,name,task,evidence,replay in adjustment_tasks(db,pid,rid,doc):
            add(key,name,task,evidence)
            if replay:actions[-1]['recheck']=replay
        for key,name,task,evidence,replay in motion_tasks(db,pid,rid,doc['parts'],include_request=True):
            add(key,name,task,evidence)
            if replay:actions[-1]['recheck']=replay
    if pid!=P.BOARD or doc.get('working'):
        from shop_note_review import stale_notes,explanation
        for key,numbers in stale_notes(db,pid,rid,doc['parts']).items():
            add('cad-drawing-notes-'+key,doc['parts'][key]['name'],'Recheck dimensional drawing notes',
                explanation(numbers),f'/p/{pid}/history/drawing.pdf?rev={rid}&part={key}')

    for requirement in clearance_tasks(db,pid,rid,doc['parts']):
        add(*requirement)

    from installed_fit import read as read_fit,outdated as fit_outdated
    installed=read_fit(pid,rid) if rid and pid!=P.BOARD else None
    if not installed and rid and pid!=P.BOARD and fit_outdated(pid,rid):          # (measured before by other code or another CAD engine only: never silently clear)
        add('cad-installed-rerun','Full assembly','Verify installed solid fits','Check installed solid fits')
    if installed:
        if installed['status']=='unavailable':
            add('cad-installed-unavailable','Full assembly','Verify installed solid fits',installed['reason'])
        for conflict in installed['overlaps']:
            pair=conflict['parts']
            worst=max(conflict['positions'],key=lambda item:item['volumeMm3'])
            digest=hashlib.sha256(CAD.encode(pair)).hexdigest()[:16]
            add('installed-overlap-'+digest,' / '.join(doc['parts'][k]['name'] for k in pair),
                'Review solid interference',f"{worst['volumeMm3']:.6g} mm³ of shared material across {len(conflict['positions'])} position(s). Verify an intended interference fit or revise the parts.",conflict['viewerUrl'])
    from cut_stock import group_cuts, group_sheets
    linear_stock=group_cuts(doc['parts'])
    for group in linear_stock:
        if group['issues']:
            code=hashlib.sha256(CAD.encode([group['url'],group['sku']])).hexdigest()[:16]
            add('cad-linear-stock-'+code,group['sku'],'Resolve retail stock cut lengths',' '.join(group['issues']))
    sheet_stock=group_sheets(doc['parts'])
    for group in sheet_stock:
        if group['issues']:
            code=hashlib.sha256(CAD.encode([group['url'],group['sku'],'sheet'])).hexdigest()[:16]
            add('cad-sheet-stock-'+code,group['sku'],'Resolve the sheet cutting plan',' '.join(group['issues']))

    for a in actions:
        # A changed requirement or evidence automatically reopens the item.
        a["quote"] = a["key"].startswith("order-") or a["key"] in (
            "spring",
            "fuse-holder",
            "hinge-stack",
        )
        key = "evidence/" + pid + "/" + str(rid) + "/" + hashlib.sha256(CAD.encode(a)).hexdigest()
        a["automatic"] = a["key"] in ("deck-clip","carriage-bush","spring-assist","wheel-loads","hinge-release","quote-scope","baseline-release") or a["key"].startswith(("cad-","hold-"))
        v, note = W.config(db, key, "")
        if a["automatic"]:note=""
        a.update(
            record=key,
            version=v,
            resolution=note.get("note", "") if isinstance(note, dict) else note,
            price=note.get("price") if isinstance(note, dict) else None,
        )
    documents={}
    for task,digest,title in db.execute('SELECT task,digest,title FROM bom_document WHERE project=? AND revision=? AND kit=? ORDER BY title,digest',(pid,rid,kit)):
        documents.setdefault(task,[]).append(dict(title=title,url=f'/p/{pid}/manufacturing/review.pdf?rev={rid}&kit={kit}&id={digest}'))
    from urllib.parse import urlencode
    for task,digest,title in db.execute('SELECT task,digest,title FROM bom_assembly_review WHERE project=? AND revision=? AND kit=?',(pid,rid,kit)):
        query=urlencode(dict(rev=rid,kit=kit,task=task,id=digest))
        documents.setdefault(task,[]).insert(0,dict(title=title,url=f'/p/{pid}/manufacturing/assembly-review?{query}#ws=assembly&kit={kit}'))
    for action in actions:
        action['documents']=documents.get(action['key'],[])
    return dict(
        revision=rid, assemblyPending=pending_assembly,linearStock=linear_stock,sheetStock=sheet_stock,installedFit=installed,
        items=sorted(actions, key=lambda a: (bool(a["resolution"]),not a["key"].startswith(("cad-assembly-","cad-clearance-","installed-overlap-","hold-")) and a["key"] not in ("deck-clip","carriage-bush","spring-assist","wheel-loads","hinge-release","baseline-release"))),
        components=[
            dict(
                id=k,
                name=p["name"].split(" (")[0],
                material=(p.get("manufacturing") or {}).get("material") or p.get("material") or "",
                purchase=(p.get("manufacturing") or {}).get("purchase",{}),
                orderSource=(p.get("manufacturing") or {}).get("orderSource"),
                instanceOf=p.get("instanceOf"),
                process=(p.get("manufacturing") or {}).get("process") or p.get("policy", ""),
            )
            for k, p in doc["parts"].items()
            if k not in references          # (10 Dec) the BOM: made and bought parts only, never a reference object
        ]
        if pid != P.BOARD
        else [],
    )
