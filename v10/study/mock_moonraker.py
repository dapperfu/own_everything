#!/usr/bin/env python3
"""A mock Moonraker printer for the checks (11 Dec): answers what a Klipper printer's API answers, on 127.0.0.1 only, so connecting, naming the
model from the bed size and a job's progress can be tested with no printer on the network.
  python3 v10/study/mock_moonraker.py [--port 0 | --k2] [--size 220,215,245] [--nozzle 0.4] [--max-nozzle 300] [--max-bed 100] [--hostname k2-mock]
It prints 'listening <port>' once it answers. GET /mock/state?print=printing|complete|standby sets the print state of the file it was sent
(15 Dec) and &progress=0.3&printed=<s>&layer=<n>&layers=<n>&estimate=<s> what it reports of the print's time, as a K2 does (the time printed in
print_stats, the layers and the file's estimate in virtual_sdcard's record of the print).
(13 Dec, NEXT 5.10) --k2 answers where a K2 is looked for on this computer: BOARD_MOCK_PRINTER_PORT, else 4408 (the K2's own port, as the gate
uses it). Two runs of check_ux_bom_status at once each set their own (a scratch dashboard started with the same variable looks there instead of
4408: print_devices.discover), so neither finds the other's printer."""
import argparse
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

K2_PORT = int(os.environ.get('BOARD_MOCK_PRINTER_PORT') or 4408)


def make(size=(220, 215, 245), nozzle=0.4, max_nozzle=300, max_bed=100, hostname='k2-mock'):
    state = dict(print='standby', file='', progress=0.0, printed=0.0, layer=0, layers=0, estimate=None, files=[])

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def send(self, body, code=200):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            u = urlsplit(self.path)
            q = parse_qs(u.query, keep_blank_values=True)
            if u.path == '/printer/info':
                return self.send(dict(result=dict(state='ready', state_message='Printer is ready', hostname=hostname, software_version='v0.12.0-mock')))
            if u.path == '/server/info':
                return self.send(dict(result=dict(klippy_state='ready', moonraker_version='v0.9.0-mock')))
            if u.path == '/printer/objects/query':
                status = {}
                if 'configfile' in q:
                    status['configfile'] = dict(settings=dict(
                        stepper_x=dict(position_min=0, position_max=size[0]), stepper_y=dict(position_min=0, position_max=size[1]),
                        stepper_z=dict(position_min=0, position_max=size[2]), extruder=dict(nozzle_diameter=nozzle, max_temp=max_nozzle),
                        heater_bed=dict(max_temp=max_bed)))
                if 'print_stats' in q:
                    status['print_stats'] = dict(state=state['print'], filename=state['file'], print_duration=state['printed'],
                                                 info=dict(current_layer=None, total_layer=None))          # (a K2 leaves these empty)
                if 'virtual_sdcard' in q:
                    record = dict(metadata=dict(estimated_time=state['estimate'])) if state['estimate'] else {}
                    status['virtual_sdcard'] = dict(progress=state['progress'], layer=state['layer'], layer_count=state['layers'], cur_print_data=record)
                return self.send(dict(result=dict(status=status)))
            if u.path == '/mock/state':
                state['print'] = q.get('print', [state['print']])[0]
                state['progress'] = 1.0 if state['print'] == 'complete' else state['progress']
                for k in ('progress', 'printed', 'layer', 'layers', 'estimate'):
                    if k in q:
                        state[k] = float(q[k][0]) if k in ('progress', 'printed', 'estimate') else int(q[k][0])
                return self.send({k: v for k, v in state.items() if k != 'uploads'})
            self.send(dict(error='not found'), 404)

        def do_POST(self):
            u = urlsplit(self.path)
            n = int(self.headers.get('Content-Length') or 0)
            body = self.rfile.read(n) if n else b''
            if u.path == '/server/files/upload':
                name = body.split(b'filename="', 1)[1].split(b'"', 1)[0].decode() if b'filename="' in body else ''
                state['files'].append(name)
                state.setdefault('uploads', {})[name] = body          # (12 Dec) what it received, for the checks to read back
                return self.send(dict(item=dict(path=name, root='gcodes')))
            if u.path == '/printer/print/start':
                state.update(print='printing', file=parse_qs(u.query).get('filename', [''])[0], progress=0.1, printed=0.0)
                return self.send(dict(result='ok'))
            if u.path in ('/printer/print/pause', '/printer/print/resume', '/printer/print/cancel'):
                state['print'] = dict(pause='paused', resume='printing', cancel='cancelled')[u.path.rsplit('/', 1)[1]]
                return self.send(dict(result='ok'))
            self.send(dict(error='not found'), 404)

    return Handler, state


def serve(port=0, **kw):
    """Start one in a thread (for a Python check): (server, state); server.shutdown() stops it."""
    handler, state = make(**kw)
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--k2', action='store_true', help='listen on BOARD_MOCK_PRINTER_PORT, else 4408: where this computer looks for a K2')
    ap.add_argument('--size', default='220,215,245')
    ap.add_argument('--nozzle', type=float, default=0.4)
    ap.add_argument('--max-nozzle', type=float, default=300)
    ap.add_argument('--max-bed', type=float, default=100)
    ap.add_argument('--hostname', default='k2-mock')
    a = ap.parse_args()
    server, _ = serve(K2_PORT if a.k2 else a.port, size=tuple(float(x) for x in a.size.split(',')), nozzle=a.nozzle, max_nozzle=a.max_nozzle, max_bed=a.max_bed,
                      hostname=a.hostname)
    print('listening', server.server_address[1], flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit(0)
