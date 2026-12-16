"""workshop_cura.py (12 Dec) — the slicer as a local service of the platform: CuraEngine in Docker on the user's own computer. OFF by default (some
people do not want it); 'Enable' in Settings > WORKSHOP sets it up step by step, each step with its progress and a plain reason when it fails:

  1 Docker     installed and running? Missing: the official download page for this system, then Check again. Installed but stopped: started
               (macOS `open -a Docker`, Windows Docker Desktop, Linux the docker-desktop user service) and waited for.
  2 Download   the public makermate/curaengine-slicer-api (FastAPI + CuraEngine 5.6.0 from the official UltiMaker Cura AppImage) at a pinned
               commit, into the user's local data area OUTSIDE the repository (engines_dir()). What downloads is said first and agreed once:
               the source is small, the image build downloads about 400 MB (the Cura AppImage, 304 MB, and its base system) and takes about 1 GB.
  3 Image      built for linux/amd64 (its CuraEngine is x86-64: an Apple-silicon Mac runs it emulated), or pulled when a published image is named
               (BOARD_SLICER_IMAGE_PULL; upstream publishes none today). An image already on this computer is used as it is.
  4 Running    its container bound to 127.0.0.1 only (port 8000, else the next free one), restarted by Docker unless stopped; up when GET
               /version answers.
  5 Connected  the workshop's engine setting (workshop.py 'engine': url, enabled) written: Manufacturing slices with it. A printer's slicer
               profile (.3mf) imported in its settings then becomes the slicer's profile too (workshop.import_printer_profile).
'Disable' stops and removes the container and turns the engine setting off; the image stays (Docker removes it: docker image rm <image>).
No Docker call when a project opens: the long steps run in a process of their own (this file run as a script), its state in
<data>/projects/slicer-service/state.json; the page reads it (status()) every few seconds while a step runs.

For the checks (a fake Docker) and for other setups: BOARD_DOCKER (the docker program), BOARD_DOCKER_FALLBACKS (where else to look, os.pathsep
separated; empty: nowhere), BOARD_DOCKER_START (the command that starts Docker), BOARD_ENGINES (the engines folder), BOARD_SLICER_SOURCE (a
local .tar.gz of the source), BOARD_SLICER_IMAGE (the image to use), BOARD_SLICER_IMAGE_PULL (a published image to pull), BOARD_SLICER_NAME
(the container), BOARD_SLICER_PORT (the first port)."""

import io
import json
import os
from pathlib import Path
import shlex
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from tempfile import NamedTemporaryFile
import urllib.request

try:
    import fcntl
except ImportError:                                                   # (Windows: one worker at a time is kept by the page instead)
    fcntl = None

import projects as P
import slicers

# (12 Dec) Cura as the slicer registry describes it (slicers.py: the one engine today; this module is its adapter)
SLICER = slicers.get("cura")
NAME = os.environ.get("BOARD_SLICER_NAME") or "own-everything-cura"
LABEL = "org.owneverything.workshop"
ROOT = P.ROOT / "slicer-service"
REPO = SLICER["install"]["source"]
COMMIT = SLICER["install"]["commit"]          # (its main on 12 Dec 2026; the source the old launcher built)
IMAGE = os.environ.get("BOARD_SLICER_IMAGE") or "own-everything-cura:" + COMMIT[:7]
PUBLISHED = os.environ.get("BOARD_SLICER_IMAGE_PULL") or ""
DOWNLOAD_MB, DISK_MB = SLICER["install"]["downloadMB"], SLICER["install"]["diskMB"]
FIRST_PORT = int(os.environ.get("BOARD_SLICER_PORT") or SLICER["install"]["port"])
PLATFORM, HEALTH = SLICER["install"]["platform"], SLICER["install"]["health"]          # (the image's platform, and the address that answers when it is up)
GET_DOCKER = {"darwin": "https://docs.docker.com/desktop/setup/install/mac-install/",
              "win32": "https://docs.docker.com/desktop/setup/install/windows-install/",
              "linux": "https://docs.docker.com/engine/install/"}
FALLBACKS = ["/usr/local/bin/docker", "/opt/homebrew/bin/docker", "/Applications/Docker.app/Contents/Resources/bin/docker",
             r"C:\Program Files\Docker\Docker\resources\bin\docker.exe"]
STEPS = [("docker", "Docker"), ("download", "Download"), ("image", "Slicer image"), ("running", "Running"), ("connected", "Connected")]
PHASE_STEP = {"checking": "docker", "docker-missing": "docker", "docker-stopped": "docker", "docker-starting": "docker",
              "needs-consent": "download", "fetching": "download", "building": "image", "pulling": "image", "starting": "running",
              "connecting": "connected"}
BUSY = ("checking", "docker-starting", "fetching", "building", "pulling", "starting", "connecting", "stopping")


def engines_dir():
    """the user's local data area for engines, outside any repository: macOS ~/Library/Application Support/Own Everything/engines, Windows
    %LOCALAPPDATA%\\Own Everything\\engines, Linux $XDG_DATA_HOME (~/.local/share)/own-everything/engines"""
    given = os.environ.get("BOARD_ENGINES")
    if given:
        return Path(given)
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Own Everything" / "engines"
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "Own Everything" / "engines"
    return Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / "own-everything" / "engines"


def state():
    try:
        s = json.loads((ROOT / "state.json").read_text())
    except (OSError, ValueError):
        s = {"phase": "off", "message": ""}
    s["consent"] = (ROOT / "consent").exists()
    return s


def write(phase, message="", **extra):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    old = state()
    data = {k: v for k, v in old.items() if k in ("port", "url", "version", "step")}
    data.update(phase=phase, message=message, updated=time.time(), **extra)
    if phase in PHASE_STEP:
        data["step"] = PHASE_STEP[phase]
    with NamedTemporaryFile(mode="w", dir=str(ROOT), delete=False) as out:
        json.dump(data, out)
    Path(out.name).replace(ROOT / "state.json")


def docker_path():
    given = os.environ.get("BOARD_DOCKER")
    if given is not None:
        return given if given and os.access(given, os.X_OK) else None
    extra = os.environ.get("BOARD_DOCKER_FALLBACKS")
    for path in [shutil.which("docker")] + (FALLBACKS if extra is None else [p for p in extra.split(os.pathsep) if p]):
        if path and os.access(path, os.X_OK):
            return path
    return None


def get_docker():
    return GET_DOCKER.get(sys.platform, GET_DOCKER["linux"])


def docker():
    path = docker_path()
    if not path:
        raise ValueError("Docker is not installed on this computer: get it from " + get_docker() + ", then check again.")
    return path


def run(*args, timeout=15):
    try:
        result = subprocess.run([docker(), *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Docker did not answer in %d s (docker %s)." % (timeout, args[0])) from exc
    if result.returncode:
        said = (result.stderr or result.stdout).strip().splitlines() or ["no answer"]
        raise ValueError("Docker said: " + said[-1][:220])
    return result.stdout.strip()


def running():
    try:
        return subprocess.run([docker(), "info", "--format", "{{.ServerVersion}}"], capture_output=True, text=True, timeout=12).returncode == 0
    except (ValueError, OSError, subprocess.SubprocessError):
        return False


def detect():
    """{installed, running, getDocker}: quick, for the first step and the page's Check again"""
    path = docker_path()
    return {"installed": bool(path), "running": bool(path) and running(), "getDocker": get_docker()}


def owned():
    """whether our container exists (refused when another program's container has its name)"""
    ids = run("ps", "-a", "--filter", "name=^/" + NAME + "$", "--format", "{{.ID}}")
    if not ids:
        return False
    if run("inspect", "--format", '{{ index .Config.Labels "' + LABEL + '" }}', NAME) != "cura":
        raise ValueError("Another program's container already uses the name " + NAME + ": the workshop leaves it alone.")
    return True


def steps(s):
    """the five steps as the page lists them: done, active, failed or todo"""
    phase = s.get("phase", "off")
    if phase == "on":
        return [dict(id=k, label=l, state="done") for k, l in STEPS]
    at = PHASE_STEP.get(phase) or (s.get("step") if phase == "error" else None)
    ids = [k for k, _ in STEPS]
    out = []
    for k, l in STEPS:
        if at is None:
            st = "todo"
        elif ids.index(k) < ids.index(at):
            st = "done"
        elif k == at:
            st = "failed" if phase in ("error", "docker-missing") else "waiting" if phase in ("needs-consent", "docker-stopped") else "active"
        else:
            st = "todo"
        out.append(dict(id=k, label=l, state=st))
    return out


def status():
    """the setup as the page shows it: its phase and words, the five steps, the address, the sizes; Docker's state when nothing runs"""
    s = state()
    if s["phase"] in BUSY and time.time() - s.get("updated", 0) > 900 and not worker_alive():
        s.update(phase="error", message="The setup stopped without finishing (the computer slept or the dashboard restarted). Enable again.")
    s.update(steps=steps(s), downloadMB=DOWNLOAD_MB, diskMB=DISK_MB, image=IMAGE, source=REPO, commit=COMMIT[:7], name=NAME,
             engines=str(engines_dir()), getDocker=get_docker(), busy=s["phase"] in BUSY,
             slicer=slicers.public("cura"))          # (12 Dec, D11) its name and how to bring a printer's own Cura profile (the page's setup box)
    return s


def worker_alive():
    if fcntl is None:
        return False
    try:
        with (ROOT / "worker.lock").open("a") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def request(action):
    """enable (set it up, or start it again), consent (agree to the download, then enable), disable (stop and remove the container), check
    (Docker's state now, for Check again)"""
    if action not in ("enable", "consent", "disable", "check"):
        raise ValueError("Unknown slicer action.")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if action == "consent":
        (ROOT / "consent").write_text(str(time.time()))
    if action == "check":
        if state()["phase"] in ("docker-missing", "docker-stopped", "error", "off") and not worker_alive():
            d = detect()
            if not d["installed"]:
                write("docker-missing", "Docker is not installed on this computer.")
            elif state()["phase"] != "off":
                action = "enable"                                     # (Docker is there now: carry on with the setup)
        if action == "check":
            return status()
    job = "disable" if action == "disable" else "enable"
    (ROOT / "desired").write_text(job)
    if worker_alive():
        return status()                                               # (a worker runs: it reads 'desired' when its step ends)
    write("checking" if job == "enable" else "stopping", "Checking Docker." if job == "enable" else "Stopping the slicer.")
    kw = dict(creationflags=0x00000008) if sys.platform == "win32" else dict(start_new_session=True)
    try:
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), job], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, cwd=str(Path(__file__).resolve().parent), **kw)
    except OSError:
        write("error", "The setup could not start on this computer.")
        raise
    return status()


def free_port(first=None):
    first = first or FIRST_PORT
    for port in range(first, first + 50):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    raise ValueError("No free port from %d to %d on this computer." % (first, first + 49))


def answers(port, wait=0):
    """the slicer's health line (Cura's /version: 'Cura_SteamEngine version 5.6.0'), or None when it does not answer"""
    t0 = time.time()
    while True:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, HEALTH), timeout=4) as r:
                text = r.read(400).decode("utf-8", "replace").strip()
                return text or "answering"
        except (OSError, ValueError):
            if time.time() - t0 >= wait:
                return None
            time.sleep(1)


def start_docker():
    given = os.environ.get("BOARD_DOCKER_START")
    if given:
        cmd = shlex.split(given)
    elif sys.platform == "darwin":
        cmd = ["open", "-a", "Docker"]
    elif sys.platform == "win32":
        cmd = ["cmd", "/c", "start", "", r"C:\Program Files\Docker\Docker\Docker Desktop.exe"]
    else:
        cmd = ["systemctl", "--user", "start", "docker-desktop"]
    try:
        subprocess.run(cmd, capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass
    limit = 150 if sys.platform in ("darwin", "win32") or given else 25
    t0 = time.time()
    while time.time() - t0 < limit:
        if running():
            return
        time.sleep(2)
    if sys.platform.startswith("linux") and not given:
        raise ValueError("Docker is installed but not running: start it (sudo systemctl start docker), then check again.")
    raise ValueError("Docker did not start in %d s: open Docker yourself, then check again." % limit)


def fetch():
    """the slicer's source at the pinned commit, into the engines folder (a .tar.gz from GitHub: no git needed)"""
    dest = engines_dir() / ("curaengine-slicer-api-" + COMMIT[:7])
    if (dest / "Dockerfile").exists():
        return dest
    given = os.environ.get("BOARD_SLICER_SOURCE")
    try:
        if given:
            raw = Path(given).read_bytes()
        else:
            with urllib.request.urlopen("https://codeload.github.com/makermate/curaengine-slicer-api/tar.gz/" + COMMIT, timeout=60) as r:
                raw = r.read(64 * 1024 ** 2)
    except OSError as exc:
        raise ValueError("Could not download the slicer's source from GitHub (" + str(exc)[:120] + "). Check the network, then try again.") from exc
    tmp = dest.with_name(dest.name + ".part")
    shutil.rmtree(str(tmp), ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as t:
            for m in t.getmembers():
                parts = Path(m.name).parts[1:]                        # (GitHub's archive has one top folder)
                if not parts or m.issym() or m.islnk() or ".." in parts or Path(m.name).is_absolute() or not (m.isfile() or m.isdir()):
                    continue
                target = tmp.joinpath(*parts)
                if m.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(t.extractfile(m).read())
    except (tarfile.TarError, OSError) as exc:
        shutil.rmtree(str(tmp), ignore_errors=True)
        raise ValueError("The slicer's source arrived damaged: try again.") from exc
    if not (tmp / "Dockerfile").exists():
        shutil.rmtree(str(tmp), ignore_errors=True)
        raise ValueError("The slicer's source has no Dockerfile: the workshop cannot build it.")
    shutil.rmtree(str(dest), ignore_errors=True)
    tmp.replace(dest)
    return dest


def has_image():
    try:
        return bool(run("image", "ls", "-q", IMAGE, timeout=30))     # (ls, not inspect: an amd64-only image on an arm64 Mac is listed by name)
    except ValueError:
        return False


def build(src):
    log = ROOT / "build.log"
    with log.open("w") as out:
        p = subprocess.Popen([docker(), "build", "--platform", PLATFORM, "-t", IMAGE, str(src)], stdout=out, stderr=subprocess.STDOUT)
        last = 0.0
        while p.poll() is None:
            if time.time() - last > 3:
                last = time.time()
                tail = [l.strip() for l in log.read_text(errors="replace").splitlines() if l.strip()][-1:]
                write("building", "Building the slicer image (about 5 to 15 minutes)" + (": " + tail[0][:110] if tail else "."))
            time.sleep(0.5)
    if p.returncode:
        tail = [l.strip() for l in log.read_text(errors="replace").splitlines() if l.strip()][-1:]
        raise ValueError("Docker could not build the slicer" + (" (" + tail[0][:140] + ")" if tail else "") + ". Check Docker's free disk "
                         "space and the network, then try again.")


def engine(url, enabled):
    """the workshop's engine setting, as Workshop settings would save it"""
    import workshop as W
    with P.database() as db:
        W.schema(db)
        ver, old = W.config(db, "engine", W.DEFAULT_ENGINE)
        W.save(db, "engine", ver, dict(enabled=enabled, url=url or old.get("url") or W.DEFAULT_ENGINE["url"], key=old.get("key", "") if url is None else ""))


def enable():
    write("checking", "Checking Docker.")
    if not docker_path():
        write("docker-missing", "Docker is not installed on this computer.")
        return
    if not running():
        write("docker-starting", "Starting Docker and waiting for it.")
        start_docker()
    if owned():
        write("starting", "Starting the slicer.")
        run("start", NAME, timeout=90)
        port = int(run("inspect", "--format", '{{ (index (index .NetworkSettings.Ports "8000/tcp") 0).HostPort }}', NAME) or FIRST_PORT)
    else:
        if not has_image():
            if not (ROOT / "consent").exists():
                write("needs-consent", "About %d MB will download (CuraEngine %s from UltiMaker's Cura, built by Docker); about %.0f GB on disk."
                      % (DOWNLOAD_MB, "5.6.0", DISK_MB / 1000))
                return
            if PUBLISHED:
                write("pulling", "Downloading the slicer image.")
                run("pull", "--platform", PLATFORM, PUBLISHED, timeout=3600)
                run("tag", PUBLISHED, IMAGE)
            else:
                write("fetching", "Downloading the slicer's source.")
                src = fetch()
                write("building", "Building the slicer image (about 5 to 15 minutes).")
                build(src)
        port = free_port()
        write("starting", "Starting the slicer on 127.0.0.1:%d." % port)
        run("run", "-d", "--platform", PLATFORM, "--name", NAME, "--label", LABEL + "=cura", "--restart", "unless-stopped", "--cpus=2",
            "--memory=2g", "-p", "127.0.0.1:%d:8000" % port, "-e", "TZ=UTC", "-e", "CURA_THREADS=1", "-e", "PROFILES_DIR=/profiles",
            "-e", "JOBS_DIR=/jobs", "-v", NAME + "-profiles:/profiles", "-v", NAME + "-jobs:/jobs", IMAGE, timeout=180)
    url = "http://127.0.0.1:%d" % port
    write("starting", "Waiting for the slicer to answer on 127.0.0.1:%d." % port, port=port, url=url)
    v = answers(port, wait=180)
    if v is None:
        raise ValueError("The slicer did not answer on 127.0.0.1:%d%s in 3 minutes: see docker logs %s." % (port, HEALTH, NAME))
    write("connecting", "Connecting the workshop to it.")
    engine(url, True)
    write("on", v + " at " + url, port=port, url=url, version=v)


def disable():
    write("stopping", "Stopping the slicer.")
    if docker_path() and running() and owned():
        run("rm", "-f", NAME, timeout=90)
    try:
        engine(None, False)
    except Exception as exc:          # (the container is gone either way; the setting is the workshop's)
        write("off", "Stopped; the workshop setting could not be changed (" + str(exc)[:120] + ").")
        return
    write("off", "Stopped and removed. Its image stays on this computer (docker image rm %s removes it)." % IMAGE)


def worker(action):
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "worker.lock").open("a") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        while True:
            try:
                (enable if action == "enable" else disable)()
            except (ValueError, OSError, subprocess.SubprocessError) as exc:
                write("error", str(exc), log=str(ROOT / "build.log") if state().get("step") == "image" else "")
            want = (ROOT / "desired").read_text() if (ROOT / "desired").exists() else action
            if want == action:
                return
            action = want          # (the owner changed their mind while a step ran: do what they want now)


if __name__ == "__main__":
    worker(sys.argv[1])
