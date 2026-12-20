#!/usr/bin/env python3
"""A mock of the slicer's API (makermate/curaengine-slicer-api) for the checks (13 Dec): it answers what the workshop asks the local slicer
(workshop.py slice_bed, poll and ensure_profile, print_devices.profile_check), on 127.0.0.1 only, so the printer page's Send to print can be
tested end to end with no Docker: slice, check the G-code (validate_gcode), upload to a mock printer (mock_moonraker.py), start.
  python3 v10/study/mock_cura.py [--port 0]
It prints 'listening <port>' once it answers. Its G-code is a square per layer around the bed's parts (read from the STL it is sent), at the
layer height the slice asked for, with CuraEngine's placeholder header (the workshop fills it in, as Cura's front end does); a job is 'running'
at its first status read, then 'completed'.

Profiles, as the real API keeps them: POST /profiles/from-3mf stores what the API reads of a folded project (its quality_changes, then its
definition_changes, then the nozzle size: the API's own order, over the definitions' defaults), typed as the API types them, and answers 201,
or 409 for an id it has. GET /profiles/{id} gives its metadata (the build size from its values), /download a zip of machine.def.json and
extruder.def.json with each value as default_value, DELETE removes it. An id it never stored answers {id} (a profile set by hand, as the printer
page's check sets), except a made one ('oe-...'), which answers 404 as the real API does.
POST /mock/corrupt {key, value} changes that value in the next profile stored; {gcodeTemp: n} heats the next file's nozzle to n at its start.
A slice with a stored profile prints at the profile's layer height; its start G-code filled from its values, CuraEngine's heating before it
when its prepend settings are on; at the second layer the print temperature when it differs from the first layer's, and the bed's; F1800 on
each layer's first extrusion."""
import argparse
import configparser
import io
import json
import math
import re
import secrets
import struct
import sys
import threading
import time
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit


def parts(body, boundary):
    """the multipart form's fields and its file, by name"""
    out = {}
    for piece in body.split(b'--' + boundary):
        head, _, data = piece.partition(b'\r\n\r\n')
        m = re.search(rb'name="([^"]+)"', head)
        if m:
            out[m.group(1).decode()] = data[:-2] if data.endswith(b'\r\n') else data
    return out


def box(stl):
    """the extruded box of a binary STL: (x0, y0, x1, y1, z1)"""
    n = struct.unpack_from('<I', stl, 80)[0]
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    for i in range(n):
        v = struct.unpack_from('<9f', stl, 84 + 50 * i + 12)
        for j in range(9):
            lo[j % 3], hi[j % 3] = min(lo[j % 3], v[j]), max(hi[j % 3], v[j])
    return lo[0], lo[1], hi[0], hi[1], hi[2]


def typed(value):
    """a value as the API types it (services/cura.py convert_value_to_type): True/False, a whole number, a number, else the text"""
    if isinstance(value, (bool, int, float)):
        return value
    text = str(value).strip()
    if text.lower() in ('true', 'false'):
        return text.lower() == 'true'
    try:
        return int(text) if '.' not in text else float(text)
    except ValueError:
        try:
            return float(text)
        except ValueError:
            return str(value)


def defaults(node, out):
    """every default_value in a definition, by its setting's name"""
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, dict) and 'default_value' in v:
                out.setdefault(k, typed(v['default_value']))
            if isinstance(v, (dict, list)):
                defaults(v, out)
    elif isinstance(node, list):
        for v in node:
            defaults(v, out)
    return out


def stored(data, nozzle):
    """what the API keeps of a Cura project: the definitions' defaults, the printer's then the extruder's quality_changes, the definition_changes,
    the nozzle size last"""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        values = {}
        for n in sorted(names, key=lambda n: 'extruder' in n):
            if n.startswith('Cura/') and n.endswith('.def.json'):
                defaults(json.loads(z.read(n)), values)
        layers = {'qc': [], 'qce': [], 'dc': []}
        for n in sorted(names):
            if not (n.startswith('Cura/') and n.endswith('.inst.cfg')):
                continue
            c = configparser.RawConfigParser(strict=False)
            c.optionxform = str
            c.read_string(z.read(n).decode('utf-8', 'replace'))
            kind = c.get('metadata', 'type', fallback='')
            got = dict(c.items('values')) if c.has_section('values') else {}
            if kind == 'quality_changes':
                layers['qce' if c.has_option('metadata', 'position') else 'qc'].append(got)
            elif kind == 'definition_changes':
                layers['dc'].append(got)
        for layer in ('qc', 'qce', 'dc'):
            for got in layers[layer]:
                values.update({k: typed(v) for k, v in got.items()})
        values['machine_nozzle_size'] = typed(nozzle)
        return values


def fill(text, values):
    """the start G-code's {key} and {key, n} filled from the profile's values, as the API fills them (an unknown name stays)"""
    def put(m):
        name = m.group(1).split(',')[0].strip()
        return str(values[name]) if name in values else m.group(0)
    return re.sub(r'\{(\w[\w\s,]*)\}', put, text)


def gcode(stl, layer, profile=None, hot=None):
    x0, y0, x1, y1, z1 = box(stl)
    count = max(4, min(30, round(z1 / layer)))
    out = [';FLAVOR:Marlin', ';TIME:6666', ';Filament used: 0m', ';Layer height: %g' % layer, ';MINX:2.14748e+06', ';MINY:2.14748e+06',
           ';MINZ:2.14748e+06', ';MAXX:-2.14748e+06', ';MAXY:-2.14748e+06', ';MAXZ:-2.14748e+06', '', ';Generated with Cura_SteamEngine 5.6.0 (mock)']
    if profile is None:
        out += ['M82 ;absolute extrusion mode', 'G28', 'G90', 'M83', 'G1 Z%.3f F600' % (layer + .1), 'G92 E0', ';LAYER_COUNT:%d' % count]
    else:
        values = dict(profile)
        if hot is not None:
            values.update(material_print_temperature_layer_0=hot, material_print_temperature=hot)
        num = lambda k, alt=None: float(values.get(k, values.get(alt, 0)) or 0)
        nozzle0, bed0 = num('material_print_temperature_layer_0', 'material_print_temperature'), num('material_bed_temperature_layer_0',
                                                                                                    'material_bed_temperature')
        if values.get('material_bed_temp_prepend', True) is not False and bed0:
            out += ['M140 S%g' % bed0, 'M105', 'M190 S%g' % bed0]
        if values.get('material_print_temp_prepend', True) is not False:
            out += ['M104 S%g' % nozzle0, 'M105', 'M109 S%g' % nozzle0]
        start = fill(str(values.get('machine_start_gcode') or ''), values)
        if hot is not None:          # (a start G-code the fold already filled in holds the first-layer temperature as a number: that number)
            was = float(profile.get('material_print_temperature_layer_0', profile.get('material_print_temperature', 0)) or 0)
            start = re.sub(r'(?<![\d.])%g(?:\.0+)?(?![\d.])' % was, '%g' % hot, start)
        out += ['M82 ;absolute extrusion mode'] + start.splitlines()
        out += ['G90', 'M83', 'G1 Z%.3f F600' % (layer + .1), 'G92 E0', ';LAYER_COUNT:%d' % count]
    t = 0.0
    for n in range(count):
        z = layer * (n + 1)
        out.append(';LAYER:%d' % n)
        if profile is not None and n == 1:
            nozzle, bed = float(profile.get('material_print_temperature') or 0), float(profile.get('material_bed_temperature') or 0)
            if abs(nozzle - float(profile.get('material_print_temperature_layer_0', nozzle) or 0)) > 0.01:
                out.append('M104 S%g' % nozzle)
            if bed:
                out.append('M140 S%g' % bed)
        first = ' F1800' if profile is not None else ''
        out += ['G0 X%.3f Y%.3f Z%.3f' % (x0, y0, z), 'G1 X%.3f Y%.3f E1%s' % (x1, y0, first), 'G1 X%.3f Y%.3f E1' % (x1, y1),
                'G1 X%.3f Y%.3f E1' % (x0, y1), 'G1 X%.3f Y%.3f E1' % (x0, y0)]
        t += 6.0
        out.append(';TIME_ELAPSED:%.3f' % t)
    out += [';End of Gcode']
    return ('\n'.join(out) + '\n').encode()


def make():
    jobs = {}
    state = dict(profiles={}, posts=[], deletes=[], corrupt=None, gcodeTemp=None)
    lock = threading.Lock()

    def metadata(pid):
        p = state['profiles'][pid]
        v = p['values']
        num = lambda k: float(v[k]) if isinstance(v.get(k), (int, float)) and not isinstance(v.get(k), bool) else None
        return dict(id=pid, name=p['name'], description=p['description'], created_at=p['created'], machine_name=str(v.get('machine_name', '')),
                    nozzle_size=num('machine_nozzle_size'), build_width=num('machine_width'), build_depth=num('machine_depth'),
                    build_height=num('machine_height'))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, code=200, kind='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == '/version':
                return self.send(b'Cura_SteamEngine version 5.6.0 (mock)', kind='text/plain')
            if path == '/profiles':
                with lock:
                    return self.send(dict(profiles=[metadata(p) for p in state['profiles']]))
            m = re.fullmatch(r'/profiles/([^/]+)(/download)?', path)
            if m:
                pid = m.group(1)
                with lock:
                    if pid not in state['profiles']:
                        if pid.startswith('oe-'):
                            return self.send(dict(detail="Profile '%s' not found" % pid), 404)
                        return self.send(dict(id=pid))          # (a profile set by hand: every one exists; no build size: the workshop's own is used)
                    if not m.group(2):
                        return self.send(metadata(pid))
                    v = state['profiles'][pid]['values']
                buf = io.BytesIO()
                with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
                    z.writestr('machine.def.json', json.dumps(dict(name=str(v.get('machine_name', 'mock')), settings=dict(
                        machine_settings=dict(children={k: dict(default_value=x) for k, x in v.items() if k != 'machine_nozzle_size'})))))
                    z.writestr('extruder.def.json', json.dumps(dict(settings=dict(machine_settings=dict(children=dict(
                        machine_nozzle_size=dict(default_value=v.get('machine_nozzle_size'))))))))
                return self.send(buf.getvalue(), kind='application/zip')
            m = re.fullmatch(r'/slice/(status|result)/([0-9a-f]+)', path)
            job = m and jobs.get(m.group(2))
            if not job:
                return self.send(dict(detail='not found'), 404)
            if m.group(1) == 'status':
                job['reads'] += 1
                return self.send(dict(status='running') if job['reads'] == 1 else dict(status='completed', estimated_time_formatted='0h 3m'))
            return self.send(job['gcode'], kind='application/octet-stream')

        def do_DELETE(self):
            m = re.fullmatch(r'/profiles/([A-Za-z0-9_-]+)', urlsplit(self.path).path)
            with lock:
                if not m or m.group(1) not in state['profiles']:
                    return self.send(dict(detail='not found'), 404)
                state['profiles'].pop(m.group(1))
                state['deletes'].append(m.group(1))
            return self.send(dict(message='deleted'))

        def do_POST(self):
            path = urlsplit(self.path).path
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            if path == '/mock/corrupt':
                ask = json.loads(body or b'{}')
                with lock:
                    if 'key' in ask:
                        state['corrupt'] = (ask['key'], ask.get('value'))
                    if 'gcodeTemp' in ask:
                        state['gcodeTemp'] = ask['gcodeTemp']
                    if 'old' in ask:          # (19 Dec: answer as the API before b03f637, with no safe_profile)
                        state['old'] = bool(ask['old'])
                return self.send(dict(ok=True))
            b = re.search(r'boundary=(\S+)', self.headers.get('Content-Type', ''))
            form = parts(body, b.group(1).encode()) if b else {}
            if path == '/profiles/from-3mf':
                pid = form.get('profile_id', b'').decode().strip() or 'profile_' + secrets.token_hex(4)
                if 'file_3mf' not in form or not re.fullmatch(r'[A-Za-z0-9_-]+', pid):
                    return self.send(dict(detail='bad request'), 400)
                with lock:
                    if pid in state['profiles']:
                        return self.send(dict(detail="Profile '%s' already exists" % pid), 409)
                try:
                    values = stored(form['file_3mf'], form.get('nozzle_size', b'0.4').decode() or '0.4')
                except (zipfile.BadZipFile, ValueError, configparser.Error) as exc:
                    return self.send(dict(detail='Failed to process 3MF file: %s' % exc), 400)
                with lock:
                    if state['corrupt']:
                        key, value = state['corrupt']
                        values[key], state['corrupt'] = value, None
                    state['profiles'][pid] = dict(values=values, name=form.get('name', b'').decode(), description=form.get('description', b'').decode(),
                                                  created=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
                    state['posts'].append(dict(id=pid, name=form.get('name', b'').decode(), nozzle_size=form.get('nozzle_size', b'').decode(),
                                               description=form.get('description', b'').decode()))
                    return self.send(metadata(pid), 201)
            if path == '/slice/start':
                if 'model' not in form:
                    return self.send(dict(detail='no model'), 422)
                pid = form.get('profile_id', b'').decode()
                with lock:
                    profile = dict(state['profiles'][pid]['values']) if pid in state['profiles'] else None
                    hot, state['gcodeTemp'] = state['gcodeTemp'], None
                layer = float(profile['layer_height']) if profile and profile.get('layer_height') else float(form.get('layer_height', b'0.2') or 0.2)
                jid = secrets.token_hex(8)
                jobs[jid] = dict(reads=0, gcode=gcode(form['model'], layer, profile, hot),
                                 fields={k: v.decode('utf-8', 'replace') for k, v in form.items() if k != 'model'})
                # (19 Dec) as the API since b03f637: whether its safe quality profile went over the profile (state 'old': as before it, no answer)
                safe = form.get('safe_profile', b'true').decode().strip().lower() not in ('false', '0', 'no')
                return self.send(dict(job_id=jid) if state.get('old') else dict(job_id=jid, safe_profile=safe))
            self.send(dict(detail='not found'), 404)

    return Handler, jobs, state


def serve(port=0):
    """Start one in a thread (for a Python check): (server, jobs); server.shutdown() stops it. server.mock holds its profiles, the profiles posted
    (posts), the ids deleted (deletes) and what /mock/corrupt asked."""
    handler, jobs, state = make()
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.daemon_threads = True
    server.mock = state
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, jobs


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=0)
    server, _ = serve(ap.parse_args().port)
    print('listening', server.server_address[1], flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit(0)
