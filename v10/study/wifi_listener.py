"""A Wi-Fi listener for the browser checks (check_ux_pwa.mjs): serve.LanHandler of this checkout on 127.0.0.1 and a free port, on the data folder
named by BOARD_WORK_DATA (a scratch dashboard's, never the live one), so a headless browser gets what a phone on the Wi-Fi gets: NOT_PAIRED until it
pairs. Prints its port, then serves until its standard input closes.
  BOARD_WORK_DATA=<a scratch dashboard's data folder> python3 v10/study/wifi_listener.py"""
import os
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

if not os.environ.get('BOARD_WORK_DATA'): sys.exit('BOARD_WORK_DATA: a scratch dashboard\'s data folder (never the live one)')
os.environ.setdefault('BOARD_CONSOLE', 'off')
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
import serve  # noqa: E402

s = ThreadingHTTPServer(('127.0.0.1', 0), serve.LanHandler); s.daemon_threads = True; s.lan = True
serve.LANW.ip = '127.0.0.1'          # (it answers to its own address, as the Wi-Fi listener answers to this Mac's Wi-Fi address)
threading.Thread(target=s.serve_forever, daemon=True).start()
print(s.server_address[1], flush=True)
sys.stdin.read()
