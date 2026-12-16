"""restart_fake_console.py <code> <busy-flag> (12 Dec 2026, check_restart_ui S7) — a console that started before the 12 Dec update, for
a scratch dashboard: it answers that dashboard's console socket as console.py does ('status', with its process id; busy while the file
<busy-flag> exists) but publishes no code.json, as the live console of an earlier build. SIGTERM ends it, as it ends console.py. It never
talks to a model. Refused unless BOARD_WORK_DATA is a scratch dashboard's data folder (ui_serve.sh marks its folder with .nofeed)."""
import json, os, signal, socket, sys

code, flag = sys.argv[1:3]
sys.path.insert(0, os.path.join(code, 'v10', 'work'))
import common as W  # noqa: E402

if not os.environ.get('BOARD_WORK_DATA') or not os.path.exists(os.path.join(os.path.dirname(W.DATA), '.nofeed')):
    sys.exit('REFUSED: only a scratch dashboard\'s data folder (ui_serve.sh), never the live one')
sock = W.console_sock()
os.makedirs(os.path.dirname(sock), exist_ok=True)
for f in (sock, os.path.join(W.DATA, 'console', 'code.json')):          # (an earlier build published nothing)
    if os.path.lexists(f): os.remove(f)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); srv.bind(sock); srv.listen(8)


def leave(*_):
    try: os.remove(sock)
    except OSError: pass
    os._exit(0)


signal.signal(signal.SIGTERM, leave)
print('fake console %d on %s' % (os.getpid(), sock), flush=True)
while True:
    c, _ = srv.accept()
    try:
        c.settimeout(5); buf = b''
        while not buf.endswith(b'\n'):
            ch = c.recv(65536)
            if not ch: break
            buf += ch
        d = json.loads(buf or b'{}'); busy = os.path.exists(flag)
        out = dict(ok=True, up=True, st='working' if busy else 'idle', busy=busy, asks=[], pid=os.getpid()) if d.get('cmd') == 'status' else \
            dict(ok=False, error='cmd: status only')
        c.sendall((json.dumps(out) + '\n').encode())
    except (OSError, ValueError): pass
    finally: c.close()
