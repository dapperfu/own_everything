"""codewatch.py (12 Dec 2026) — has the builder code a running process loaded changed since it loaded it?
After a code merge the builder never restarts by itself: it adds a NEEDS YOU item and the user restarts when it suits them (they may be in
the middle of something).
A process's builder modules (v10/work and v10/page: never a project's CAD) are fingerprinted when first seen, at its start or within 5 s of a
later import: their stat and the hash of their content. A file whose content differs later, or that is gone, has changed: the process runs
old code. serve.py watches its own modules (CodeWatch) and the console's: console.py is its own long-lived process, so it publishes what it
loaded in data/console/code.json {pid, started, files} (Publish), and RESTART restarts it too when it is idle."""
import asyncio, hashlib, json, os, sys, time


def digest(f):
    try:
        with open(f, 'rb') as h: return hashlib.sha256(h.read()).hexdigest()
    except OSError: return None


def mark(f):
    try: st = os.stat(f); return [st.st_mtime_ns, st.st_size]
    except OSError: return None


class Loaded:
    """the builder modules this process loaded: {file: [mtime_ns, size, sha256]}, each from when it was first seen"""
    def __init__(self, v10):
        self.roots = tuple(os.path.realpath(os.path.join(v10, d)) + os.sep for d in ('work', 'page')); self.base = {}

    def files(self):
        for m in list(sys.modules.values()):
            f = getattr(m, '__file__', None)
            if isinstance(f, str) and f.endswith('.py'):
                f = os.path.realpath(f)
                if f.startswith(self.roots): yield f

    def see(self):
        """fingerprints the modules loaded since the last look -> True when there were new ones"""
        new = False
        for f in set(self.files()) - set(self.base):
            m = mark(f)
            if m: self.base[f] = m + [digest(f)]; new = True
        return new


def changed(base, same, skip=()):
    """the files of a base whose content is no longer the content loaded. same: {file: mark} of later looks that found the same content
    (no hash again while the stat stays); skip: files already known as changed"""
    out = []
    for f, fp in base.items():
        if f in skip or not isinstance(fp, list) or len(fp) != 3: continue
        m = mark(f)
        if m is not None and (m == fp[:2] or same.get(f) == m): continue
        if m is not None and digest(f) == fp[2]: same[f] = m
        else: out.append(f)
    return out


class Publish:
    """(console.py) what this process loaded, written for serve.py whenever it grows: {pid, started, files}"""
    def __init__(self, path, v10):
        self.path, self.loaded, self.started = path, Loaded(v10), time.time()
        self.loaded.see(); self.write()

    def write(self):
        tmp = '%s.%d.tmp' % (self.path, os.getpid())
        with open(tmp, 'w') as f: json.dump(dict(pid=os.getpid(), started=self.started, files=self.loaded.base), f)
        os.replace(tmp, self.path)

    async def loop(self, every=5):
        while True:
            await asyncio.sleep(every)
            try:
                if self.loaded.see(): self.write()
            except OSError as e: print('code watch: %s' % e, flush=True)
