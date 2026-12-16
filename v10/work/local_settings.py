#!/usr/bin/env python3
"""local_settings.py — what differs from one computer to the next, kept out of the code (stdlib only, Python 3.9 or newer).

Every setting is an environment variable. The same names can also go in ONE local file outside the repository:
  $BOARD_CONFIG, by default ~/Own-Everything-local/config.env      one NAME=value a line; '#' (at the start, or after a space) starts a comment;
                                                                     quotes around a value are optional
The environment wins over the file. config.example.env (at the top of the repository) lists every setting with its default.
The file may give only the plain data settings (FROM_FILE: your name, this computer's Wi-Fi address and name, the delivery country, the Codex
model, the stress server's host and folder, the workspace, picture folders and the catalog's address); importing this module copies those into
os.environ for the names the environment does not set, so every part of the builder and every program it starts sees the same values. A setting
that names a program the builder starts is taken from the environment only (see FROM_FILE below). BOARD_CONFIG and BOARD_WORK_DATA are read from the environment
only (a check gives its own scratch data folder that way, and a file must never send it to the real one). Keep keys and passwords out of this file: Compute keeps a server's token in
the system keychain (or a 0600 file in the data folder), and an ssh key stays in its own file.
  python3 v10/work/local_settings.py            every setting: its value and where it comes from (environment, file or default)
  python3 v10/work/local_settings.py NAME       one value, with its default applied (for shell scripts); empty when it has none
"""
import os, re, sys, shutil

WORK = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(WORK))
CONFIG = os.path.expanduser(os.environ.get('BOARD_CONFIG') or os.path.join('~', 'Own-Everything-local', 'config.env'))
NAME_RE = re.compile(r'^[A-Z][A-Z0-9_]{1,63}$')

# the settings a person may want to change (name: what it is, its default in words); config.example.env explains each one
ENV_ONLY = {
    'BOARD_CONFIG': ('this file\'s place', '~/Own-Everything-local/config.env'),
    'BOARD_WORK_DATA': ('the dashboard\'s data folder (projects, tasks, settings, logins)', 'v10/work/data in the repository'),
}
SETTINGS = {
    'BOARD_CAD_PYTHON': ('the Python with the CAD libraries (requirements.txt)', '~/.venvs/boardcad/bin/python, else python3.12, else this Python'),
    'BOARD_WORKSPACE': ('the folder your coordinating Claude Code session runs in (its chat, memory and scratchpads)', 'the repository'),
    'BOARD_WATCH_ROOTS': ('more folders whose new pictures show on the dashboard: label=path;label=path (a * stands for any folder name)', 'none'),
    'BOARD_OWNER_NAME': ('how the dashboard and its agents name you', 'the owner'),
    'BOARD_LAN_ADDRESS': ('this computer\'s address on your Wi-Fi, used when it cannot be found (pairing links)', 'found automatically'),
    'BOARD_LAN_NAME': ('this computer\'s name on your Wi-Fi (name.local), used when it cannot be found', 'found automatically'),
    'BOARD_SHIP_TO': ('your delivery country (two letters, like DE or US) for a project that has none yet', 'none: Settings > Delivery asks'),
    'BOARD_CHROME': ('Chrome or Chromium, for the quote drivers, page reading and the browser checks', 'found in the usual places'),
    'BOARD_SSH_CONFIG': ('the ssh config of a stress server you run with your own scripts', 'the first of BOARD_SSH_CONFIG_SEARCH'),
    'BOARD_SSH_CONFIG_SEARCH': ('where to look for that ssh config: paths or patterns, ;-separated, the newest match first', '<data>/net/ssh_config;<data>/ssh_config'),
    'BOARD_STRESS_HOST': ('that server\'s Host name in the ssh config (server_watch.py, stress_stream.py)', 'none'),
    'BOARD_STRESS_ROOT': ('the folder on that server that holds the runs', 'none'),
    'BOARD_CODEX_BIN': ('the Codex command line, when projects use Codex as their generator', 'found in the usual places'),
    'BOARD_CODEX_MODEL': ('the Codex model', 'Codex\'s own default'),
    'BOARD_GENERATOR_PYTHON': ('the Python that runs a project\'s agent (the Claude Agent SDK)', 'v10/work/.venv/bin/python'),
    'CAD_WHISPER_MODEL': ('a whisper.cpp model file, to check spoken videos', 'none'),
    'BOARD_SUPPLIER_CATALOG': ('the supplier catalog: another folder, a raw https address, or upstream', 'suppliers/ in the repository'),
    'BOARD_SUPPLIER_CATALOG_UPSTREAM': ('the raw https address that BOARD_SUPPLIER_CATALOG=upstream reads', 'none'),
}


# (13 Dec) the settings the local file may give: plain data only (read_file below); every other setting is the environment's
FROM_FILE = ('BOARD_OWNER_NAME', 'BOARD_LAN_ADDRESS', 'BOARD_LAN_NAME', 'BOARD_SHIP_TO', 'BOARD_CODEX_MODEL', 'BOARD_STRESS_HOST', 'BOARD_STRESS_ROOT',
             'BOARD_WORKSPACE', 'BOARD_WATCH_ROOTS', 'BOARD_SUPPLIER_CATALOG_UPSTREAM')          # (13 Dec: folders and an address that are only read, never run)


def _unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'': return v[1:-1]
    return v


def read_file(path=None):
    """{NAME: value} from the local file (no file: {}). A line that is not NAME=value is skipped."""
    out = {}
    try:
        with open(path or CONFIG, encoding='utf-8') as f: lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError): return out
    for line in lines:
        s = line.strip()
        if not s or s.startswith('#'): continue
        if s.startswith('export '): s = s[7:].strip()
        k, eq, v = s.partition('=')
        k = k.strip(); v = v if v.lstrip()[:1] in ('"', "'") else re.split(r'\s#', v, 1)[0]          # (a comment after a space; a quoted value keeps its #)
        if eq and k in FROM_FILE and '\x00' not in v: out[k] = _unquote(v)          # (only the plain data settings: never a program, a folder, BOARD_WORK_DATA, a test switch or anything else; a NUL byte would stop every import)
    return out


FILE = read_file()
# (13 Dec) only plain data goes from the file into the environment, each setting by its own name (the environment wins; programs started from here
# inherit both): names, addresses, and folders that are only read (the workspace, picture folders, the catalog's address). A setting that names a
# program the builder starts (the Chrome of a supplier's sign-in, the agent's and the CAD's Python, Codex, the whisper model, the ssh config and its
# search, the catalog's own folder) comes from the environment only: a file an agent could write must never point the browser that signs in with a
# saved login, or any program the builder starts, somewhere else.
if 'BOARD_OWNER_NAME' in FILE: os.environ.setdefault('BOARD_OWNER_NAME', FILE['BOARD_OWNER_NAME'])
if 'BOARD_LAN_ADDRESS' in FILE: os.environ.setdefault('BOARD_LAN_ADDRESS', FILE['BOARD_LAN_ADDRESS'])
if 'BOARD_LAN_NAME' in FILE: os.environ.setdefault('BOARD_LAN_NAME', FILE['BOARD_LAN_NAME'])
if 'BOARD_SHIP_TO' in FILE: os.environ.setdefault('BOARD_SHIP_TO', FILE['BOARD_SHIP_TO'])
if 'BOARD_CODEX_MODEL' in FILE: os.environ.setdefault('BOARD_CODEX_MODEL', FILE['BOARD_CODEX_MODEL'])
if 'BOARD_STRESS_HOST' in FILE: os.environ.setdefault('BOARD_STRESS_HOST', FILE['BOARD_STRESS_HOST'])
if 'BOARD_STRESS_ROOT' in FILE: os.environ.setdefault('BOARD_STRESS_ROOT', FILE['BOARD_STRESS_ROOT'])
if 'BOARD_WORKSPACE' in FILE: os.environ.setdefault('BOARD_WORKSPACE', FILE['BOARD_WORKSPACE'])
if 'BOARD_WATCH_ROOTS' in FILE: os.environ.setdefault('BOARD_WATCH_ROOTS', FILE['BOARD_WATCH_ROOTS'])
if 'BOARD_SUPPLIER_CATALOG_UPSTREAM' in FILE: os.environ.setdefault('BOARD_SUPPLIER_CATALOG_UPSTREAM', FILE['BOARD_SUPPLIER_CATALOG_UPSTREAM'])


def get(name, default=''):
    """a setting's value: the environment (which already holds the file's settings), else default"""
    v = os.environ.get(name)
    return v if v not in (None, '') else default


def source(name):
    if name in os.environ and os.environ[name] != '' and FILE.get(name) == os.environ[name]: return 'file'
    if os.environ.get(name): return 'environment'
    return 'default'


# ---------------------------------------------------------------- the settings with a default worked out on this computer
def cad_python():
    """the CAD Python: BOARD_CAD_PYTHON, else ~/.venvs/boardcad/bin/python (the README's place), else python3.12 on the PATH, else this Python"""
    p = get('BOARD_CAD_PYTHON')
    if p: return os.path.expanduser(p)
    for c in (os.path.expanduser('~/.venvs/boardcad/bin/python'), shutil.which('python3.12')):
        if c and os.path.isfile(c): return c
    return sys.executable


def workspace():
    """the folder the coordinating Claude Code session runs in (BOARD_WORKSPACE), else the repository"""
    return os.path.realpath(os.path.expanduser(get('BOARD_WORKSPACE') or REPO))


def claude_folder(path):
    """Claude Code's folder for sessions started in `path`: ~/.claude/projects/<the path with every character but letters and digits as '-'>"""
    return os.path.join(os.path.expanduser('~'), '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(path)))


def scratchpads(path=None):
    """the pattern of Claude Code's session scratchpads for sessions started in `path` (default: the workspace)"""
    uid = os.getuid() if hasattr(os, 'getuid') else 0
    return os.path.join(os.path.realpath('/tmp'), 'claude-%d' % uid, re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(path or workspace())), '*', 'scratchpad')


def owner(cap=False):
    """the owner's name (BOARD_OWNER_NAME), else 'the owner' ('The owner' at the start of a sentence)"""
    n = ' '.join(get('BOARD_OWNER_NAME').split())[:40]
    return n or ('The owner' if cap else 'the owner')


def owners(cap=False):
    """the possessive: "Ana's", else "the owner's" """
    n = owner(cap)
    return n + ("'" if n.endswith('s') and n not in ('the owner', 'The owner') else "'s")


def watch_roots():
    """[(label, path)] from BOARD_WATCH_ROOTS ('label=path;label=path'), the labels made safe (a-z 0-9 _ -)"""
    out = []
    for item in get('BOARD_WATCH_ROOTS').split(';'):
        label, eq, path = item.strip().partition('=')
        label = re.sub(r'[^a-z0-9_-]', '-', label.strip().lower())[:24]
        if eq and label and path.strip(): out.append((label, path.strip()))
    return out


def ship_to():
    """the delivery country's two-letter code (BOARD_SHIP_TO), upper case, or ''"""
    v = get('BOARD_SHIP_TO').strip().upper()
    return v if re.match(r'^[A-Z]{2}$', v) else ''


def ssh_config_search(data):
    """where to look for a stress server's ssh config, in order: BOARD_SSH_CONFIG_SEARCH (paths or patterns), else <data>/net/ssh_config and <data>/ssh_config"""
    s = get('BOARD_SSH_CONFIG_SEARCH')
    items = [x.strip() for x in s.split(';') if x.strip()] if s else ['<data>/net/ssh_config', '<data>/ssh_config']
    return [os.path.expanduser(x.replace('<data>', data)) for x in items]          # (<data>: the data folder in use)


def chrome():
    """Chrome or Chromium: BOARD_CHROME or CHROME_BIN, else the usual places on macOS and Linux, else ''"""
    for c in (get('BOARD_CHROME'), get('CHROME_BIN')):
        if c: return os.path.expanduser(c)
    for c in ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium',
              os.path.expanduser('~/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')):
        if os.path.isfile(c): return c
    for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser', 'chrome'):
        p = shutil.which(n)
        if p: return p
    return ''


RESOLVED = dict(BOARD_CAD_PYTHON=cad_python, BOARD_WORKSPACE=workspace, BOARD_OWNER_NAME=lambda: get('BOARD_OWNER_NAME'), BOARD_SHIP_TO=ship_to, BOARD_CHROME=chrome)


def value(name):
    """a setting with its default applied where one is worked out here (for shell scripts)"""
    return RESOLVED[name]() if name in RESOLVED else get(name)


if __name__ == '__main__':
    if len(sys.argv) > 1:
        n = sys.argv[1]
        if not NAME_RE.match(n): sys.exit('local_settings.py: a setting\'s NAME (letters, digits and _)')
        print(value(n)); sys.exit(0)
    print('local settings file: %s (%s)' % (CONFIG, 'found' if os.path.isfile(CONFIG) else 'none'))
    for n, (what, default) in ENV_ONLY.items(): print('%-24s %-12s %s' % (n, 'environment' if os.environ.get(n) else 'default', os.environ.get(n) or '(%s)' % default))
    for n, (what, default) in SETTINGS.items():
        v = value(n)
        print('%-24s %-12s %s' % (n, source(n), v if v else '(%s)' % default))
