#!/usr/bin/env python3
"""check_slicer_setup.py (12 Dec) — the slicer's guided setup (workshop_cura.py) through every state, with a fake docker on PATH (fake_docker.py)
and a throwaway data folder: nothing real is started, nothing outside the temporary folder is written.
  missing   no docker anywhere: the first step fails with this system's official download page; Check again stays there
  stopped   docker installed, its daemon down: the setup starts it (BOARD_DOCKER_START) and waits, then asks before downloading
  building  agreed: the source is fetched into the engines folder (outside the repository) and the image built; the page sees 'building'
  running   the container bound to 127.0.0.1 only, on the next free port when the first is taken, restart unless-stopped, its /version answered;
            the workshop's engine setting written; Compute lists the slicer under This computer
  disabled  the container stopped and removed, the engine setting off, the image kept
  failed    a build that fails says why (Docker's own last line) and marks the image step failed; Try again after the cause is gone finishes
Also: the cancel-while-busy path (Stop during a build ends 'off'), and that a project opening never calls docker.
  python3 v10/study/check_slicer_setup.py        prints PASS/FAIL lines, exit 0 when all pass"""
import io
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tarfile
import tempfile
import time

HERE = Path(__file__).resolve().parent
TMP = Path(tempfile.mkdtemp(prefix="slicer-setup-"))
BIN = TMP / "bin"
BIN.mkdir()
(BIN / "docker").symlink_to(HERE / "fake_docker.py")
os.chmod(HERE / "fake_docker.py", 0o755)
NOBIN = TMP / "nobin"
NOBIN.mkdir()
for tool in ("python3", "open", "env"):                               # (a PATH with no docker on it, for 'missing')
    found = shutil.which(tool)
    if found:
        (NOBIN / tool).symlink_to(found)
src = io.BytesIO()
with tarfile.open(fileobj=src, mode="w:gz") as t:
    for name, text in (("curaengine-slicer-api-fake/Dockerfile", "FROM scratch\n"), ("curaengine-slicer-api-fake/README.md", "fake\n")):
        info = tarfile.TarInfo(name)
        info.size = len(text)
        t.addfile(info, io.BytesIO(text.encode()))
(TMP / "source.tar.gz").write_bytes(src.getvalue())
taken = socket.socket()
taken.bind(("127.0.0.1", 0))
taken.listen(1)
FIRST = taken.getsockname()[1]                                        # (the first port is taken: the setup must choose the next free one)
os.environ.update(BOARD_WORK_DATA=str(TMP / "data"), FAKE_DOCKER_STATE=str(TMP / "docker.json"), BOARD_DOCKER_FALLBACKS="",
                  BOARD_DOCKER_START=sys.executable + " " + str(HERE / "fake_docker.py") + " --start-daemon", BOARD_ENGINES=str(TMP / "engines"),
                  BOARD_SLICER_SOURCE=str(TMP / "source.tar.gz"), BOARD_SLICER_PORT=str(FIRST), BOARD_SLICER_NAME="slicer-setup-check",
                  PATH=str(BIN) + os.pathsep + os.environ["PATH"])
os.environ.pop("BOARD_DOCKER", None)
(TMP / "data").mkdir()
sys.path.insert(0, str(HERE.parent / "work"))
import projects as P  # noqa: E402
P.initialize()
import workshop_cura as C  # noqa: E402
import workshop as W  # noqa: E402
import compute  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else " · " + str(detail)[:400]), flush=True)
    if not ok:
        FAILS.append(name)


def docker_state():
    return json.loads((TMP / "docker.json").read_text()) if (TMP / "docker.json").exists() else {}


def set_docker(**kw):
    s = docker_state() or {"daemon": True, "images": [], "containers": {}, "calls": []}
    s.update(kw)
    (TMP / "docker.json").write_text(json.dumps(s))


def until(phases, limit=60, seen=None):
    t0 = time.time()
    while True:
        s = C.status()
        if seen is not None:
            seen.add(s["phase"])
        if s["phase"] in phases or time.time() - t0 > limit:
            return s
        time.sleep(0.1)


def engine():
    with P.database() as db:
        W.schema(db)
        return W.config(db, "engine", W.DEFAULT_ENGINE)[1]


def step(s, sid):
    return next(x["state"] for x in s["steps"] if x["id"] == sid)


try:
    # ---- off by default, and nothing calls docker when a project opens or Settings reads the state
    s = C.status()
    check("off by default: phase off, every step to do, the engine setting off", s["phase"] == "off" and all(x["state"] == "todo" for x in s["steps"])
          and not engine()["enabled"], s)
    check("reading the state never calls docker", not (TMP / "docker.json").exists())
    repo = HERE.parent.parent.resolve()
    os.environ.pop("BOARD_ENGINES")
    default = C.engines_dir().resolve()
    os.environ["BOARD_ENGINES"] = str(TMP / "engines")
    check("the engines folder is the user's local data area, outside the repository", repo not in default.parents, default)

    # ---- missing
    path = os.environ["PATH"]
    os.environ["PATH"] = str(NOBIN)
    C.request("enable")
    s = until({"docker-missing", "error"})
    check("missing: the Docker step fails with a plain reason", s["phase"] == "docker-missing" and step(s, "docker") == "failed"
          and "not installed" in s["message"], s)
    check("missing: the official download page for this system", s["getDocker"].startswith("https://docs.docker.com/") and
          ("mac" in s["getDocker"] if sys.platform == "darwin" else True), s["getDocker"])
    s = C.request("check")
    check("missing: Check again with no Docker stays missing", s["phase"] == "docker-missing", s)
    os.environ["PATH"] = path

    # ---- stopped -> started -> asks before the download
    set_docker(daemon=False)
    s = C.request("check")
    seen = set()
    s = until({"needs-consent", "error", "on"}, seen=seen)
    check("stopped: the setup starts Docker itself and waits for it", "docker-starting" in seen and docker_state()["daemon"], seen)
    check("stopped: then it asks once before anything downloads, with the sizes", s["phase"] == "needs-consent" and step(s, "docker") == "done"
          and step(s, "download") == "waiting" and "400 MB" in s["message"] and "1 GB" in s["message"], s)
    check("nothing downloaded or built before the answer", not (TMP / "engines").exists() and not any(c[0] == "build" for c in docker_state()["calls"]))

    # ---- building -> running
    os.environ["FAKE_DOCKER_BUILD"] = "2"
    C.request("consent")
    seen = set()
    s = until({"building"}, seen=seen)
    check("building: the page sees the image step in progress", s["phase"] == "building" and step(s, "image") == "active"
          and step(s, "download") == "done", s)
    check("building: the source sits in the engines folder", (TMP / "engines" / ("curaengine-slicer-api-" + C.COMMIT[:7]) / "Dockerfile").exists())
    for _ in range(50):                                               # ('building' is written just before docker build starts)
        build = next((c for c in docker_state()["calls"] if c[0] == "build"), None)
        if build:
            break
        time.sleep(0.1)
    check("building: for linux/amd64 (CuraEngine is x86-64)", build[1:3] == ["--platform", "linux/amd64"], build)
    s = until({"on", "error"}, seen=seen)
    check("running: every step done", s["phase"] == "on" and all(x["state"] == "done" for x in s["steps"]), s)
    c = docker_state()["containers"].get("slicer-setup-check", {})
    port = s.get("port") or 0                                         # (the next free one after the taken first port; another program may hold FIRST+1)
    check("running: bound to 127.0.0.1 only, on the next free port", FIRST < port < FIRST + 50 and c.get("bind") == "127.0.0.1:%d:8000" % port, c)
    check("running: restarted by Docker unless stopped, labelled as the workshop's", c.get("restart") == "unless-stopped" and c.get("label") == "cura", c)
    check("running: its /version answered and is shown", "Cura_SteamEngine version 5.6.0" in s["message"] and s["url"] == "http://127.0.0.1:%d" % port, s)
    e = engine()
    check("running: the workshop's engine setting written (enabled, its address)", e["enabled"] and e["url"] == "http://127.0.0.1:%d" % port, e)
    svc = compute.machine()["services"]
    check("running: Compute lists the slicer under This computer", svc and svc[0]["name"] == "Slicer" and svc[0]["state"] == "running"
          and "127.0.0.1:%d" % port in svc[0]["detail"], svc)

    # ---- disabled
    C.request("disable")
    s = until({"off", "error"})
    check("disabled: the container stopped and removed", s["phase"] == "off" and "slicer-setup-check" not in docker_state()["containers"], s)
    check("disabled: the engine setting off, the image kept", not engine()["enabled"] and C.IMAGE in docker_state()["images"], docker_state()["images"])
    check("disabled: Compute lists nothing", compute.machine()["services"] == [])

    # ---- enabled again: the image is there, nothing is built again
    n = sum(1 for c in docker_state()["calls"] if c[0] == "build")
    C.request("enable")
    s = until({"on", "error"})
    check("enabled again: running with the image already there, no second build", s["phase"] == "on" and
          sum(1 for c in docker_state()["calls"] if c[0] == "build") == n, s)
    C.request("disable")
    until({"off", "error"})

    # ---- failed, then Try again
    set_docker(images=[])
    os.environ["FAKE_DOCKER_BUILD"] = "fail"
    C.request("enable")
    s = until({"error", "on"})
    check("failed: a build that fails names Docker's reason and what to do", s["phase"] == "error" and "no space left on device" in s["message"]
          and "free disk" in s["message"], s)
    check("failed: the image step is marked failed, the ones before done", step(s, "image") == "failed" and step(s, "download") == "done", s["steps"])
    check("failed: the engine setting stays off", not engine()["enabled"])
    os.environ["FAKE_DOCKER_BUILD"] = "0.2"
    C.request("enable")
    s = until({"on", "error"})
    check("failed: Try again after the cause is gone finishes the setup", s["phase"] == "on", s)

    # ---- Stop while it builds
    C.request("disable")
    until({"off", "error"})
    set_docker(images=[])
    os.environ["FAKE_DOCKER_BUILD"] = "2"
    C.request("enable")
    until({"building"})
    C.request("disable")
    s = until({"off"}, limit=30)
    check("Stop during a build: it ends off, the container removed, the setting off", s["phase"] == "off" and not engine()["enabled"]
          and "slicer-setup-check" not in docker_state()["containers"], s)
finally:
    for c in (docker_state().get("containers") or {}).values():
        if c.get("pid"):
            try:
                os.kill(c["pid"], 15)
            except OSError:
                pass
    taken.close()
    shutil.rmtree(str(TMP), ignore_errors=True)

print("ALL PASS" if not FAILS else "FAILED: " + ", ".join(FAILS))
sys.exit(1 if FAILS else 0)
