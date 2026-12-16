#!/usr/bin/env python3
"""A mock of the slicer's API (makermate/curaengine-slicer-api) for the checks (13 Dec): it answers what the workshop asks the local slicer
(workshop.py slice_bed and poll, print_devices.profile_check), on 127.0.0.1 only, so the printer page's Send to print can be tested end to end
with no Docker: slice, check the G-code (validate_gcode), upload to a mock printer (mock_moonraker.py), start.
  python3 v10/study/mock_cura.py [--port 0]
It prints 'listening <port>' once it answers. Its G-code is a square per layer around the bed's parts (read from the STL it is sent), at the
layer height the slice asked for, with CuraEngine's placeholder header (the workshop fills it in, as Cura's front end does); a job is 'running'
at its first status read, then 'completed'."""
import argparse
import json
import math
import re
import secrets
import struct
import sys
import threading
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


def gcode(stl, layer):
    x0, y0, x1, y1, z1 = box(stl)
    count = max(4, min(30, round(z1 / layer)))
    out = [';FLAVOR:Marlin', ';TIME:6666', ';Filament used: 0m', ';Layer height: %g' % layer, ';MINX:2.14748e+06', ';MINY:2.14748e+06',
           ';MINZ:2.14748e+06', ';MAXX:-2.14748e+06', ';MAXY:-2.14748e+06', ';MAXZ:-2.14748e+06', '', ';Generated with Cura_SteamEngine 5.6.0 (mock)',
           'M82 ;absolute extrusion mode', 'G28', 'G90', 'M83', 'G1 Z%.3f F600' % (layer + .1), 'G92 E0', ';LAYER_COUNT:%d' % count]
    t = 0.0
    for n in range(count):
        z = layer * (n + 1)
        out += [';LAYER:%d' % n, 'G0 X%.3f Y%.3f Z%.3f' % (x0, y0, z), 'G1 X%.3f Y%.3f E1' % (x1, y0), 'G1 X%.3f Y%.3f E1' % (x1, y1),
                'G1 X%.3f Y%.3f E1' % (x0, y1), 'G1 X%.3f Y%.3f E1' % (x0, y0)]
        t += 6.0
        out.append(';TIME_ELAPSED:%.3f' % t)
    out += [';End of Gcode']
    return ('\n'.join(out) + '\n').encode()


def make():
    jobs = {}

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
                return self.send(dict(profiles=[]))
            if path.startswith('/profiles/'):
                return self.send(dict(id=path.rsplit('/', 1)[1]))          # (every profile exists; no build size: the workshop's own is used)
            m = re.fullmatch(r'/slice/(status|result)/([0-9a-f]+)', path)
            job = m and jobs.get(m.group(2))
            if not job:
                return self.send(dict(detail='not found'), 404)
            if m.group(1) == 'status':
                job['reads'] += 1
                return self.send(dict(status='running') if job['reads'] == 1 else dict(status='completed', estimated_time_formatted='0h 3m'))
            return self.send(job['gcode'], kind='application/octet-stream')

        def do_POST(self):
            path = urlsplit(self.path).path
            body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
            if path == '/slice/start':
                b = re.search(r'boundary=(\S+)', self.headers.get('Content-Type', ''))
                form = parts(body, b.group(1).encode()) if b else {}
                if 'model' not in form:
                    return self.send(dict(detail='no model'), 422)
                jid = secrets.token_hex(8)
                jobs[jid] = dict(reads=0, gcode=gcode(form['model'], float(form.get('layer_height', b'0.2') or 0.2)),
                                 fields={k: v.decode('utf-8', 'replace') for k, v in form.items() if k != 'model'})
                return self.send(dict(job_id=jid))
            self.send(dict(detail='not found'), 404)

    return Handler, jobs


def serve(port=0):
    """Start one in a thread (for a Python check): (server, jobs); server.shutdown() stops it."""
    handler, jobs = make()
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.daemon_threads = True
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
