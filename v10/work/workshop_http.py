"""HTTP surface for the workshop. The project router checks device and CSRF scope."""

import hmac
import io
import json
import zipfile
from pathlib import Path
from urllib.parse import parse_qs
import bom_tasks
import projects as P
import workshop as W
import print_devices as dev


def page(h, token, pid, view, board_token=""):
    from project_http import ASSETS, PAGE_HEADERS

    html = (
        (ASSETS / "workshop.html")
        .read_text()
        .replace("{{TOKEN}}", token)
        .replace("{{BOARD_TOKEN}}", board_token)
        .replace("{{PROJECT}}", pid)
        .replace("{{VIEW}}", view)
    )
    import example_edition as E          # (12 Dec) the example's kits and first rear plates: one kit, no kit field (the public example)
    ed = E.load() if pid == P.BOARD else None
    html = html.replace("{{KITS}}", ",".join(ed["kits"]) if ed else "").replace("{{REAR}}", ed["rear"] if ed else "")
    return h._send(200, html, "text/html", PAGE_HEADERS)


def settings(h, url, secret):
    from project_http import scoped_token, body

    if not h._device():
        return h._notpaired()
    token = scoped_token(secret, "workshop")
    post = h.command == "POST"
    if post and (
        not h.headers.get("Origin")
        or not hmac.compare_digest(token, h.headers.get("X-Project-Token", ""))
    ):
        return h._send(403, {"error": "Refresh Workshop settings."})
    action = url.path.removeprefix("/workshop").strip("/")
    if not post and not action:
        return page(h, token, "", "settings", secret)
    if not post and action == "token":
        # (11 Dec) the workshop settings open in a dialog over the project page: it reads the token this page would carry (paired devices only)
        return h._send(200, {"token": token})
    with P.database() as db:
        W.schema(db)
        if not post and action == "status":          # (13 Dec) a printer's connection and what it does, read now: Manufacturing's dots, the printer page
            return h._send(200, W.status(db, parse_qs(url.query).get("id", [""])[0]))
        if not post and action == "state":
            import slicers

            # (12 Dec) the local slicer's setup as the page shows it (its state file only: no Docker call when Settings opens), through the
            # slicer registry's adapter (slicers.py, D11: Cura's workshop_cura.py today)
            local = slicers.adapter().status() if not h._lan() else None
            return h._send(200, dict(W.workshop_state(db), local=local, localOwner=not h._lan()))
        if post and action in ("local-enable", "local-consent", "local-disable", "local-check"):
            if h._lan():
                return h._send(403, {"error": "Set up the slicer on the workshop computer itself."})
            import slicers

            return h._send(202, slicers.adapter().request(action.split("-")[1]))
        if post and action == "import-printer-profile":          # (11 Dec) a printer's slicer profile (.3mf from Cura, Creality Print or OrcaSlicer)
            n = int(h.headers.get("Content-Length") or 0)
            if not 0 < n <= 64 * 1024**2:
                raise ValueError("Choose a slicer project (.3mf) under 64 MB.")
            query = parse_qs(url.query)
            version = query.get("version", [""])[0]
            if not version.isdigit():
                raise ValueError("Reload these settings.")
            return h._send(200, W.import_printer_profile(db, query.get("id", [""])[0], int(version), h.rfile.read(n)))
        if post and action == "import-profile":
            n = int(h.headers.get("Content-Length") or 0)
            if not 0 < n <= 32 * 1024**2:
                raise ValueError("Choose a Cura 3MF under 32 MB.")
            query = parse_qs(url.query)
            name = P.clean(query.get("name", [""])[0], 80, "a profile name")
            nozzle = W.scalar(float(query.get("nozzle", [".4"])[0]), 0.1, 2.4, "nozzle")
            data = h.rfile.read(n)
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    entries = archive.infolist()
                    if len(entries) > 1500 or sum(e.file_size for e in entries) > 256 * 1024**2:
                        raise ValueError("Export a smaller Cura profile project.")
                    if any(
                        Path(e.filename).is_absolute() or ".." in Path(e.filename).parts
                        for e in entries
                    ):
                        raise ValueError("Invalid archive paths in the Cura project.")
                    if not any("Cura" in Path(e.filename).parts for e in entries):
                        raise ValueError(
                            "Choose a project exported from Cura with its printer profile."
                        )
            except zipfile.BadZipFile as exc:
                raise ValueError("Choose a valid Cura project saved as 3MF.") from exc
            # (12 Dec) Cura's whole stack folded in first (cura_profile.fold): the API alone loses the quality and material containers
            pid = W.engine_profile(W.enabled_engine(db), data, "profile", name, nozzle)
            return h._send(201, {"id": pid})
        if post:
            d = body(h)
            result = W.setup(db, action, d)
            if action == "engine" and not d.get("enabled") and not h._lan():
                import slicers

                slicer = slicers.adapter()
                if slicer.state()["phase"] in ("on", "starting"):
                    slicer.request("disable")
            return h._send(200, result)
    raise LookupError("Unknown workshop route.")


def project(h, db, pid, action, query, token, full):
    from project_http import body

    W.schema(db)
    post = h.command == "POST"
    sub = action.partition("/")[2]
    if not post and not sub and action == "bom":
        return page(h, token, pid, "bom")
    if post and not h.headers.get("Origin"):
        return h._send(403, {"error": "Open this project in the dashboard."})
    if sub in ("bom-data", "bom-model", "bom.xlsx"):          # (12 Dec) Manufacturing's bill of materials and its workbook (bom_data.py)
        import bom_data
        bom_kit = query.get("kit", ["mine"])[0]
        if pid == P.BOARD:
            W.CAD.import_board(db)
            db.commit()
        if sub == "bom-data" and not post:
            return h._send(200, bom_data.data(db, pid, query.get("rev", [None])[0], bom_kit, query.get("rear", ["frame"])[0]))
        if sub == "bom-model" and post:          # (the rows the page shows: up to 4 MB; body() takes 100 kB)
            n = int(h.headers.get("Content-Length") or 0)
            if not 0 < n <= 4 * 1024 * 1024:
                raise ValueError("Invalid request size.")
            return h._send(200, bom_data.save_model(db, pid, bom_kit, json.loads(h.rfile.read(n))))
        if sub == "bom.xlsx" and not post:
            data, name = bom_data.workbook(db, pid, bom_kit)
            ascii_name = name.encode("ascii", "replace").decode().replace("?", "-").replace('"', "")
            from urllib.parse import quote
            return h._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           {"Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}", "X-Content-Type-Options": "nosniff"})
        raise LookupError("Unknown BOM route.")
    d = body(h) if post else {}
    rev = query.get("rev", [None])[0]
    kit = query.get("kit", ["mine"])[0]
    if kit not in ("mine", "public"):
        raise ValueError("Choose a kit.")
    if action == "manufacturing" and not post:
        target = f"/p/{pid}/"
        if pid == P.BOARD:
            target = "/"
            if rev is not None:
                W.CAD.import_board(db)
                db.commit()
                rid, _ = W.CAD.rev(db, pid, rev)
                published = db.execute(
                    "SELECT max(id) FROM cad_revision WHERE project=? AND actor='CAD exporter'", (pid,)
                ).fetchone()[0]
                if rid != published:
                    target = f"/p/{pid}/history/guide?rev={rid}"
        elif rev is not None:
            rid, _ = W.CAD.rev(db, pid, rev)
            target += f"?rev={rid}"
        fragment = "#ws=manufacturing" + ("&kit=" + kit if pid == P.BOARD else "")
        return h._send(302, b"", "text/plain", {"Location": target + fragment})
    if pid == P.BOARD and sub == "fabrication-checks" and not post:
        _,doc=W.CAD.rev(db,pid,rev)
        folder=W.beds.ORDER
        release=doc.get('release','')
        if len(release)==16 and all(c in '0123456789abcdef' for c in release):
            candidate=folder/'reviews'/release
            if (candidate/'ENGINEERING_REVIEW.txt').is_file():folder=candidate
        return h._send(200,(folder/'2 PCBWay bent parts'/'PCBWay - please confirm.txt').read_text(),'text/plain')
    if sub == "assembly-review" and not post:
        if rev is None:raise ValueError("Choose the CAD revision for this review.")
        from assembly_review import render
        rid,_=W.CAD.rev(db,pid,rev)
        result=render(db,pid,rid,kit,query.get("task",[""])[0],query.get("id",[""])[0])
        return h._send(200,result,"text/html",{
            "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
            "Content-Security-Policy":"sandbox allow-scripts allow-downloads; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src data: blob:; form-action 'none'; base-uri 'none'"},cache='private, no-store')
    if sub == "review.pdf" and not post:
        if rev is None:raise ValueError("Choose the CAD revision for this review.")
        rid,_=W.CAD.rev(db,pid,rev)
        digest=query.get("id",[""])[0]
        if len(digest)!=64 or any(c not in "0123456789abcdef" for c in digest):
            raise ValueError("Invalid review document.")
        data=bom_tasks.pdf_for_project(db,pid,rid,kit,digest)
        return h._send(200,data,"application/pdf",{"Content-Disposition":f'attachment; filename="engineering-review-{digest[:12]}.pdf"',"X-Content-Type-Options":"nosniff"})
    if sub == "quote-register.csv" and not post:
        design = query.get("design", [""])[0]
        # (9 Dec) a project's numbered revision too (r12): approvals.py files a quote under the revision its files came from
        if not (len(design) in (16, 64) and all(c in "0123456789abcdef" for c in design)) and not (design[:1] == "r" and design[1:].isdigit() and len(design) <= 10):
            raise ValueError("Choose a quoted CAD revision.")
        file = Path(__file__).with_name("quote_registers") / pid / (design + ".csv")
        if not file.is_file():
            raise LookupError("No supplier register for this project and CAD revision.")
        return h._send(200, file.read_bytes(), "text/csv; charset=utf-8",
                       {"Content-Disposition": f'attachment; filename="supplier-prices-{design}.csv"'})
    if pid == P.BOARD and not post:
        if sub == "quote-history":
            return h._send(
                200, (W.beds.ORDER / "quotes_5dec" / "summary.txt").read_text(), "text/plain"
            )
        if sub == "controller-inspection.pdf":
            file = Path(__file__).resolve().parents[1] / "parts/HD75/mounting-inspection.pdf"
            return h._send(
                200,
                file.read_bytes(),
                "application/pdf",
                {"Content-Disposition": 'inline; filename="HD75-mounting-inspection.pdf"'},
            )
    if sub=="recheck-motion" and post:
        import project_checks, common
        revision=d.get('revision')
        if type(revision) is not int or revision<1 or (rev is not None and str(revision)!=rev):
            raise ValueError("Select the saved BOM revision to check.")
        job_dir=Path(common.JOBS_DIR) if pid==P.BOARD else P.ROOT/'workspaces'/pid/'work'/'jobs'
        job=common.job_create('Recheck saved service travel',kind='check',tags=dict(workspace='assembly'),revision=revision,directory=job_dir)
        try:
            result=project_checks.rerun_motion(pid,revision,d.get('task'))
        except Exception as error:
            common.job_end(job['id'],'failed',str(error),directory=job_dir)
            raise
        summary=(f"{len(result['stations'])} station paths" if result.get('kind')=='adjustment-travel'
                 else f"{result['distanceMm']:.3g} mm stroke")
        common.job_update(job['id'],directory=job_dir,state='done',revision=revision,
                          result=summary+' · '+result['status'],
                          tags=dict(parts=result['parts']),geometryCheck=result)
        return h._send(200,result)
    if sub in ("tasks","assembly-tasks","resolve"):
        if pid == P.BOARD:
            W.CAD.import_board(db)
            db.commit()
        rear = query.get("rear", ["frame"])[0]
        if rear not in ("plain", "frame"):
            raise ValueError("Choose a rear-plate variant.")
        tasks = bom_tasks.get(db, pid, rev, kit, check_assembly=sub=="assembly-tasks" and not post, requested_rear=rear,
                            latest_only=query.get("follow")==["latest"])
        if sub == "resolve" and post:
            item = next((x for x in tasks["items"] if x["record"] == d.get("record")), None)
            if not item:
                raise ValueError("This BOM task has changed.")
            if item.get("automatic"):
                raise ValueError("Update the verified project record or CAD revision to clear this item.")
            if item["key"].startswith("measurement-"):
                raise ValueError("Enter the measured value in Measurements.")
            note = d.get("evidence", "")
            result = ""
            if note:
                result = {"note": P.clean(note, 700, "the source and result")}
                if item["quote"]:
                    price = d.get("price")
                    if (
                        not isinstance(price, dict)
                        or price.get("currency") not in ("EUR", "USD", "GBP")
                        or price.get("terms")
                        not in ("Delivered incl. tax", "Delivered excl. tax", "Parts only")
                    ):
                        raise ValueError("Enter the confirmed amount, currency and delivery terms.")
                    result["price"] = {
                        "amount": W.scalar(price.get("amount"), 0, 10000000, "quoted amount"),
                        "currency": price["currency"],
                        "terms": price["terms"],
                    }
            W.save(db, item["record"], d.get("version"), result)
            tasks = bom_tasks.get(db, pid, rev, kit)
        tasks["name"] = P.project(db, pid)["name"]
        return h._send(200, tasks)
    if sub in ("poll", "gcode"):
        jid = d.get("id") if post else query.get("id", [""])[0]
        if sub == "poll" and post:
            return h._send(200, W.poll(db, pid, jid))
        if sub == "gcode" and not post:
            r = W.jobrow(db, pid, jid)
            if r["state"] not in ("ready", "sent", "sending", "check printer"):
                raise ValueError("Slice this bed first.")
            return h._send(
                200,
                W.gfile(jid).read_bytes(),
                "application/octet-stream",
                {
                    "Content-Disposition": 'attachment; filename="bed-%d-r%d.gcode"'
                    % (r["bed"] + 1, r["revision"])
                },
            )
        raise LookupError("Unknown action.")
    if sub == "guide" and post:
        import supplier_guides
        supplier_guides.ensure(d.get("provider"),d.get("source"))
        return h._send(200,{"archived":True})
    if sub == "guide" and not post:
        import supplier_guides
        ref,original,txt=supplier_guides.files(query.get("provider",[""])[0],query.get("source",[""])[0])
        if query.get("original") == ["1"]:
            if not original.is_file():
                raise LookupError("The reviewed original is missing. Save the guide again from Manufacturing.")
            headers = {"Content-Disposition": 'attachment; filename="guide' + original.suffix + '"',
                       "X-Content-Type-Options": "nosniff"}
            mime = "application/pdf" if original.suffix == ".pdf" else "application/octet-stream"
            return h._send(200,original.read_bytes(),mime,headers)
        if not txt.is_file():
            raise LookupError("This guide is available from the source website.")
        return h._send(200,txt.read_bytes(),"text/plain; charset=utf-8",{"X-Content-Type-Options":"nosniff"})
    if sub == "progress":          # (11 Dec) each component's real-life progress, one record per component (component_progress.py documents it)
        import component_progress
        return h._send(200, component_progress.http(db, pid, d if post else None))
    if sub in ("suppliers","destination","supplier-quote","fabrication-policy","supplier-choice","supplier-own","methods","choices","sourcing-aims"):
        import manufacturers as suppliers
        if sub=="choices" and not post:          # (11 Dec 22:10) the supplier of each method (agent's, ranked or the owner's): the BOM and the order list read it
            if pid==P.BOARD:
                W.CAD.import_board(db);db.commit()
            return h._send(200,suppliers.choices(db,pid,rev,kit,query.get("rear",["frame"])[0]))
        if sub=="sourcing-aims":          # (11 Dec 22:10) the project's sourcing aims (supplier_catalog.py)
            import supplier_catalog
            return h._send(200,supplier_catalog.save_aims(db,pid,d) if post else supplier_catalog.aims(db,pid))
        if post and sub=="fabrication-policy":return h._send(200,suppliers.save_policy(db,pid,d))
        if post and sub=="supplier-choice":return h._send(200,suppliers.save_choice(db,pid,d))          # (11 Dec) the supplier picked for a method
        if post and sub=="supplier-own":return h._send(200,suppliers.save_own(db,pid,d))          # (11 Dec) a supplier the owner adds or removes
        if sub=="methods":return h._send(200,suppliers.save_method(db,pid,d) if post else suppliers.methods(db,pid))          # (11 Dec) the methods, the project's own too
        if not post and sub=="suppliers" or post and sub=="supplier-quote":
            if pid==P.BOARD:
                W.CAD.import_board(db)
                db.commit()
            process=query.get("process",["laser"])[0]
            rear=query.get("rear",["frame"])[0]
            component=query.get("component",[""])[0]
            state=suppliers.stores(db,pid,rev,kit,rear,process,component)
            if component:
                qty=int(query.get("qty",["1"])[0])
                currency=query.get("currency",["EUR"])[0]
                suppliers.quote_data(db,pid,state,kit,rear,component,qty,currency,d if post else None)
                if post:          # (11 Dec) a recorded quote moves a needed component to quoted (component_progress.py)
                    import component_progress
                    component_progress.quoted(db,pid,component,next((s['name'] for s in state['providers'] if s['id']==d.get('provider')),''))
            elif post:
                raise ValueError("Select the quoted component.")
            return h._send(200,state)
        if post and sub=="destination":
            dest=suppliers.save_destination(db,pid,d)
            return h._send(200,dest)
        if not post and sub=="destination":
            # (10 Dec, layout) the project's delivery destination with the catalog shops that deliver there: the BOM shows both
            version,dest=suppliers.location(db,pid)
            shops=suppliers.catalog_choices(dest)
            return h._send(200,dict(destination=dest,version=version,countries=sorted(suppliers.COUNTRIES),
                                    catalogs=shops['shops']+[dict(row,offers=[],flags=[dict(code='unreadable',level='warn',text=row['reason'])]) for row in shops['unreadable']]))
        raise LookupError("Unknown sourcing action.")
    release = None
    if not post and sub == "state" and rev is None and pid == P.BOARD and "design" in query:
        release = {"design": query["design"][0], "signature": query.get("signature", [""])[0]}
    if sub == "planning-profile" and post:
        import planning_printer
        planning_printer.save(db,pid,d)
        return h._send(200, {"ok":True})
    if not post and sub=="bed.zip" and rev is not None:
        previous=W.exported_bed(db,pid,rev,kit,query.get("stamp",[""])[0])
        if previous:
            _,items=W.beds.catalog(db,pid,rev,kit)
            return bed_download(h,db,items,previous)
    state, items, machine = W.prepare(db, pid, rev, kit, release=release)
    if release is not None:
        state["release"] = release
    state["manage"] = bool(full)
    state["name"] = P.project(db, pid)["name"]
    if sub in ("bed.stl","bed.zip") and not post:
        bed = next((x for x in state["beds"] if x["stamp"] == query.get("stamp", [""])[0]), None)
        if not bed:raise LookupError("This bed plan changed.")
        if sub=="bed.stl":
            return h._send(200,W.beds.stl(db,items,bed),"application/octet-stream")
        W.archive_bed(db,pid,state,machine,bed)
        db.commit()
        return bed_download(h,db,items,W.exported_bed(db,pid,state["revision"],kit,bed["stamp"]))
    if sub == "state" and not post:
        return h._send(200, state)
    if sub in ("preferences", "part", "settings", "print", "place") and post:          # (14 Dec: the components' Print, the slicing settings; 15 Dec: places on a bed)
        W.change(db, pid, sub, d, state, items)
        db.commit()          # (14 Dec: saved before the answer: the page reads it back at once; a reply sent before the commit let it read the old plan and build its next change on it)
        return h._send(200, {"ok": True})
    if sub == "slice" and post:
        return h._send(202, W.slice_bed(db, pid, d, state, items, machine))
    if sub == "printer" and post:
        if not full:
            return h._send(403, {"error": "Use a paired workshop device to control the printer."})
        result = W.printer_action(db, pid, d, state)
        import component_progress          # (11 Dec) a job sent: its bed's parts printing; the printer reporting it complete: printed
        component_progress.printer_hook(db, pid, d, state, result)
        return h._send(200, result)
    raise LookupError("Unknown manufacturing route.")


def bed_download(h,db,items,setup):
    with io.BytesIO() as data:
        with zipfile.ZipFile(data,"w",zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("bed.stl",W.beds.stl(db,items,setup))
            bundle.writestr("setup.json",json.dumps(setup,indent=2,ensure_ascii=False)+"\n")
        return h._send(200,data.getvalue(),"application/zip",{
            "Content-Disposition":f'attachment; filename="bed-{setup["index"]}-r{setup["revision"]}.zip"'})
