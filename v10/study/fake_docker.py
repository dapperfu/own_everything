#!/usr/bin/env python3
"""fake_docker.py (12 Dec) — a stand-in for the docker command, for the slicer setup's checks (check_slicer_setup.py) and screenshots: it keeps
its state in $FAKE_DOCKER_STATE (a JSON file) and answers the commands workshop_cura.py uses. Its 'run' starts a tiny HTTP server on the bound
127.0.0.1 port that answers GET /version like the slicer API, so the health check is real.
  FAKE_DOCKER_STATE  its state file: {daemon: running?, images: [...], containers: {name: {...}}, calls: [[args]...]}
  FAKE_DOCKER_BUILD  'fail' makes 'build' fail as a full disk would; a number of seconds makes it take that long (default 1.5); the state
                     file's 'build' overrides it
  fake_docker.py --start-daemon   what BOARD_DOCKER_START runs: the daemon is up after FAKE_DOCKER_START_DELAY seconds (default 1)"""
import json
import os
import signal
import socket
import subprocess
import sys
import time

STATE = os.environ.get("FAKE_DOCKER_STATE") or "/tmp/fake_docker_state.json"
SERVER = ("import http.server,sys\n"
          "class H(http.server.BaseHTTPRequestHandler):\n"
          " def log_message(s,*a):pass\n"
          " def do_GET(s):\n"
          "  b=b'Cura_SteamEngine version 5.6.0' if s.path=='/version' else b'{\"status\":\"ok\"}'\n"
          "  s.send_response(200);s.send_header('Content-Length',str(len(b)));s.end_headers();s.wfile.write(b)\n"
          "http.server.HTTPServer(('127.0.0.1',int(sys.argv[1])),H).serve_forever()\n")


def load():
    try:
        with open(STATE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"daemon": True, "images": [], "containers": {}, "calls": []}


def save(s):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(s, f)
    os.replace(tmp, STATE)


def serve(c):
    p = subprocess.Popen([sys.executable, "-c", SERVER, str(c["port"])], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", c["port"]), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    c.update(running=True, pid=p.pid)


def kill(c):
    if c.get("pid"):
        try:
            os.kill(c["pid"], signal.SIGTERM)
        except OSError:
            pass
    c.update(running=False, pid=None)


def main(a):
    s = load()
    if a[:1] == ["--start-daemon"]:
        time.sleep(float(os.environ.get("FAKE_DOCKER_START_DELAY") or 1))
        s["daemon"] = True
        save(s)
        return 0
    s.setdefault("calls", []).append(a)
    save(s)
    if not s.get("daemon"):
        print("Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?", file=sys.stderr)
        return 1
    cmd = a[0] if a else ""
    if cmd == "info":
        print("29.0.0-fake")
        return 0
    if cmd == "ps":
        name = a[a.index("--filter") + 1].split("^/", 1)[1].rstrip("$")
        if name in s["containers"]:
            print("c0ffee" + name[:4])
        return 0
    if cmd == "inspect":
        name, fmt = a[-1], a[a.index("--format") + 1]
        c = s["containers"].get(name)
        if not c:
            print("Error: No such object: " + name, file=sys.stderr)
            return 1
        print(c["port"] if "HostPort" in fmt else c.get("label", ""))
        return 0
    if cmd == "image" and a[1] == "ls":
        if a[-1] in s["images"]:
            print("ba0be08e0730")
        return 0
    if cmd == "build":
        mode = str(s.get("build") or os.environ.get("FAKE_DOCKER_BUILD") or "1.5")          # (the state file's 'build' wins: a page check sets it)
        print("#1 [builder 1/6] FROM ubuntu:24.04", flush=True)
        if mode == "fail":
            print("ERROR: failed to solve: write /var/lib/docker/tmp: no space left on device")
            return 1
        time.sleep(float(mode))
        print("#9 naming to " + a[a.index("-t") + 1] + " done")
        s = load()
        s["images"].append(a[a.index("-t") + 1])
        save(s)
        return 0
    if cmd == "pull":
        s["images"].append(a[-1])
        save(s)
        return 0
    if cmd == "tag":
        s["images"].append(a[-1])
        save(s)
        return 0
    if cmd == "run":
        name = a[a.index("--name") + 1]
        if name in s["containers"]:
            print("Conflict. The container name is already in use.", file=sys.stderr)
            return 1
        bind = a[a.index("-p") + 1]
        label = next((x.split("=", 1)[1] for i, x in enumerate(a) if a[i - 1] == "--label"), "")
        c = dict(port=int(bind.split(":")[1]), bind=bind, label=label, restart=a[a.index("--restart") + 1], image=a[-1])
        serve(c)
        s["containers"][name] = c
        save(s)
        print("f00d" * 8)
        return 0
    if cmd == "start":
        c = s["containers"][a[-1]]
        if not c.get("running"):
            serve(c)
        save(s)
        return 0
    if cmd in ("stop", "rm"):
        name = a[-1]
        c = s["containers"].get(name)
        if c:
            kill(c)
            if cmd == "rm":
                del s["containers"][name]
        save(s)
        return 0
    print("fake docker: unknown command " + " ".join(a), file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
