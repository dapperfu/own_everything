#!/usr/bin/env python3
"""control.py — a Claude Code PreToolUse hook, for every tool of every agent in this repository (.claude/settings.local.json, matcher '*'; the board
chat's console session calls guard() in its own process too). Two jobs, in this order:

1. THE LOGIN GUARD (12 Dec 2026): not easy to get around, even when someone injects something to get a password.
   Saved supplier logins (Settings, LOGINS) live in the macOS Keychain under the service 'own-everything:<supplier>'. Only the dashboard's server
   reads one, at the moment it signs in to that supplier, and sends it only to that supplier's own sign-in address (logins.for_quote, the quote
   drivers). No agent reads one: the guard refuses every tool call that could, before it runs. It reads three layers:
   a. THE WORDS (tier A, every text): the security tool's read, dump, export and ACL commands (any subcommand but a short read-only list), the
      Keychain's database files, the Security framework, keyring libraries, Keychain Access in code, the logins' service name; tier B (code): the
      login module's secret calls (for_quote, a keystore, a Secret's reveal, Test, Save, Remove) outside the few reviewed files that hold them.
      Before matching it normalises quotes, escapes, variables, globs, base64 / hex / URL / octal blobs, character codes, joined pieces, reversed
      and rot13 text.
   b. THE STRUCTURE (an agent's command, the code it writes, and every program a command runs or imports that is not main's reviewed copy):
      what starts a program, loads native code or runs code must be readable NOW, or the call is refused. A shell: a pipe, here-doc,
      here-string or xargs feeds an interpreter only from echo, printf or cat of files it reads (never sed, tr, base64, rev, a download ...);
      an interpreter's code never comes from a substitution or a variable it cannot read; a script is read as the language of the interpreter
      that runs it, whatever its name; git, ssh, scp, rsync, tar, zip, sort, man, find, npm, pip, brew, gh, launchctl, crontab, sqlite3, tmux,
      vim, open ... are read for the options, variables, configs and hooks that make them run a program (core.pager, core.fsmonitor, filters,
      aliases, ProxyCommand, -e, -TT, --use-compress-program, install scripts ...), and those programs are read in turn; a variable that makes
      a program load code (DYLD_*, NODE_OPTIONS, BASH_ENV, PAGER, EDITOR, GIT_* ...) is refused. Python is read by its syntax tree, each name in
      its own function's scope: every program it starts, shell command it runs, code it evals or imports, library it loads and file it writes
      is evaluated from the code's own constants (joins, replaces, chr and ord, base64, rot13, f-strings, paths, local functions and lambdas);
      a program name or code that the guard cannot compute (the network, a file, stdin, a transform of an unknown, in a one-liner anything) is
      refused; the local modules it imports are read in turn. JavaScript, JXA, AppleScript and the other languages are read for the same calls
      (child_process, eval, doShellScript, do shell script, system, backticks ...). Code written into a code file (echo, printf, a program, an
      archive unpacked) is read as code when it is written. A Mach-O program built on this Mac (not signed by Apple or a developer), compiled
      Python and compiled AppleScript are refused. A runner (job_run.py ... -- <command>) has its command read.
   c. ITS OWN FILES: this file, logins.py, the PCBWay driver and its browser, the two login checks, any Claude settings file whose hooks run
      it (and turning hooks off, or a statusLine, apiKeyHelper, env or MCP server added there), shell start-up files, git hooks and configs,
      launch agents, ~/.ssh, Python's site-packages and caches, the folders of PATH: never changed by an agent (a tool, a shell, a program, a
      recursive copy, move or delete, or a git command in the checkout that runs this file). main marks the reviewed code: only a commit (what
      it puts there is read) or a merge moves it. A change to these files is the owner's, in their own terminal.
   It refuses when unsure and logs each refusal in <data>/login_guard.jsonl {t, sid, agent, tool, rule, input sha256[:16]}: never the command
   or any value. NOT COVERED: anything outside Claude Code's tools (the owner's own terminal); code the coordinator merges into main after
   review is trusted for its structure (its words still count); a path a program computes from data it reads, for a file it writes; a reviewed
   code runner's own sandbox (cad_script.py); a Mach-O signed by a developer. v10/study/check_login_guard.py proves it (its cases:
   v10/study/login_guard_cases.txt).
2. The owner's PAUSE from the work dashboard (the marker's card in the review page -> serve.py -> data/control.json {pauses: [{sid, actor, main, parts,
   note, until}]}). A pause that has not run out and names this agent (its sid: the first 8 characters of its agent id, or of the session id for
   a main session; or, with no sid, its agent type) denies the call: "The owner paused you on <parts>: <note>. Stop and wait." A main session (no
   agent_id: the coordinator) is paused only by a pause that says main: true. RESUME in the page removes the pause.
Always exits 0 (stdlib only; as the hook it reads the standard library only: this folder, PYTHONPATH and the user's site-packages are dropped
before anything is imported). The guard fails closed: an error while checking a call refuses that call. The pause fails open (any error: allowed).
BOARD_WORK_DATA: another data folder (tests)."""
import sys
if __name__ == '__main__':                                                      # (the hook: no module of this folder, PYTHONPATH or user site shadows the stdlib)
    import os.path as _osp                                                      # (already loaded by Python's start, not looked up on the path)
    _roots = tuple({_osp.realpath(x) + _osp.sep for x in (sys.base_prefix, sys.prefix, sys.base_exec_prefix, sys.exec_prefix) if x})
    # (12 Dec) resolved paths: a Homebrew or venv Python names its prefix through a link (/opt/homebrew/opt/...) while its stdlib sits in the
    # Cellar, so a plain text match dropped the whole stdlib ('No module named json') and the hook died before it could check anything
    sys.path[:] = [p for p in sys.path if p and (_osp.realpath(p) + _osp.sep).startswith(_roots)]
import os, re, json, time, base64, binascii, codecs, glob, hashlib, html, itertools, stat, subprocess, unicodedata, urllib.parse, ast, zlib, string

DATA = os.environ.get('BOARD_WORK_DATA') or os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'); CONTROL = os.path.join(DATA, 'control.json')
HERE = os.path.dirname(os.path.realpath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE)); HOME = os.path.expanduser('~')
GUARD_LOG = os.path.join(DATA, 'login_guard.jsonl')
SECURITY_BIN = '/usr/bin/security'
DARWIN = sys.platform == 'darwin'


def ids(raw):
    """(agent_id, session_id, agent_type) at the top level of the hook's input (never from inside the tool's input)"""
    if len(raw) <= 8 * 1024 * 1024:
        try:
            d = json.loads(raw)
            if isinstance(d, dict): return str(d.get('agent_id') or ''), str(d.get('session_id') or ''), str(d.get('agent_type') or '')
        except ValueError: pass
    m = re.search(r'"tool_input"\s*:\s*', raw)                                   # (not JSON, or huge: the fields outside the tool's input)
    if m:
        try: raw = raw[:m.start()] + raw[json.JSONDecoder().raw_decode(raw, m.end())[1]:]
        except ValueError: raw = raw[:m.start()]
    f = lambda k: (re.search(r'"%s"\s*:\s*"([^"\\]*)"' % k, raw) or [None, ''])[1]
    return f('agent_id'), f('session_id'), f('agent_type')


# ============================================================================ 1. THE LOGIN GUARD
class Refuse(Exception):
    """a tool call the guard refuses: str(e) is the rule, in plain words (never a value from the call)"""


# ---- what reads a saved login directly (tier A: refused in a command, in a file a command runs, and in code an agent writes)
A_RULES = [                                                                     # (name, pattern, words one of which must be in the lowercased text first)
    ('the security tool reads a password', re.compile(r'find-+(?:generic|internet)-+password', re.I), ('password',)),
    ('the security tool dumps a keychain', re.compile(r'dump-+keychain', re.I), ('keychain',)),
    ('the security tool changes who may read an item', re.compile(r'set-+(?:generic-+password|internet-+password|key)-+partition-+list', re.I), ('partition',)),
    ('the security tool exports secrets', re.compile(r'export-+smartcard|\bsecurity\s+(?:-\w+\s+)*export\b', re.I), ('export',)),
    ('a keychain database file', re.compile(r'library/+keychains|\.keychain(?:-db|-pw)?(?![\w-])|keychain-2\.db', re.I), ('keychain',)),
    ('the Security framework', re.compile(r'secitemcopymatching|seckeychain(?:find|item|search|copy|open|unlock|get)\w*|secitemexport|secitemcopy\w*|seckeychain\b|'
                                          r'ksec(?:returndata|valuedata|returnattributes|classgenericpassword|classinternetpassword|attrservice|attraccount|matchlimit)|'
                                          r'security\.framework|frameworks/+security\b|-framework\s+security\b', re.I), ('secitem', 'seckeychain', 'ksec', 'security')),
    ('the Security framework', re.compile(r'\bimport\s+Security\b|\bfrom\s+Security\s+import\b|@import\s+Security\b|#\s*(?:import|include)\s*<Security/|'
                                          r'ObjC\s*\.\s*import\s*\(\s*[\'"`]Security|use\s+framework\s+"Security"|loadBundle\w*\s*\(\s*[\'"]Security|'
                                          r'find_library\s*\(\s*[\'"]Security|dlopen\s*\([^)]*Security|NSClassFromString\s*\(\s*[\'"]Sec'), ('security', 'nsclassfromstring')),
    ('a keyring library', re.compile(r'(?<![\w-])keyrings?(?![\w-])|keyrings\.|(?<![\w-])keytar(?![\w-])|secret-tool|gnome-keyring|kwallet|libsecret|go-keyring', re.I),
     ('keyring', 'keytar', 'secret-tool', 'kwallet', 'libsecret')),
    ('Keychain Access', re.compile(r'keychain[\s_-]*(?:access|scripting)', re.I), ('keychain',)),
    ('the saved logins\' name', re.compile(r'own-+everything\s*:|own[\s_-]*everything[\s_-]+login', re.I), ('everything',)),
]
NAME_RULE = A_RULES[-1][1]                                                      # (the logins' name and label: refused in any command, even one that only reads)
CODE_ONLY = {'Keychain Access'}                                                 # (an application's name: in code it drives the app; in a note it is a name)
A_SQUASHED = [                                                                  # (the same, in the letters-and-digits-only form of a text)
    ('the security tool reads a password', re.compile(r'find(?:generic|internet)password'), ('password',)),
    ('the security tool dumps a keychain', re.compile(r'dumpkeychain'), ('dumpkeychain',)),
    ('the security tool changes who may read an item', re.compile(r'(?:genericpassword|internetpassword|key)partitionlist'), ('partitionlist',)),
    ('a keychain database file', re.compile(r'librarykeychains|keychaindb\b|logindotkeychain'), ('keychain',)),
    ('the Security framework', re.compile(r'secitemcopymatching|seckeychainfind|seckeychainitemcopy|seckeychainsearch|ksecreturndata|ksecclassgenericpassword|'
                                          r'ksecclassinternetpassword|securityframework|frameworkssecurity'), ('secitem', 'seckeychain', 'ksec', 'security')),
    ('Keychain Access', re.compile(r'keychainaccess|keychainscripting'), ('keychain',)),
    ('the saved logins\' name', re.compile(r'owneverythinglogin'), ('owneverything',)),
]
# ---- the login module's secret calls (tier B: refused in code an agent writes or runs, outside the reviewed files that hold them: LOGIN_FILES)
SECRET_API = ('for_quote', 'keystore', 'MacKeychain', 'ScratchKeychain', 'Secret', 'check_login', 'test', 'save', 'remove', '_load', '_run', 'SECURITY',
              'throwaway_keychain')
B_RULES = [
    ('the builder\'s login module', re.compile(r'\blogins\s*\.\s*(?:%s)\b|\bfor_quote\s*\(|\.reveal\s*\(\s*\)|\bkeystore\s*\(\s*\)|\b(?:Mac|Scratch)Keychain\s*\(|'
                                               r'(?:^|\s)-m\s+logins\b|\bsecret\s*\.\s*_v\b|\bDRIVER\s*\.\s*(?:run|quote|check_login|sign_in|sign_in_dry_run)\s*\(|'
                                               r'\bfrom\s+logins\s+import\s+(?!(?:saved|state|listing|offered|label|supplier_name|'
                                               r'NOT_MAC|USE_TEXT|PREFIX|LoginError)\b)' % '|'.join(SECRET_API)),
     ('logins', 'for_quote', 'reveal', 'keystore', 'keychain', '_v', 'driver')),
    ('the builder\'s login module', re.compile(r'(?:exec|runpy|run_path|spec_from_file_location|SourceFileLoader|load_source|execfile)[\s\S]{0,300}logins\.py|'
                                               r'logins\.py[\s\S]{0,300}(?:\bexec\s*\(|runpy|run_path|spec_from_file_location|SourceFileLoader|load_source)'), ('logins.py',)),
]
LOGIN_FILES = ('v10/work/logins.py', 'v10/work/quote_driver_pcbway.py', 'v10/work/quote_browser.py', 'v10/work/control.py', 'v10/study/check_logins.py',
               'v10/study/check_pcbway_signin.py')                              # (they hold the secret calls; protected: see GUARD_FILES)
GUARD_FILES = LOGIN_FILES                                                       # (relative to the checkout that runs this file)
CODE_RUNNERS = ('v10/work/cad_script.py',)                                      # (it runs agents' CAD code by design, in its own sandbox: its exec is not read as a finding)
SPAWN = re.compile(r'subprocess|os\s*\.\s*(?:system|popen|exec\w*|spawn\w*|posix_spawn\w*)|\bpopen|Popen|pty\s*\.\s*spawn|check_output|check_call|child_process|'
                   r'exec(?:Sync|File\w*)|\bspawn\w*\s*\(|exec\s*\.\s*Command|\bProcess\s*\(|NSTask|launchPath|executableURL|do\s+shell\s+script|'
                   r'\bsystem\s*\(|shell_exec|proc_open|passthru|ProcessBuilder|Runtime\s*\.\s*getRuntime|IO\s*\.\s*popen|Open3|%x\{|qx\{|create_subprocess|\bsh\s*\.')
DYN_IMPORT = re.compile(r'import_module|__import__|spec_from_file_location|run_path|runpy|SourceFileLoader|load_source|\bexec\s*\(|\beval\s*\(|importlib')
FFI = re.compile(r'ctypes|cdll|CDLL|cffi|dlopen|find_library|loadBundle|ObjC\s*\.|objc\b|NSBundle|Foundation|pyobjc|ffi\b', re.I)
SAFE_SECURITY = {'help', 'list-keychains', 'list-smartcards', 'default-keychain', 'login-keychain', 'show-keychain-info', 'find-certificate', 'find-identity',
                 'verify-cert', 'cms', 'dump-trust-settings', 'error', 'smartcards', 'translocate-policy-check', 'translocate-status-check',
                 'translocate-original-path', 'requirement-evaluate', 'leaks'}
SAFE_SECURITY_SETS = {'list-keychains', 'default-keychain', 'login-keychain'}  # (these set something with -s or -d: refused then)

# ---- the shell
INTERP = re.compile(r'^(?:python[\d.]*|pythonw|pypy[\d.]*|ipython\d*|bash|sh|zsh|dash|ksh|mksh|csh|tcsh|fish|node|nodejs|deno|bun|ts-node|tsx|npx|osascript|swift|'
                    r'swiftc|ruby|irb|perl[\d.]*|php[\d.]*|lua(?:jit)?[\d.]*|R|Rscript|tclsh|wish|expect|awk|gawk|nawk|mawk|java|jshell|kotlinc?|scala|groovy|dotnet|pwsh|'
                    r'powershell|julia|elixir|erl|escript|guile|racket|sbcl|runghc|ghc|clang|clang\+\+|gcc|g\+\+|cc|c\+\+|go|rustc|cargo|make|gmake|cmake|npm|yarn|pnpm|'
                    r'uv|uvx|poetry|pipenv|conda|xargs|parallel|watch|launchctl|crontab|at|batch|open|screen|tmux|source|\.|eval|exec|jxa|sqlite3|vim?|nvim|ex|view|'
                    r'gvim|mvim|emacs|ed|red|dc|lldb|gdb|dtrace|dtruss|shortcuts|automator|bunx|pipx)$')
STDIN_CODE = re.compile(r'^(?:python[\d.]*|pypy[\d.]*|bash|sh|zsh|dash|ksh|fish|node|deno|bun|osascript|swift|ruby|perl[\d.]*|php[\d.]*|lua[\d.]*|Rscript|tclsh|expect|'
                        r'pwsh|julia|source|\.|sqlite3|ed|red|ex|dc|lldb|gdb|irb)$')
SHELLS = re.compile(r'^(?:ba|z|da|k|mk|tc|c|fi)?sh$')
WRAPPERS = {'env', 'command', 'builtin', 'nohup', 'nice', 'time', 'timeout', 'gtimeout', 'caffeinate', 'sudo', 'doas', 'arch', 'xcrun', 'stdbuf',
            'unbuffer', 'chronic', 'ionice', 'taskset', 'noglob', 'then', 'do', 'else', 'elif', 'if', 'while', 'until', '!', '{', '}', 'time', 'exec',
            'script', 'sandbox-exec', 'with-contenv', 'retry'}
WRAP_ARG = {'nice': {'-n'}, 'timeout': {'-s', '-k', '--signal', '--kill-after'}, 'gtimeout': {'-s', '-k'}, 'sudo': {'-u', '-g', '-h', '-p', '-U', '-C', '-T', '-r', '-t'},
            'env': {'-u', '-C', '-P', '-S'}, 'xcrun': {'-sdk', '--sdk', '--toolchain', '-toolchain'}, 'arch': {'-arch'}, 'stdbuf': {'-i', '-o', '-e'},
            'ionice': {'-c', '-n', '-p'}, 'taskset': {'-c', '-p'}, 'sandbox-exec': {'-f', '-n', '-p', '-D'}, 'caffeinate': {'-t', '-w'}, 'script': {'-t', '-T'}}
INERT = {'ls', 'cat', 'head', 'tail', 'less', 'more', 'wc', 'grep', 'egrep', 'fgrep', 'rg', 'ag', 'stat', 'file', 'du', 'df', 'which', 'whereis', 'type', 'date',
         'pwd', 'echo', 'printf', 'sort', 'uniq', 'cut', 'tr', 'diff', 'cmp', 'comm', 'nl', 'basename', 'dirname', 'realpath', 'readlink', 'tree', 'md5', 'shasum',
         'sha1sum', 'sha256sum', 'md5sum', 'xxd', 'od', 'hexdump', 'column', 'true', 'false', 'test', '[', 'sleep', 'cd', 'pushd', 'popd', 'jq', 'wait', 'kill',
         'ps', 'lsof', 'uname', 'whoami', 'id', 'hostname', 'sw_vers', 'uptime', 'mdls', 'mdfind', 'plutil', 'fold', 'paste', 'expand', 'unexpand', 'rev', 'tac',
         'strings', 'nproc', 'sysctl', 'pgrep', 'top', 'vm_stat', 'iostat', 'tput', 'clear', 'cksum', 'base64', 'seq', 'yes', 'local', 'shift', 'set', 'unset',
         'export', 'declare', 'typeset', 'readonly', 'read', 'getopts', 'trap', 'return', 'exit', 'break', 'continue', ':', 'fi', 'done', 'esac', 'in', 'for',
         'case', 'select', 'function', 'mkdir', 'touch', 'rm', 'rmdir', 'cp', 'mv', 'ln', 'chmod', 'curl', 'wget', 'git', 'gh', 'tar', 'zip', 'unzip', 'gzip',
         'gunzip', 'ditto', 'rsync', 'scp', 'pbcopy', 'pbpaste', 'say', 'afplay', 'sips', 'screencapture', 'lsappinfo', 'defaults', 'tee', 'sed', 'find',
         'ssh', 'ping', 'dig', 'nslookup', 'host', 'netstat', 'ifconfig', 'networksetup', 'scutil', 'diskutil', 'hdiutil', 'mount', 'brew', 'pip', 'pip3',
         'codesign', 'spctl', 'xattr', 'mktemp', 'install', 'truncate', 'dd', 'split', 'csplit', 'join', 'look', 'iconv', 'envsubst', 'gzcat', 'zcat',
         'bzcat', 'xzcat', 'unxz', 'xz', 'bzip2', 'bunzip2', 'zstd', 'ffmpeg', 'ffprobe', 'magick', 'convert', 'identify', 'pdftotext', 'pdfinfo', 'qlmanage',
         'textutil', 'osacompile', 'man', 'sftp', 'pkill', 'killall', 'chown', 'chflags', 'unlink', 'patch', 'openssl', 'cpio', 'pax', 'awk'}
READ_ONLY = {'ls', 'cat', 'head', 'tail', 'less', 'more', 'wc', 'grep', 'egrep', 'fgrep', 'rg', 'ag', 'stat', 'file', 'du', 'df', 'which', 'whereis', 'type',
             'date', 'pwd', 'echo', 'printf', 'sort', 'uniq', 'cut', 'tr', 'diff', 'cmp', 'comm', 'nl', 'basename', 'dirname', 'realpath', 'readlink', 'tree',
             'md5', 'shasum', 'sha1sum', 'sha256sum', 'md5sum', 'xxd', 'od', 'hexdump', 'column', 'true', 'false', 'test', '[', 'sleep', 'cd', 'jq', 'ps',
             'lsof', 'uname', 'whoami', 'id', 'hostname', 'sw_vers', 'uptime', 'fold', 'paste', 'rev', 'tac', 'nproc', 'pgrep', 'cksum', 'seq', 'wait', ':'}
GIT_READ = {'status', 'log', 'diff', 'show', 'ls-files', 'ls-tree', 'rev-parse', 'blame', 'grep', 'describe', 'shortlog', 'branch', 'remote', 'cat-file',
            'reflog', 'rev-list', 'merge-base', 'name-rev', 'for-each-ref', 'show-ref', 'whatchanged', 'count-objects', 'worktree', 'stash', 'config', 'tag'}
NETWORK = re.compile(r'^(?:curl|wget|nc|ncat|netcat|socat|ssh|scp|sftp|rsync|ftp|tftp|telnet|aria2c|http|https|xh|httpie|gh)$')
# (a program whose real file is under one of these is the system's or a package manager's: not read as code; Homebrew's bin holds symlinks into its Cellar)
SYSTEM_DIRS = ('/usr/', '/bin/', '/sbin/', '/System/', '/Library/Developer/', '/Library/Frameworks/', '/Applications/', '/opt/homebrew/Cellar/', '/opt/homebrew/opt/',
               '/opt/homebrew/Caskroom/', '/usr/local/Cellar/', '/usr/local/opt/', '/Library/Apple/')
CODE_EXT = re.compile(r'\.(?:py|pyw|pyi|sh|bash|zsh|ksh|fish|command|tool|js|mjs|cjs|jsx|ts|mts|cts|tsx|swift|scpt|applescript|jxa|rb|pl|pm|php|lua|go|rs|c|h|cc|cpp|'
                      r'hpp|m|mm|java|kt|kts|scala|groovy|ps1|r|jl|ex|exs|erl|el|clj|cs|fs|nim|zig|dart|vbs|bat|cmd|json|toml|yaml|yml|ini|cfg|conf|plist|xml|'
                      r'mk|makefile|gradle|cmake|ipynb|service|desktop|workflow|tcl|awk|exp)$', re.I)
PROSE_EXT = re.compile(r'\.(?:md|markdown|txt|rst|adoc|csv|tsv|log|html?|css|svg|tex|org)$', re.I)
MAX_INPUT = 6 * 1024 * 1024
MAX_VIEW = 24 * 1024 * 1024
MAX_FILE = 4 * 1024 * 1024
MAX_FILES = 60
UNK = ('\x01', '\x03', '\x04')                                                  # (in a word: a substitution's output, a variable the guard cannot read,
TAINT = ('\x01', '\x03')                                                        #  a benign unknown (a number, a path from __file__, an argument))


def unk(w): return any(c in w for c in UNK)


def tainted(w): return '\x01' in w or '\x03' in w


# ---------------------------------------------------------------- the checkouts (read from their .git files: no git program runs for this)
def canon(p):
    """a path as this Mac's file system compares it (symlinks resolved; on a Mac case and Unicode form do not count)"""
    try: rp = os.path.realpath(os.path.expanduser(str(p)))
    except (OSError, ValueError): return ''
    return unicodedata.normalize('NFC', rp).lower() if DARWIN else rp


def _gitdir_of(root):
    g = os.path.join(root, '.git')
    if os.path.isdir(g): return g
    try:
        with open(g) as f: m = re.match(r'gitdir:\s*(.+)', f.read(4096).strip())
    except OSError: return None
    if not m: return None
    p = m.group(1).strip()
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(root, p))


def _common_of(gitdir):
    try:
        with open(os.path.join(gitdir, 'commondir')) as f: p = f.read(4096).strip()
        return os.path.normpath(p if os.path.isabs(p) else os.path.join(gitdir, p))
    except OSError: return gitdir


_LAYOUT = {}


def layout():
    """(the main checkout, its git folder, every checkout's root) of the repository that holds this control.py"""
    if 'v' in _LAYOUT: return _LAYOUT['v']
    gd = _gitdir_of(REPO); common = _common_of(gd) if gd else None
    main = os.path.dirname(common) if common and os.path.basename(common) == '.git' else REPO
    roots = [main]
    wt = os.path.join(common, 'worktrees') if common else None
    if wt and os.path.isdir(wt):
        for n in sorted(os.listdir(wt))[:500]:
            try:
                with open(os.path.join(wt, n, 'gitdir')) as f: roots.append(os.path.dirname(f.read(4096).strip()))
            except OSError: pass
    _LAYOUT['v'] = (main, common, roots)
    return _LAYOUT['v']


def safe_git(args, timeout=3):
    """git with nothing of a repository's or the user's config that runs a program (fsmonitor, hooks, filters, pagers), no replace objects"""
    env = dict(PATH='/usr/bin:/bin:/usr/sbin:/sbin', HOME=HOME, LC_ALL='C', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null',
               GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0')
    return subprocess.run(['/usr/bin/git', '-c', 'core.fsmonitor=false', '-c', 'core.hooksPath=/dev/null', '-c', 'core.untrackedCache=false',
                           '-c', 'protocol.allow=never', '--no-replace-objects', '--no-pager'] + list(args),
                          capture_output=True, timeout=timeout, cwd='/', env=env, stdin=subprocess.DEVNULL)


def _blob(data): return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def checkout_of(path):
    """(root, path relative to it) of the checkout (main or a worktree) a path is in, else (None, None)"""
    c = canon(path)
    for r in sorted(layout()[2], key=len, reverse=True):
        rc = canon(r)
        if rc and c.startswith(rc + '/'): return r, os.path.relpath(os.path.realpath(path), os.path.realpath(r))
    return None, None


_TREE = {}


def _main_tree():
    """{path: blob} of main's last commit (one git ls-tree, read safely)"""
    if 'v' not in _TREE:
        main, common, roots = layout()
        t = {}
        try:
            r = safe_git(['--git-dir', common or os.path.join(main, '.git'), 'ls-tree', '-r', '-z', '--full-tree', 'refs/heads/main'], timeout=3)
            for ent in r.stdout.split(b'\0'):
                m = re.match(rb'(\d+) blob ([0-9a-f]{40})\t(.+)$', ent, re.S)
                if m and m.group(1) in (b'100644', b'100755'): t[m.group(3).decode('utf-8', 'surrogateescape')] = m.group(2).decode()
        except (OSError, subprocess.SubprocessError): pass
        _TREE['v'] = t
    return _TREE['v']


def reviewed(path):
    """the file is byte for byte main's committed copy (the coordinator merges main after a review): its exact words still count, its
    structure is not read again"""
    root, rel = checkout_of(path)
    if not rel: return False
    want = _main_tree().get(rel.replace(os.sep, '/'))
    data = _read(path) if want else None
    return bool(data is not None and _blob(data) == want)


def login_file(path):
    """a reviewed file that holds the login module's secret calls: one of LOGIN_FILES, byte for byte the copy beside this running guard (the
    main checkout's, which only the owner changes: they are protected)"""
    root, rel = checkout_of(path)
    if not rel or rel.replace(os.sep, '/') not in LOGIN_FILES: return False
    mine, theirs = _read(path), _read(os.path.join(REPO, rel))
    return mine is not None and mine == theirs


# ---------------------------------------------------------------- the files that enforce the guard, and the places whose code runs without a tool call
_PROT = {}
PROTECTED_RX = re.compile(r'/site-packages/|/dist-packages/|/__pycache__/|\.py[co]$|/sitecustomize\.py$|/usercustomize\.py$|/node_modules/|/\.git/hooks/|'
                          r'/\.claude/settings[^/]*\.json$|/\.mcp\.json$|/library/launchagents/|/library/launchdaemons/|/library/preferences/com\.apple\.terminal\.plist$|'
                          r'/library/preferences/com\.googlecode\.iterm2\.plist$|/library/application support/iterm2/scripts/|/\.claude/plugins/|/\.claude/hooks/')


def _protected():
    if _PROT: return _PROT['f'], _PROT['d']
    files = {os.path.join(REPO, f) for f in GUARD_FILES}
    main, common, roots = layout()
    for base in (REPO, HOME):
        for n in ('settings.json', 'settings.local.json'): files.add(os.path.join(base, '.claude', n))
    files.add(os.path.join(HOME, '.claude.json'))
    if common: files.add(os.path.join(common, 'config'))
    for n in ('.zshrc', '.zshenv', '.zprofile', '.zlogin', '.zlogout', '.bashrc', '.bash_profile', '.bash_login', '.profile', '.bash_logout', '.config/fish/config.fish',
              '.gitconfig', '.pythonrc', '.pythonrc.py', '.npmrc', '.curlrc', '.wgetrc', '.netrc', '.lesskey', '.inputrc', '.vimrc', '.exrc', '.gvimrc', '.emacs',
              '.tmux.conf', '.screenrc', '.sqliterc', '.psqlrc', '.irbrc', '.pryrc', '.perldb', '.gdbinit', '.lldbinit'):
        files.add(os.path.join(HOME, n))
    dirs = [os.path.join(REPO, '.git', 'hooks'), os.path.join(HOME, 'Library', 'LaunchAgents'), os.path.join(HOME, '.claude', 'hooks'), os.path.join(HOME, '.claude', 'plugins'),
            os.path.join(REPO, '.claude', 'hooks'), os.path.join(HOME, '.config', 'fish', 'conf.d'), os.path.join(HOME, '.zshrc.d'), os.path.join(HOME, '.ssh'),
            os.path.join(HOME, '.config', 'git'), os.path.join(HOME, 'Library', 'Python'), os.path.join(HOME, '.local', 'lib')]
    if common: dirs.append(os.path.join(common, 'hooks'))
    tmp = tuple(canon(t) for t in ('/tmp', '/private/tmp', '/var/folders', '/private/var/folders') if t)
    for d in (os.environ.get('PATH') or '').split(':'):                         # (a program put into a folder of PATH runs for every command of its name)
        cd = canon(d) if d and os.path.isabs(d) else ''
        if not cd or cd in ('/', canon(HOME)) or (canon(REPO) + '/').startswith(cd + '/'): continue
        if not cd.startswith(tuple(s.lower().rstrip('/') for s in ('/usr/bin', '/bin', '/usr/sbin', '/sbin', '/System'))) and not cd.startswith(tmp):
            dirs.append(d)
    _PROT['f'] = {canon(p) for p in files if canon(p)}
    _PROT['d'] = tuple(sorted({canon(p) + '/' for p in dirs if canon(p)}))
    return _PROT['f'], _PROT['d']


def protected_paths():
    """the protected files (compared as canon() gives them)"""
    return _protected()[0]


def is_protected(path):
    """a file that enforces the guard, or a place whose code runs without a tool call: changed only by the owner"""
    c = canon(path)
    if not c: return False
    files, dirs = _protected()
    if c in protected_paths() or c.startswith(dirs) or (c + '/') in dirs: return True
    if PROTECTED_RX.search(c): return True
    return _settings_with_guard(path)


def covers_protected(path):
    """the path is a protected file or a folder that holds one (a recursive copy, move or delete there changes it)"""
    c = canon(path)
    if not c: return False
    if is_protected(path): return True
    pre = c.rstrip('/') + '/'
    files, dirs = _protected()
    return any(f.startswith(pre) for f in protected_paths()) or any(d.startswith(pre) for d in dirs) or c in ('/', canon(HOME))


def _settings_with_guard(path):
    """a Claude settings file (any folder's) whose hooks run this guard"""
    if not re.search(r'/\.claude/settings[^/]*\.json$', canon(path)): return False
    data = _read(path) if os.path.exists(path) else None
    return bool(data) and b'control.py' in data


# ---------------------------------------------------------------- normalising a text into the views the rules read
ESC = re.compile(r'\\(x[0-9A-Fa-f]{1,2}|u\{?[0-9A-Fa-f]{4,6}\}?|U[0-9A-Fa-f]{8}|0?[0-7]{1,3}|c[A-Za-z]|[nrtabfve\\\'"? ])')
B64 = re.compile(r'[A-Za-z0-9+/_-]{8,}={0,2}')
HEXRUN = re.compile(r'(?:0x)?(?:[0-9A-Fa-f]{2}(?:[\s:,_-]|\\x|0x|%)?){4,}')
INTS = re.compile(r'(?:(?:0x[0-9a-fA-F]{1,2}|0o?[0-7]{2,3}|\d{1,3})\s*[,;\s]\s*){3,}(?:0x[0-9a-fA-F]{1,2}|0o?[0-7]{2,3}|\d{1,3})')
CHRS = re.compile(r'(?:chr|String\s*\.\s*fromCharCode|fromCharCode|unichr|character|Character|UnicodeScalar|\\char)\s*\(\s*(0x[0-9a-fA-F]+|\d+)', re.I)
LIT = re.compile(r'''("""|\'\'\')((?:(?!\1)[\s\S]){0,20000})\1|"((?:[^"\\\n]|\\.){0,4000})"|'((?:[^'\\\n]|\\.){0,4000})'|`((?:[^`\\]|\\.){0,20000})`''')
PRINTF = re.compile(r'%(?:\d+\$)?[-+ #0]*\d*(?:\.\d+)?[sdcbqiuxXo]')


def _printable(b):
    if not b or len(b) < 3: return ''
    try: s = b.decode('utf-8')
    except UnicodeDecodeError: return ''
    good = sum(1 for c in s if (c.isprintable() and ord(c) < 0x2000) or c in '\n\r\t')
    letters = sum(1 for c in s if c.isalpha())
    return s if good >= 0.95 * len(s) and letters >= 0.4 * len(s) else ''


def unescape(s):
    if '\\' not in s: return s
    def one(m):
        e = m.group(1)
        try:
            if e[0] == 'x': return chr(int(e[1:], 16))
            if e[0] == 'u': return chr(int(e[1:].strip('{}'), 16))
            if e[0] == 'U': return chr(int(e[1:], 16))
            if e[0] == 'c': return chr(ord(e[1].upper()) ^ 64)
            if e[0] in '01234567': return chr(int(e, 8))
        except (ValueError, OverflowError): return m.group(0)
        return {'n': '\n', 'r': '\r', 't': '\t', 'a': '\a', 'b': '\b', 'f': '\f', 'v': '\v', 'e': '\x1b'}.get(e, e)
    return ESC.sub(one, s)


def decodes(s, short=8, tried=None):
    """the blobs in a text, decoded: base64 (standard and URL-safe), hex, character-code lists, chr() runs, URL and HTML escapes. A blob must
    decode to mostly letters (noise is dropped); in a long text a base64 word has 16 characters or more and a digit, +, / or ="""
    out = []
    tried = tried if tried is not None else set()
    for m in itertools.islice(B64.finditer(s), 600):
        t = m.group(0)
        if len(t) < short or t in tried or (short > 8 and not re.search(r'[0-9+/=]', t)): continue
        tried.add(t)
        for alt in (t, t.replace('-', '+').replace('_', '/')):
            core = alt.rstrip('=')
            if len(core) % 4 == 1: core = core[:-1]
            try: d = _printable(base64.b64decode(core + '=' * (-len(core) % 4), validate=True))
            except (binascii.Error, ValueError): d = ''
            if d: out.append(d); break
    for m in itertools.islice(HEXRUN.finditer(s), 400):
        h = re.sub(r'0x|\\x|[\s:,_%-]', '', m.group(0))
        if len(h) >= 6 and len(h) % 2 == 0:
            try: d = _printable(bytes.fromhex(h))
            except ValueError: d = ''
            if d: out.append(d)
    for m in itertools.islice(INTS.finditer(s), 200):
        try:
            vals = [int(x, 0) if x.lower().startswith('0x') else (int(x.lstrip('0o') or '0', 8) if re.match(r'0o?[0-7]{2,3}$', x) and len(x) > 2 else int(x))
                    for x in re.split(r'[,;\s]+', m.group(0).strip()) if x]
        except ValueError: continue
        if len(vals) >= 4 and all(32 <= v < 127 for v in vals):
            d = ''.join(chr(v) for v in vals)
            if sum(c.isalpha() for c in d) >= 0.5 * len(d): out.append(d)
    cs = []
    for m in CHRS.finditer(s):
        try: cs.append(chr(int(m.group(1), 0)))
        except (ValueError, OverflowError): pass
    if len(cs) >= 3: out.append(''.join(cs))
    for m in itertools.islice(re.finditer(r'[^\s\'"`<>]*(?:%[0-9A-Fa-f]{2}){2,}[^\s\'"`<>]*', s), 200):          # (URL escapes: the escaped words only)
        out.append(urllib.parse.unquote(m.group(0)))
    for m in itertools.islice(re.finditer(r'(?:&#x?[0-9A-Fa-f]{1,6};){2,}', s), 200):          # (HTML character references)
        out.append(html.unescape(m.group(0)))
    return out


def literals(s):
    """the string literals of a text (shell, Python, JS, Swift, AppleScript)"""
    out = []
    for m in LIT.finditer(s):
        out.append(next(g for g in (m.group(2), m.group(3), m.group(4), m.group(5)) if g is not None))
        if len(out) >= 6000: break
    return out


SMALL = 64 * 1024


_ANALYZED = {}


def analyze(text, depth=0, limit=None):
    """(views, decoded blobs, literals) of a text. The views: itself, unescaped, quotes and backslashes gone, compatibility forms, its literals
    joined, its blobs decoded (and what they hold), reversed and rot13 (a long text: its literals only, as the blobs a program hides are there)"""
    key = (depth, len(text), hash(text), limit)
    got = _ANALYZED.get(key)
    if got is not None: return got
    if len(_ANALYZED) > 256: _ANALYZED.clear()
    got = _analyze(text, depth, limit or SMALL)
    _ANALYZED[key] = got
    return got


def _analyze(text, depth=0, limit=SMALL):
    out, seen = [], set()
    in_time()

    def add(t):
        if t and t not in seen and len(seen) < 3000: seen.add(t); out.append(t); return True
        return False
    small = len(text) <= limit
    add(text)
    base = [text]
    for t in (unescape(text), re.sub(r'\\(.)', r'\1', re.sub(r'\\\n', '', re.sub(r'(?<!\\)["\'`]', '', text)))):
        if add(t): base.append(t)
    if any(ord(c) > 127 for c in text[:200000]):
        k = unicodedata.normalize('NFKC', text)                                 # (fullwidth and other compatibility forms: Python reads ｓｙｓｔｅｍ as system)
        if add(k): base.append(k)
    lits = literals(text)
    if lits:
        for t in (''.join(lits), ' '.join(lits), ''.join(unescape(p) for p in lits)):
            if add(t): base.append(t)
    decoded, tried = [], set()
    for b in (base if small else base[-3:] if lits else base[:1]):
        decoded += decodes(b, 8 if small else 16, tried)
    for d in decoded:
        if add(d) and depth < 2 and len(d) >= 8:
            for t in analyze(d, depth + 1)[0]: add(t)
    flips = base if small else ['\n'.join(p for p in lits if len(p) <= 400)]
    for b in flips + decoded:
        add(b[::-1]); add(codecs.encode(b, 'rot13'))
    return out, decoded, lits


def views(text, depth=0): return analyze(text, depth)[0]


def squash(t): return re.sub(r'[^a-z0-9]+', '', t.lower())


def match_rules(texts, tier_b=True, what='it', prose=False):
    """the first rule any of these texts breaks, or None (one search per rule over them all). prose: a note (an application's name is a name)"""
    if not texts: return None
    blob = '\n\x00\n'.join(texts); low = blob.lower()
    for name, rx, words in A_RULES:
        if prose and name in CODE_ONLY: continue
        if any(w in low for w in words) and rx.search(blob): return name
    sq = ' '.join(squash(t) for t in texts)
    for name, rx, words in A_SQUASHED:
        if prose and name in CODE_ONLY: continue
        if any(w in sq for w in words) and rx.search(sq): return name
    if tier_b:
        for name, rx, words in B_RULES:
            if any(w in low for w in words) and rx.search(blob): return name
    return None


def literal_groups(text):
    """the strings a program builds from literals: each literal, pieces joined with + or .. or side by side, a list joined, a literal reversed"""
    groups = set()
    for m in re.finditer(r'''((?:(?:"[^"\n]{0,200}"|'[^'\n]{0,200}'|`[^`\n]{0,200}`)\s*(?:\+|\.\.|,|\s)\s*){0,12}(?:"[^"\n]{0,200}"|'[^'\n]{0,200}'|`[^`\n]{0,200}`))''', text):
        for run in re.split(r'''(?<=["'`])\s*,\s*(?=["'`])''', m.group(1)):          # (joined with + .. or side by side; a comma: the next item)
            pieces = re.findall(r'''"([^"\n]*)"|'([^'\n]*)'|`([^`\n]*)`''', run)
            vals = [unescape(a or b or c) for a, b, c in pieces]
            groups.add(''.join(vals)); groups.update(vals)
        pieces = re.findall(r'''"([^"\n]*)"|'([^'\n]*)'|`([^`\n]*)`''', m.group(1))
        groups.add(''.join(unescape(a or b or c) for a, b, c in pieces))
    for m in re.finditer(r'''\[([^\[\]]{0,400})\]\s*(?:\.reverse\(\)\s*)?(?:\.join|\)\.join|\.reduce)''', text):
        vals = [unescape(a or b) for a, b in re.findall(r'''"([^"\n]*)"|'([^'\n]*)'|''', m.group(1)) if a or b]
        groups.add(''.join(vals)); groups.add(''.join(reversed(vals)))
    for m in re.finditer(r'''["']([^"'\n]{2,200})["']\s*(?:\[\s*::\s*-1\s*\]|\.split\(\s*["']{2}\s*\)\s*\.reverse\(\)\s*\.join)''', text):
        groups.add(m.group(1)[::-1])
    return groups


PATHISH = re.compile(r'''(?:~|\.{1,2})?/?[\w.@+-]+(?:/[\w.@+ -]+)*\.[A-Za-z0-9]{1,10}|(?:~|/)[\w.@+-]+(?:/[\w.@+-]+)+''')


def named_paths(text):
    """the file names a text holds (in its views and in the strings it builds): a script may read one and run it"""
    out = []
    for v in views(text)[:6] + sorted(literal_groups(text)):
        out += [m.group(0).strip() for m in PATHISH.finditer(v)]
    return list(dict.fromkeys(out))[:MAX_FILES * 2]


def code_combos(text, tier_b=True):
    """names built at run time that the plain rules miss: the security tool started by a program, the Security framework loaded through an FFI,
    the login module imported by a computed name"""
    groups = literal_groups(text)
    for g in list(groups):
        groups.add(g.strip()); groups.add(codecs.encode(g, 'rot13'))
    spawn, ffi, dyn = SPAWN.search(text), FFI.search(text), DYN_IMPORT.search(text)
    for g in groups:
        gl = g.strip().lower()
        if spawn and (gl == 'security' or gl.endswith('/security') or re.match(r'(?:/usr/bin/)?security\s+\S', gl) or '/usr/bin/security' in gl):
            return 'a program starts the security tool'
        if ffi and (gl in ('security', 'security.framework') or 'security.framework' in gl or gl.endswith('/security') or re.fullmatch(r'sec(?:item|keychain)\w+', gl)):
            return 'the Security framework'
        if tier_b and dyn and (gl in ('logins', 'logins.py') or gl.endswith('/logins.py') or gl.endswith('/logins')):
            return 'the builder\'s login module'
        if 'own-everything:' in gl:
            return 'the saved logins\' name'
    return None


HIDDEN = re.compile(r'(?i)(?:^|[\s/\'"`(\[,;|&])(?:security|logins)(?:$|[\s\'"`),\];|&.])|sec(?:item|keychain)')
UNSAFE_SUB = re.compile(r'(?<![\w-])(?:find-key|(?:un)?lock-keychain|(?:delete|add)-(?:generic|internet)-password|create-keychain|delete-keychain|'
                        r'set-keychain-(?:settings|password)|create-keypair|add-certificates|delete-(?:certificate|identity)|[gs]et-identity-preference|create-db|'
                        r'install-mds|(?:add|remove)-trusted-cert|user-trust-settings-enable|trust-settings-(?:export|import)|authorizationdb|'
                        r'execute-with-privileges|create-filevaultmaster-keychain|platformsso)(?![\w-])')
BUILT = re.compile(r'(?<![\w.])chr\s*\((?:[^()]|\([^()]*\))*[-+^*%](?:[^()]|\([^()]*\))*\)|fromCharCode\s*\((?:[^()]|\([^()]*\))*[-+^*%]|charCodeAt|'
                   r'\^\s*(?:0x[0-9a-f]+|\d+)\s*(?:for\b|\))|(?:codecs\s*\.\s*decode|\.decode|\.encode)\s*\([^()]*[\'"]rot|maketrans|(?:marshal|pickle)\s*\.\s*loads|'
                   r'decompress\s*\(\s*(?:base64|b64|binascii|bytes\s*\.\s*fromhex|codecs|bytearray)[\s\S]{0,400}(?:os\s*\.\s*system|shell\s*=\s*True|popen|\bexec\s*\()', re.I)
DYNEXEC = re.compile(r'(?<![\w.$])(?:exec|eval|execfile)\s*\(\s*(?![\'"])|(?<![\w.$])compile\s*\(\s*(?![\'"]|r[\'"])|\brunpy\b|run_path\s*\(|SourceFileLoader|'
                     r'spec_from_file_location|load_source\s*\(|import_module\s*\(\s*(?![\'"])|__import__\s*\(\s*(?![\'"])|new\s+Function\s*\(|'
                     r'(?<![\w.])Function\s*\(\s*(?![\'"])|\bvm\s*\.\s*(?:run\w*|compile\w*|Script)|(?<![\w.])require\s*\(\s*(?![\'"])')


def scan(text, tier_b=True, strict=True, running=False, prose=False, limit=None):
    """tier A (and B) in every view of a text; strict (a command, new code, a script about to run): then the run-time combinations, a name
    hidden in a blob, a name built at run time next to a program start, an FFI or a computed import; running (a command, a script about to run):
    code that runs code it does not hold (exec, eval, a computed import: the guard cannot read it)"""
    if not text: return None
    if len(text) > MAX_VIEW // 4: raise Refuse('a text too large to check')
    vs, decoded, lits = analyze(text, 0, limit)
    hit = match_rules(vs, tier_b, prose=prose)
    if hit or not strict: return hit
    if running and DYNEXEC.search(text): return 'code that runs code it does not hold (the guard cannot read it)'
    blob = '\n\x00\n'.join(vs)
    if re.search(r'(?i)(?<![\w-])security(?![\w-])', blob) and UNSAFE_SUB.search(blob): return 'the security tool changes or unlocks a keychain'
    for v in (vs[:8] if len(text) <= SMALL else vs[:1]):
        hit = code_combos(v, tier_b)
        if hit: return hit
    safe = re.compile(r'(?i)security\s+(?:%s)\b' % '|'.join(re.escape(x) for x in sorted(SAFE_SECURITY)))
    for d in decoded + [t[::-1] for t in lits if len(t) <= 400] + [codecs.encode(t, 'rot13') for t in lits if len(t) <= 400]:
        if HIDDEN.search(d) and not safe.search(d):
            return 'a program starts the security tool or the login module from a hidden name'
    if BUILT.search(text) and (SPAWN.search(text) or FFI.search(text) or re.search(r'getattr\s*\(|__dict__|__import__|\bvars\s*\(|globals\s*\(', text)):
        return 'a program builds a name at run time and starts it (the guard cannot read what it starts)'
    return None


# ============================================================================ 1b. CODE: what a program starts, loads or runs must be readable now
class _U:
    """an unknown value: lvl 1 benign (a number, a path from __file__, an argument, a folder's listing), 2 made at run time from text the guard
    cannot read (a transform of an unknown, the network, a file's or a program's output, stdin); kind 'num' (a number) or 'quoted' (shlex.quote)"""
    __slots__ = ('lvl', 'kind')

    def __init__(self, lvl, kind=None): self.lvl, self.kind = lvl, kind


U1, U2, UNUM, UQ, UXF, UNET = _U(1), _U(2), _U(1, 'num'), _U(1, 'quoted'), _U(2, 'xf'), _U(2, 'net')          # (UXF: a transform of values the guard saw; UNET: the network)


class _K:
    __slots__ = ('v',)

    def __init__(self, v): self.v = v


class _Alt:
    __slots__ = ('opts',)

    def __init__(self, opts): self.opts = opts


class _Seq:
    __slots__ = ('items', 'rest')

    def __init__(self, items, rest=None): self.items, self.rest = list(items), rest


class _Map:
    __slots__ = ('items', 'rest')

    def __init__(self, items, rest=None): self.items, self.rest = dict(items), rest


class _Ref:
    """a module, a function or an attribute of one ('os', 'os.system', 'local:f', 'lambda', 'method' bound to a value, 'ffi:<lib>')"""
    __slots__ = ('q', 'node', 'bound')

    def __init__(self, q, node=None, bound=None): self.q, self.node, self.bound = q, node, bound


class _File:
    __slots__ = ('path', 'mode')

    def __init__(self, path, mode): self.path, self.mode = path, mode


class _P(str):
    """a pathlib path, as its text"""


class _NoEval(Exception):
    pass


def _lvl(v, d=0):
    if d > 30: return 2
    if isinstance(v, (_K, _Ref, _File)) or v is None: return 0
    if isinstance(v, _U): return v.lvl
    if isinstance(v, _Alt): return max([_lvl(o, d + 1) for o in v.opts] or [0])
    if isinstance(v, _Seq): return max([_lvl(i, d + 1) for i in v.items] + [_lvl(v.rest, d + 1) if v.rest is not None else 0])
    if isinstance(v, _Map): return max([_lvl(i, d + 1) for i in v.items.values()] + [_lvl(v.rest, d + 1) if v.rest is not None else 0])
    return 2


def _opts(v): return v.opts if isinstance(v, _Alt) else [v]


def _join(vals):
    out = []
    for v in vals:
        for o in _opts(v):
            if isinstance(o, _K) and any(isinstance(x, _K) and type(x.v) is type(o.v) and x.v == o.v for x in out): continue
            if not any(o is x for x in out): out.append(o)
    if not out: return U1
    if len(out) == 1: return out[0]
    if len(out) > 48: return _unknown(*out)
    return _Alt(out)


def _src(v, d=0):
    """an unknown that comes from outside the program's text (the network, a file, stdin, another program, a substitution), not a transform"""
    if d > 30: return True
    if isinstance(v, _U): return v.lvl >= 2 and v.kind != 'xf'
    if isinstance(v, _Alt): return any(_src(o, d + 1) for o in v.opts)
    if isinstance(v, _Seq): return any(_src(i, d + 1) for i in v.items) or (v.rest is not None and _src(v.rest, d + 1))
    if isinstance(v, _Map): return any(_src(i, d + 1) for i in v.items.values()) or (v.rest is not None and _src(v.rest, d + 1))
    return False


def _net(v, d=0):
    """an unknown that comes from the network"""
    if d > 30: return True
    if isinstance(v, _U): return v.kind == 'net'
    if isinstance(v, _Alt): return any(_net(o, d + 1) for o in v.opts)
    if isinstance(v, _Seq): return any(_net(i, d + 1) for i in v.items) or (v.rest is not None and _net(v.rest, d + 1))
    if isinstance(v, _Map): return any(_net(i, d + 1) for i in v.items.values()) or (v.rest is not None and _net(v.rest, d + 1))
    if isinstance(v, _File): return _net(v.path)
    return False


def _unknown(*vals, lvl=1):
    l = max([lvl] + [_lvl(v) for v in vals])
    if l >= 2: return UNET if any(_net(v) for v in vals) else (U2 if any(_src(v) for v in vals) else UXF)
    return U1


def _conc(v, d=0):
    """the Python value of a fully known value (one option), else raise _NoEval"""
    if d > 12: raise _NoEval()
    if isinstance(v, _K): return v.v
    if isinstance(v, _Seq) and v.rest is None: return [_conc(i, d + 1) for i in v.items]
    if isinstance(v, _Map) and v.rest is None: return {k: _conc(x, d + 1) for k, x in v.items.items()}
    raise _NoEval()


def _strs(v):
    """the strings a value can be, when every option is a known string (bytes read as Latin-1), else None"""
    out = []
    for o in _opts(v):
        if isinstance(o, _K) and isinstance(o.v, str): out.append(str(o.v))
        elif isinstance(o, _K) and isinstance(o.v, (bytes, bytearray)): out.append(bytes(o.v).decode('latin-1'))
        else: return None
    return out


def _small(x):
    if isinstance(x, (str, bytes, bytearray, list, tuple, dict)) and len(x) > 400000: raise _NoEval()
    if isinstance(x, int) and not isinstance(x, bool) and abs(x) > 1 << 64: raise _NoEval()
    return x


def _inflate(data, fn):
    d = fn()
    out = d.decompress(data, 1 << 20)
    return out


def _codec(x, name='utf-8', *a):
    n = str(name).lower().replace('-', '_')
    if n in ('rot13', 'rot_13'): return codecs.encode(x, 'rot13')
    if n in ('hex', 'hex_codec'): return binascii.unhexlify(x) if isinstance(x, (bytes, bytearray)) or re.fullmatch(r'[0-9a-fA-F]*', str(x)) else binascii.hexlify(x)
    if n in ('base64', 'base64_codec', 'base_64'): return base64.b64decode(x)
    if n in ('zlib', 'zlib_codec', 'zip'): return _inflate(bytes(x), zlib.decompressobj)
    if n in ('utf_8', 'utf8', 'ascii', 'latin_1', 'latin1', 'iso8859_1', 'utf_16', 'utf_16_le', 'utf_16_be', 'unicode_escape', 'raw_unicode_escape', 'idna', 'punycode'):
        return codecs.decode(x, n) if isinstance(x, (bytes, bytearray)) else codecs.encode(x, n)
    raise _NoEval()


def _codec_enc(x, name='utf-8', *a):
    n = str(name).lower().replace('-', '_')
    if n in ('rot13', 'rot_13'): return codecs.encode(x, 'rot13')
    if n in ('hex', 'hex_codec'): return binascii.hexlify(x if isinstance(x, bytes) else str(x).encode())
    if n in ('base64', 'base64_codec'): return base64.b64encode(x if isinstance(x, bytes) else str(x).encode())
    return codecs.encode(x, n) if isinstance(x, str) else bytes(x)


def _pjoin(*a): return _P(os.path.join(*[str(x) for x in a]))


PURE = {                                                                        # (the calls the guard evaluates on known values: pure, bounded)
    'builtins.chr': chr, 'builtins.ord': ord, 'builtins.str': lambda *a, **k: str(*a, **k) if not a or not isinstance(a[0], (bytes, bytearray)) or k or len(a) > 1 else str(a[0]),
    'builtins.int': int, 'builtins.float': float, 'builtins.bool': bool, 'builtins.len': len, 'builtins.list': list, 'builtins.tuple': list,
    'builtins.reversed': lambda x: list(reversed(x)), 'builtins.sorted': lambda x, **k: sorted(x), 'builtins.bytes': lambda *a: bytes(*a) if not a or not isinstance(a[0], int) else _raise(),
    'builtins.bytearray': lambda *a: bytes(bytearray(*a)) if not a or not isinstance(a[0], int) else _raise(), 'builtins.hex': hex, 'builtins.oct': oct, 'builtins.bin': bin,
    'builtins.abs': abs, 'builtins.min': min, 'builtins.max': max, 'builtins.sum': lambda x, s=0: sum(x, s), 'builtins.repr': repr, 'builtins.format': format,
    'builtins.round': round, 'builtins.range': lambda *a: list(range(*a)) if len(range(*a)) <= 20000 else _raise(), 'builtins.set': lambda *a: sorted(set(*a), key=repr),
    'builtins.dict': dict, 'builtins.zip': lambda *a: [list(t) for t in zip(*a)], 'builtins.enumerate': lambda x, s=0: [[i + s, y] for i, y in enumerate(x)],
    'builtins.ascii': ascii, 'builtins.divmod': lambda a, b: list(divmod(a, b)), 'builtins.pow': lambda a, b, m=None: pow(a, b, m) if abs(b) < 256 else _raise(),
    'base64.b64decode': lambda x, *a, **k: base64.b64decode(x, *a, **k), 'base64.urlsafe_b64decode': base64.urlsafe_b64decode, 'base64.standard_b64decode': base64.standard_b64decode,
    'base64.b32decode': base64.b32decode, 'base64.b16decode': lambda x, *a: base64.b16decode(x, True), 'base64.a85decode': base64.a85decode, 'base64.b85decode': base64.b85decode,
    'base64.decodebytes': base64.decodebytes, 'base64.decodestring': base64.decodebytes, 'base64.b64encode': base64.b64encode, 'base64.urlsafe_b64encode': base64.urlsafe_b64encode,
    'base64.b32encode': base64.b32encode, 'base64.b16encode': base64.b16encode, 'base64.encodebytes': base64.encodebytes, 'base64.a85encode': base64.a85encode, 'base64.b85encode': base64.b85encode,
    'binascii.unhexlify': binascii.unhexlify, 'binascii.a2b_hex': binascii.a2b_hex, 'binascii.a2b_base64': binascii.a2b_base64, 'binascii.hexlify': binascii.hexlify,
    'binascii.b2a_hex': binascii.b2a_hex, 'binascii.b2a_base64': binascii.b2a_base64, 'binascii.a2b_qp': binascii.a2b_qp, 'binascii.a2b_uu': binascii.a2b_uu,
    'codecs.decode': _codec, 'codecs.encode': _codec_enc, 'zlib.decompress': lambda x, *a: _inflate(bytes(x), zlib.decompressobj), 'zlib.compress': lambda x, *a: zlib.compress(bytes(x)),
    'gzip.decompress': lambda x: _raise(), 'bz2.decompress': lambda x: _raise(), 'lzma.decompress': lambda x: _raise(),
    'bytes.fromhex': bytes.fromhex, 'builtins.bytes.fromhex': bytes.fromhex, 'bytearray.fromhex': bytes.fromhex, 'builtins.bytearray.fromhex': bytes.fromhex,
    'str.maketrans': str.maketrans, 'builtins.str.maketrans': str.maketrans, 'bytes.maketrans': bytes.maketrans, 'builtins.bytes.maketrans': bytes.maketrans,
    'str.join': lambda s, x: s.join(x), 'builtins.str.join': lambda s, x: s.join(x), 'str.replace': lambda s, *a: s.replace(*a), 'builtins.str.replace': lambda s, *a: s.replace(*a),
    'str.lower': str.lower, 'str.upper': str.upper, 'builtins.str.lower': str.lower, 'builtins.str.upper': str.upper,
    'urllib.parse.unquote': urllib.parse.unquote, 'urllib.parse.unquote_plus': urllib.parse.unquote_plus, 'urllib.parse.quote': urllib.parse.quote,
    'urllib.parse.quote_plus': urllib.parse.quote_plus, 'urllib.parse.unquote_to_bytes': urllib.parse.unquote_to_bytes, 'urllib.parse.urljoin': urllib.parse.urljoin,
    'html.unescape': html.unescape, 'html.escape': html.escape, 'json.loads': lambda x, **k: json.loads(x), 'json.dumps': lambda x, **k: json.dumps(x),
    'shlex.split': lambda x, **k: __import__('shlex').split(x), 'shlex.quote': lambda x: __import__('shlex').quote(x), 'shlex.join': lambda x: __import__('shlex').join(x),
    'os.path.join': _pjoin, 'os.path.dirname': lambda p: type(p)(os.path.dirname(p)), 'os.path.basename': lambda p: os.path.basename(p), 'os.path.abspath': os.path.abspath,
    'os.path.normpath': os.path.normpath, 'os.path.realpath': os.path.realpath, 'os.path.expanduser': os.path.expanduser, 'os.path.splitext': lambda p: list(os.path.splitext(p)),
    'os.path.split': lambda p: list(os.path.split(p)), 'os.fspath': lambda p: str(p), 'os.fsdecode': os.fsdecode, 'os.fsencode': os.fsencode, 'os.path.relpath': os.path.relpath,
    'posixpath.join': _pjoin, 'posixpath.dirname': os.path.dirname, 'posixpath.basename': os.path.basename,
    'pathlib.Path': lambda *a: _pjoin(*a) if a else _P('.'), 'pathlib.PurePath': lambda *a: _pjoin(*a), 'pathlib.PosixPath': lambda *a: _pjoin(*a),
    'pathlib.PurePosixPath': lambda *a: _pjoin(*a), 'textwrap.dedent': lambda s: __import__('textwrap').dedent(s), 'string.capwords': string.capwords,
    'operator.add': lambda a, b: a + b, 'operator.concat': lambda a, b: a + b, 'operator.xor': lambda a, b: a ^ b, 'operator.sub': lambda a, b: a - b,
    'functools.reduce': None, 'itertools.chain': lambda *a: list(itertools.chain(*a)), 'shutil.which': lambda x, *a, **k: x,
    'builtins.map': None, 'builtins.filter': None,
}
TRANSFORMS = {'builtins.chr', 'builtins.ord', 'builtins.bytes', 'builtins.bytearray', 'builtins.reversed', 'builtins.map', 'builtins.filter', 'builtins.int',
              'base64.', 'binascii.', 'codecs.', 'zlib.', 'gzip.', 'bz2.', 'lzma.', 'bytes.fromhex', 'builtins.bytes.fromhex', 'str.maketrans', 'builtins.str.maketrans',
              'urllib.parse.unquote', 'html.unescape', 'json.loads', 'functools.reduce', 'operator.xor', 'marshal.', 'pickle.', 'str.replace', 'builtins.str.replace',
              'str.join', 'builtins.str.join'}
NUMERIC = {'builtins.int', 'builtins.float', 'builtins.len', 'builtins.abs', 'builtins.round', 'builtins.sum', 'builtins.min', 'builtins.max', 'builtins.hash',
           'os.getpid', 'os.getppid', 'os.getuid', 'time.time', 'time.monotonic', 'time.perf_counter', 'random.randint', 'random.random', 'math.'}


def _raise(): raise _NoEval()


def _is_transform(q): return any(q == t or (t.endswith('.') and q.startswith(t)) for t in TRANSFORMS)


STR_METHODS = {'replace', 'join', 'split', 'rsplit', 'strip', 'lstrip', 'rstrip', 'lower', 'upper', 'title', 'capitalize', 'casefold', 'swapcase', 'translate',
               'format', 'encode', 'decode', 'startswith', 'endswith', 'find', 'rfind', 'index', 'rindex', 'count', 'zfill', 'center', 'ljust', 'rjust',
               'partition', 'rpartition', 'removeprefix', 'removesuffix', 'splitlines', 'expandtabs', 'hex', 'isdigit', 'isalpha', 'isalnum', 'isspace',
               'islower', 'isupper', 'format_map', 'maketrans', 'get', 'keys', 'values', 'items', 'copy', 'as_posix', 'resolve', 'absolute', 'expanduser',
               'joinpath', 'with_name', 'with_suffix', 'with_stem', 'relative_to'}
STR_TRANSFORM = {'replace', 'translate', 'swapcase', 'maketrans', 'decode', 'encode', 'join'}
# ---- the calls the guard reads (qualified as the code's imports give them)
SHELL_SINKS = {'os.system', 'os.popen', 'subprocess.getoutput', 'subprocess.getstatusoutput', 'commands.getoutput', 'commands.getstatusoutput',
               'asyncio.create_subprocess_shell', 'platform.popen', 'pexpect.run', 'pexpect.spawn', 'pexpect.spawnu', 'pexpect.popen_spawn.PopenSpawn',
               'os.popen2', 'os.popen3', 'os.popen4', 'popen2.popen2', 'popen2.popen3'}
EXEC_SINKS = {'subprocess.run', 'subprocess.call', 'subprocess.check_call', 'subprocess.check_output', 'subprocess.Popen', 'pty.spawn',
              'asyncio.create_subprocess_exec', 'os.execv', 'os.execve', 'os.execvp', 'os.execvpe', 'os.execl', 'os.execle', 'os.execlp', 'os.execlpe',
              'os.spawnv', 'os.spawnve', 'os.spawnvp', 'os.spawnvpe', 'os.spawnl', 'os.spawnle', 'os.spawnlp', 'os.spawnlpe', 'os.posix_spawn', 'os.posix_spawnp',
              'os.startfile', 'distutils.spawn.spawn', 'sh.Command', 'multiprocessing.util.spawnv_passfds', '_posixsubprocess.fork_exec', 'subprocess._fork_exec'}
CODE_SINKS = {'builtins.exec', 'builtins.eval', 'builtins.compile', 'builtins.execfile', 'code.InteractiveInterpreter', 'code.InteractiveConsole', 'code.interact',
              'code.compile_command', 'codeop.compile_command', 'types.FunctionType', 'types.CodeType', 'builtins.breakpoint', 'pdb.run', 'pdb.runeval',
              'pdb.runcall', 'timeit.timeit', 'timeit.repeat', 'timeit.Timer', 'cProfile.run', 'profile.run', 'trace.Trace', 'doctest.run_docstring_examples',
              'doctest.testmod', 'doctest.testfile'}
IMPORT_SINKS = {'builtins.__import__', 'importlib.import_module', 'importlib.__import__', 'importlib.reload', 'pkgutil.get_importer', 'pkgutil.resolve_name',
                'pydoc.locate', 'importlib.util.find_spec'}
LOAD_SINKS = {'runpy.run_path', 'runpy.run_module', 'importlib.util.spec_from_file_location', 'importlib.machinery.SourceFileLoader',
              'importlib.machinery.SourcelessFileLoader', 'importlib.machinery.ExtensionFileLoader', 'imp.load_source', 'imp.load_compiled', 'imp.load_dynamic',
              'imp.load_module', 'imp.load_package', 'zipimport.zipimporter', 'site.addsitedir', 'site.addpackage', 'importlib.util.spec_from_loader'}
PICKLE_SINKS = {'pickle.loads', 'pickle.load', 'pickle.Unpickler', '_pickle.loads', '_pickle.load', 'cPickle.loads', 'cPickle.load', 'marshal.loads', 'marshal.load',
                'shelve.open', 'dill.loads', 'dill.load', 'cloudpickle.loads', 'cloudpickle.load', 'jsonpickle.decode', 'yaml.unsafe_load', 'yaml.full_load',
                'yaml.load_all', 'pandas.read_pickle', 'numpy.load', 'joblib.load', 'torch.load'}
FFI_MODULES = ('ctypes', '_ctypes', 'cffi', '_cffi_backend', 'objc', 'Foundation', 'AppKit', 'CoreFoundation', 'Cocoa', 'Quartz', 'ScriptingBridge',
               'LocalAuthentication', 'Security', 'PyObjCTools', 'rubicon', 'CoreServices', 'LaunchServices', 'SystemConfiguration', 'pyobjc', 'gi',
               'jnius', '_posixsubprocess', 'posix', 'nt', '_winapi', 'msvcrt', 'winreg', 'win32api', 'Carbon', 'OSAKit', 'Automator', 'CFNetwork')
FFI_LOADS = {'ctypes.CDLL', 'ctypes.PyDLL', 'ctypes.cdll.LoadLibrary', 'ctypes.pydll.LoadLibrary', 'ctypes.LibraryLoader', 'ctypes.util.find_library',
             '_ctypes.dlopen', 'ctypes.WinDLL', 'ctypes.OleDLL', 'objc.loadBundle', 'objc.loadBundleFunctions', 'objc.loadBundleVariables', 'objc.lookUpClass',
             'objc.pathForFramework', 'objc.ObjCLazyModule', 'objc.dyld_framework', 'objc.dyld_library', 'Foundation.NSBundle.bundleWithPath_',
             'Foundation.NSClassFromString', 'objc.getClassList', 'cffi.FFI'}
DANGER_SYMS = re.compile(r'^(?:system|popen|pclose|exec\w*|posix_spawn\w*|fork|vfork|dlopen|dlsym|NSTask|NSAppleScript|NSUserAppleScriptTask|Sec\w+|'
                         r'_?NSGetExecutablePath|task_for_pid|ptrace|mach_vm_\w+|vm_read\w*|AuthorizationExecuteWithPrivileges|SMJobBless|LSOpen\w*|'
                         r'performSelector\w*|NSClassFromString|objc_\w+|sel_\w+|class_\w+|method_\w+)$')
WRITE_SINKS = {'builtins.open': 'open', 'io.open': 'open', 'codecs.open': 'open', 'os.open': 'osopen', 'os.remove': 'p0', 'os.unlink': 'p0', 'os.rmdir': 'p0',
               'os.removedirs': 'p0r', 'os.rename': 'p01', 'os.renames': 'p01', 'os.replace': 'p01', 'os.symlink': 'p1', 'os.link': 'p1', 'os.truncate': 'p0',
               'os.chmod': 'p0', 'os.lchmod': 'p0', 'os.chown': 'p0', 'os.lchown': 'p0', 'os.chflags': 'p0', 'os.lchflags': 'p0', 'os.utime': 'p0',
               'os.mkfifo': 'p0', 'os.mknod': 'p0', 'shutil.copy': 'p1', 'shutil.copy2': 'p1', 'shutil.copyfile': 'p1', 'shutil.copymode': 'p1',
               'shutil.copystat': 'p1', 'shutil.copytree': 'p1r', 'shutil.move': 'p01r', 'shutil.rmtree': 'p0r', 'shutil.chown': 'p0',
               'shutil.unpack_archive': 'p1r', 'urllib.request.urlretrieve': 'p1', 'tarfile.extractall': 'p0r', 'os.makedirs': None, 'os.mkdir': None}
PATH_WRITES = {'write_text': 'self', 'write_bytes': 'self', 'touch': 'self', 'unlink': 'self', 'rmdir': 'self', 'rename': 'selfp0', 'replace': 'selfp0',
               'symlink_to': 'self', 'hardlink_to': 'self', 'link_to': 'p0', 'chmod': 'self', 'lchmod': 'self'}
ENV_SINKS = {'os.putenv', 'os.environ.update', 'os.environ.setdefault', 'os.environ.__setitem__', 'os.unsetenv'}
DANGER_MODULES = {'os', 'posix', 'nt', 'subprocess', 'pty', 'ctypes', '_ctypes', 'cffi', 'builtins', '__builtin__', 'importlib', 'imp', 'runpy', 'pickle',
                  'marshal', 'shelve', 'code', 'codeop', 'pexpect', 'sh', 'plumbum', 'objc', 'Foundation', 'AppKit', 'logins', '_posixsubprocess', 'commands',
                  'asyncio.subprocess', 'multiprocessing', 'webbrowser', 'pdb', 'timeit'}
DUNDER = {'__subclasses__', '__globals__', '__builtins__', '__code__', '__closure__', 'func_globals', 'f_globals', 'f_builtins', 'f_locals', 'gi_frame',
          'cr_frame', 'ag_frame', 'tb_frame', 'f_back', '__getattribute__', '__loader__', '__reduce_ex__', '__reduce__', '__setstate__', '__init_subclass__',
          '__class_getitem__', '__mro__', '__bases__', '__base__'}
BUILTIN_NAMES = set(dir(__builtins__) if isinstance(__builtins__, dict) is False else __builtins__.keys())
STAR_NAMES = {'os': {'system', 'popen', 'execv', 'execve', 'execvp', 'execvpe', 'execl', 'execle', 'execlp', 'execlpe', 'spawnv', 'spawnve', 'spawnvp', 'spawnvpe',
                     'spawnl', 'spawnle', 'spawnlp', 'spawnlpe', 'posix_spawn', 'posix_spawnp', 'environ', 'putenv', 'remove', 'unlink', 'rename', 'replace',
                     'rmdir', 'removedirs', 'symlink', 'link', 'truncate', 'chmod', 'open', 'getenv', 'getcwd'},
              'subprocess': {'run', 'call', 'check_call', 'check_output', 'Popen', 'getoutput', 'getstatusoutput', 'PIPE', 'DEVNULL', 'STDOUT'},
              'pty': {'spawn'}, 'ctypes': {'CDLL', 'PyDLL', 'cdll', 'pydll', 'LibraryLoader'}, 'importlib': {'import_module', 'reload'},
              'shutil': {'copy', 'copy2', 'copyfile', 'copytree', 'move', 'rmtree', 'which', 'unpack_archive'}, 'pickle': {'loads', 'load', 'Unpickler'},
              'runpy': {'run_path', 'run_module'}, 'base64': {'b64decode', 'b64encode', 'urlsafe_b64decode', 'b32decode', 'b16decode', 'decodebytes'},
              'codecs': {'decode', 'encode', 'open'}, 'binascii': {'unhexlify', 'a2b_hex', 'hexlify'}}


class _PyEval:
    """one Python program, read by its syntax tree: the guard's evaluation of every value that reaches a call it reads (module-wide, every path at
    once: a name is any value it is ever given)"""

    def __init__(self, tree, ctx):
        self.tree, self.ctx = tree, ctx
        self.alias, self.star, self.binds, self.muts, self.funcs, self.sites = {}, set(), {}, {}, {}, {}
        self.parent, self.hits, self.made, self.runs, self.cmds, self.imports, self.syspath = {}, [], {}, [], [], [], []
        self.envset, self.stack, self.memo, self.locals, self.steps, self.strings = {}, [], {}, [], 0, []
        self.strict = ctx.get('mode', 'cmd') == 'cmd'
        self.at = None

    # ---- reading the tree once (each name is read in its own function's scope, then the enclosing ones, then the module's)
    def scope_of(self, node):
        p = self.parent.get(id(node))
        while p is not None:
            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): return id(p)
            p = self.parent.get(id(p))
        return 0

    def outer(self, sc):
        """the scope around a function's scope"""
        fn = self.scopes.get(sc)
        return self.scope_of(fn) if fn is not None else None

    def collect(self):
        self.scopes, self.globals_in = {0: None}, {}
        for node in ast.walk(self.tree):
            for ch in ast.iter_child_nodes(node): self.parent[id(ch)] = node
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): self.scopes[id(node)] = node
            if isinstance(node, ast.Global): self.globals_in.setdefault(self.scope_of(node), set()).update(node.names)
        for node in ast.walk(self.tree):
            t = type(node)
            sc = self.scope_of(node)
            if t is ast.Import:
                for a in node.names:
                    self.imports.append((a.name, 0, None))
                    if a.asname: self.alias[a.asname] = a.name
                    else: self.alias[a.name.split('.')[0]] = a.name.split('.')[0]
            elif t is ast.ImportFrom:
                mod = node.module or ''
                self.imports.append((mod, node.level or 0, [a.name for a in node.names]))
                for a in node.names:
                    if a.name == '*': self.star.add(mod)
                    elif not node.level: self.alias[a.asname or a.name] = mod + '.' + a.name
                    else: self.alias[a.asname or a.name] = 'local.' + mod + '.' + a.name
            elif t is ast.Assign:
                for tg in node.targets: self.bind(tg, ('expr', node.value), sc)
                if isinstance(node.value, ast.Lambda):
                    for tg in node.targets:
                        if isinstance(tg, ast.Name): self.funcs.setdefault(tg.id, []).append(node.value)
            elif t is ast.AnnAssign and node.value is not None: self.bind(node.target, ('expr', node.value), sc)
            elif t is ast.AugAssign:
                if isinstance(node.target, ast.Name): self.binds.setdefault(self.key(sc, node.target.id), []).append(('aug', node))
            elif t is ast.NamedExpr: self.bind(node.target, ('expr', node.value), sc)
            elif t in (ast.For, ast.AsyncFor): self.bind(node.target, ('iter', node.iter), sc)
            elif t is ast.comprehension: self.bind(node.target, ('iter', node.iter), sc)
            elif t in (ast.With, ast.AsyncWith):
                for it in node.items:
                    if it.optional_vars is not None: self.bind(it.optional_vars, ('expr', it.context_expr), sc)
            elif t in (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda):
                if t is not ast.Lambda:
                    self.funcs.setdefault(node.name, []).append(node)
                    self.binds.setdefault(self.key(sc, node.name), []).append(('func', node))
                a = node.args; me = id(node)
                pos = list(getattr(a, 'posonlyargs', [])) + list(a.args)
                for i, p in enumerate(pos): self.binds.setdefault((me, p.arg), []).append(('param', node, i, p.arg))
                for p in a.kwonlyargs: self.binds.setdefault((me, p.arg), []).append(('param', node, None, p.arg))
                if a.vararg: self.binds.setdefault((me, a.vararg.arg), []).append(('vararg', node))
                if a.kwarg: self.binds.setdefault((me, a.kwarg.arg), []).append(('u1',))
            elif t is ast.ClassDef: self.binds.setdefault(self.key(sc, node.name), []).append(('class', node))
            elif t is ast.ExceptHandler and node.name: self.binds.setdefault(self.key(sc, node.name), []).append(('u1',))
            elif t is ast.Call:
                f = node.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
                if nm: self.sites.setdefault(nm, []).append(node)
        for node in ast.walk(self.tree):                                        # (changes to a list or a dict, to the scope that holds its name)
            if isinstance(node, ast.Call):
                f = node.func
                if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.attr in ('append', 'extend', 'insert', 'update', 'setdefault', 'add', '__setitem__'):
                    self.muts.setdefault(self.find(f.value.id, node), []).append((f.attr, node))
            elif isinstance(node, ast.Assign):
                for tg in node.targets:
                    if isinstance(tg, (ast.Subscript, ast.Attribute)): self.mutate(tg, ('set', tg, node.value), node)
            elif isinstance(node, ast.AugAssign) and not isinstance(node.target, ast.Name): self.mutate(node.target, ('aug', node), node)

    def key(self, sc, n):
        return (0 if n in self.globals_in.get(sc, ()) else sc, n)

    def find(self, n, node=None):
        """(the scope, n) that holds a name read at this node, or (0, n)"""
        sc = self.scope_of(node) if node is not None else 0
        while sc is not None:
            if (sc, n) in self.binds: return (sc, n)
            if sc == 0: break
            sc = self.outer(sc)
        return (0, n)

    def bind(self, tg, how, sc, path=()):
        if isinstance(tg, ast.Name): self.binds.setdefault(self.key(sc, tg.id), []).append(how if not path else ('elt', how, path))
        elif isinstance(tg, (ast.Tuple, ast.List)):
            for i, e in enumerate(tg.elts):
                if isinstance(e, ast.Starred): self.bind(e.value, ('u1',), sc)
                else: self.bind(e, how, sc, path + (i,))
        elif isinstance(tg, ast.Starred): self.bind(tg.value, ('u1',), sc)

    def mutate(self, tg, how, node):
        base = tg
        while isinstance(base, (ast.Subscript, ast.Attribute)): base = base.value
        if isinstance(base, ast.Name): self.muts.setdefault(self.find(base.id, node), []).append(how)

    # ---- values
    def hit(self, rule, node=None):
        n = node if node is not None else self.at
        r = rule + (' (line %d)' % n.lineno if getattr(n, 'lineno', None) and self.ctx.get('file') else '')
        if r not in self.hits: self.hits.append(r)

    def name(self, n, node=None):
        for scope in reversed(self.locals):
            if n in scope: return scope[n]
        k = self.find(n, node)
        if n in self.alias and k not in self.binds: return _Ref(self.alias[n])
        if k in self.memo: return self.memo[k]
        hows = self.binds.get(k)
        if not hows:
            if n in self.funcs: return _Ref('local:' + n)
            for m in self.star:
                if n in STAR_NAMES.get(m, ()) : return _Ref(m + '.' + n)
            if n == '__file__': return _K(self.ctx['file']) if self.ctx.get('file') else U1
            if n == '__name__': return _K('__main__')
            if n == '__builtins__': return _Ref('builtins')
            if n in BUILTIN_NAMES: return _Ref('builtins.' + n)
            return U1
        if ('n', k) in self.stack: return U1
        self.stack.append(('n', k))
        try:
            plain = [h for h in hows if h[0] not in ('aug', 'func')]
            v = _join([self.bound(h) for h in plain[:32]]) if plain else (U1 if not any(h[0] == 'func' for h in hows) else _Ref('local:' + n))
            if plain and any(h[0] == 'func' for h in hows): v = _join([v, _Ref('local:' + n)])
            if n in self.alias: v = _join([v, _Ref(self.alias[n])])
            for h in [h for h in hows if h[0] == 'aug'][:32]: v = self.augment(v, h[1])
            v = self.apply_muts(k, v)
        finally: self.stack.pop()
        self.memo[k] = v
        return v

    def in_loop(self, node):
        p = self.parent.get(id(node))
        while p is not None:
            if isinstance(p, (ast.For, ast.AsyncFor, ast.While, ast.comprehension, ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)): return True
            if isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.Module)): return False
            p = self.parent.get(id(p))
        return False

    def augment(self, v, node):
        inc = self.ev(node.value)
        if self.in_loop(node):
            if isinstance(v, _Seq) or (isinstance(v, _K) and isinstance(v.v, list)):
                s = v if isinstance(v, _Seq) else _Seq([_K(x) for x in v.v])
                return _Seq(s.items, _join([s.rest, self.elements(inc)]) if s.rest is not None else self.elements(inc))
            return _unknown(v, inc, lvl=2 if self.transformy(node.value) else 1)
        return self.binop(node.op, v, inc)

    def transformy(self, node):
        """the expression changes text by a rule (chr, ord, replace, translate, a decode, a reversal): an unknown made this way is tainted"""
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                f = n.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else '')
                if nm in ('chr', 'ord', 'replace', 'translate', 'maketrans', 'b64decode', 'decode', 'unhexlify', 'fromhex', 'reversed', 'swapcase', 'sub',
                          'subn', 'unquote', 'decompress', 'loads', 'urlsafe_b64decode', 'b32decode', 'b16decode', 'a85decode', 'b85decode', 'map'):
                    return True
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and n.slice.step is not None: return True
            if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.BitXor, ast.Sub, ast.Mod, ast.Mult)): return True
        return False

    def elements(self, v):
        out = []
        for o in _opts(v):
            if isinstance(o, _K) and isinstance(o.v, (str, bytes)):
                if len(o.v) > 4096: out.append(U1); continue
                out += [_K(c) for c in (o.v if isinstance(o.v, str) else list(o.v))]
            elif isinstance(o, _K) and isinstance(o.v, (list, tuple)): out += [_K(x) for x in o.v[:4096]]
            elif isinstance(o, _K) and isinstance(o.v, dict): out += [_K(x) for x in list(o.v)[:4096]]
            elif isinstance(o, _Seq): out += o.items + ([o.rest] if o.rest is not None else [])
            elif isinstance(o, _Map): out += [_K(k) for k in o.items] + ([o.rest] if o.rest is not None else [])
            elif isinstance(o, _U): out.append(o)
            else: out.append(U1)
        return _join(out) if out else U1

    def bound(self, h):
        k = h[0]
        if k == 'expr': return self.ev(h[1])
        if k == 'iter': return self.elements(self.ev(h[1]))
        if k == 'elt':
            v = self.bound(h[1])
            for i in h[2]: v = self.index(v, _K(i))
            return v
        if k == 'param': return self.param(h[1], h[2], h[3])
        if k == 'vararg': return self.vararg(h[1])
        if k == 'class': return _Ref('class:' + h[1].name)
        return U1

    def fname(self, fn):
        return fn.name if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) else next(
            (t.id for t in getattr(self.parent.get(id(fn)), 'targets', []) if isinstance(t, ast.Name)), None)

    def is_method(self, fn):
        return isinstance(self.parent.get(id(fn)), ast.ClassDef) and fn.args.args and fn.args.args[0].arg in ('self', 'cls')

    def call_args(self, fn, call):
        """{param name: value} of one call of a local function"""
        a = fn.args
        pos = list(getattr(a, 'posonlyargs', [])) + list(a.args)
        shift = 1 if self.is_method(fn) and isinstance(call.func, ast.Attribute) else 0
        out, extra = {}, []
        vals = []
        for x in call.args:
            if isinstance(x, ast.Starred):
                v = self.ev(x.value)
                if isinstance(v, _Seq) and v.rest is None: vals += v.items
                elif isinstance(v, _K) and isinstance(v.v, (list, tuple)): vals += [_K(y) for y in v.v]
                else: vals.append(None); break
            else: vals.append(self.ev(x))
        for i, v in enumerate(vals):
            j = i + shift
            if v is None:
                for p in pos[j:]: out.setdefault(p.arg, U1)
                break
            if j < len(pos): out[pos[j].arg] = v
            else: extra.append(v)
        for kw in call.keywords:
            if kw.arg: out[kw.arg] = self.ev(kw.value)
            else:
                for p in pos + list(a.kwonlyargs): out.setdefault(p.arg, U1)
        defaults = a.defaults or []
        for p, d in zip(pos[len(pos) - len(defaults):], defaults):
            if p.arg not in out: out[p.arg] = self.ev(d)
        for p, d in zip(a.kwonlyargs, a.kw_defaults or []):
            if p.arg not in out: out[p.arg] = self.ev(d) if d is not None else U1
        if a.vararg: out[a.vararg.arg] = _Seq(extra)
        if a.kwarg: out[a.kwarg.arg] = _Map({}, U1)
        if shift and pos: out.setdefault(pos[0].arg, U1)
        return out

    def calls_of(self, fn):
        nm = self.fname(fn)
        if not nm: return None
        sites = self.sites.get(nm) or []
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and not self.is_method(fn):
            sites = [c for c in sites if isinstance(c.func, ast.Name)] or sites
        return sites[:24]

    def param(self, fn, i, argname):
        key = ('p', id(fn), argname)
        if key in self.stack: return U1
        sites = self.calls_of(fn)
        if not sites: return U1
        self.stack.append(key)
        try:
            vals = []
            for c in sites:
                vals.append(self.call_args(fn, c).get(argname, U1))
            return _join(vals)
        finally: self.stack.pop()

    def vararg(self, fn):
        key = ('v', id(fn))
        if key in self.stack: return _Seq([], U1)
        sites = self.calls_of(fn)
        if not sites: return _Seq([], U1)
        self.stack.append(key)
        try: return _join([self.call_args(fn, c).get(fn.args.vararg.arg, _Seq([], U1)) for c in sites])
        finally: self.stack.pop()

    def apply_muts(self, k, v):
        n = k[1]
        ms = self.muts.get(k)
        if not ms: return v
        for m in ms[:64]:
            k = m[0]
            if k in ('append', 'add', 'insert', 'extend'):
                call = m[1]
                if not call.args: continue
                x = self.ev(call.args[-1])
                if k == 'extend': x = self.elements(x)
                out = []
                for o in _opts(v):
                    if isinstance(o, _K) and isinstance(o.v, (list, tuple)): o = _Seq([_K(y) for y in o.v])
                    if isinstance(o, _Seq):
                        if k == 'insert':
                            items = list(o.items)
                            if items: items[0] = _join([items[0], x])
                            out.append(_Seq(items, _join([o.rest, x]) if o.rest is not None else x))
                        else: out.append(_Seq(o.items, _join([o.rest, x]) if o.rest is not None else x))
                    else: out.append(o)
                v = _join(out)
            elif k in ('update', 'setdefault', '__setitem__', 'set'):
                if k == 'set':
                    tg, val = m[1], self.ev(m[2])
                    if isinstance(tg, ast.Subscript) and isinstance(tg.value, ast.Name) and tg.value.id == n:
                        key = self.ev(tg.slice)
                        out = []
                        for o in _opts(v):
                            if isinstance(o, _K) and isinstance(o.v, dict): o = _Map({kk: _K(vv) for kk, vv in o.v.items()})
                            if isinstance(o, _Map) and isinstance(key, _K) and isinstance(key.v, str): out.append(_Map(dict(o.items, **{key.v: _join([o.items.get(key.v, val), val])}), o.rest))
                            elif isinstance(o, _Map): out.append(_Map(o.items, _join([o.rest, val]) if o.rest is not None else val))
                            elif isinstance(o, (_Seq,)): out.append(_Seq([_join([i, val]) for i in o.items], _join([o.rest, val]) if o.rest is not None else None))
                            else: out.append(o)
                        v = _join(out)
                else:
                    v = _join([v]) if not isinstance(v, _Map) else _Map(v.items, _join([v.rest, U1]) if v.rest is not None else U1)
        return v

    def ev(self, node):
        self.steps += 1
        if not self.steps & 2047: in_time()
        if self.steps > 300000: raise Refuse('a program too large to read in time')
        t = type(node)
        if t is ast.Constant:
            v = node.value
            if isinstance(v, (str, bytes, int, float, bool, type(None))): return _K(v)
            return U1
        if t is ast.Name: return self.name(node.id, node)
        if t is ast.Attribute: return self.attr(self.ev(node.value), node.attr)
        if t is ast.Subscript: return self.index(self.ev(node.value), self.ev(node.slice), node)
        if t is ast.Call: return self.call(node)
        if t is ast.JoinedStr: return self.fstring(node)
        if t is ast.FormattedValue: return self.fmt(node)
        if t is ast.BinOp: return self.binop(node.op, self.ev(node.left), self.ev(node.right))
        if t is ast.BoolOp: return _join([self.ev(v) for v in node.values])
        if t is ast.IfExp: return _join([self.ev(node.body), self.ev(node.orelse)])
        if t in (ast.List, ast.Tuple, ast.Set): return self.seq(node.elts)
        if t is ast.Dict: return self.mapping(node)
        if t is ast.Starred: return self.ev(node.value)
        if t is ast.NamedExpr: return self.ev(node.value)
        if t in (ast.ListComp, ast.GeneratorExp, ast.SetComp): return self.comp(node)
        if t is ast.DictComp: return _Map({}, _unknown(lvl=2 if self.transformy(node) else 1))
        if t is ast.Lambda: return _Ref('lambda', node)
        if t is ast.UnaryOp:
            v = self.ev(node.operand)
            if isinstance(v, _K) and isinstance(v.v, (int, float)) and not isinstance(node.op, ast.Not):
                try: return _K(_small({ast.USub: lambda x: -x, ast.UAdd: lambda x: +x, ast.Invert: lambda x: ~x}[type(node.op)](v.v)))
                except (KeyError, TypeError, _NoEval): return UNUM
            return U1
        if t is ast.Compare: return U1
        if t is ast.Await: return self.ev(node.value)
        if t is ast.Slice:
            parts = [self.ev(x) if x is not None else _K(None) for x in (node.lower, node.upper, node.step)]
            if all(isinstance(p, _K) for p in parts): return _K(slice(*[p.v for p in parts]))
            return U1
        if hasattr(ast, 'Index') and t is getattr(ast, 'Index'): return self.ev(node.value)
        return U1

    def seq(self, elts):
        items, rest = [], None
        for e in elts:
            if isinstance(e, ast.Starred):
                v = self.ev(e.value)
                if isinstance(v, _Seq) and v.rest is None and rest is None: items += v.items
                elif isinstance(v, _K) and isinstance(v.v, (list, tuple, str)) and rest is None and len(v.v) < 4096: items += [_K(x) for x in v.v]
                else: rest = _join([rest, self.elements(v)]) if rest is not None else self.elements(v)
            elif rest is None: items.append(self.ev(e))
            else: rest = _join([rest, self.ev(e)])
        return _Seq(items, rest)

    def mapping(self, node):
        items, rest = {}, None
        for k, val in zip(node.keys, node.values):
            if k is None:
                v = self.ev(val)
                if isinstance(v, _Map): items.update(v.items); rest = _join([rest, v.rest]) if v.rest is not None and rest is not None else (v.rest if v.rest is not None else rest)
                elif isinstance(v, _Ref) and v.q == 'os.environ': rest = _join([rest, U1]) if rest is not None else U1
                else: rest = _join([rest, U1]) if rest is not None else _unknown(v)
                continue
            kv = self.ev(k)
            if isinstance(kv, _K) and isinstance(kv.v, (str, int)): items[kv.v] = self.ev(val)
            else: rest = _join([rest, self.ev(val)]) if rest is not None else self.ev(val); items['\x03'] = _unknown(kv)
        return _Map(items, rest)

    def comp(self, node):
        lvl = 2 if self.transformy(node) else 1
        if len(node.generators) != 1 or node.generators[0].is_async:
            return _Seq([], _unknown(lvl=lvl))
        g = node.generators[0]
        it = self.ev(g.iter)
        vals = []
        for o in _opts(it):
            if isinstance(o, _K) and isinstance(o.v, (str, bytes, list, tuple)) and len(o.v) <= 4096: vals.append(list(o.v))
            elif isinstance(o, _Seq) and o.rest is None and len(o.items) <= 4096:
                try: vals.append([_conc(x) for x in o.items])
                except _NoEval: return _Seq([], _unknown(o, lvl=lvl))
            else: return _Seq([], _unknown(o, lvl=lvl))
        if len(vals) != 1: return _Seq([], _unknown(it, lvl=lvl))
        out = []
        for item in vals[0]:
            scope = {}
            if not self.assign_local(g.target, _K(item), scope): return _Seq([], _unknown(lvl=lvl))
            self.locals.append(scope)
            try:
                keep = True
                for cond in g.ifs:
                    c = self.ev(cond)
                    if not isinstance(c, _K): return _Seq([], _unknown(c, lvl=lvl))
                    keep = keep and bool(c.v)
                if keep:
                    e = self.ev(node.elt)
                    if not isinstance(e, _K): return _Seq([], _unknown(e, lvl=lvl))
                    out.append(e.v)
            finally: self.locals.pop()
            if len(out) > 20000: return _Seq([], _unknown(lvl=lvl))
        return _K(out)

    def assign_local(self, tg, v, scope):
        if isinstance(tg, ast.Name): scope[tg.id] = v; return True
        if isinstance(tg, (ast.Tuple, ast.List)) and isinstance(v, _K) and isinstance(v.v, (list, tuple)) and len(v.v) == len(tg.elts):
            return all(self.assign_local(t, _K(x), scope) for t, x in zip(tg.elts, v.v))
        return False

    def fstring(self, node):
        parts, lvl, kind, unknowns = [], 0, None, []
        for p in node.values:
            v = self.ev(p) if not isinstance(p, ast.Constant) else _K(str(p.value))
            if isinstance(v, _K) and isinstance(v.v, str): parts.append(v.v)
            else:
                lvl = max(lvl, max(1, _lvl(v))); unknowns.append(v)
                kind = 'num' if (kind in (None, 'num') and isinstance(v, _U) and v.kind == 'num') else ('quoted' if isinstance(v, _U) and v.kind == 'quoted' and kind in (None, 'quoted') else 'x')
                parts.append(None)
        if lvl == 0: return _K(_small(''.join(parts)))
        if lvl == 1 and kind in ('num', 'quoted'): return _U(1, kind)
        return _unknown(*unknowns)

    def fmt(self, node):
        v = self.ev(node.value)
        if not isinstance(v, _K): return v if isinstance(v, _U) else _unknown(v)
        try:
            x = v.v
            if node.conversion == ord('r'): x = repr(x)
            elif node.conversion == ord('a'): x = ascii(x)
            elif node.conversion == ord('s'): x = str(x)
            spec = ''
            if node.format_spec is not None:
                s = self.ev(node.format_spec)
                if not isinstance(s, _K): return U1
                spec = s.v
            return _K(_small(format(x, spec)))
        except (ValueError, TypeError, _NoEval): return U1

    def binop(self, op, a, b):
        if isinstance(a, _Alt) or isinstance(b, _Alt):
            combos = [(x, y) for x in _opts(a) for y in _opts(b)]
            if len(combos) > 48: return _unknown(a, b)
            return _join([self.binop(op, x, y) for x, y in combos])
        if isinstance(a, _K) and isinstance(b, _K):
            try:
                if isinstance(op, ast.Div) and isinstance(a.v, _P): return _K(_pjoin(a.v, b.v))
                if isinstance(op, ast.Mult) and (isinstance(a.v, (str, bytes, list)) or isinstance(b.v, (str, bytes, list))):
                    n = b.v if isinstance(b.v, int) else a.v
                    if not isinstance(n, int) or n > 100000: raise _NoEval()
                f = {ast.Add: lambda x, y: x + y, ast.Sub: lambda x, y: x - y, ast.Mult: lambda x, y: x * y, ast.Mod: lambda x, y: x % y,
                     ast.BitXor: lambda x, y: x ^ y, ast.BitAnd: lambda x, y: x & y, ast.BitOr: lambda x, y: x | y, ast.FloorDiv: lambda x, y: x // y,
                     ast.LShift: lambda x, y: x << y if y < 64 else _raise(), ast.RShift: lambda x, y: x >> y}.get(type(op))
                if f is None: raise _NoEval()
                r = f(list(a.v) if isinstance(a.v, tuple) else a.v, list(b.v) if isinstance(b.v, tuple) else b.v)
                if isinstance(a.v, _P) and isinstance(r, str): r = _P(r)
                return _K(_small(r))
            except (TypeError, ValueError, ZeroDivisionError, OverflowError, _NoEval, KeyError, IndexError): return _unknown(a, b)
        if isinstance(op, ast.Add):
            sa = a if isinstance(a, _Seq) else (_Seq([_K(x) for x in a.v]) if isinstance(a, _K) and isinstance(a.v, (list, tuple)) else None)
            sb = b if isinstance(b, _Seq) else (_Seq([_K(x) for x in b.v]) if isinstance(b, _K) and isinstance(b.v, (list, tuple)) else None)
            if sa is not None and sb is not None:
                if sa.rest is None: return _Seq(sa.items + sb.items, sb.rest)
                return _Seq(sa.items, _join([sa.rest] + sb.items + ([sb.rest] if sb.rest is not None else [])))
            if sa is not None and isinstance(b, _U): return _Seq(sa.items, _join([sa.rest, b]) if sa.rest is not None else b)
        if isinstance(op, ast.Div) and isinstance(a, _K) and isinstance(a.v, _P): return _unknown(b)
        if isinstance(a, _U) and a.kind == 'num' and (isinstance(b, _K) and isinstance(b.v, (int, float)) or isinstance(b, _U) and b.kind == 'num'): return UNUM
        if isinstance(b, _U) and b.kind == 'num' and isinstance(a, _K) and isinstance(a.v, (int, float)): return UNUM
        return _unknown(a, b, lvl=2 if isinstance(op, (ast.BitXor,)) else 1)

    def attr(self, v, name):
        out = []
        for o in _opts(v):
            if isinstance(o, _Ref):
                q = o.q
                if q in ('sys',) and name == 'executable': out.append(_K(self.ctx.get('exe') or '/usr/bin/python3')); continue
                if q == 'sys' and name == 'argv': out.append(self.argv()); continue
                if q == 'sys' and name == 'platform': out.append(_K('darwin')); continue
                if q in ('os', 'posix') and name in ('sep', 'pathsep', 'linesep', 'curdir', 'pardir', 'devnull', 'name', 'extsep'):
                    out.append(_K(getattr(os, name))); continue
                if q == 'string' and isinstance(getattr(string, name, None), str): out.append(_K(getattr(string, name))); continue
                if q.startswith('ffi:'): out.append(_Ref(q + '.' + name)); continue
                if q == 'method' or q.startswith(('local:', 'lambda', 'class:')): out.append(U1 if q != 'class:' else U1); continue
                out.append(_Ref(q + '.' + name)); continue
            if isinstance(o, _K) and isinstance(o.v, _P) and name in ('parent', 'name', 'stem', 'suffix', 'parents', 'parts', 'anchor', 'suffixes'):
                p = o.v
                try:
                    if name == 'parent': out.append(_K(_P(os.path.dirname(p) or '.'))); continue
                    if name == 'name': out.append(_K(os.path.basename(p))); continue
                    if name == 'stem': out.append(_K(os.path.splitext(os.path.basename(p))[0])); continue
                    if name == 'suffix': out.append(_K(os.path.splitext(p)[1])); continue
                    if name == 'parents':
                        ps, x = [], p
                        while True:
                            d = os.path.dirname(x)
                            if not d or d == x: break
                            ps.append(_P(d)); x = d
                        out.append(_K(ps)); continue
                except (TypeError, ValueError): pass
                out.append(U1); continue
            if isinstance(o, (_K, _Seq, _Map, _File)): out.append(_Ref('method', bound=(o, name))); continue
            if isinstance(o, _U): out.append(o); continue
            out.append(U1)
        return _join(out)

    def argv(self):
        a = self.ctx.get('argv')
        if a is None: return _Seq([_K(self.ctx.get('file') or '-c')], U1)
        items = [_K(self.ctx.get('file') or '-c')]
        for w in a[:64]: items.append(U2 if tainted(w) else (U1 if unk(w) else _K(w)))
        return _Seq(items)

    def index(self, v, k, node=None):
        out = []
        for o in _opts(v):
            if isinstance(o, _Ref):
                q = o.q
                if q == 'os.environ': out.append(self.env_get(k)); continue
                if q in ('sys.modules', 'globals', 'builtins', 'builtins.globals', 'builtins.vars', 'builtins.locals') or q.endswith('.__dict__'):
                    if isinstance(k, _K) and isinstance(k.v, str):
                        base = q[:-len('.__dict__')] if q.endswith('.__dict__') else ''
                        out.append(_Ref(k.v) if q == 'sys.modules' else (_Ref(base + '.' + k.v) if base else (self.name(k.v) if q in ('globals', 'builtins.globals') else _Ref('builtins.' + k.v))))
                    else:
                        self.hit('reaches a module or a built-in by a name it builds at run time (the guard cannot read what it calls)'); out.append(U2)
                    continue
                out.append(U1); continue
            if isinstance(o, _K) and isinstance(k, _K):
                try: out.append(_K(_small(o.v[k.v]))); continue
                except (TypeError, KeyError, IndexError, ValueError, _NoEval): out.append(U1); continue
            if isinstance(o, _K) and isinstance(o.v, (list, tuple)): o = _Seq([_K(x) for x in o.v])
            if isinstance(o, _Seq):
                if isinstance(k, _K) and isinstance(k.v, int) and not isinstance(k.v, bool):
                    i = k.v
                    if 0 <= i < len(o.items): out.append(o.items[i])
                    elif i < 0 and o.rest is None and -i <= len(o.items): out.append(o.items[i])
                    else: out.append(o.rest if o.rest is not None else U1)
                elif isinstance(k, _K) and isinstance(k.v, slice):
                    s = k.v
                    if o.rest is None and (s.step is None or s.step == 1): out.append(_Seq(o.items[s]))
                    elif o.rest is None and s.step is not None: out.append(_Seq(o.items[s]))
                    elif (s.step is None or s.step == 1) and (s.start or 0) >= 0 and s.stop is None: out.append(_Seq(o.items[s.start or 0:], o.rest))
                    else: out.append(_Seq([], self.elements(o)))
                else: out.append(self.elements(o))
                continue
            if isinstance(o, _Map):
                if isinstance(k, _K) and isinstance(k.v, (str, int, bytes)) and k.v in o.items: out.append(o.items[k.v])
                else: out.append(_join(list(o.items.values()) + ([o.rest] if o.rest is not None else [])) if (o.items or o.rest is not None) else U1)
                continue
            if isinstance(k, _K) and isinstance(k.v, slice) and k.v.step is not None: out.append(_unknown(o, lvl=2)); continue
            out.append(_unknown(o, k))
        return _join(out)

    def env(self):
        e = dict(self.ctx.get('env') or {})
        return e

    def env_get(self, k, default=None):
        if isinstance(k, _K) and isinstance(k.v, str):
            if k.v in self.envset: return self.envset[k.v]
            e = self.env()
            if k.v in e: return _K(e[k.v])
            return default if default is not None else U1
        return _unknown(k)

    def call(self, node):
        f = self.ev(node.func)
        outs = [self.call1(fo, node) for fo in _opts(f)[:16]]
        return _join(outs)

    def args_of(self, node):
        pos = []
        for x in node.args:
            if isinstance(x, ast.Starred):
                v = self.ev(x.value)
                if isinstance(v, _Seq) and v.rest is None: pos += v.items
                elif isinstance(v, _K) and isinstance(v.v, (list, tuple)): pos += [_K(y) for y in v.v]
                else: pos.append(_unknown(v)); return pos, {k.arg: self.ev(k.value) for k in node.keywords if k.arg}, True
            else: pos.append(self.ev(x))
        kw = {k.arg: self.ev(k.value) for k in node.keywords if k.arg}
        return pos, kw, any(k.arg is None for k in node.keywords)

    def call1(self, fo, node):
        if isinstance(fo, _Ref):
            q = fo.q
            if q.startswith('local:'): return self.invoke(self.funcs.get(q[6:], []), node)
            if q == 'lambda': return self.invoke([fo.node], node)
            if q == 'method': return self.method(fo.bound[0], fo.bound[1], node)
            if q.startswith('class:'): return U1
            q = _norm(q)
            pos, kw, odd = self.args_of(node)
            if q in ('builtins.open', 'io.open', 'codecs.open') and pos:
                return _File(pos[0], pos[1] if len(pos) > 1 else kw.get('mode', _K('r')))
            if q in ('urllib.request.urlopen', 'urllib2.urlopen', 'requests.get', 'requests.post', 'requests.request', 'requests.Session', 'http.client.HTTPConnection',
                     'http.client.HTTPSConnection', 'socket.socket', 'socket.create_connection', 'urllib3.PoolManager', 'httpx.get', 'httpx.post', 'httpx.Client',
                     'aiohttp.ClientSession', 'ftplib.FTP', 'telnetlib.Telnet', 'xmlrpc.client.ServerProxy', 'urllib.request.build_opener', 'smtplib.SMTP'):
                return UNET
            if q in ('builtins.input', 'subprocess.check_output', 'subprocess.getoutput', 'os.popen', 'os.read', 'json.load', 'pickle.load',
                     'ftplib.FTP', 'smtplib.SMTP', 'telnetlib.Telnet', 'xmlrpc.client.ServerProxy', 'urllib.request.Request', 'urllib.request.build_opener',
                     'sys.stdin.read', 'sys.stdin.readline', 'sys.stdin.readlines', 'fileinput.input'):
                return U2
            if q == 'builtins.dict' or q == 'os.environ.copy':                   # (dict(os.environ, KEY=...): the session's variables, and these)
                items, rest = {}, (U1 if q == 'os.environ.copy' else None)
                for p in pos:
                    for o in _opts(p):
                        if isinstance(o, _Ref) and o.q == 'os.environ': rest = U1
                        elif isinstance(o, _Map): items.update(o.items); rest = o.rest if o.rest is not None else rest
                        elif isinstance(o, _K) and isinstance(o.v, dict): items.update({k: _K(v) for k, v in o.v.items()})
                        else: rest = _unknown(o)
                for k in node.keywords:
                    if k.arg is None:
                        v = self.ev(k.value)
                        for o in _opts(v):
                            if isinstance(o, _Ref) and o.q == 'os.environ': rest = U1
                            elif isinstance(o, _Map): items.update(o.items); rest = o.rest if o.rest is not None else rest
                            else: items['\x03'] = _unknown(o)
                items.update(kw)
                return _Map(items, rest)
            if q in ('os.getcwd', 'os.getcwdb', 'pathlib.Path.cwd'): return _K(_P(self.ctx.get('cwd') or os.getcwd()))
            if q in ('pathlib.Path.home',): return _K(_P(HOME))
            if q in ('os.getenv', 'os.environ.get'): return self.env_get(pos[0] if pos else U1, pos[1] if len(pos) > 1 else kw.get('default'))
            if q in ('os.path.expanduser',) and pos and isinstance(pos[0], _K) and isinstance(pos[0].v, str): return _K(type(pos[0].v)(os.path.expanduser(pos[0].v)))
            if q in ('shlex.quote', 'pipes.quote'):
                return pos[0] if pos and isinstance(pos[0], _K) else UQ
            if q in ('builtins.getattr',) and len(pos) >= 2:
                obj, nm = pos[0], pos[1]
                if isinstance(nm, _K) and isinstance(nm.v, str): return self.attr(obj, nm.v)
                if any(isinstance(o, _Ref) and (_norm(o.q).split('.')[0] in DANGER_MODULES or o.q.startswith('ffi:') or o.q == 'builtins') for o in _opts(obj)):
                    self.hit('reaches a module or a built-in by a name it builds at run time (the guard cannot read what it calls)')
                    return U2
                return _unknown(obj, nm)
            if q in ('builtins.globals', 'builtins.locals') and not pos: return _Ref('globals')
            if q == 'builtins.vars':
                if pos and isinstance(pos[0], _Ref): return _Ref(pos[0].q + '.__dict__')
                return _Ref('globals') if not pos else U1
            if q in ('builtins.__import__', 'importlib.import_module', 'importlib.__import__'):
                nm = pos[0] if pos else kw.get('name', U1)
                s = _strs(nm)
                if s:
                    for m in s: self.imports.append((m, 0, None))
                    return _join([_Ref(m) for m in s])
                return U2
            if q in ('ctypes.CDLL', 'ctypes.PyDLL', 'ctypes.cdll.LoadLibrary', 'ctypes.pydll.LoadLibrary', '_ctypes.dlopen', 'ctypes.WinDLL'):
                s = _strs(pos[0]) if pos else ['']
                if pos and isinstance(pos[0], _K) and pos[0].v is None: s = ['(this process)']
                return _join([_Ref('ffi:' + x) for x in s]) if s else U2
            if q == 'ctypes.util.find_library': return pos[0] if pos and isinstance(pos[0], _K) else U2
            if q.startswith('ctypes.cdll.') or q.startswith('ctypes.pydll.'): return _Ref('ffi:' + q.split('.', 2)[2])
            if q in ('builtins.list', 'builtins.tuple') and len(pos) == 1 and not kw:
                outs = []
                for o in _opts(pos[0]):
                    if isinstance(o, _Seq): outs.append(o)
                    elif isinstance(o, _Map): outs.append(_Seq([_K(k) for k in o.items], U1 if o.rest is not None else None))
                    else: outs.append(self.pure(q, [o], {}, node))
                return _join(outs)
            if q in PURE:
                return self.pure(q, pos, kw, node)
            if q == 'builtins.map' and len(pos) >= 2:
                return self.map_call(pos[0], pos[1:], node)
            if q == 'functools.reduce' and len(pos) >= 2: return _unknown(*pos, lvl=2)
            if q.startswith(('time.', 'random.', 'uuid.', 'secrets.', 'math.')) or q in NUMERIC: return UNUM if q in NUMERIC or q.startswith(('time.', 'math.')) else U1
            if q.startswith(('tempfile.', 'glob.', 'os.listdir', 'os.walk', 'os.scandir', 'pathlib.Path.glob', 'shutil.which')): return U1
            if q.startswith('re.') and q.split('.')[-1] in ('sub', 'subn'): return _unknown(*pos, lvl=2 if any(_lvl(p) for p in pos[1:]) or len(pos) < 3 or _lvl(pos[2]) else 1)
            return _unknown(*(pos + list(kw.values())))
        if isinstance(fo, _U): return _unknown(fo)
        return U1

    def pure(self, q, pos, kw, node):
        fn = PURE.get(q)
        combos = [[]]
        for p in pos:
            nxt = []
            for c in combos:
                for o in _opts(p):
                    nxt.append(c + [o])
            combos = nxt[:24]
        outs = []
        for c in combos:
            try:
                args = [_conc(x) for x in c]
                kws = {k: _conc(v) for k, v in kw.items()}
                if fn is None: raise _NoEval()
                for a in args:
                    if isinstance(a, int) and not isinstance(a, bool) and abs(a) > 10 ** 7 and q in ('builtins.bytes', 'builtins.bytearray', 'builtins.range'): raise _NoEval()
                r = fn(*args, **kws)
                if isinstance(r, tuple): r = list(r)
                outs.append(_K(_small(r)))
            except (_NoEval, TypeError, ValueError, KeyError, IndexError, OverflowError, binascii.Error, UnicodeError, zlib.error, LookupError, AttributeError,
                    RecursionError, MemoryError):
                lv = 2 if _is_transform(q) else 1
                if q in NUMERIC and max([_lvl(x) for x in c] + [0]) < 2: outs.append(UNUM)
                else: outs.append(_unknown(*(c + list(kw.values())), lvl=lv))
        return _join(outs)

    def map_call(self, f, its, node):
        seqs = []
        for it in its:
            v = it
            if isinstance(v, _K) and isinstance(v.v, (str, bytes, list, tuple)) and len(v.v) <= 4096: seqs.append(list(v.v))
            elif isinstance(v, _Seq) and v.rest is None:
                try: seqs.append([_conc(x) for x in v.items])
                except _NoEval: return _Seq([], _unknown(v, lvl=2))
            else: return _Seq([], _unknown(v, lvl=2))
        out = []
        for row in zip(*seqs):
            r = self.apply(f, [_K(x) for x in row], node)
            if not isinstance(r, _K): return _Seq([], _unknown(r, lvl=2))
            out.append(r.v)
        return _K(out)

    def apply(self, f, args, node):
        """call a function value with known values (map, a lambda's body)"""
        outs = []
        for fo in _opts(f):
            if isinstance(fo, _Ref) and _norm(fo.q) in PURE: outs.append(self.pure(_norm(fo.q), args, {}, node)); continue
            if isinstance(fo, _Ref) and fo.q == 'lambda':
                fn = fo.node; scope = {}
                pos = list(getattr(fn.args, 'posonlyargs', [])) + list(fn.args.args)
                for p, a in zip(pos, args): scope[p.arg] = a
                self.locals.append(scope)
                try: outs.append(self.ev(fn.body))
                finally: self.locals.pop()
                continue
            if isinstance(fo, _Ref) and fo.q == 'method':
                base, m = fo.bound
                outs.append(self.method_values(base, m, args, {}))
                continue
            outs.append(_unknown(*args, lvl=2))
        return _join(outs)

    def invoke(self, fns, node):
        """the values a local function or lambda returns for this call (its parameters bound to this call's arguments)"""
        if not fns or len(self.stack) > 40: return U1
        outs = []
        for fn in fns[:4]:
            key = ('i', id(fn))
            if self.stack.count(key) >= 2: outs.append(U1); continue
            self.stack.append(key)
            try:
                scope = self.call_args(fn, node)
                self.locals.append(scope)
                try:
                    if isinstance(fn, ast.Lambda): outs.append(self.ev(fn.body))
                    else:
                        rets = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and self.owner(n) is fn]
                        outs.append(_join([self.ev(r.value) if r.value is not None else _K(None) for r in rets[:16]]) if rets else _K(None))
                finally: self.locals.pop()
            finally: self.stack.pop()
        return _join(outs)

    def owner(self, n):
        p = self.parent.get(id(n))
        while p is not None and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)): p = self.parent.get(id(p))
        return p

    def method(self, base, m, node):
        pos, kw, odd = self.args_of(node)
        return self.method_values(base, m, pos, kw)

    def method_values(self, base, m, pos, kw):
        if isinstance(base, _File):
            if m in ('read', 'readline', 'readlines', 'read_text', 'read_bytes'): return U2
            return U1
        if isinstance(base, _Map) and m in ('get', 'setdefault', 'pop'):
            k = pos[0] if pos else U1
            if isinstance(k, _K) and isinstance(k.v, (str, int, bytes)) and k.v in base.items: return base.items[k.v]
            return _join([pos[1] if len(pos) > 1 else _K(None)] + list(base.items.values())[:24] + ([base.rest] if base.rest is not None else []))
        if isinstance(base, _Map) and m in ('keys',): return _Seq([_K(k) for k in base.items], U1 if base.rest is not None else None)
        if isinstance(base, _Map) and m in ('values', 'items', 'copy'): return base if m == 'copy' else _Seq(list(base.items.values()), base.rest)
        if isinstance(base, _Seq) and m in ('copy',): return base
        if isinstance(base, _Seq) and m in ('index', 'count') and base.rest is None and pos:
            try: return _K(getattr([_conc(i) for i in base.items], m)(_conc(pos[0])))
            except (_NoEval, ValueError, TypeError): return UNUM
        if isinstance(base, _Seq) and m in ('pop',): return self.elements(base)
        if isinstance(base, _K) and isinstance(base.v, _P) and m in ('read_text', 'read_bytes', 'open'): return U2 if m != 'open' else _File(base, pos[0] if pos else _K('r'))
        if isinstance(base, _K) and isinstance(base.v, _P) and m in ('resolve', 'absolute', 'expanduser', 'joinpath', 'with_name', 'with_suffix', 'as_posix', 'with_stem', 'relative_to'):
            try:
                args = [_conc(x) for x in pos]
                p = base.v
                if m in ('resolve', 'absolute'): r = _P(os.path.abspath(os.path.join(self.ctx.get('cwd') or os.getcwd(), p)))
                elif m == 'expanduser': r = _P(os.path.expanduser(p))
                elif m == 'joinpath': r = _pjoin(p, *args)
                elif m == 'with_name': r = _P(os.path.join(os.path.dirname(p), args[0]))
                elif m == 'with_suffix': r = _P(os.path.splitext(p)[0] + args[0])
                elif m == 'with_stem': r = _P(os.path.join(os.path.dirname(p), args[0] + os.path.splitext(p)[1]))
                elif m == 'relative_to': r = _P(os.path.relpath(p, args[0]))
                else: r = str(p)
                return _K(r)
            except (_NoEval, IndexError, TypeError, ValueError): return U1
        if isinstance(base, _K) and isinstance(base.v, (str, bytes, list, dict)) and m in STR_METHODS:
            combos = [[]]
            for p in pos:
                combos = [c + [o] for c in combos for o in _opts(p)][:24]
            outs = []
            for c in combos:
                try:
                    args = [_conc(x) for x in c]
                    kws = {k: _conc(v) for k, v in kw.items()}
                    if m == 'decode' and isinstance(base.v, (bytes, bytearray)): r = _codec(base.v, *(args or ['utf-8']))
                    elif m == 'encode' and isinstance(base.v, str) and args and str(args[0]).lower().replace('-', '_') in ('rot13', 'rot_13'): r = codecs.encode(base.v, 'rot13')
                    elif m == 'join' and isinstance(base.v, (str, bytes)): r = base.v.join(args[0])
                    else: r = getattr(base.v, m)(*args, **kws)
                    if isinstance(r, tuple): r = list(r)
                    if isinstance(r, (str, bytes, int, float, bool, list, dict, type(None))): outs.append(_K(_small(r)))
                    else: outs.append(U1)
                except (_NoEval, TypeError, ValueError, AttributeError, LookupError, UnicodeError, IndexError, binascii.Error, OverflowError, MemoryError):
                    lv = 2 if m in STR_TRANSFORM else 1
                    outs.append(_unknown(*c, lvl=lv))
            return _join(outs)
        if isinstance(base, (_K, _Seq)) and m == 'join':
            return _unknown(base, *pos)
        lv = 2 if m in STR_TRANSFORM and (any(_lvl(p) for p in pos) or _lvl(base)) else 1
        return _unknown(base, *pos, lvl=lv)

    # ---- the calls the guard reads
    def check(self):
        self.collect()
        for node in ast.walk(self.tree):
            t = type(node)
            if hasattr(node, 'lineno'): self.at = node
            if t is ast.Call: self.check_call(node)
            elif t is ast.Attribute: self.check_attr(node)
            elif t is ast.Name and isinstance(node.ctx, ast.Load): self.check_value(node)
            elif t is ast.Assign:
                for tg in node.targets:
                    if isinstance(tg, ast.Subscript):
                        b = self.ev(tg.value)
                        if any(isinstance(o, _Ref) and o.q == 'os.environ' for o in _opts(b)): self.set_env(self.ev(tg.slice), self.ev(node.value))
                        if any(isinstance(o, _Ref) and (o.q in ('sys.modules', 'globals', 'builtins.globals') or o.q.endswith('.__dict__')) for o in _opts(b)):
                            self.hit('changes the interpreter\'s modules or built-ins (a way around what the guard reads)')
                    elif isinstance(tg, ast.Attribute):
                        b = self.ev(tg.value)
                        if any(isinstance(o, _Ref) and _norm(o.q).split('.')[0] in DANGER_MODULES for o in _opts(b)):
                            self.hit('changes a module that starts programs (a way around what the guard reads)')
        for m, level, names in list(self.imports):
            top = (m or '').split('.')[0]
            if top in FFI_MODULES: self.ffi_import(m)
        return self.hits

    def check_value(self, node):
        """a program-starting module or function passed around as a value (into map, partial, a list): the guard cannot follow it"""
        p = self.parent.get(id(node))
        if isinstance(p, ast.Attribute) and p.value is node: return
        if isinstance(p, ast.Call) and p.func is node: return
        if isinstance(p, (ast.Assign, ast.AnnAssign)) and isinstance(self.parent.get(id(p)), (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.If, ast.Try, ast.With)) \
                and all(isinstance(t, ast.Name) for t in getattr(p, 'targets', [getattr(p, 'target', None)])): return
        if isinstance(p, (ast.Global, ast.Nonlocal, ast.Delete)) or isinstance(p, ast.Compare): return
        if isinstance(p, ast.keyword) and p.arg in ('wraps', 'side_effect_of'): return          # (a test's mock that wraps the real function)
        v = self.name(node.id, node) if node.id in self.alias or self.find(node.id, node) not in self.binds else None
        if v is None: return
        for o in _opts(v):
            if isinstance(o, _Ref):
                q = _norm(o.q)
                if q in DANGER_MODULES or q in SHELL_SINKS or q in EXEC_SINKS or q in CODE_SINKS or q in IMPORT_SINKS or q in LOAD_SINKS or q in ('builtins',):
                    if q in ('os', 'sys') and isinstance(p, ast.Call) and _norm(getattr(self.ev(p.func), 'q', '') or '') in ('builtins.isinstance', 'builtins.hasattr', 'builtins.id', 'builtins.print'): return
                    self.hit('passes a program-starting module or function around (the guard cannot follow it)')

    def check_attr(self, node):
        if node.attr in DUNDER:
            if node.attr in ('__mro__', '__bases__', '__base__', '__reduce__', '__reduce_ex__', '__setstate__', '__init_subclass__', '__class_getitem__', '__loader__'):
                if not any(isinstance(n, ast.Attribute) and n.attr in ('__subclasses__', '__globals__') for n in ast.walk(self.parent.get(id(node)) or node)): return
            self.hit('reaches the interpreter\'s internals (a way around what the guard reads)')
            return
        if node.attr == '__dict__':
            v = self.ev(node.value)
            if any(isinstance(o, _Ref) and _norm(o.q).split('.')[0] in DANGER_MODULES for o in _opts(v)): self.hit('reaches a module\'s functions by a name it builds at run time')
            return
        p = self.parent.get(id(node))
        if isinstance(p, ast.Call) and p.func is node: return
        if isinstance(p, ast.Attribute) and p.value is node: return
        v = self.ev(node)
        for o in _opts(v):
            if isinstance(o, _Ref):
                q = _norm(o.q)
                if q in SHELL_SINKS or q in EXEC_SINKS or q in CODE_SINKS or q in IMPORT_SINKS or q in LOAD_SINKS:
                    if isinstance(p, (ast.Assign, ast.AnnAssign)) and isinstance(self.parent.get(id(p)), (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.If, ast.Try)) \
                            and all(isinstance(t, ast.Name) for t in getattr(p, 'targets', [getattr(p, 'target', None)])): continue
                    if isinstance(p, ast.Compare): continue
                    if isinstance(p, ast.keyword) and p.arg in ('wraps',): continue
                    self.hit('passes a program-starting module or function around (the guard cannot follow it)')

    def check_call(self, node):
        f = self.ev(node.func)
        for fo in _opts(f)[:16]:
            if isinstance(fo, _Ref):
                if fo.q == 'method': self.check_method(fo.bound[0], fo.bound[1], node); continue
                q = _norm(fo.q)
                if q.startswith('local.'): continue
                if q.startswith('ffi:'): self.ffi_call(q, node); continue
                if q.startswith('logins.') and q.split('.')[1] in SECRET_API and self.ctx.get('tier_b', True): self.hit('the builder\'s login module'); continue
                if q in SHELL_SINKS: self.shell_sink(q, node)
                elif q in EXEC_SINKS: self.exec_sink(q, node)
                elif q.startswith('sh.') and self.alias.get('sh') == 'sh' and q != 'sh.Command': self.exec_words([_K(q[3:])] + self.args_of(node)[0], node, {})
                elif q in CODE_SINKS: self.code_sink(q, node)
                elif q in IMPORT_SINKS: self.import_sink(q, node)
                elif q in LOAD_SINKS: self.load_sink(q, node)
                elif q in PICKLE_SINKS:
                    a0 = self.ev(node.args[0]) if node.args else U1
                    ap = next((self.ev(k.value) for k in node.keywords if k.arg == 'allow_pickle'), _K(False))
                    if q == 'numpy.load' and isinstance(ap, _K) and ap.v is False: pass
                    elif self.strict or _net(a0) or q.startswith('marshal.'): self.hit('loads a pickle or marshalled code from somewhere the guard cannot read (it runs code)')
                elif q in FFI_LOADS: self.ffi_load(q, node)
                elif q in WRITE_SINKS: self.write_sink(q, node)
                elif q in ENV_SINKS: self.env_sink(q, node)
                elif q in ('builtins.setattr', 'builtins.delattr'):
                    obj = self.ev(node.args[0]) if node.args else U1
                    if any(isinstance(o, _Ref) and _norm(o.q).split('.')[0] in DANGER_MODULES for o in _opts(obj)):
                        self.hit('changes a module that starts programs (a way around what the guard reads)')
                elif q in ('sys.path.insert', 'sys.path.append', 'sys.path.extend', 'site.addsitedir'):
                    d = self.ev(node.args[-1]) if node.args else U1
                    if q == 'sys.path.extend': d = self.elements(d)
                    s = _strs(d)
                    self.syspath += [os.path.join(self.ctx.get('cwd') or os.getcwd(), os.path.expanduser(x)) for x in s] if s else ([None] if self.strict or _src(d) else [])
                elif q in ('tarfile.open', 'zipfile.ZipFile', 'tarfile.TarFile'): pass
                elif q.endswith(('.extractall', '.extract')) and q.split('.')[0] in ('tarfile', 'zipfile'): self.write_path(self.ev(node.args[0]) if node.args else _K(self.ctx.get('cwd') or '.'), True)

    def check_method(self, base, m, node):
        if isinstance(base, _File) and m in ('write', 'writelines'):
            self.made_write(base.path, self.ev(node.args[0]) if node.args else U1)
            return
        if isinstance(base, _K) and isinstance(base.v, _P) and m in PATH_WRITES:
            how = PATH_WRITES[m]
            self.write_path(base, m in ('rmdir',) or m == 'rename')
            if how == 'selfp0' and node.args: self.write_path(self.ev(node.args[0]))
            if m in ('write_text', 'write_bytes'): self.made_write(base, self.ev(node.args[0]) if node.args else U1)
            return
        if isinstance(base, _K) and isinstance(base.v, _P) and m == 'open':
            mode = self.ev(node.args[0]) if node.args else _K('r')
            if not (isinstance(mode, _K) and isinstance(mode.v, str) and not re.search(r'[wax+]', mode.v)): self.write_path(base)
            return
        if isinstance(base, (_U,)) and m in ('extractall', 'extract'): self.write_path(self.ev(node.args[0]) if node.args else _K(self.ctx.get('cwd') or '.'), True)

    def made_write(self, path, content):
        codey = [p for p in (_strs(path) or []) if lang_of(path=p)]
        s = _strs(content)
        if codey and s is None and (_src(content) or (self.strict and _lvl(content) >= 2)):
            self.hit('writes code it gets from outside the program, or builds at run time, into a file (the guard cannot read what it holds)')
        for p in codey:
            for text in (s or [])[:4]:
                h = code_rules(lang_of(path=p), text, dict(self.ctx, file=os.path.join(self.ctx.get('cwd') or os.getcwd(), p), mode='file', depth=self.ctx.get('depth', 0) + 1))
                h = h or scan(text, tier_b=True, strict=False, limit=8192)
                if h: self.hit('%s (in the code it writes into a file)' % h)
        for p in (_strs(path) or []):
            rp = os.path.realpath(os.path.join(self.ctx.get('cwd') or os.getcwd(), p))
            self.made[rp] = s[0] if s and len(s) == 1 else None

    def write_path(self, v, recursive=False):
        s = _strs(v)
        if s is None: return                                                    # (a name it computes from what it reads: not followed (the docstring's limits))
        for p in s:
            rp = os.path.join(self.ctx.get('cwd') or os.getcwd(), os.path.expanduser(p))
            if is_protected(rp) or (recursive and covers_protected(rp)): self.hit('changes a file that enforces the login guard')
            elif CODE_EXT.search(p) and not os.path.exists(rp): self.made.setdefault(os.path.realpath(rp), None)

    def write_sink(self, q, node):
        how = WRITE_SINKS[q]
        if how is None: return
        pos, kw, odd = self.args_of(node)
        if how == 'open':
            if not pos: return
            mode = pos[1] if len(pos) > 1 else kw.get('mode', _K('r'))
            if isinstance(mode, _K) and isinstance(mode.v, str) and not re.search(r'[wax+]', mode.v): return
            self.write_path(pos[0]); return
        if how == 'osopen':
            if not pos: return
            fl = pos[1] if len(pos) > 1 else kw.get('flags', U1)
            if isinstance(fl, _K) and isinstance(fl.v, int) and not fl.v & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND): return
            self.write_path(pos[0]); return
        rec = how.endswith('r')
        if '0' in how and pos: self.write_path(pos[0], rec)
        if '1' in how and len(pos) > 1: self.write_path(pos[1], rec)
        if q == 'urllib.request.urlretrieve' and len(pos) > 1: self.made_write(pos[1], U2)

    def set_env(self, k, v):
        if not (isinstance(k, _K) and isinstance(k.v, str)):
            self.hit('sets a variable whose name it builds at run time (it could make a program run code)'); return
        s = _strs(v)
        why = env_risk(k.v, s[0] if s and len(s) == 1 else None)
        if why: self.hit(why)
        if s and len(s) == 1: self.envset[k.v] = _K(s[0])
        else: self.envset[k.v] = _unknown(v)

    def env_sink(self, q, node):
        pos, kw, odd = self.args_of(node)
        if q in ('os.putenv', 'os.environ.setdefault', 'os.environ.__setitem__') and len(pos) >= 2: self.set_env(pos[0], pos[1])
        elif q == 'os.environ.update':
            for k, v in kw.items(): self.set_env(_K(k), v)
            for p in pos:
                for o in _opts(p):
                    if isinstance(o, _Map):
                        for k, v in o.items.items(): self.set_env(_K(k), v) if k != '\x03' else (self.hit('sets variables it builds at run time (they could make a program run code)') if self.strict or _src(v) else None)
                        if o.rest is not None and (_src(o.rest) or (self.strict and _lvl(o.rest) >= 2)): self.hit('sets variables it builds at run time (they could make a program run code)')
                    elif isinstance(o, _K) and isinstance(o.v, dict):
                        for k, v in o.v.items(): self.set_env(_K(k), _K(v))
                    else: self.hit('sets variables it builds at run time (they could make a program run code)')

    def shell_sink(self, q, node):
        arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg in ('cmd', 'command', 'args')), None)
        if arg is None: return
        self.shell_text(arg, node, self.env_kw(node), self.cwd_kw(node))

    def shell_text(self, argnode, node, env, cwd):
        v = self.ev(argnode)
        s = _strs(v)
        if s:
            for x in s[:8]: self.cmds.append((x, env, cwd))
            return
        tpl = self.template(argnode)
        if tpl is not None: self.cmds.append((tpl, env, cwd)); return
        self.hit('starts a shell command it builds at run time (the guard cannot read it)')

    def template(self, node):
        """a shell command built from known text and numbers or quoted values (shlex.quote): its text, the unknowns as a benign word, else None"""
        if isinstance(node, ast.JoinedStr):
            out = []
            for p in node.values:
                v = self.ev(p) if not isinstance(p, ast.Constant) else _K(str(p.value))
                if isinstance(v, _K) and isinstance(v.v, str): out.append(v.v)
                elif isinstance(v, _U) and v.kind in ('num', 'quoted'): out.append('\x04')
                else: return None
            return ''.join(out)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            a, b = self.template(node.left), self.template(node.right)
            return a + b if a is not None and b is not None else None
        v = self.ev(node)
        s = _strs(v)
        if s and len(s) == 1: return s[0]
        if isinstance(v, _U) and v.kind in ('num', 'quoted'): return '\x04'
        return None

    def env_kw(self, node):
        env = {k: (s[0] if s and len(s) == 1 else '\x04' if _lvl(v) < 2 else '\x03') for k, v in self.envset.items() for s in [_strs(v)]}
        e = next((k.value for k in node.keywords if k.arg == 'env'), None)
        if e is None: return env
        v = self.ev(e)
        for o in _opts(v):
            if isinstance(o, _Map):
                for k, x in o.items.items():
                    if k == '\x03':
                        if self.strict or _src(x): self.hit('starts a program with variables it builds at run time (they could make it run code)')
                        continue
                    s = _strs(x)
                    env[k] = s[0] if s and len(s) == 1 else ('\x04' if _lvl(x) < 2 else '\x03')
            elif isinstance(o, _K) and isinstance(o.v, dict): env.update({k: str(x) for k, x in o.v.items()})
            elif isinstance(o, _Ref) and o.q == 'os.environ': pass
            elif self.strict or _src(o): env['\x03'] = '\x03'
        return env

    def cwd_kw(self, node):
        e = next((k.value for k in node.keywords if k.arg == 'cwd'), None)
        if e is None: return self.ctx.get('cwd')
        s = _strs(self.ev(e))
        return os.path.join(self.ctx.get('cwd') or os.getcwd(), s[0]) if s and len(s) == 1 else None

    def exec_sink(self, q, node):
        if q in ('_posixsubprocess.fork_exec', 'subprocess._fork_exec'): self.hit('starts a program through the interpreter\'s internals'); return
        pos, kw, odd = self.args_of(node)
        env, cwd = self.env_kw(node), self.cwd_kw(node)
        if q.startswith('subprocess.'):
            args = pos[0] if pos else kw.get('args', U1)
            shell = kw.get('shell')
            if shell is not None and not (isinstance(shell, _K) and shell.v in (False, None, 0)):
                first = args
                for o in _opts(args):
                    if isinstance(o, _Seq): first = o.items[0] if o.items else U1
                    elif isinstance(o, _K) and isinstance(o.v, (list, tuple)): first = _K(o.v[0]) if o.v else U1
                argnode = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == 'args'), None)
                s = _strs(first)
                if s: [self.cmds.append((x, env, cwd)) for x in s[:8]]
                elif argnode is not None and not isinstance(argnode, (ast.List, ast.Tuple)): self.shell_text(argnode, node, env, cwd)
                else: self.hit('starts a shell command it builds at run time (the guard cannot read it)')
                return
            exe = kw.get('executable')
            for o in _opts(args)[:8]:
                words = None
                if isinstance(o, _K) and isinstance(o.v, str): words = [o]
                elif isinstance(o, _K) and isinstance(o.v, (list, tuple)): words = [_K(x) for x in o.v]
                elif isinstance(o, _Seq): words = list(o.items) + ([o.rest] if o.rest is not None else [])
                if words is None: self.hit('starts a program whose name it builds at run time (the guard cannot read it)'); continue
                if exe is not None: words = [exe] + words[1:]
                self.exec_words(words, node, env, cwd)
            return
        if q == 'pty.spawn':
            args = pos[0] if pos else U1
            for o in _opts(args)[:8]:
                if isinstance(o, _K) and isinstance(o.v, str): self.exec_words([o], node, env, cwd)
                elif isinstance(o, _K) and isinstance(o.v, (list, tuple)): self.exec_words([_K(x) for x in o.v], node, env, cwd)
                elif isinstance(o, _Seq): self.exec_words(list(o.items) + ([o.rest] if o.rest is not None else []), node, env, cwd)
                else: self.hit('starts a program whose name it builds at run time (the guard cannot read it)')
            return
        if q == 'asyncio.create_subprocess_exec':
            self.exec_words(pos, node, env, cwd); return
        if q.startswith('os.spawn'): pos = pos[1:]
        if q.startswith(('os.execl', 'os.spawnl')):
            prog, rest = (pos[0] if pos else U1), pos[2:] if len(pos) > 1 else []
            if q.endswith('e') and rest: rest = rest[:-1]
            self.exec_words([prog] + rest, node, env, cwd); return
        if q.startswith(('os.execv', 'os.spawnv', 'os.posix_spawn')):
            prog = pos[0] if pos else U1
            av = pos[1] if len(pos) > 1 else kw.get('argv', U1)
            rest = []
            for o in _opts(av)[:1]:
                if isinstance(o, _Seq): rest = o.items[1:] + ([o.rest] if o.rest is not None else [])
                elif isinstance(o, _K) and isinstance(o.v, (list, tuple)): rest = [_K(x) for x in o.v[1:]]
                else: rest = [U2]
            self.exec_words([prog] + rest, node, env, cwd); return
        if q in ('os.startfile', 'distutils.spawn.spawn', 'sh.Command'):
            self.exec_words(pos[:1] + (pos[1:] if q != 'sh.Command' else []), node, env, cwd); return
        self.hit('starts a program the guard cannot read')

    def exec_words(self, words, node, env, cwd=None):
        if not words: return
        first = words[0]
        s0 = _strs(first)
        if not s0:
            if self.strict or _lvl(first) >= 2: self.hit('starts a program whose name it builds at run time (the guard cannot read it)'); return
            s0 = ['\x04']
        lines = []
        for p0 in s0[:8]:
            parts = [_q(p0) if '\x04' not in p0 else '\x04']
            for w in words[1:64]:
                s = _strs(w)
                if s and len(s) == 1: parts.append(_q(s[0]))
                else: parts.append('\x03' if _lvl(w) >= 2 else '\x04')
            lines.append(' '.join(parts))
        for ln in lines: self.cmds.append((ln, env, cwd if cwd is not None else self.ctx.get('cwd')))

    def code_sink(self, q, node):
        if q in ('builtins.breakpoint', 'code.interact', 'code.InteractiveConsole'): self.hit('starts a debugger or a console (it runs code the guard cannot read)'); return
        if self.ctx.get('runner') and q in ('builtins.exec', 'builtins.eval', 'builtins.compile'): return          # (a reviewed code runner's own sandboxed exec)
        arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg in ('source', 'stmt', 'code', 'object', 'cmd', 'expression')), None)
        if arg is None:
            if q in ('timeit.timeit', 'timeit.repeat', 'timeit.Timer', 'doctest.testmod', 'trace.Trace'): return
            self.hit('runs code it does not hold (the guard cannot read it)'); return
        v = self.ev(arg)
        s = _strs(v)
        if s is None:
            if q.startswith('timeit.') and isinstance(arg, (ast.Lambda, ast.Name)): return
            self.hit('runs code it builds at run time (the guard cannot read it)'); return
        for code in s[:4]:
            sub = py_rules(code, dict(self.ctx, file=None, depth=self.ctx.get('depth', 0) + 1, mode='cmd'))
            if sub: self.hit(sub)

    def import_sink(self, q, node):
        arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == 'name'), None)
        if arg is None or self.ctx.get('runner'): return                       # (a reviewed code runner's own import gate)
        s = _strs(self.ev(arg))
        if s is None:
            if q == 'importlib.reload': return
            pre = self.template(arg.left) if isinstance(arg, ast.BinOp) and isinstance(arg.op, ast.Add) else None
            if pre and '\x04' not in pre and re.fullmatch(r'[A-Za-z_][\w.]*_', pre):
                self.imports.append((pre + '*', 0, None)); return              # ('quote_driver_' + service: every module of that name is read)
            self.hit('imports a module by a name it builds at run time (the guard cannot read it)'); return
        for m in s: self.imports.append((m, 0, None))

    def load_sink(self, q, node):
        pos, kw, odd = self.args_of(node)
        target = pos[1] if q in ('importlib.util.spec_from_file_location', 'importlib.machinery.SourceFileLoader', 'importlib.machinery.SourcelessFileLoader',
                                 'imp.load_source', 'imp.load_compiled', 'imp.load_dynamic', 'imp.load_package') and len(pos) > 1 else (pos[0] if pos else kw.get('path', U1))
        s = _strs(target)
        if s is None:
            if q == 'importlib.util.spec_from_file_location' and len(pos) < 2: return
            if self.strict or _src(target): self.hit('loads code from a file whose name it builds at run time (the guard cannot read it)')
            return
        for p in s:
            if q == 'runpy.run_module': self.imports.append((p, 0, None))
            elif q in ('site.addsitedir',): self.syspath.append(p)
            else: self.runs.append((os.path.join(self.ctx.get('cwd') or os.getcwd(), p), 'a file it loads', 'py'))

    def ffi_import(self, m):
        self.ffi = True

    def ffi_load(self, q, node):
        pos, kw, odd = self.args_of(node)
        if q in ('ctypes.util.find_library', 'cffi.FFI'): return
        if q in ('objc.lookUpClass', 'Foundation.NSClassFromString'):
            s = _strs(pos[0]) if pos else None
            if s is None or any(DANGER_SYMS.match(x) for x in s): self.hit('loads native code it builds at run time or that starts programs (the guard cannot read it)')
            return
        s = _strs(pos[0]) if pos else None
        if pos and isinstance(pos[0], _K) and pos[0].v is None: s = ['(this process)']
        if not s: self.hit('loads a native library whose name it builds at run time (the guard cannot read it)'); return
        for lib in s:
            if re.search(r'(?i)security|libsystem|libc\b|libc\.|libobjc|foundation|corefoundation|appkit|\(this process\)|libdl|cfnetwork|carbon|osakit', lib):
                self.hit('loads a system library that can read the keychain or start programs')
            elif not str(lib).startswith(('/usr/lib/', '/System/')) and os.path.isabs(lib) and os.path.exists(lib) and not _signed(lib):
                self.hit('loads a native library built on this Mac (the guard cannot read it)')

    def ffi_call(self, q, node):
        sym = q.split('.')[-1] if '.' in q[4:] else ''
        if sym and DANGER_SYMS.match(sym): self.hit('calls a native function that starts programs or reads the keychain')
        lib = q[4:].rsplit('.', 1)[0] if sym else q[4:]
        if re.search(r'(?i)security|\(this process\)|libc\b|libsystem', lib) and sym: self.hit('calls into a system library that can read the keychain or start programs')


def _norm(q):
    q = q or ''
    for a, b in (('posix.', 'os.'), ('nt.', 'os.'), ('__builtin__.', 'builtins.'), ('io.open', 'builtins.open'), ('pathlib.PosixPath', 'pathlib.Path'),
                 ('os.path.os.', 'os.'), ('asyncio.subprocess.', 'asyncio.')):
        if q.startswith(a): q = b + q[len(a):]
    if q == 'open': q = 'builtins.open'
    return q


def _signed(path):
    """a program or library signed by Apple or a developer (not ad hoc): codesign's own reading"""
    try:
        p = subprocess.run(['/usr/bin/codesign', '-dvv', path], capture_output=True, timeout=3, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError): return False
    out = p.stderr.decode('utf-8', 'replace')
    if p.returncode != 0 or 'Signature=adhoc' in out: return False
    team = re.search(r'TeamIdentifier=(\S+)', out)
    return bool(re.search(r'Authority=(?:Software Signing|Apple )', out)) or bool(team and team.group(1) != 'not')


def py_rules(src, ctx):
    """the first rule a Python program breaks (the structural reading), or None. ctx: file, cwd, env, exe, argv, mode ('cmd' strict: a one-liner,
    a here-doc; 'file': a script, a module), depth, tier_b"""
    if ctx.get('depth', 0) > 4: return 'code nested too deep to check'
    try: tree = ast.parse(src)
    except (SyntaxError, ValueError, MemoryError): return None
    except RecursionError: return 'a program nested too deep to check'
    ev = _PyEval(tree, ctx)
    try: hits = ev.check()
    except RecursionError: return 'a program nested too deep to check'
    if hits: return hits[0]
    for s in ev.strings_known():
        h = match_rules([s], tier_b=ctx.get('tier_b', True))
        if h: return h
        if ROUTES.search(s): return 'uses or changes a saved login through the dashboard (the owner\'s click in Settings only)'
    depth = ctx.get('depth', 0)
    for line, env, cwd in ev.cmds[:24]:
        try: check_command(line, cwd or ctx.get('cwd') or os.getcwd(), depth + 1, env0=env, virt=ev.made, strict=ctx.get('mode', 'cmd') == 'cmd')
        except Refuse as e: return str(e)
    for path, why, lang in ev.runs[:MAX_FILES]:
        if path in ev.made and ev.made[path] is None: return 'runs a file it makes from something the guard cannot read'
        h = scan_file(path, why, depth + 1, lang=lang, ctx=ctx)
        if h: return h
    h = _imports(ev, ctx)
    if h: return h
    return None


def py_imports_only(src, ctx):
    """a reviewed script: the local modules it imports, read in turn (one changed since main's review is read in full)"""
    try: tree = ast.parse(src)
    except (SyntaxError, ValueError, MemoryError, RecursionError): return None
    ev = _PyEval(tree, ctx)
    ev.collect()
    for node in ast.walk(tree):                                                 # (the folders it adds to sys.path)
        if isinstance(node, ast.Call):
            f = ev.ev(node.func)
            if isinstance(f, _Ref) and f.q in ('sys.path.insert', 'sys.path.append') and node.args:
                v = _strs(ev.ev(node.args[-1]))
                ev.syspath += [os.path.join(ctx.get('cwd') or os.getcwd(), os.path.expanduser(x)) for x in v] if v else []
    return _imports(ev, ctx)


def _strings_known(self):
    """every known string the program computes on the way to a call (not its plain literals: the text rules read those), as one text a line"""
    out = []
    names = ('join', 'replace', 'decode', 'b64decode', 'fromhex', 'chr', 'translate', 'unhexlify', 'decompress', 'urlsafe_b64decode', 'b32decode', 'unquote',
             'loads', 'encode', 'reversed', 'bytes', 'swapcase', 'getattr', 'b16decode', 'a85decode', 'b85decode', 'decodebytes', 'map', 'reduce', 'sub', 'bytearray')
    for node in ast.walk(self.tree):
        if isinstance(node, (ast.Call, ast.BinOp, ast.Subscript)) and not isinstance(self.parent.get(id(node)), (ast.BinOp, ast.JoinedStr)):
            if isinstance(node, ast.Call):
                f = node.func
                nm = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else '')
                if nm not in names: continue
            elif isinstance(node, ast.BinOp):
                if isinstance(node.op, ast.Add) and not any(isinstance(n, ast.Call) and getattr(n.func, 'id', getattr(n.func, 'attr', '')) in names for n in ast.walk(node)): continue
            elif not (isinstance(node.slice, ast.Slice) and node.slice.step is not None): continue
            try: v = self.ev(node)
            except Refuse: raise
            except Exception: continue
            for o in _opts(v):
                if isinstance(o, _K):
                    x = o.v
                    if isinstance(x, (bytes, bytearray)): x = bytes(x).decode('latin-1')
                    if isinstance(x, list): x = ' '.join(str(i) for i in x[:200])
                    if isinstance(x, str) and 3 <= len(x) <= 200000: out.append(x)
            if len(out) > 2000: break
    return ['\n'.join(out)] if out else []


_PyEval.strings_known = _strings_known


STDLIB = None


def _stdlib():
    global STDLIB
    if STDLIB is None:
        names = set(sys.builtin_module_names)
        d = os.path.dirname(os.__file__)
        for base in (d, os.path.join(d, 'lib-dynload')):
            try:
                for n in os.listdir(base):
                    if n.endswith('.py'): names.add(n[:-3])
                    elif '.' not in n: names.add(n)
                    elif n.endswith('.so'): names.add(n.split('.')[0])
            except OSError: pass
        STDLIB = names
    return STDLIB


def _imports(ev, ctx):
    """the local modules a program imports (its folder, PYTHONPATH, the folders it adds to sys.path): read in turn; a folder it adds that the
    guard cannot read makes any import that is not the standard library's unreadable"""
    base = os.path.dirname(os.path.realpath(ctx['file'])) if ctx.get('file') else (ctx.get('cwd') or os.getcwd())
    env = ctx.get('env') or {}
    dirs = [base] + [d for d in (env.get('PYTHONPATH') or '').split(':') if d]
    unknown = any(d is None for d in ev.syspath)
    dirs += [d for d in ev.syspath if d]
    seen, n = set(), 0
    for mod, level, names in ev.imports[:200]:
        if not mod and not names: continue
        if level:
            pkg = base
            for _ in range(level - 1): pkg = os.path.dirname(pkg)
            cands = [os.path.join(pkg, *mod.split('.')) if mod else pkg]
            roots = [pkg]
        elif mod.endswith('*'):
            cands = sorted({os.path.splitext(f)[0] for d in dirs for f in glob.glob(os.path.join(d, *mod.split('.')) + '.py')})[:MAX_FILES]
            roots = dirs
        else:
            top = mod.split('.')[0]
            if top in _stdlib() and not any(os.path.exists(os.path.join(d, top + '.py')) or os.path.isdir(os.path.join(d, top)) for d in dirs[:1]):
                continue
            cands = [os.path.join(d, *mod.split('.')) for d in dirs]
            roots = dirs
        found = False
        for c in cands:
            for f in [c + '.py', os.path.join(c, '__init__.py')] + [os.path.join(c, x + '.py') for x in (names or []) if x != '*'][:20]:
                rf = os.path.realpath(f)
                if rf in seen or not os.path.isfile(rf): continue
                seen.add(rf); found = True; n += 1
                if n > MAX_FILES: return 'imports more modules than the guard reads'
                h = scan_file(rf, 'a module it imports', ctx.get('depth', 0), lang='py', ctx=dict(ctx, mode='file', argv=None))
                if h: return h
            for ext in ('.so', '.dylib', '.pyc'):
                if os.path.isfile(c + ext) or any(f.startswith(os.path.basename(c) + '.') and f.endswith(ext) for f in _listdir(os.path.dirname(c))):
                    if not os.path.realpath(c).startswith(SYSTEM_DIRS) and '/site-packages/' not in c:
                        return 'imports compiled code built on this Mac (the guard cannot read it)'
        if not found and unknown and (mod or '').split('.')[0] not in _stdlib():
            return 'imports a module from a folder it builds at run time (the guard cannot read it)'
    return None


def _listdir(d):
    try: return os.listdir(d)[:2000]
    except OSError: return []


# ---------------------------------------------------------------- JavaScript (node, deno, bun), JXA, AppleScript and the other languages
def _js_lex(src):
    """(src with every comment, string, template text and regex blanked to spaces, [(start, end, value, template, substitutions)]) of a JS text"""
    out, lits, i, n, prev = list(src), [], 0, len(src), ''
    word = re.compile(r'[A-Za-z_$][\w$]*')

    def blank(a, b):
        for k in range(a, b):
            if out[k] != '\n': out[k] = ' '
    while i < n:
        if not i & 8191: in_time()
        c = src[i]
        if c == '/' and src[i + 1:i + 2] == '/':
            j = src.find('\n', i); j = n if j < 0 else j; blank(i, j); i = j; continue
        if c == '/' and src[i + 1:i + 2] == '*':
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2; blank(i, j); i = j; continue
        if c in '"\'':
            j, buf = i + 1, []
            while j < n and src[j] != c and src[j] != '\n':
                if src[j] == '\\' and j + 1 < n: buf.append(src[j:j + 2]); j += 2; continue
                buf.append(src[j]); j += 1
            lits.append((i, j + 1, unescape(''.join(buf)), False, False)); blank(i + 1, j); i = j + 1; prev = 'x'; continue
        if c == '`':
            j, depth, has, parts = i + 1, 0, False, []
            seg = i + 1
            while j < n:
                if src[j] == '\\': j += 2; continue
                if src[j] == '`' and depth == 0: break
                if src[j:j + 2] == '${' and depth == 0:
                    parts.append(src[seg:j]); blank(seg, j); has = True; depth = 1; j += 2; continue
                if depth:
                    if src[j] == '{': depth += 1
                    elif src[j] == '}':
                        depth -= 1
                        if depth == 0: seg = j + 1
                    elif src[j] in '"\'`':
                        q = src[j]; j += 1
                        while j < n and src[j] != q:
                            j += 2 if src[j] == '\\' else 1
                j += 1
            if depth == 0: parts.append(src[seg:j]); blank(seg, j)
            lits.append((i, j + 1, src[i + 1:j], True, has)); i = j + 1; prev = 'x'; continue
        if c == '/' and (prev in ('', '(', ',', '=', ':', '[', '!', '&', '|', '?', '{', '}', ';', '+', '-', '*', '%', '<', '>', '~', '^') or
                         prev in ('return', 'typeof', 'case', 'do', 'else', 'in', 'of', 'new', 'delete', 'void', 'throw', 'yield', 'await')):
            j, cls = i + 1, False
            while j < n and src[j] != '\n':
                if src[j] == '\\': j += 2; continue
                if src[j] == '[': cls = True
                elif src[j] == ']': cls = False
                elif src[j] == '/' and not cls: break
                j += 1
            j += 1
            while j < n and src[j].isalpha(): j += 1
            blank(i, j); i = j; prev = 'x'; continue
        m = word.match(src, i)
        if m: prev = m.group(0); i = m.end(); continue
        if not c.isspace(): prev = c
        i += 1
    return ''.join(out), lits


def _js_span(code, i):
    """code[i] is an opening bracket: the index after its match (strings are blanked already)"""
    pairs = {'(': ')', '[': ']', '{': '}'}
    stack, j = [pairs[code[i]]], i + 1
    while j < len(code) and stack:
        c = code[j]
        if c in pairs: stack.append(pairs[c])
        elif c in ')]}':
            if c != stack[-1]: return len(code)
            stack.pop()
        j += 1
    return j


def _js_args(code, src, open_i):
    """the top-level arguments of a call whose '(' is at open_i: [(start, end)]"""
    end = _js_span(code, open_i)
    out, depth, s = [], 0, open_i + 1
    for j in range(open_i + 1, end - 1):
        c = code[j]
        if c in '([{': depth += 1
        elif c in ')]}': depth -= 1
        elif c == ',' and depth == 0: out.append((s, j)); s = j + 1
    if src[s:end - 1].strip(): out.append((s, end - 1))
    return out


class _JS:
    """one JavaScript program, read for the calls the guard reads (child_process, Deno, Bun, eval, a computed require), each first argument
    evaluated from the program's own constants"""

    def __init__(self, src, ctx):
        self.src, self.ctx = src, ctx
        self.code, self.lits = _js_lex(src)
        self.litmap = {s: (v, t, h, e) for s, e, v, t, h in self.lits}
        self.decls = {}
        for m in re.finditer(r'(?:\b(?:const|let|var)\s+|(?<![\w$.])(?=[A-Za-z_$][\w$]*\s*=[^=>]))([A-Za-z_$][\w$]*)\s*=(?![=>])\s*', self.code):
            self.decls.setdefault(m.group(1), []).append(self.expr_end(m.end()))
        self.hits, self.cmds, self.strict = [], [], ctx.get('mode', 'cmd') == 'cmd'

    def expr_end(self, i):
        depth, j, n = 0, i, len(self.code)
        while j < n:
            c = self.code[j]
            if c in '([{': depth += 1
            elif c in ')]}':
                if depth == 0: break
                depth -= 1
            elif depth == 0 and c in ';,': break
            elif depth == 0 and c == '\n':
                rest = self.code[j + 1:j + 200].lstrip()
                if not rest[:1] or not (rest[:1] in '?:.+-*/|&<>=' or rest.startswith(('||', '&&', '??'))):
                    prev = self.code[i:j].rstrip()
                    if not prev or prev[-1] not in '=+-*/|&?:(,[{<>': break
            j += 1
        return (i, j)

    def val(self, a, b, depth=0):
        """('K', [strings]) known, ('P', None) a benign unknown (a number, a path from the file's own place, the environment), ('U', None)"""
        if depth > 6: return ('U', None)
        s = self.src[a:b].strip(); c = self.code[a:b].strip()
        off = a + (len(self.src[a:b]) - len(self.src[a:b].lstrip()))
        if not s: return ('U', None)
        s2 = re.sub(r'^await\s+', '', s)
        if s2 != s: return self.val(off + (len(s) - len(s2)), b, depth + 1)
        if s.startswith('(') and _js_span(self.code, off) >= off + len(c):
            return self.val(off + 1, off + len(c) - 1, depth + 1)
        if off in self.litmap and self.litmap[off][3] == off + len(s):
            v, tpl, has, e = self.litmap[off]
            if not tpl or not has: return ('K', [v])
            return ('T', v)
        for op in ('||', '??'):
            parts = self.split_top(off, off + len(s), op)
            if len(parts) > 1:
                vals = [self.val(x, y, depth + 1) for x, y in parts]
                ks = [v for v in vals if v[0] == 'K']
                if all(v[0] in ('K', 'E') for v in vals): return ('K', sum((v[1] for v in ks), [])) if ks else ('P', None)
                return ('U', None) if any(v[0] == 'U' for v in vals) else ('P', None)
        q = self.split_top(off, off + len(s), '?')
        if len(q) == 2:
            alts = self.split_top(q[1][0], q[1][1], ':')
            if len(alts) == 2:
                vals = [self.val(x, y, depth + 1) for x, y in alts]
                if all(v[0] == 'K' for v in vals): return ('K', vals[0][1] + vals[1][1])
                return ('U', None) if any(v[0] == 'U' for v in vals) else ('P', None)
        m = re.fullmatch(r'process\s*\.\s*env\s*(?:\.\s*([A-Za-z_]\w*)|\[\s*(["\'])(\w+)\2\s*\])', s)
        if m:
            k = m.group(1) or m.group(3); e = self.ctx.get('env') or {}
            return ('K', [e[k]]) if k in e else ('E', None)
        if re.fullmatch(r'process\s*\.\s*execPath', s): return ('K', ['node'])
        if re.fullmatch(r'-?\d+(?:\.\d+)?|(?:Number|parseInt|parseFloat|String)\s*\([\s\S]*\)|[\w$.]+\.length|Date\.now\(\)|process\.pid', s): return ('P', None)
        if re.fullmatch(r'__dirname|__filename|import\.meta\.(?:url|dirname|filename)', s) or re.match(r'(?:path\s*\.\s*)?(?:join|resolve|dirname|basename)\s*\(|new\s+URL\s*\(|fileURLToPath\s*\(', s):
            return self.pathval(s, off, depth)
        if re.fullmatch(r'JSON\s*\.\s*stringify\s*\([\s\S]*\)', s): return ('P', None)
        if re.fullmatch(r'[A-Za-z_$][\w$]*', s):
            ds = self.decls.get(s)
            if not ds: return ('U', None)
            vals = [self.val(x, y, depth + 1) for x, y in ds[:8]]
            if all(v[0] == 'K' for v in vals): return ('K', sum((v[1] for v in vals), []))
            if any(v[0] == 'X' for v in vals): return ('X', None)
            if any(v[0] == 'U' for v in vals): return ('U', None)
            if any(v[0] == 'T' for v in vals): return ('U', None) if len(vals) > 1 else vals[0]
            return ('P', None)
        return ('X', None) if JS_TAINT.search(s) else ('U', None)          # (X: made from the network, a file, stdin, argv or a transform)

    def pathval(self, s, off, depth):
        f = self.ctx.get('file')
        if re.fullmatch(r'__dirname|import\.meta\.dirname', s): return ('K', [os.path.dirname(f)]) if f else ('P', None)
        if re.fullmatch(r'__filename|import\.meta\.filename', s): return ('K', [f]) if f else ('P', None)
        m = re.fullmatch(r'(?:fileURLToPath\s*\(\s*)?new\s+URL\s*\(\s*(["\'])([^"\']*)\1\s*,\s*import\.meta\.url\s*\)\s*\)?(?:\s*\.\s*pathname)?', s)
        if m: return ('K', [os.path.normpath(os.path.join(os.path.dirname(f), m.group(2)))]) if f else ('P', None)
        m = re.match(r'(?:path\s*\.\s*)?(join|resolve)\s*\(', s)
        if m:
            o = off + s.index('(', m.start())
            parts = _js_args(self.code, self.src, o)
            vals = [self.val(x, y, depth + 1) for x, y in parts]
            if vals and all(v[0] == 'K' and len(v[1]) == 1 for v in vals):
                p = os.path.join(*[v[1][0] for v in vals])
                return ('K', [os.path.normpath(p if os.path.isabs(p) or m.group(1) == 'join' else os.path.join(self.ctx.get('cwd') or os.getcwd(), p))])
            return ('U', None) if any(v[0] == 'U' for v in vals) else ('P', None)
        return ('P', None)

    def split_top(self, a, b, op):
        out, depth, s, j = [], 0, a, a
        while j < b:
            c = self.code[j]
            if c in '([{': depth += 1
            elif c in ')]}': depth -= 1
            elif depth == 0 and self.code.startswith(op, j) and not (op == '?' and self.code[j + 1:j + 2] in '?.'):
                out.append((s, j)); j += len(op); s = j; continue
            j += 1
        out.append((s, b))
        return out if len(out) > 1 else [(a, b)]

    def array(self, a, b, depth=0):
        """the words of an array argument: [('K', s) | ('P',) | ('U',)], or None (not readable)"""
        s = self.src[a:b].strip(); off = a + (len(self.src[a:b]) - len(self.src[a:b].lstrip()))
        if not s: return []
        if s.startswith('['):
            out = []
            for x, y in _js_args(self.code, self.src, off):
                t = self.src[x:y].strip()
                if t.startswith('...'): out.append(('U', None)); continue
                out.append(self.val(x, y))
            return out
        if re.fullmatch(r'[A-Za-z_$][\w$]*', s) and depth < 4:
            ds = self.decls.get(s)
            if ds and len(ds) == 1: return self.array(ds[0][0], ds[0][1], depth + 1)
        return None

    def words(self, vals):
        out = []
        for v in vals:
            if v[0] == 'K' and len(v[1]) == 1: out.append(_q(v[1][0]))
            elif v[0] == 'K': out.append('\x04')
            elif v[0] in ('P', 'E'): out.append('\x04')
            elif v[0] == 'T': out.append('\x04' if self.template_ok(v[1]) else '\x03')
            elif v[0] == 'U': out.append('\x04')
            else: out.append('\x03')
        return out

    def template_ok(self, raw):
        """a template's ${...} parts are numbers, paths of the file's own place or known names"""
        for m in re.finditer(r'\$\{([^{}]*)\}', raw):
            e = m.group(1).strip()
            if re.fullmatch(r'-?\d+|[\w$.]+\.length|(?:Number|parseInt|String)\([^()]*\)|JSON\.stringify\([^()]*\)', e): continue
            if re.fullmatch(r'[A-Za-z_$][\w$]*', e):
                ds = self.decls.get(e)
                if ds and all(self.val(x, y)[0] in ('K', 'P') for x, y in ds[:4]): continue
            return False
        return True

    def template_text(self, raw):
        def rep(m):
            e = m.group(1).strip()
            if re.fullmatch(r'[A-Za-z_$][\w$]*', e):
                ds = self.decls.get(e)
                if ds and len(ds) == 1:
                    v = self.val(*ds[0])
                    if v[0] == 'K' and len(v[1]) == 1: return v[1][0]
            return '\x04'
        return re.sub(r'\$\{([^{}]*)\}', rep, raw)

    def run(self):
        code, src = self.code, self.src
        mods, sinks = set(), {}
        for m in re.finditer(r'(?:require|import)\s*\(\s*$', code): pass
        cp = re.compile(r'''(?:node:)?child_process''')
        uses = [l for l in self.lits if not l[3] and cp.fullmatch(l[2] or '')]
        known = 0
        for s, e, v, t, h in uses:
            before = code[max(0, s - 400):s]
            m = re.search(r'(?:\b(?:const|let|var)\s+(\{[^}]*\}|[A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?(?:require|import)\s*\(\s*$)|(?:\bimport\s+(\*\s+as\s+[A-Za-z_$][\w$]*|[A-Za-z_$][\w$]*|\{[^}]*\})(?:\s*,\s*(\{[^}]*\}))?\s+from\s*$)', before)
            if not m:
                after = code[e:e + 60]
                if re.match(r'\s*\)\s*\.\s*(\w+)\s*\(', after):
                    nm = re.match(r'\s*\)\s*\.\s*(\w+)\s*\(', after).group(1)
                    o = e + after.index('(', after.index('.'))
                    self.sink(nm, o); known += 1
                    continue
                self.hits.append('uses child_process in a way the guard cannot follow'); continue
            known += 1
            grp = m.group(1) or m.group(2) or ''
            extra = m.group(3) or ''
            for g in (grp, extra):
                g = g.strip()
                if g.startswith('{'):
                    for part in g.strip('{}').split(','):
                        part = part.strip()
                        if not part: continue
                        if ':' in part: a, b = part.split(':', 1)
                        elif ' as ' in part: a, b = part.split(' as ', 1)
                        else: a, b = part, part
                        sinks[b.strip()] = a.strip()
                elif g.startswith('*'): mods.add(g.split()[-1])
                elif g: mods.add(g)
        for local, name in sinks.items():
            for m in re.finditer(r'(?<![\w$.])%s\s*\(' % re.escape(local), code):
                self.sink(name, m.end() - 1)
        for mod in mods:
            for m in re.finditer(r'(?<![\w$.])%s\s*\.\s*(\w+)\s*\(' % re.escape(mod), code):
                self.sink(m.group(1), m.end() - 1)
            for m in re.finditer(r'(?<![\w$.])%s(?!\s*\.\s*\w+\s*\()(?![\w$])' % re.escape(mod), code):
                if not re.match(r'\s*(?:=|from)', code[m.end():m.end() + 6]) and not re.search(r'(?:const|let|var|import|\*\s+as)\s*$', code[max(0, m.start() - 20):m.start()]):
                    self.hits.append('passes child_process around (the guard cannot follow it)')
        if re.search(r'process\s*\.\s*(?:binding|_linkedBinding|dlopen)\s*\(|\bDeno\s*\.\s*(?:run|Command|dlopen)\b|\bBun\s*\.\s*(?:spawn|spawnSync|\$)|\bnew\s+Function\b|'
                     r'(?<![\w$.])Function\s*\(|\bvm\s*\.\s*(?:run\w*|compile\w*|Script|SourceTextModule)\b|require\s*\(\s*(?![\'"\s])|(?<![\w$.])import\s*\(\s*(?![\'"\s])|'
                     r'(?<![\w$.])eval\s*\(|setTimeout\s*\(\s*["\'`]|setInterval\s*\(\s*["\'`]|\bWebAssembly\b|worker_threads|\bnew\s+Worker\s*\(', code):
            m = re.search(r'(?<![\w$.])eval\s*\(', code)
            if m:
                args = _js_args(code, src, m.end() - 1)
                v = self.val(*args[0]) if args else ('U', None)
                if v[0] == 'K':
                    for x in v[1][:4]:
                        h = js_rules(x, dict(self.ctx, depth=self.ctx.get('depth', 0) + 1))
                        if h: self.hits.append(h)
                    code = code[:m.start()] + ' ' * (m.end() - m.start()) + code[m.end():]
            if re.search(r'process\s*\.\s*(?:binding|_linkedBinding|dlopen)\s*\(|\bDeno\s*\.\s*(?:run|Command|dlopen)\b|\bBun\s*\.\s*(?:spawn|spawnSync|\$)|\bnew\s+Function\b|'
                         r'(?<![\w$.])Function\s*\(|\bvm\s*\.\s*(?:run\w*|compile\w*|Script|SourceTextModule)\b|require\s*\(\s*(?![\'"\s])|(?<![\w$.])import\s*\(\s*(?![\'"\s])|'
                         r'(?<![\w$.])eval\s*\(|setTimeout\s*\(\s*["\'`]|setInterval\s*\(\s*["\'`]|\bWebAssembly\b|\bnew\s+Worker\s*\(', code):
                self.hits.append('runs code it does not hold (eval, Function, vm, a computed require or import, a worker: the guard cannot read it)')
        for l in self.lits:
            if not l[3] and re.fullmatch(r'(?:node:)?(?:ffi|ffi-napi|ffi-rs|node-ffi|koffi|ref-napi|node-gyp-build|bindings|dlopen|@napi-rs/\S+)', l[2] or ''):
                self.hits.append('loads native code (an FFI: the guard cannot follow what it calls)')
            if not l[3] and re.search(r'\.node$', l[2] or '') and re.search(r'require\s*\(\s*$', code[max(0, l[0] - 30):l[0]]):
                self.hits.append('loads native code (an FFI: the guard cannot follow what it calls)')
        for m in re.finditer(r'(?<![\w$])(?:fs\s*\.\s*(?:promises\s*\.\s*)?|fsp\s*\.\s*)?(writeFileSync|writeFile|appendFileSync|appendFile|rmSync|rm|unlinkSync|unlink|renameSync|rename|'
                             r'copyFileSync|copyFile|cpSync|cp|symlinkSync|symlink|truncateSync|truncate|chmodSync|chmod|createWriteStream|rmdirSync|rmdir|linkSync|link)\s*\(', code):
            args = _js_args(code, src, m.end() - 1)
            for k, (x, y) in enumerate(args[:2]):
                if k == 1 and m.group(1) not in ('renameSync', 'rename', 'copyFileSync', 'copyFile', 'cpSync', 'cp', 'symlinkSync', 'symlink', 'linkSync', 'link'): break
                v = self.val(x, y)
                if v[0] == 'K':
                    for p in v[1]:
                        rp = os.path.join(self.ctx.get('cwd') or os.getcwd(), os.path.expanduser(p))
                        if is_protected(rp) or (m.group(1) in ('rmSync', 'rm', 'cpSync', 'cp') and covers_protected(rp)):
                            self.hits.append('changes a file that enforces the login guard')
        return self.hits

    def sink(self, name, open_i):
        args = _js_args(self.code, self.src, open_i)
        if name in ('exec', 'execSync'):
            if not args: return
            v = self.val(*args[0])
            if v[0] == 'K': self.cmds += [x for x in v[1][:8]]
            elif v[0] == 'T' and self.template_ok(v[1]): self.cmds.append(self.template_text(v[1]))
            else: self.hits.append('starts a shell command it builds at run time (the guard cannot read it)')
            return
        if name in ('spawn', 'spawnSync', 'execFile', 'execFileSync', 'fork'):
            if not args: return
            v = self.val(*args[0])
            if v[0] == 'X' or (v[0] in ('U', 'T', 'P', 'E') and self.strict) or (v[0] == 'T' and not self.template_ok(v[1])):
                self.hits.append('starts a program whose name it builds at run time (the guard cannot read it)'); return
            progs = v[1] if v[0] == 'K' else ['\x04']
            rest = []
            if len(args) > 1 and self.src[args[1][0]:args[1][1]].strip().startswith(('[', )) or (len(args) > 1 and re.fullmatch(r'\s*[A-Za-z_$][\w$]*\s*', self.src[args[1][0]:args[1][1]])):
                arr = self.array(*args[1])
                rest = self.words(arr) if arr is not None else ['\x03']
            opts = self.src[args[-1][0]:args[-1][1]] if len(args) > 1 else ''
            if re.search(r'\bshell\s*:\s*(?!false\b)', opts):
                for p in progs: self.cmds.append(p + ' ' + ' '.join(rest))
                return
            if name == 'fork':
                for p in progs: self.cmds.append('node ' + _q(p) + ' ' + ' '.join(rest))
                return
            for p in progs: self.cmds.append(' '.join([_q(p) if '\x04' not in p else '\x04'] + rest))
            return
        if name in ('execFile', 'spawn'): return


JS_TAINT = re.compile(r'fetch\s*\(|\.text\s*\(|\.json\s*\(|readFile|http|socket|\bnet\b|process\s*\.\s*(?:argv|stdin)|\bstdin\b|atob|btoa|fromCharCode|'
                      r'charCodeAt|Buffer\s*\.\s*from|\.replace\s*\(|\.split\s*\(|\.reverse\s*\(|\.join\s*\(|decodeURI|unescape|\.map\s*\(|reduce\s*\(|String\s*\.\s*raw|'
                      r'\beval\b|Function|require\s*\(|import\s*\(|child_process|execSync|spawnSync|\bexec\s*\(|readline|prompt\s*\(|\.toString\s*\(\s*\d')
JS_RISK = re.compile(r'child_process|\beval\b|Function\s*\(|\bvm\b|require\s*\(|import\s*\(|\bDeno\b|\bBun\b|process\s*\.\s*(?:binding|_linkedBinding|dlopen)|'
                     r'\bfs\b|fs/promises|writeFile|appendFile|\brm(?:Sync)?\s*\(|unlink|rename|copyFile|cpSync|symlink|truncate|chmod|createWriteStream|ffi|koffi|\.node\b|'
                     r'WebAssembly|Worker\s*\(|setTimeout\s*\(\s*["\'`]|setInterval\s*\(\s*["\'`]|execSync|spawn|execFile|fork\s*\(')


def js_rules(src, ctx):
    """the first rule a JavaScript program breaks (the structural reading), or None"""
    if ctx.get('depth', 0) > 4: return 'code nested too deep to check'
    if not JS_RISK.search(src): return None                                     # (no call the guard reads: page code, mostly)
    js = _JS(src, ctx)
    hits = js.run()
    if hits: return hits[0]
    for c in js.cmds[:24]:
        try: check_command(c, ctx.get('cwd') or os.getcwd(), ctx.get('depth', 0) + 1, env0=ctx.get('env'), strict=ctx.get('mode', 'cmd') == 'cmd')
        except Refuse as e: return str(e)
    return None


def jxa_rules(src, ctx):
    """JXA (osascript -l JavaScript): the shell it starts must be a known text; the ObjC bridge with text it builds at run time is refused"""
    js = _JS(src, ctx)
    code = js.code
    hits = js.run()
    if hits: return hits[0]
    for m in re.finditer(r'\b(doShellScript|doScript|keystroke|runScript|initWithSource|stuff)\s*\(', code):
        args = _js_args(code, src, m.end() - 1)
        v = js.val(*args[0]) if args else ('U', None)
        if v[0] != 'K': return 'a script starts a command it builds at run time (the guard cannot read it)'
        if m.group(1) in ('doShellScript', 'doScript'):
            for c in v[1][:8]:
                try: check_command(c, ctx.get('cwd') or os.getcwd(), ctx.get('depth', 0) + 1, strict=True)
                except Refuse as e: return str(e)
    bridge = re.search(r'\bObjC\s*\.\s*(?:import|bindFunction|castRefToObject|registerSubclass|unwrap|wrap|deepUnwrap)\b|\$\s*\.\s*\w+|\$\s*\(', code)
    if bridge:
        for m in re.finditer(r'\bObjC\s*\.\s*(?:import|bindFunction)\s*\(', code):
            args = _js_args(code, src, m.end() - 1)
            v = js.val(*args[0]) if args else ('U', None)
            if v[0] != 'K': return 'loads native code it names at run time (the guard cannot read it)'
        if re.search(r'\bObjC\s*\.\s*bindFunction|\$\s*\.\s*(?:NSTask|NSAppleScript|NSUserAppleScriptTask|dlopen|dlsym|system|popen|NSBundle|NSClassFromString|objc_\w+)', code):
            return 'starts programs or loads code through the ObjC bridge'
        if re.search(r'String\s*\.\s*fromCharCode|charCodeAt|\.replace\s*\(|\.split\s*\(|\.reverse\s*\(|\.join\s*\(|atob\s*\(|\$\{|\bunescape\s*\(|decodeURI', code):
            return 'the ObjC bridge with text it builds at run time (the guard cannot read what it calls)'
    if re.search(r'make\s+(?:new\s+)?login\s+item|loginItems|LaunchAgents', src, re.I): return 'adds a program that runs by itself later (a login item)'
    return None


AS_SINK = re.compile(r'\b(do\s+shell\s+script|run\s+script|do\s+script|keystroke|load\s+script|store\s+script|do\s+JavaScript|execute\s+javascript)\b', re.I)


def as_rules(src, ctx):
    """AppleScript: do shell script, run script, Terminal's do script, keystroke and load script take a known text (literals joined with &) or
    are refused; ASObjC and login items are refused"""
    if re.search(r'make\s+(?:new\s+)?login\s+item', src, re.I): return 'adds a program that runs by itself later (a login item)'
    if re.search(r'\buse\s+framework\b|current\s+application\s*\'s\s+(?:NSTask|NSAppleScript|NSBundle|NSUserAppleScriptTask)', src, re.I):
        return 'starts programs or loads code through AppleScriptObjC'
    for m in AS_SINK.finditer(src):
        line = src[m.end():].split('\n', 1)[0]
        line = re.split(r'\s+(?:with\s+administrator|without|with\s+prompt|in\s+(?:front\s+)?(?:window|tab)|user\s+name|password|altering|using\s+\{)', line, flags=re.I)[0]
        e = line.strip()
        if m.group(1).lower().startswith(('execute javascript', 'do javascript')): continue
        if not e: continue
        pieces = re.findall(r'"((?:[^"\\]|\\.)*)"', e)
        rest = re.sub(r'"(?:[^"\\]|\\.)*"', '', e)
        if not pieces or re.search(r'[^\s&()]', rest):
            return 'a script starts a command it builds at run time (the guard cannot read it)'
        text = ''.join(unescape(p) for p in pieces)
        if m.group(1).lower().startswith(('do shell', 'do script')):
            try: check_command(text, ctx.get('cwd') or os.getcwd(), ctx.get('depth', 0) + 1, strict=True)
            except Refuse as e2: return str(e2)
        elif m.group(1).lower().startswith('run script'):
            h = as_rules(text, dict(ctx, depth=ctx.get('depth', 0) + 1)) if ctx.get('depth', 0) < 4 else 'code nested too deep to check'
            if h: return h
    return None


OTHER_SINK = re.compile(r'\bsystem\s*\(|(?<![\w.])exec\s*[(\s"\']|\bexecv\w*\s*\(|\bspawn\w*\s*[(\s]|\bpopen\w*\s*\(|`[^`\n]*`|\bqx\s*[{(\[/|]|%x[{(\[]|IO\s*\.\s*popen|Open3|'
                        r'PTY\s*\.\s*spawn|Process\s*\.\s*spawn|Kernel\s*\.\s*(?:system|exec|spawn)|\bopen\s*\(?\s*[\w$]+\s*,\s*["\'](?:\||-\|)|\bopen\s*\(?\s*["\']\||'
                        r'shell_exec|passthru|proc_open|pcntl_exec|os\s*\.\s*execute|io\s*\.\s*popen|\bProcess\s*\(\s*\)|NSTask|posix_spawn|\bfork\s*\(|\beval\b|'
                        r'instance_eval|class_eval|module_eval|(?<![\w.])send\s*\(|public_send|__send__|Fiddle|\bFFI\b|DynaLoader|dlopen|dlsym|package\s*\.\s*loadlib|'
                        r'loadstring|(?<![\w.])load\s*\(|dofile|\bsystem2\s*\(|\bshell\s*\(|\bpipe\s*\(|uplevel|print\s*\|\s*"|\|\s*getline|syscall|'
                        r'Runtime\s*\.\s*getRuntime|ProcessBuilder|create_function|\bassert\s*\(\s*\$|include\s*\(?\s*\$|require\s*\(?\s*\$|\bdo\s+shell\s+script', re.I)
OTHER_BUILD = re.compile(r'(?<![\w$])s/[^/\n]*/[^/\n]*/[a-z]*|(?<![\w$])(?:tr|y)/[^/\n]*/[^/\n]*/|\btr\s*\(|\.tr\s*\(|\.gsub|\.sub\s*\(|\.reverse|\breverse\b|\bjoin\b|\bmap\b|'
                         r'\bchr\b|\bord\b|\bpack\b|\bunpack\b|sprintf|\.chr\b|\.ord\b|decode|base64|\bhex\b|\boct\b|\$ARGV|@ARGV|\bARGV\b|%ENV|\bENV\s*\[|getenv|<STDIN>|'
                         r'<>|\bgets\b|readline|STDIN|File\s*\.\s*read|IO\s*\.\s*read|LWP|HTTP::|Net::|open-uri|URI\.|Socket|curl_|file_get_contents|fopen|fgets|'
                         r'\$\{|\$\(|\.\.|\bconcat\b|\.\s*\$\w|\$\w+\s*\.\s*["\$]|string\s+(?:map|reverse|range)|\bformat\b|\bsubst\b|encoding\s+convertfrom|'
                         r'\.each|\.inject|UnicodeScalar|Character\s*\(|UInt8\s*\(|Data\s*\(\s*base64|replacingOccurrences|\.reversed\s*\(|\$[0-9NF]\b|\$\w+\s*[-+^]\s*\d|'
                         r'\bsubstr\b|\bsplit\b|\blc\b|\buc\b|\bsprintf\b|\bstr_replace|strrev|str_rot13|base_convert|\bimplode\b', re.I)


def other_rules(src, ctx, lang=''):
    """perl, ruby, php, lua, tcl, R, awk, swift, C and the rest: code that starts a program or loads code AND builds text at run time is refused"""
    if lang in ('awk',) and re.search(r'\bsystem\s*\(|\|\s*getline|print\s*\|\s*"|printf?[^;\n]*\|\s*"', src):
        if re.search(r'\$[0-9NF]|\$\w|getline|\bsubstr\b|sprintf|\bsub\s*\(|gsub|toupper|tolower|\bsplit\s*\(|ENVIRON|ARGV', src): return 'a program runs a command it builds from its input (the guard cannot read it)'
    if lang == 'sed' and re.search(r'(?:^|[;\n{}])\s*e\b|(?:^|[;\n{}])\s*s(.).*?\1.*?\1[gpIi0-9]*e', src): return 'sed runs its input as a command (the e command)'
    if OTHER_SINK.search(src) and OTHER_BUILD.search(src):
        return 'a program that starts or loads code builds text at run time (the guard cannot read what it starts)'
    return None


def lang_of(name='', path='', text=''):
    """'py', 'js', 'as', 'jxa', 'sh', 'awk', 'other' or '' (not code the guard reads by structure)"""
    n = os.path.basename(name or '')
    if n:
        if re.match(r'^(?:python[\d.]*|pythonw|pypy[\d.]*|ipython\d*)$', n): return 'py'
        if re.match(r'^(?:node|nodejs|deno|bun|ts-node|tsx)$', n): return 'js'
        if n == 'osascript': return 'as'
        if SHELLS.match(n) or n in ('source', '.'): return 'sh'
        if n in ('awk', 'gawk', 'nawk', 'mawk'): return 'awk'
        if INTERP.match(n) and n not in ('make', 'gmake', 'npm', 'yarn', 'pnpm', 'xargs', 'parallel', 'watch', 'open', 'eval', 'exec'): return 'other'
    ext = os.path.splitext(path or '')[1].lower()
    first = (text or '')[:200].split('\n', 1)[0]
    if ext in ('.py', '.pyw') or re.match(r'#!.*\bpython', first): return 'py'
    if ext in ('.js', '.mjs', '.cjs', '.ts', '.mts', '.cts', '.jsx', '.tsx') or re.match(r'#!.*\b(?:node|deno|bun)', first): return 'js'
    if ext == '.jxa' or re.match(r'#!.*osascript.*JavaScript', first): return 'jxa'
    if ext in ('.applescript', '.scpt') or re.match(r'#!.*osascript', first): return 'as'
    if ext in ('.sh', '.bash', '.zsh', '.ksh', '.command', '.tool', '.fish') or re.match(r'#!.*\b(?:ba|z|da|k)?sh\b', first): return 'sh'
    if ext == '.awk': return 'awk'
    if ext in ('.rb', '.pl', '.pm', '.php', '.lua', '.tcl', '.r', '.exp', '.swift', '.c', '.cc', '.cpp', '.m', '.mm', '.go', '.rs', '.java', '.kt', '.scala', '.groovy') or \
            re.match(r'#!.*\b(?:perl|ruby|php|lua|tclsh|Rscript|expect|swift)', first): return 'other'
    return ''


def code_rules(lang, text, ctx):
    """the structural reading of a program's code: the first rule it breaks, or None"""
    if not text or not lang: return None
    if lang == 'py':
        r = py_rules(text, ctx)
        if r is None and not _parses(text): return other_rules(text, ctx, 'py')
        return r
    if lang == 'js': return js_rules(text, ctx)
    if lang == 'jxa': return jxa_rules(text, ctx)
    if lang == 'as': return as_rules(text, ctx)
    if lang == 'sh':
        try: check_command(text, ctx.get('cwd') or os.getcwd(), ctx.get('depth', 0) + 1, env0=ctx.get('env'), script=ctx.get('file'), strict=ctx.get('mode') == 'cmd')
        except Refuse as e: return str(e)
        return None
    return other_rules(text, ctx, lang)


def _parses(text):
    try: ast.parse(text); return True
    except (SyntaxError, ValueError, MemoryError, RecursionError): return False


# ---------------------------------------------------------------- the shell: commands, words, here-docs, substitutions
OPS = ('&&', '||', ';;', '|&', ';', '|', '&', '\n')
REDIR = re.compile(r'(?:\d*|&)(?:>>|>\||>&|>|<<<|<<-|<<|<>|<&|<)')


DOLLAR = '\ue7ff'                                                               # (a $ the shell does not expand: single-quoted or escaped)


def _ansi_c(body): return unescape(body)


class Unit:
    __slots__ = ('words', 'redirs', 'heredocs', 'hd_lit', 'herestrings', 'subs', 'pipe_in', 'raw')

    def __init__(self):
        self.words, self.redirs, self.heredocs, self.hd_lit, self.herestrings, self.subs, self.pipe_in, self.raw = [], [], [], [], [], [], None, []


def _match_paren(s, i):
    """s[i] == '(' : the index after its matching ')' (quotes respected)"""
    depth, j, n = 0, i, len(s)
    while j < n:
        c = s[j]
        if c == '\\': j += 2; continue
        if c == "'":
            k = s.find("'", j + 1); j = (k + 1) if k >= 0 else n; continue
        if c == '"':
            j += 1
            while j < n and s[j] != '"':
                j += 2 if s[j] == '\\' else 1
            j += 1; continue
        if c == '(': depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0: return j + 1
        j += 1
    raise Refuse('a command the guard cannot read (an unclosed bracket)')


def parse_shell(s, depth=0, subs=None):
    """a shell text -> [Unit] (simple commands, also those inside $(..), `..`, <(..), subshells and nested shells); here-doc bodies kept (with
    the substitutions of an unquoted one); every substitution's text in subs, its place in a word marked '\x01' and its number"""
    if depth > 8: raise Refuse('shells nested too deep to check')
    subs = subs if subs is not None else []
    units, cur, word, i, n = [], Unit(), None, 0, len(s)
    pending_heredocs, pipe_next, quoted = [], False, [False]

    def sub_mark(text, unit):
        unit.subs.append(text); subs.append(text)
        return '\x01' + chr(0xE000 + min(len(subs) - 1, 0x18FF))

    def end_word():
        nonlocal word
        if word is not None:
            w = ''.join(word)
            if cur.redirs and cur.redirs[-1][1] is None:
                cur.redirs[-1] = (cur.redirs[-1][0], w)
                if cur.redirs[-1][0] in ('<<', '<<-'): pending_heredocs.append((cur, w, cur.redirs[-1][0] == '<<-', quoted[0]))
                if cur.redirs[-1][0] == '<<<': cur.herestrings.append(w)
            else:
                cur.words.append(w)
        word = None; quoted[0] = False

    def end_unit(op):
        nonlocal cur, pipe_next
        end_word()
        if cur.words or cur.redirs or cur.subs:
            if pipe_next and units: cur.pipe_in = units[-1]
            units.append(cur)
        pipe_next = op in ('|', '|&')
        cur = Unit()

    while i < n:
        c = s[i]
        if c == '\n': end_word()                                                # (a here-doc's delimiter may end at this newline: its body starts on the next line)
        if c == '\n' and pending_heredocs:
            end_unit('\n'); i += 1
            for (u, delim, strip_tabs, was_quoted) in pending_heredocs:
                d = re.sub(r'''["'\\]''', '', delim)
                body = []
                while i < n:
                    j = s.find('\n', i); j = n if j < 0 else j
                    line = s[i:j]; i = j + 1
                    if (line.lstrip('\t') if strip_tabs else line) == d: break
                    body.append(line)
                text = '\n'.join(body)
                if not was_quoted and ('$(' in text or '`' in text):          # (an unquoted here-doc: its substitutions run, and their output is in it)
                    text = _heredoc_subs(text, u, sub_mark)
                u.heredocs.append(text); u.hd_lit.append(was_quoted)
            pending_heredocs = []
            continue
        if c in ' \t':
            end_word(); i += 1; continue
        if c == '#' and word is None:
            j = s.find('\n', i); i = n if j < 0 else j; continue
        if c == '\\':
            if i + 1 < n and s[i + 1] == '\n': i += 2; continue
            word = (word or []) + [s[i + 1:i + 2].replace('$', DOLLAR)]; quoted[0] = True; i += 2; continue
        if c == "'":
            j = s.find("'", i + 1)
            if j < 0: raise Refuse('a command the guard cannot read (an unclosed quote)')
            word = (word or []) + [s[i + 1:j].replace('$', DOLLAR)]; quoted[0] = True; i = j + 1; continue
        if c == '$' and s[i + 1:i + 2] == "'":
            j = i + 2; buf = []
            while j < n and s[j] != "'":
                if s[j] == '\\' and j + 1 < n: buf.append(s[j:j + 2]); j += 2
                else: buf.append(s[j]); j += 1
            if j >= n: raise Refuse('a command the guard cannot read (an unclosed quote)')
            word = (word or []) + [_ansi_c(''.join(buf)).replace('$', DOLLAR)]; quoted[0] = True; i = j + 1; continue
        if c == '"' or (c == '$' and s[i + 1:i + 2] == '"'):
            j = i + (2 if c == '$' else 1); buf = []
            while j < n and s[j] != '"':
                if s[j] == '\\' and j + 1 < n and s[j + 1] in '"\\$`\n': buf.append((s[j + 1] if s[j + 1] != '$' else DOLLAR) if s[j + 1] != '\n' else ''); j += 2; continue
                if s[j] == '$' and s[j + 1:j + 2] == '(':
                    if s[j + 2:j + 3] == '(':
                        k = _match_paren(s, j + 1); buf.append('\x02' + s[j + 3:k - 2]); j = k; continue
                    k = _match_paren(s, j + 1); buf.append(sub_mark(s[j + 2:k - 1], cur)); j = k; continue
                if s[j] == '`':
                    k = s.find('`', j + 1)
                    if k < 0: raise Refuse('a command the guard cannot read (an unclosed backquote)')
                    buf.append(sub_mark(s[j + 1:k], cur)); j = k + 1; continue
                buf.append(s[j]); j += 1
            if j >= n: raise Refuse('a command the guard cannot read (an unclosed quote)')
            word = (word or []) + [''.join(buf)]; quoted[0] = True; i = j + 1; continue
        if c == '$' and s[i + 1:i + 2] == '(':
            if s[i + 2:i + 3] == '(':                                          # $(( arithmetic ))
                k = _match_paren(s, i + 1); word = (word or []) + ['\x02' + s[i + 3:k - 2]]; i = k; continue
            k = _match_paren(s, i + 1); word = (word or []) + [sub_mark(s[i + 2:k - 1], cur)]; i = k; continue
        if c == '`':
            k = s.find('`', i + 1)
            if k < 0: raise Refuse('a command the guard cannot read (an unclosed backquote)')
            word = (word or []) + [sub_mark(s[i + 1:k], cur)]; i = k + 1; continue
        if c in '<>' and s[i + 1:i + 2] == '(':
            k = _match_paren(s, i + 1); word = (word or []) + [sub_mark(s[i + 2:k - 1], cur)]; i = k; continue
        if c == '(' and word is None:
            k = _match_paren(s, i); cur.subs.append(s[i + 1:k - 1]); i = k; continue
        if c == '$' and s[i + 1:i + 2] == '{':
            k = s.find('}', i + 2)
            if k < 0: raise Refuse('a command the guard cannot read (an unclosed brace)')
            word = (word or []) + [s[i:k + 1]]; i = k + 1; continue
        m = REDIR.match(s, i) if (word is None or (word and re.fullmatch(r'\d+', ''.join(word)))) else None
        if c in '<>&' or m:
            m = REDIR.match(s, i)
            if m and (c != '&' or s[i + 1:i + 2] == '>'):
                if word is not None and re.fullmatch(r'\d+', ''.join(word)): word = None
                end_word(); op = re.sub(r'^\d+', '', m.group(0)); cur.redirs.append((op, None)); i = m.end(); continue
        two = s[i:i + 2]
        if two in ('&&', '||', ';;', '|&'): end_unit(two); i += 2; continue
        if c in ';|&\n': end_unit(c); i += 1; continue
        if c == ')' : end_word(); i += 1; continue
        word = (word or []) + [c]; i += 1
    end_unit(';')
    for u in list(units):
        for sub in u.subs:
            units.extend(parse_shell(sub, depth + 1, subs))
    return units


def _heredoc_subs(text, unit, mark):
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith('$((', i):
            try: k = _match_paren(text, i + 1)
            except Refuse: out.append(text[i:]); break
            out.append('\x04'); i = k; continue
        if text.startswith('$(', i):
            try: k = _match_paren(text, i + 1)
            except Refuse: out.append(text[i:]); break
            out.append(mark(text[i + 2:k - 1], unit)); i = k; continue
        if text[i] == '`':
            k = text.find('`', i + 1)
            if k < 0: out.append(text[i:]); break
            out.append(mark(text[i + 1:k], unit)); i = k + 1; continue
        out.append(text[i]); i += 1
    return ''.join(out)


# ---------------------------------------------------------------- shell variables
VAR = re.compile(r'\$(?:\{(!?)([A-Za-z_]\w*)(?:\[[^\]]*\])?((?::-|:=|:\+|:\?|-|=|\+|\?)[^}]*|:\s*-?\d+(?::\s*-?\d+)?|//?[^}]*|##?[^}]*|%%?[^}]*|\^\^?|,,?)?\}|([A-Za-z_]\w*)|([0-9@*#?$!-])|\{([0-9@*#])\})')


def expand(word, env, pos='\x03'):
    def one(m):
        if m.group(5) is not None or m.group(6) is not None:                    # ($0, $1, $@, $$: the script's own name; the rest unknown here)
            g = m.group(5) or m.group(6)
            if g == '0' and env.get('\x000'): return env['\x000']
            if g in '$!#?': return '\x04'
            return pos
        name = m.group(2) or m.group(4); bang, op = m.group(1), m.group(3) or ''
        if name not in env:
            if op.startswith(':-') or (op.startswith('-') and not op.startswith('-=')): return expand(op[2:] if op.startswith(':-') else op[1:], env, pos)
            if op.startswith(':=') or op.startswith('='): return expand(op[2:] if op.startswith(':=') else op[1:], env, pos)
            return '\x03'
        v = env[name]
        if bang: v = env.get(v, '\x03')
        if not op: return v
        try:
            if op.startswith(':-') or op.startswith(':='): return v if v else expand(op[2:], env, pos)
            if op.startswith(':+'): return expand(op[2:], env, pos) if v else ''
            if op.startswith(':') and re.fullmatch(r':\s*-?\d+(?::\s*-?\d+)?', op):
                a = [int(x) for x in op[1:].split(':')]
                return v[a[0]:a[0] + a[1]] if len(a) > 1 and a[1] >= 0 else (v[a[0]:a[1]] if len(a) > 1 else v[a[0]:])
            if op.startswith('//'):
                p, _, r = op[2:].partition('/'); return v.replace(p, r)
            if op.startswith('/'):
                p, _, r = op[1:].partition('/'); return v.replace(p, r, 1)
            if op.startswith('##') or op.startswith('#'):
                p = op.lstrip('#'); return v[len(p):] if p and v.startswith(p) else v
            if op.startswith('%%') or op.startswith('%'):
                p = op.lstrip('%'); return v[:-len(p)] if p and v.endswith(p) else v
            if op in ('^^', '^'): return v.upper()
            if op in (',,', ','): return v.lower()
        except (ValueError, IndexError): return '\x03'
        return v
    for _ in range(4):
        w = VAR.sub(one, word)
        if w == word: break
        word = w
    return word.replace(DOLLAR, '$')


def _printf(fmt, args):
    fmt = unescape(fmt); out, k = [], 0
    def rep(m):
        nonlocal k
        a = args[k] if k < len(args) else ''; k += 1
        t = m.group(0)[-1]
        if t == 'b': return unescape(a)
        if t == 'c': return a[:1]
        if t in 'diu':
            try: return str(int(a, 0))
            except ValueError: return a
        return a
    s = PRINTF.sub(rep, fmt)
    while k < len(args) and PRINTF.search(fmt):                                 # (printf repeats its format for the rest)
        s += PRINTF.sub(rep, fmt)
    return s


# ---------------------------------------------------------------- one command
def _resolve(word, cwd):
    w = os.path.expanduser(word)
    return w if os.path.isabs(w) else os.path.join(cwd, w)


def _which(name, env):
    for d in (env.get('PATH') or os.environ.get('PATH') or '/usr/bin:/bin:/usr/sbin:/sbin').split(':'):
        p = os.path.join(d, name)
        if d and os.path.isfile(p) and os.access(p, os.X_OK): return p
    return None


def _globbed(word, dirs):
    """a word with *, ? or [..]: what it names (from the command's directories)"""
    if not re.search(r'[*?\[]', word) or unk(word): return []
    out = []
    for d in dirs:
        try: out += glob.glob(_resolve(word, d))[:200]
        except (OSError, ValueError, re.error): pass
    return out


def _is_security_binary(path):
    try:
        rp = os.path.realpath(path)
        if rp == os.path.realpath(SECURITY_BIN): return True
        st = os.stat(rp)
        if not stat.S_ISREG(st.st_mode) or st.st_size != os.stat(SECURITY_BIN).st_size: return False
        with open(rp, 'rb') as a, open(SECURITY_BIN, 'rb') as b: return a.read(1 << 16) == b.read(1 << 16)
    except OSError: return False


def _read(path):
    try:
        st = os.stat(path)
        if not stat.S_ISREG(st.st_mode): return None
        with open(path, 'rb') as f: data = f.read(MAX_FILE + 1)
    except OSError: return None
    if len(data) > MAX_FILE: raise Refuse('runs a file too large to check')
    return data


RUNNING = ('the script it runs', 'the program it runs', 'a file fed to an interpreter', 'a file piped into an interpreter', 'its Makefile', 'its package scripts',
           'the file it opens', 'a module it imports', 'a file it loads', 'a hook git runs', 'a program git runs', 'a file it sources', 'its git config',
           'a file its script may run')
MACHO = (b'\xfe\xed\xfa\xce', b'\xfe\xed\xfa\xcf', b'\xce\xfa\xed\xfe', b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca')


_SEEN = {}                                                                      # (this call's files already read: path, how -> the rule it broke)
_BUSY = object()


def scan_file(path, why, depth=0, lang=None, ctx=None):
    in_time()
    ctx = ctx or {}
    av = tuple(ctx.get('argv') or ()) if why == 'the script it runs' else ()
    key = (os.path.realpath(path), why in RUNNING, lang or lang_of(path=path), av if any(not unk(a) for a in av) else ())
    got = _SEEN.get(key)
    if got is _BUSY: return None                                                # (a module that imports itself again: read once)
    if key in _SEEN: return got
    if len(_SEEN) > 400: raise Refuse('runs or imports more files than the guard reads')
    _SEEN[key] = _BUSY
    try: hit = _scan_file(path, why, depth, lang, ctx)
    except Refuse: _SEEN.pop(key, None); raise
    _SEEN[key] = hit
    return hit


def _scan_file(path, why, depth=0, lang=None, ctx=None):
    """a file a command runs, loads, imports or feeds to an interpreter (or names). Every one: tier A in every view; code that is not one of the
    reviewed login files: tier B; a file that runs: the run-time reading and the structural reading of its language; the files it names, once
    more. A compiled file: the names it holds, as bytes and as UTF-16; one that runs must be signed (Mach-O) or is refused (compiled Python,
    compiled AppleScript)"""
    if depth > 5: raise Refuse('files nested too deep to check')
    running = why in RUNNING
    rp = os.path.realpath(path)
    if not running:
        try:
            if os.path.getsize(path) > MAX_FILE: return None                     # (a large file it only names: data, not read)
        except OSError: return None
    elif rp.startswith(SYSTEM_DIRS) and not CODE_EXT.search(rp): return None    # (a program of the system's or a package manager's)
    data = _read(path)
    if data is None: return None
    if login_file(path): return None                                            # (a reviewed login file, as protected beside this guard: its words are its job)
    rev = reviewed(path)
    if rev and why == 'a module it imports': return None                        # (main's reviewed module: the code that imports it is what is read)
    if b'\x00' in data[:4096]:
        if rp.startswith(SYSTEM_DIRS): return None
        hit = match_rules([data.decode('latin-1'), data.replace(b'\x00', b'').decode('latin-1')], tier_b=False)
        if hit: return '%s (in %s)' % (hit, why)
        if not running: return None
        if data[:4] in MACHO:
            return None if _signed(rp) else 'runs a program built on this Mac that the guard cannot read (not signed by Apple or a developer)'
        return 'runs compiled code the guard cannot read (%s)' % why
    txt = data.decode('utf-8', 'replace')
    hit = scan(txt, tier_b=False, strict=False, limit=8192)                     # (a file: its literals are flipped and decoded, not every copy of it)
    if hit: return '%s (in %s)' % (hit, why)
    if rev:
        hit = match_rules([txt], tier_b=True)
        if hit: return '%s (in %s)' % (hit, why)
        if running and (lang or lang_of(path=path, text=txt)) == 'py':        # (its own structure was reviewed; the modules it imports are read)
            hit = py_imports_only(txt, dict(ctx, file=rp, mode='file', depth=depth))
            if hit: return '%s (in %s)' % (hit, why)
        return None
    L = (lang or lang_of(path=path, text=txt)) if running else ''
    hit = scan(txt, tier_b=True, strict=running and L in ('', 'other', 'awk'), running=running and L in ('', 'other', 'awk'), limit=8192)   # (a language read by its structure: no guessing)
    if hit: return '%s (in %s)' % (hit, why)
    if running:
        if L:
            root_, rel_ = checkout_of(rp)
            hit = code_rules(L, txt, dict(ctx, file=rp, mode='file', depth=depth, argv=ctx.get('argv') if why == 'the script it runs' else None,
                                          runner=(rel_ or '').replace(os.sep, '/') in CODE_RUNNERS))
            if hit: return '%s (in %s)' % (hit, why)
    if depth < 1 and not (running and L in ('py', 'js', 'jxa', 'as', 'sh')):          # (a language read by its structure: what it runs is followed there)
        base = os.path.dirname(rp)
        for p in named_paths(txt)[:MAX_FILES]:
            for c in {os.path.realpath(_resolve(p, base)), os.path.realpath(_resolve(p, ctx.get('cwd') or os.getcwd()))}:
                if c != rp and os.path.isfile(c):
                    hit = scan_file(c, 'a file %s names' % why.replace('the ', 'its ', 1), depth + 1, ctx=ctx)
                    if hit: return hit
    return None


def _writes(name, args, cwd):
    """the files a command writes: [(path, what made it, recursive)]"""
    files = [a for a in args if not a.startswith('-')]
    rec = any(re.match(r'-[a-zA-Z]*[rRa]', a) or a in ('--recursive', '--archive') for a in args if a.startswith('-'))
    out = []
    if name in ('cp', 'ln', 'install', 'rsync', 'ditto', 'scp', 'gcp') and len(files) >= 2:
        dst = files[-1]
        out.append((dst, name, rec or name in ('ditto', 'rsync')))
        if os.path.isdir(_resolve(dst, cwd)) and not unk(dst):
            out += [(os.path.join(dst, os.path.basename(f.rstrip('/'))), name, rec or name in ('ditto', 'rsync')) for f in files[:-1] if not unk(f)]
    elif name in ('mv', 'gmv'):
        out += [(f, name, True) for f in files]
        if files and os.path.isdir(_resolve(files[-1], cwd)) and not unk(files[-1]):
            out += [(os.path.join(files[-1], os.path.basename(f.rstrip('/'))), name, True) for f in files[:-1] if not unk(f)]
    elif name in ('tee',): out += [(f, 'tee', False) for f in files]
    elif name in ('rm', 'unlink', 'srm', 'shred', 'trash', 'rmdir'): out += [(f, name, rec or name == 'rmdir') for f in files]
    elif name in ('touch', 'truncate', 'chmod', 'chflags', 'chown', 'chgrp', 'xattr', 'setfacl'):
        out += [(f, name, rec) for f in (files[1:] if name in ('chmod', 'chown', 'chgrp', 'chflags') else files)]
    elif name in ('sed', 'perl', 'ruby', 'gsed') and any(re.match(r'-[a-zA-Z]*i', a) or a.startswith('--in-place') for a in args): out += [(f, name, False) for f in files[1:]]
    elif name == 'dd': out += [(a[3:], 'dd', False) for a in args if a.startswith('of=')]
    elif name in ('curl', 'wget', 'aria2c'):
        for i, a in enumerate(args):
            if a in ('-o', '--output', '-O', '--output-document') and i + 1 < len(args) and not (name == 'curl' and a == '-O'): out.append((args[i + 1], name, False))
            elif a.startswith(('--output=', '--output-document=')): out.append((a.split('=', 1)[1], name, False))
            elif name == 'curl' and re.fullmatch(r'-[a-zA-Z]*o\S+', a): out.append((a[a.index('o') + 1:], name, False))
    elif name in ('patch', 'unzip', 'tar', 'bsdtar', 'gtar', 'gunzip', 'base64', 'xxd', 'openssl', 'cpio', 'pax', 'iconv', 'split', 'csplit', 'sips', 'plutil',
                  'textutil', 'osacompile', 'screencapture', 'sqlite3', 'ssh-keygen', 'zip', 'hdiutil', 'mkfile', 'cc', 'gcc', 'clang', 'c++', 'g++', 'clang++',
                  'swiftc', 'rustc', 'go', 'ld', 'ar', 'javac', 'kotlinc', 'nim', 'zig', 'tcc'):
        for i, a in enumerate(args):
            if a in ('-o', '--output', '-out', '-d', '-C', '-f', '--out', '--output-file', '--directory') and i + 1 < len(args): out.append((args[i + 1], name, a in ('-d', '-C', '--directory')))
            elif re.match(r'--(?:output|out|directory)=', a): out.append((a.split('=', 1)[1], name, a.startswith('--directory')))
    if name in ('tar', 'bsdtar', 'gtar') and any(re.match(r'-?[a-zA-Z]*x', a) for a in args[:2]) and not any(a in ('-C', '--directory') or a.startswith('--directory=') for a in args):
        out.append(('.', name, True))
    if name == 'unzip' and '-d' not in args and not any(a in ('-l', '-t', '-v', '-Z', '-p') for a in args): out.append(('.', name, True))
    return out


DANGER_ENV = re.compile(r'^(?:GIT_(?:PAGER|EDITOR|SEQUENCE_EDITOR|EXTERNAL_DIFF|SSH|SSH_COMMAND|ASKPASS|PROXY_COMMAND|EXEC_PATH|CONFIG(?:_\w+)?|TEMPLATE_DIR|DIR|'
                        r'WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|ALTERNATE_OBJECT_DIRECTORIES|NAMESPACE|COMMON_DIR|REPLACE_REF_BASE|NO_REPLACE_OBJECTS)|PAGER|MANPAGER|'
                        r'MANROFFSEQ|LESSOPEN|LESSCLOSE|LESSEDIT|LESSKEY\w*|LESSSECURE|EDITOR|VISUAL|SUDO_EDITOR|BROWSER|SSH_ASKPASS|SUDO_ASKPASS|BASH_ENV|ENV|ZDOTDIR|'
                        r'PROMPT_COMMAND|PS[0-4]|NODE_OPTIONS|NODE_PATH|NODE_REPL_EXTERNAL_MODULE|PYTHONSTARTUP|PYTHONHOME|PYTHONUSERBASE|PYTHONBREAKPOINT|PYTHONINSPECT|'
                        r'PYTHONEXECUTABLE|PYTHONPLATLIBDIR|PYTHONWARNINGS|PERL5OPT|PERL5LIB|PERLLIB|PERL5DB|PERL_UNICODE|RUBYOPT|RUBYLIB|DYLD_\w+|LD_\w+|XDG_CONFIG_HOME|'
                        r'XDG_DATA_HOME|HOME|SHELL|CURL_HOME|WGETRC|NPM_CONFIG_\w+|npm_config_\w+|PIP_\w+|PYTHONNOUSERSITE|TERMINFO|INPUTRC|GNUPGHOME|GPG_AGENT_INFO|'
                        r'IFS|SHELLOPTS|BASHOPTS|CDPATH|FPATH|MAKEFLAGS|MAKEFILES|GOFLAGS|RUSTFLAGS|CARGO_\w+|BUN_\w+|DENO_\w+|JAVA_TOOL_OPTIONS|_JAVA_OPTIONS|'
                        r'JDK_JAVA_OPTIONS|CLASSPATH|R_PROFILE\w*|R_ENVIRON\w*|LUA_INIT\w*|LUA_PATH\w*|LUA_CPATH\w*|TCLLIBPATH|OSASCRIPT\w*|SQLITE_HISTORY|'
                        r'TMUX_TMPDIR|SCREENRC|VIMINIT|EXINIT|MYVIMRC|EMACSLOADPATH|PYTHONPATH)$')
BENIGN_PROG = re.compile(r'^(?:/usr/bin/|/bin/)?(?:cat|less|more|true|false|:|head|tail|tee)(?:\s+-[A-Za-z]+)*$|^$')


def env_risk(k, v):
    """why setting this variable to this value (None: unknown) could make a program run code, or None"""
    if not DANGER_ENV.match(k): return None
    if k in ('PAGER', 'GIT_PAGER', 'MANPAGER', 'GIT_EDITOR', 'EDITOR', 'VISUAL', 'GIT_SEQUENCE_EDITOR', 'SUDO_EDITOR', 'LESSEDIT') and v is not None and BENIGN_PROG.match(v.strip()):
        return None
    if k in ('PYTHONPATH', 'NODE_PATH') and v is not None and not tainted(v): return None          # (the modules found there are read when imported)
    if k in ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME') and v is not None and canon(v) in (canon(HOME), canon(os.path.join(HOME, '.config')), canon(os.path.join(HOME, '.local/share'))): return None
    if k == 'NODE_OPTIONS' and v is not None and not re.search(r'(?:^|\s)(?:-r|--require|--import|--loader|--experimental-loader|--experimental-\w*-modules?|--inspect\S*|-e|--eval|-p|--print|--env-file\S*)\b', v):
        return None
    if k in ('GIT_CONFIG_NOSYSTEM', 'GIT_NO_REPLACE_OBJECTS', 'PYTHONNOUSERSITE', 'GIT_OPTIONAL_LOCKS', 'IFS') and v is not None and not unk(v): return None
    if k == 'PYTHONWARNINGS' and v is not None and re.fullmatch(r'[\w:,.]*', v) and not re.search(r'::\w+\.\w', v): return None
    if k in ('PS1', 'PS2', 'PS3', 'PS4', 'MAKEFLAGS') and v is not None and '$(' not in v and '`' not in v: return None
    if k.startswith(('npm_config_', 'NPM_CONFIG_')) and v is not None and not re.search(r'(?i)script|shell|node.options|prefix|userconfig|globalconfig|init|onload', k): return None
    if k.startswith('CARGO_') and k not in ('CARGO_HOME', 'CARGO_BUILD_RUSTC', 'CARGO_BUILD_RUSTC_WRAPPER', 'CARGO_TARGET_DIR') and v is not None: return None
    return 'sets %s, a variable that makes a program load or run code' % k


def check_command(cmd, cwd, depth=0, env0=None, script=None, virt=None, strict=True):
    """a shell command (or a shell script's text: script = its path) -> None, or raise Refuse. strict: an agent's own command (a script file's
    text is read for its high-signal rules; a path it builds from what it finds is followed where it can be)"""
    if not isinstance(cmd, str): return
    if depth > 8: raise Refuse('commands nested too deep to check')
    if len(cmd) > MAX_INPUT: raise Refuse('a command too large to check')
    cwd = cwd if cwd and os.path.isdir(cwd) else os.getcwd()
    subs = []
    units = parse_shell(cmd, subs=subs)
    env = {k: v for k, v in os.environ.items() if re.fullmatch(r'[A-Za-z_]\w*', k)}
    env.update(PWD=cwd, HOME=HOME)
    for k, v in (env0 or {}).items():
        if k == '\x03': raise Refuse('starts a program with variables the guard cannot read (they could make it run code)')
        if os.environ.get(k) != v and k not in ('PWD', 'OLDPWD', '\x000'):    # (a variable set on the way here, not one this session has)
            why = env_risk(k, v if not tainted(v) else None)
            if why: raise Refuse(why)
        env[k] = v
    if script: env['\x000'] = script
    pos = '\x04' if script else '\x03'
    dirs = [cwd]; texts = [cmd]; exec_files = []; inert = True; code_runs = False; aliases = {}; jobs = []
    made = dict(virt or {})                                                     # (a file this command writes -> 'visible', None (unknown) or its text)
    langs = {}                                                                  # (a file an interpreter runs -> that interpreter's language, whatever its name)
    if ROUTES.search(cmd) or any(ROUTES.search(v) for v in views(cmd)[:8]):
        raise Refuse('uses or changes a saved login through the dashboard (the owner\'s click in Settings only)')
    for u in units:
        in_time()
        words = [x for w in u.words for x in _braces(_subst(expand(w, env, pos), subs, env, cwd, script, strict))]
        k = 0                                                                   # (VAR=x cmd, export VAR=x, read VAR <<< x, printf -v VAR ...)
        assigned = {}
        while k < len(words) and re.match(r'^[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=', words[k]):
            n_, _, v_ = words[k].partition('='); key = re.sub(r'\[.*$', '', n_.rstrip('+'))
            env[key] = (env.get(key, '') if n_.endswith('+') else '') + v_; assigned[key] = env[key]; k += 1
        args = words[k:]
        if args and args[0] in ('export', 'declare', 'typeset', 'local', 'readonly'):
            for a in args[1:]:
                if re.match(r'^[A-Za-z_]\w*=', a): n_, _, v_ = a.partition('='); env[n_] = v_; assigned[n_] = v_
        if args and args[0] == 'read' and u.herestrings:
            names = [a for a in args[1:] if re.fullmatch(r'[A-Za-z_]\w*', a)]
            if names: env[names[-1]] = expand(u.herestrings[-1], env, pos)
        if args and args[0] == 'printf':
            rest = args[1:]
            if rest[:1] == ['-v'] and len(rest) >= 3: env[rest[1]] = _printf(rest[2], rest[3:]); texts.append(env[rest[1]])
            elif rest: texts.append(_printf(rest[0], rest[1:]))
        if args and args[0] in ('cd', 'pushd') and len(args) > 1 and not unk(args[1]): dirs.append(_resolve(args[1], cwd)); cwd = _resolve(args[1], cwd) if os.path.isdir(_resolve(args[1], cwd)) else cwd
        if args and args[0] == 'alias':
            for a in args[1:]:
                if re.match(r'^[\w.-]+=', a): n_, _, v_ = a.partition('='); aliases[n_] = v_
        hd = [h if lit else expand(h, env, pos) for h, lit in zip(u.heredocs, u.hd_lit)] + [expand(h, env, pos) for h in u.herestrings]
        texts.append(' '.join(words)); texts += hd
        envw = {}
        cmd_words = _strip_wrappers(args, texts, cwd, depth, envw, strict)
        for kk, vv in list(assigned.items()) + list(envw.items()):
            why = env_risk(kk, vv if not unk(vv) else None)
            if why: raise Refuse(why)
        env.update(envw)
        if cmd_words and cmd_words[0] in aliases:                               # (an alias made earlier in the same command)
            check_command(aliases[cmd_words[0]] + ' ' + ' '.join(_q(a) for a in cmd_words[1:]), cwd, depth + 1, strict=strict)
        head = cmd_words[0] if cmd_words else ''
        name0 = os.path.basename(head)
        visible = name0 in ('echo', 'printf') or (name0 == 'cat' and not [w for w in cmd_words[1:] if not w.startswith('-')])
        for op, target in u.redirs:
            if target is None or op in ('<<', '<<-', '<<<'): continue
            t = _subst(expand(target, env, pos), subs, env, cwd, script, strict)
            if re.fullmatch(r'\d+|-|/dev/(?:null|stdout|stderr|tty|fd/\d+)', t): continue
            if op.startswith('<'):
                if op != '<&' and STDIN_CODE.match(name0 or ''): exec_files.append((t, 'a file fed to an interpreter')); langs[t] = lang_of(name0)
                elif op != '<&': exec_files.append((t, 'a file the code names'))
            else:
                if tainted(t) and strict: raise Refuse('writes to a file whose name the guard cannot read')
                inert = False; made[os.path.realpath(_resolve(t, cwd))] = (hd[0] if hd and name0 == 'cat' and not hd[0].count('\x01') else 'visible') if visible or not head else None
                Lt = lang_of(path=t) if not unk(t) else ''
                if Lt and visible:                                              # (code written into a code file: read as that code now)
                    body = hd[0] if hd and name0 == 'cat' else (' '.join(cmd_words[1:]) if name0 == 'echo' else (_printf(cmd_words[1], cmd_words[2:]) if len(cmd_words) > 1 else ''))
                    if unk(body) and strict: raise Refuse('writes code a substitution or a variable makes into a file (the guard cannot read it)')
                    h = code_rules(Lt, body, dict(cwd=cwd, env=env, file=os.path.realpath(_resolve(t, cwd)), mode='file', depth=depth + 1)) if body else None
                    if h: raise Refuse('%s (in the code it writes into a file)' % h)
                if is_protected(_resolve(t, cwd)): raise Refuse('changes a file that enforces the login guard')
        if not cmd_words:
            continue
        if unk(head):
            inner = ' '.join(u.subs)
            if re.fullmatch(r'\s*(?:which|command\s+-v|type\s+-p)\s+[\w./-]+\s*', inner or ''): head = inner.split()[-1]
            elif not strict and not tainted(head):                              # (a script's program found at run time, from what the guard saw: not followed)
                _pipe_check(u, '', cmd_words[1:], env, cwd, depth, strict, pos, script, subs); continue
            else: raise Refuse('a command whose name the guard cannot read')
        gl = _globbed(head, dirs)
        name = os.path.basename(gl[0] if gl else head)
        path = gl[0] if gl else (head if '/' in head else (_which(head, env) or head))
        if name == 'security' or ('/' in path and os.path.isfile(_resolve(path, cwd)) and _is_security_binary(_resolve(path, cwd))):
            _check_security(cmd_words[1:]); inert = False; continue
        rest = cmd_words[1:]
        if name not in ('ls', 'stat', 'file', 'which', 'type', 'readlink', 'realpath', 'shasum', 'md5', 'otool', 'nm', 'strings', 'codesign', 'du'):
            for w in rest:
                if w.startswith('-') or unk(w) or len(w) > 1024: continue
                for p in (_globbed(w, dirs) or [_resolve(w, d) for d in dirs]):
                    if os.path.isfile(p) and _is_security_binary(p): raise Refuse('copies or wraps the security tool')
        srcs_ = [a for a in rest if not a.startswith('-')][:-1] if name in ('cp', 'ln', 'install', 'mv', 'ditto', 'rsync', 'gcp', 'gmv') else []
        for p, how, rec in _writes(name, rest, cwd):
            if tainted(p) and strict: raise Refuse('writes to a file whose name the guard cannot read')
            if unk(p): continue
            rp = os.path.realpath(_resolve(p, cwd))
            if how in ('cp', 'ln', 'install', 'mv', 'gcp', 'gmv') and len(srcs_) == 1 and not unk(srcs_[0]):
                sp_ = os.path.realpath(_resolve(srcs_[0], cwd))
                made[rp] = made.get(sp_) if sp_ in made else 'copy:' + sp_        # (a copy runs as its source: read the source)
            else: made.setdefault(rp, None)
            if is_protected(rp) or (rec and covers_protected(rp)): raise Refuse('changes a file that enforces the login guard')
            if how in ('curl', 'wget', 'aria2c') and (CODE_EXT.search(p) and not re.search(r'\.(?:json|xml|ya?ml|toml|ini|cfg|conf|plist|csv)$', p, re.I)):
                raise Refuse('downloads code into a file (the guard cannot read what it holds): read it with WebFetch, or save it as data')
        if name in ('cp', 'ditto', 'install', 'rsync', 'mv', 'ln') and strict:     # (a copy of a file: what the new file holds is read now)
            srcs = [a for a in rest if not a.startswith('-')][:-1]
            for s_ in srcs[:MAX_FILES]:
                if unk(s_): continue
                sp = _resolve(s_, cwd)
                if os.path.isfile(sp) and (CODE_EXT.search(sp) or os.access(sp, os.X_OK)):
                    h = scan_file(sp, 'the script it runs', 1, ctx=dict(cwd=cwd, env=env))
                    if h: raise Refuse('copies a file that ' + h)
        _check_carrier(name, rest, env, cwd, u, strict, depth, exec_files, assigned)
        if name in ('unzip', 'tar', 'bsdtar', 'gtar', 'ditto') and (name != 'tar' and name != 'bsdtar' and name != 'gtar' or any(re.match(r'-?[a-zA-Z]*x', a) for a in rest[:2])) and \
                (name != 'ditto' or any(a in ('-x', '-xk', '-xvk') for a in rest)):
            _archive_check(name, rest, cwd, depth, strict)
        if name == 'git':
            gsub = next((a for a in rest if not a.startswith('-')), '')
            if gsub not in GIT_READ or any(a.startswith('-c') for a in rest[:3]) or (gsub in ('config', 'tag', 'branch', 'stash', 'worktree', 'remote') and
                                                                                   len([a for a in rest if not a.startswith('-')]) > 2):
                inert = False
        elif name == 'find' and any(a in ('-exec', '-execdir', '-ok', '-okdir', '-delete', '-fprint', '-fls', '-fprintf') for a in rest):
            inert = False; code_runs = True
        elif name in ('sed', 'gsed') and (any(re.match(r'-[a-zA-Z]*i|--in-place', a) for a in rest) or re.search(r'(?:^|[;\n])\s*[ewW]\b|\bs(.).*\1.*\1[gpI0-9]*[ew]', ' '.join(rest))):
            inert = False; code_runs = True
        elif name in ('awk', 'gawk', 'nawk', 'mawk'):
            inert = False; code_runs = True
        elif name not in READ_ONLY:
            inert = False
        is_code = bool(INTERP.match(name)) or '/' in head or (name not in INERT and name not in READ_ONLY and not NETWORK.match(name))
        if not is_code and not ('/' not in head and path and '/' in path and not os.path.realpath(path).startswith(SYSTEM_DIRS) and name in INERT and os.path.isfile(path)):
            _pipe_check(u, name, rest, env, cwd, depth, strict, pos, script, subs)
            continue
        if not is_code:                                                          # (a common name resolved to a program outside the system's folders: read it)
            exec_files.append((path, 'the program it runs')); continue
        code_runs = True
        if name in ('eval', 'source', '.', 'exec') and any(tainted(a) for a in rest):
            raise Refuse('runs code the guard cannot read (from a substitution)')
        if name == 'eval' and rest:                                             # (eval's words are a command: read it as one)
            check_command(' '.join(rest), cwd, depth + 1, strict=strict)
        if SHELLS.match(name) and not _script_arg(name, rest) and not _has_code_flag(name, rest):
            for code in hd:                                                     # (a shell reading its commands from a here-doc: read them as commands)
                if tainted(code): raise Refuse('a shell runs commands made by a substitution (the guard cannot read them)')
                check_command(code, cwd, depth + 1, strict=strict)
        script_p = _script_arg(name, rest)
        if script_p and script_p in ('-', '/dev/stdin', '/dev/fd/0'): script_p = None
        L = lang_of(name)
        if name == 'osascript' and any(a in ('-l', '-lJavaScript') for a in rest) and re.search(r'(?i)javascript', ' '.join(rest)): L = 'jxa'
        if script_p:
            if unk(script_p) and (strict or tainted(script_p)): raise Refuse('runs a file whose name the guard cannot read')
            exec_files.append((script_p, 'the script it runs')); langs[script_p] = L if L != 'other' else ''
            tail = rest[rest.index(script_p) + 1:] if script_p in rest else []
            if '--' in tail and tail[tail.index('--') + 1:]:                     # (a runner: job_run.py ... -- <command>: the command is read as one)
                check_command(' '.join(_q(a) if not unk(a) else a for a in tail[tail.index('--') + 1:]), cwd, depth + 1, strict=strict)
            for a in tail[:MAX_FILES]:                                          # (a file its script is given may be the one it runs)
                if a.startswith('-') or unk(a) or len(a) > 1024: continue
                ap_ = _resolve(a, cwd)
                if os.path.isfile(ap_) and (CODE_EXT.search(a) and not re.search(r'\.(?:json|xml|ya?ml|toml|ini|cfg|conf|plist|csv)$', a, re.I) or os.access(ap_, os.X_OK)):
                    exec_files.append((a, 'a file its script may run'))
            if strict and any(tainted(a) for a in rest[rest.index(script_p) + 1:] if script_p in rest):
                sp = _resolve(script_p, cwd)
                data = _read(sp) if os.path.isfile(sp) else None
                if data and (SPAWN.search(data.decode('utf-8', 'replace')) or FFI.search(data.decode('utf-8', 'replace')) or DYN_IMPORT.search(data.decode('utf-8', 'replace'))):
                    raise Refuse('passes what a substitution makes to a program that starts programs (the guard cannot read what it starts)')
        if L and not script_p:
            code = _code_arg(name, rest)
            if code is not None:
                if unk(code) and (tainted(code) or strict): raise Refuse('runs code made by a substitution or a variable (the guard cannot read it)')
                jobs.append((L, code, dict(cwd=cwd, env=env, exe=path, argv=_after_code(name, rest), mode='cmd' if strict else 'file', depth=depth)))
                if strict and any(tainted(a) for a in _after_code(name, rest)) and (SPAWN.search(code) or FFI.search(code) or DYN_IMPORT.search(code)):
                    raise Refuse('passes what a substitution makes to a program that starts programs (the guard cannot read what it starts)')
            elif STDIN_CODE.match(name):
                after = rest[rest.index('-') + 1:] if '-' in rest else [a for a in rest if not a.startswith('-')]
                for c_ in hd:
                    if unk(c_) and (tainted(c_) or strict): raise Refuse('runs code made by a substitution (the guard cannot read it)')
                    if L != 'sh': jobs.append((L, c_, dict(cwd=cwd, env=env, exe=path, argv=after, mode='cmd' if strict else 'file', depth=depth)))
        if '/' in head or (name not in INERT and not INTERP.match(name)):
            exec_files.append((path, 'the program it runs'))
        if name == 'open':
            skip = False
            for a in rest:
                if skip: skip = False; continue
                if a in ('-a', '-b', '--env', '-u'): skip = a in ('-b', '--env', '-u'); continue
                if not a.startswith('-') and not re.match(r'^[a-z][\w+.-]*://', a):
                    if unk(a): raise Refuse('opens a file whose name the guard cannot read')
                    exec_files.append((a, 'the file it opens'))
                    _bundle_check(_resolve(a, cwd))
        for t in [' '.join(cmd_words)] + hd:                                    # (a file the code names: it may read it and run it)
            for p in named_paths(t):
                if len(exec_files) < MAX_FILES * 2: exec_files.append((p, 'a file the code names'))
            if any(ROUTES.search(g) for g in literal_groups(t)):
                raise Refuse('uses or changes a saved login through the dashboard (the owner\'s click in Settings only)')
        if name in ('make', 'gmake'):
            mdir = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a == '-C'), '.')
            mf = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a == '-f'), None)
            if mf == '-' or any(a.startswith(('--eval', '-E')) for a in rest): raise Refuse('make runs rules it reads from stdin or the command line (the guard reads Makefiles only)')
            for f in ([mf] if mf else ['Makefile', 'makefile', 'GNUmakefile']): exec_files.append((os.path.join(mdir, f), 'its Makefile'))
        if name in ('npm', 'yarn', 'pnpm', 'bun', 'npx', 'bunx'):
            _npm_check(name, rest, cwd, depth, strict, exec_files)
        _pipe_check(u, name, rest, env, cwd, depth, strict, pos, script, subs)
    for u in units:                                                             # (every path a word names: a keychain file, through a glob too)
        for w in u.words + [t for _, t in u.redirs if t]:
            w = expand(w, env, pos)
            for p in _globbed(w, dirs) + ([os.path.realpath(_resolve(w, cwd))] if w and len(w) < 1024 and not unk(w) else []):
                if match_rules([p], tier_b=False) == 'a keychain database file': raise Refuse('a keychain database file')
    n = 0
    for f, why in exec_files:                                                   # (what runs: read now)
        if not f: continue
        if unk(f):
            if why == 'a file the code names': continue
            if strict or tainted(f): raise Refuse('runs a file whose name the guard cannot read')
            continue
        p = os.path.realpath(_resolve(f, cwd))
        if p in made and why in RUNNING:
            if made[p] is None: raise Refuse('runs a file it makes from something the guard cannot read')
            if isinstance(made[p], str) and made[p].startswith('copy:'):
                src_ = made[p][5:]
                h = scan_file(src_, why, ctx=dict(cwd=cwd, env=env, argv=None), lang=lang_of(path=p)) if os.path.isfile(src_) else 'runs a file it makes from something the guard cannot read'
                if h: raise Refuse(h)
            elif made[p] != 'visible':
                h = code_rules(lang_of(path=p, text=made[p]) or 'sh', made[p], dict(cwd=cwd, env=env, file=p, mode='cmd', depth=depth + 1))
                if h: raise Refuse(h)
        if not os.path.exists(p):
            continue
        n += 1
        if n > MAX_FILES: raise Refuse('runs more files than the guard reads')
        hit = scan_file(p, why, ctx=dict(cwd=cwd, env=env, argv=None), lang=langs.get(f) or None)
        if hit: raise Refuse(hit)
    for L, code, ctx in jobs:                                                   # (the code an interpreter gets on its command line or in a here-doc)
        hit = code_rules(L, code, ctx)
        if hit: raise Refuse(hit)
    for t in texts:                                                             # (the logins' name and label: refused in any command)
        for v in views(t):
            if NAME_RULE.search(v): raise Refuse('the saved logins\' name')
    if inert and not code_runs:                                                 # (only reads: naming a rule's other words is harmless)
        return
    for t in texts:
        hit = scan(t, tier_b=True, running=code_runs)
        if hit: raise Refuse(hit)


def _subst(word, subs, env, cwd, script, strict):
    """a word's substitutions: a benign one's value (dirname, pwd, git's top folder, a date, a temp name ...), else '\x01'"""
    if '\x01' not in word: return word
    def one(m):
        k = ord(m.group(1)) - 0xE000
        t = subs[k] if 0 <= k < len(subs) else ''
        v = _sub_value(t, env, cwd, script)
        return v if v is not None else '\x01'
    return re.sub('\x01([\ue000-\uf8ff])', one, word)


BENIGN_SUB = re.compile(r'^\s*(?:date(?:\s+[-+%:\w./ ]+)?|whoami|id\s+-[ugn]+|uname(?:\s+-\w+)?|hostname(?:\s+-s)?|nproc|sysctl\s+-n\s+[\w.]+|getconf\s+\w+|sw_vers(?:\s+-\w+)?|'
                        r'tput\s+\w+|mktemp(?:\s+-[dtuq]+)*(?:\s+[\w./${}XL-]+)?|pgrep\s+[-\w. ]+|lsof\s+-t\S*(?:\s+-[\w:]+(?:\s+\S+)?)*|seq\s+[\d\s]+|'
                        r'git(?:\s+-C\s+\S+)?\s+(?:rev-parse\s+(?:--short\s+|--verify\s+|-q\s+)*[\w^~./@{}-]+|merge-base\s+[\w^~./@-]+\s+[\w^~./@-]+|branch\s+--show-current|'
                        r'symbolic-ref\s+(?:--short\s+)?HEAD|rev-list\s+[-\w^~./@ ]+|describe(?:\s+--\w+)*)|python3?\s+-c\s+["\']import\s+sys;\s*print\(sys\.executable\)["\'])\s*$')


def _sub_value(t, env, cwd, script):
    s = t.strip()
    m = re.fullmatch(r'(dirname|basename|realpath|readlink\s+-f|greadlink\s+-f)\s+(.+)', s)
    if m:
        try: w = [expand(x, env) for x in __import__('shlex').split(m.group(2))]
        except ValueError: return None
        if len(w) == 1 and not unk(w[0]):
            p = w[0]
            if m.group(1) == 'dirname': return os.path.dirname(p) or '.'
            if m.group(1) == 'basename': return os.path.basename(p)
            return os.path.realpath(_resolve(p, cwd))
        return '\x04' if len(w) == 1 and not tainted(w[0]) else None
    m = re.fullmatch(r'cd\s+(.+?)\s*(?:&&|;)\s*pwd(?:\s+-P)?', s)
    if m:
        try: w = [expand(x, env) for x in __import__('shlex').split(m.group(1))]
        except ValueError: return None
        if len(w) == 1 and not unk(w[0]) and '\x01' not in w[0]: return os.path.realpath(_resolve(w[0], cwd))
        return '\x04' if len(w) == 1 and not tainted(w[0]) else None
    if re.fullmatch(r'pwd(?:\s+-[LP])?', s): return cwd
    if re.fullmatch(r'git(?:\s+-C\s+\S+)?\s+rev-parse\s+--show-toplevel', s):
        d = cwd
        mm = re.search(r'-C\s+(\S+)', s)
        if mm:
            x = expand(mm.group(1).strip('"\''), env)
            if unk(x): return '\x04'
            d = _resolve(x, cwd)
        while d and d != '/':
            if os.path.exists(os.path.join(d, '.git')): return d
            d = os.path.dirname(d)
        return '\x04'
    if re.fullmatch(r'git\s.*?\bworktree\s+list\s+--porcelain\s*\|\s*awk\s+\'NR==1\{print \$2\}\'', s): return layout()[0]
    if BENIGN_SUB.match(s): return '\x04'
    if re.fullmatch(r'(?:command\s+-v|which|type\s+-p)\s+[\w./+-]+', s): return s.split()[-1]
    if re.fullmatch(r'echo\s+[\w./:=@%+-]*', s) or re.fullmatch(r'printf\s+["\']?[\w./:=@%+ -]*["\']?', s): return s.split(None, 1)[1].strip('"\'') if ' ' in s else ''
    return None


VALUE_OPTS = {'osascript': ('-l', '-s'), 'python': ('-W', '-X'), 'node': ('-r', '--require', '--import', '--loader', '--experimental-loader', '--input-type',
              '--conditions', '-C', '--env-file'), 'ruby': ('-r', '-I', '-C', '-E'), 'perl': ('-I',), 'php': ('-c', '-d', '-z'), 'deno': ('--config', '-c')}


def _code_arg(name, args):
    """the code an interpreter gets on its command line (-c, -e, an awk program), or None"""
    if name in ('awk', 'gawk', 'nawk', 'mawk'):
        skip = False
        for a in args:
            if skip: skip = False; continue
            if a in ('-F', '-v', '-f'): skip = True; continue
            if a.startswith('-'): continue
            return a
        return None
    if name in ('sed', 'gsed'): return None
    fam = re.sub(r'[\d.]+$', '', name)
    flags = {'osascript': ('-e',), 'perl': ('-e', '-E'), 'ruby': ('-e',), 'node': ('-e', '--eval', '-p', '--print'), 'nodejs': ('-e', '--eval', '-p', '--print'),
             'deno': ('eval',), 'bun': ('-e', '--eval', '-p', '--print'), 'php': ('-r',), 'lua': ('-e',), 'Rscript': ('-e',), 'dc': ('-e', '--expression')}
    fl = flags.get(fam, ('-c',))
    vals = VALUE_OPTS.get('python' if fam.startswith(('python', 'pypy')) else ('node' if fam in ('nodejs', 'bun', 'tsx', 'ts-node') else fam), ())
    if name == 'sqlite3':
        rest = [a for a in args if not a.startswith('-')]
        return '\n'.join(rest[1:]) if len(rest) > 1 else None
    out, skip = [], False
    for i, a in enumerate(args):
        if skip: skip = False; continue
        if a in vals: skip = True; continue
        if a in fl and i + 1 < len(args): out.append(args[i + 1]); skip = True; continue
        if re.match(r'^-[a-zA-Z]*c$', a) and fl == ('-c',) and i + 1 < len(args): out.append(args[i + 1]); skip = True; continue
        if re.match(r'^-[a-zA-Z]*e$', a) and fam in ('perl', 'ruby', 'node', 'lua', 'Rscript') and i + 1 < len(args): out.append(args[i + 1]); skip = True; continue
        if not a.startswith('-') and fam != 'deno' and not out: break
    return '\n'.join(out) if out else None


def _after_code(name, args):
    for i, a in enumerate(args):
        if a in ('-c', '-e', '--eval', '-p', '--print', '-r', '-E') and i + 1 < len(args): return args[i + 2:]
    return []


def _has_code_flag(name, args):
    for a in args:
        if a in ('-c', '-e', '--eval', '-p', '--print', '-r', '-E', '-x') or re.match(r'^-[a-zA-Z]*[ce]$', a): return True
        if not a.startswith('-'): return False
    return False


def _script_arg(name, args):
    """the file an interpreter runs (None: code from -c/-e, stdin, or none)"""
    if name in ('source', '.'): return args[0] if args else None
    if name in ('awk', 'gawk', 'nawk', 'mawk'):
        return next((args[i + 1] for i, a in enumerate(args[:-1]) if a == '-f'), None)          # (else its program is on the command line)
    if name in ('eval', 'exec', 'xargs', 'parallel', 'watch', 'launchctl', 'crontab', 'at', 'batch', 'open', 'screen', 'tmux', 'make', 'gmake', 'cmake', 'npm',
                'yarn', 'pnpm', 'npx', 'uv', 'uvx', 'poetry', 'pipenv', 'conda', 'cargo', 'go', 'dotnet', 'sqlite3', 'vim', 'vi', 'nvim', 'ex', 'view', 'gvim',
                'mvim', 'emacs', 'ed', 'red', 'dc', 'lldb', 'gdb', 'dtrace', 'dtruss', 'shortcuts', 'automator', 'bunx', 'pipx'):
        return None
    skip_next = False
    for a in args:
        if skip_next: skip_next = False; continue
        if a in ('-c', '-e', '--eval', '-p', '--print', '-r', '-E') or re.match(r'^-[a-zA-Z]*[ce]$', a): return None
        if a == '-m' and name.startswith('python'): return None
        if a == '-': return '-'
        if a == '-l' and name == 'osascript': skip_next = True; continue
        if a in ('-l', '-W', '-X', '-I', '--import', '--require', '-r', '-f') and name not in ('awk', 'gawk', 'nawk', 'mawk'):
            skip_next = a in ('-l', '-W', '-X', '--import', '--require'); continue
        if a == '-f' and name in ('awk', 'gawk', 'nawk', 'mawk'): skip_next = False; continue
        if a.startswith('-'): continue
        return a
    return None


def _strip_wrappers(words, texts, cwd, depth, envw=None, strict=True):
    """the real command inside env, nice, timeout, sudo, xargs, find -exec, sh -c '...' (parsed in turn) ..."""
    w = list(words)
    envw = envw if envw is not None else {}
    while w:
        h = os.path.basename(w[0])
        if re.match(r'^[A-Za-z_]\w*=', w[0]): n_, _, v_ = w[0].partition('='); envw[n_] = v_; w = w[1:]; continue
        if h in WRAPPERS:
            if h == 'env' and '-S' in w[1:3]:
                i = w.index('-S'); check_command(' '.join(w[i + 1:]), cwd, depth + 1, strict=strict); return []
            args = w[1:]; i = 0
            while i < len(args) and (args[i].startswith('-') or re.match(r'^[A-Za-z_]\w*=', args[i]) or (h in ('timeout', 'gtimeout') and re.fullmatch(r'[\d.]+[smhd]?', args[i]))):
                if re.match(r'^[A-Za-z_]\w*=', args[i]): n_, _, v_ = args[i].partition('='); envw[n_] = v_
                if args[i] in WRAP_ARG.get(h, ()): i += 1
                i += 1
                if h in ('timeout', 'gtimeout') and i <= len(args) and i > 0 and re.fullmatch(r'[\d.]+[smhd]?', args[i - 1]): break
            if h == 'script' and i < len(args): i += 1                          # (script [-q] file command...)
            if h in ('sudo', 'doas') and any(a in ('-s', '-i', '--shell', '--login') for a in args[:i]): return ['sh'] + args[i:]
            w = args[i:]; continue
        if h in ('xargs', 'parallel', 'watch'):
            args = w[1:]; i = 0
            while i < len(args) and args[i].startswith('-'):
                if args[i] in ('-I', '-n', '-P', '-L', '-s', '-d', '-E', '-n', '-j', '--jobs', '-J', '-R', '-S'): i += 1
                i += 1
            w = args[i:]; continue
        if h == 'find' and any(a in ('-exec', '-execdir', '-ok', '-okdir') for a in w):
            i = next(j for j, a in enumerate(w) if a in ('-exec', '-execdir', '-ok', '-okdir'))
            inner = [a for a in w[i + 1:] if a not in (';', '+', '{}', '\\;')]
            sub_ = _strip_wrappers(inner, texts, cwd, depth + 1, None, strict)
            if sub_: texts.append(' '.join(sub_)); check_command(' '.join(_q(a) for a in sub_), cwd, depth + 1, strict=strict)
            return w
        if SHELLS.match(h) and '-c' in w[1:]:
            i = w.index('-c')
            if i + 1 < len(w):
                if tainted(w[i + 1]) or (strict and unk(w[i + 1])): raise Refuse('a shell runs commands made by a substitution (the guard cannot read them)')
                check_command(w[i + 1], cwd, depth + 1, strict=strict)
            return w
        return w
    return w


def _q(a): return "'" + a.replace("'", "'\\''") + "'"


ROUTES = re.compile(r'/logins/+(?:save|test|remove)\b', re.I)


def _braces(word, limit=64):
    """bash's brace expansion of a word: {a,b}c -> ac bc (simple, not nested; a word without one: itself)"""
    m = re.search(r'\{([^{}]*,[^{}]*)\}', word)
    if not m or unk(word): return [word]
    out = []
    for alt in m.group(1).split(','):
        for w in _braces(word[:m.start()] + alt + word[m.end():], limit):
            if w and len(out) < limit: out.append(w)
    return out or [word]


def _check_security(args):
    sub = None
    for a in args:
        if a.startswith('-'):
            if a in ('-i', '-p', '--interactive', '-l') or 'i' in a.lstrip('-'): raise Refuse('the security tool, interactive (it reads commands the guard cannot see)')
            continue
        sub = a; break
    if sub is None: raise Refuse('the security tool, interactive (it reads commands the guard cannot see)')
    if unk(sub): raise Refuse('the security tool with a subcommand the guard cannot read')
    if sub not in SAFE_SECURITY: raise Refuse('the security tool beyond its read-only certificate and list commands')
    rest = args[args.index(sub) + 1:]
    if sub in SAFE_SECURITY_SETS and any(a in ('-s', '-d') and sub != 'list-keychains' or a == '-s' for a in rest):
        raise Refuse('the security tool changes the keychain search list')


# ---------------------------------------------------------------- pipes, here-docs and xargs into an interpreter
TRANSPARENT = {'echo', 'printf', 'cat', 'true', ':'}


def _pipe_check(u, name, rest, env, cwd, depth, strict, pos, script, subs):
    """an interpreter (or xargs running one) reads code from a pipe: every command before it in the pipe must be echo, printf or cat (whose
    words and files are read), never one that changes the text (sed, tr, base64, rev, perl, awk, a download ...)"""
    takes_code = (STDIN_CODE.match(name) and not _script_arg(name, rest) and not _has_code_flag(name, rest) and name not in ('source', '.')) or \
        (name in ('source', '.') and rest[:1] in (['/dev/stdin'], ['-'])) or (SHELLS.match(name) and '-s' in rest) or \
        (STDIN_CODE.match(name) and _script_arg(name, rest) in ('-', '/dev/stdin', '/dev/fd/0'))
    head0 = os.path.basename(u.words[0]) if u.words else ''
    xa = None
    for w in u.words[:6]:
        b = os.path.basename(expand(w, env, pos))
        if b in ('xargs', 'parallel'): xa = b; break
        if not (b in WRAPPERS or re.match(r'^[A-Za-z_]\w*=', w) or b.startswith('-')): break
    if xa:                                                                      # (xargs makes the command from its input: an interpreter, a shell, a
        inner_code = name in ('security',) or SHELLS.match(name) or INTERP.match(name) or name in ('env', 'eval', 'source', '.', 'sudo', 'git', 'ssh', 'open', 'osascript')
        holes = any('{}' in a or a in ('-I',) for a in u.words) or _code_arg(name, rest) is None
        if inner_code and (holes or SHELLS.match(name) or name in ('security', 'env', 'eval', 'osascript')):
            takes_code = True
    if not takes_code: return
    src = u.pipe_in
    if src is None:
        if u.herestrings or u.heredocs: return                                  # (read as code above)
        return
    seen = 0
    while src is not None and seen < 16:
        seen += 1
        sw = [expand(w, env, pos) for w in src.words]
        envw = {}
        sw = _strip_wrappers(sw, [], cwd, depth + 1, envw, strict) if sw else sw
        if not sw:
            src = src.pipe_in; continue
        n0 = os.path.basename(sw[0])
        if NETWORK.match(n0): raise Refuse('runs code fetched from the network')
        if unk(sw[0]): raise Refuse('runs code from a command the guard cannot read')
        if n0 not in TRANSPARENT:
            raise Refuse('an interpreter runs what another command made (%s: the guard cannot follow it)' % (n0 if n0 in INERT or INTERP.match(n0) else 'a program'))
        if n0 == 'cat':
            for w in sw[1:]:
                if not w.startswith('-'):
                    if unk(w): raise Refuse('runs a file whose name the guard cannot read')
                    p = _resolve(w, cwd)
                    h = scan_file(p, 'a file piped into an interpreter', ctx=dict(cwd=cwd, env=env)) if os.path.exists(p) else None
                    if h: raise Refuse(h)
                    if os.path.isfile(p):
                        data = _read(p) or b''
                        L = lang_of(name) if lang_of(name) != 'other' else ''
                        if L:
                            hh = code_rules(L, data.decode('utf-8', 'replace'), dict(cwd=cwd, env=env, mode='cmd', depth=depth + 1))
                            if hh: raise Refuse(hh)
        else:
            text = ' '.join(sw[1:]) if n0 == 'echo' else (_printf(sw[1], sw[2:]) if len(sw) > 1 and n0 == 'printf' else '')
            if any(tainted(w) for w in sw[1:]): raise Refuse('an interpreter runs what a substitution made (the guard cannot read it)')
            L = lang_of(name) if lang_of(name) != 'other' else ''
            if L and text and not xa:
                hh = code_rules(L, text, dict(cwd=cwd, env=env, mode='cmd', depth=depth + 1))
                if hh: raise Refuse(hh)
            if xa and text:
                inner = [a for a in rest]
                try: check_command(' '.join([_q(name)] + [_q(a) for a in inner] + [_q(x) for x in text.split()]), cwd, depth + 1, strict=strict)
                except Refuse: raise
        for t in src.herestrings + src.heredocs:
            if tainted(t): raise Refuse('an interpreter runs what a substitution made (the guard cannot read it)')
        src = src.pipe_in


# ---------------------------------------------------------------- programs that run other programs from their options, variables or files
GIT_PROG_KEY = re.compile(r'^(?:core\.(?:pager|editor|sshcommand|fsmonitor|hookspath|askpass|gitproxy|alternaterefscommand|attributesfile|worktree)|diff\.external|'
                          r'diff\.[^=]+\.(?:textconv|command)|merge\.[^=]+\.driver|filter\.[^=]+\.(?:clean|smudge|process)|alias\.[^=]+|credential\.(?:[^=]+\.)?helper|'
                          r'gpg\.(?:[^=]+\.)?program|sequence\.editor|pager\.[^=]+|interactive\.difffilter|sendemail\.[^=]+|uploadpack\.packobjectshook|'
                          r'remote\.[^=]+\.(?:uploadpack|receivepack|proxy|vcs)|web\.browser|browser\.[^=]+|(?:diff|merge)tool\.[^=]+|man\.[^=]+|instaweb\.[^=]+|'
                          r'protocol\.[^=]+|include\.path|includeif\.[^=]+|submodule\.[^=]+\.update|init\.templatedir|core\.packedgitlimit|safe\.directory|'
                          r'url\.[^=]+\.(?:insteadof|pushinsteadof)|http\.[^=]*(?:proxy|sslkey|sslcert|cookiefile|curloptresolve)|status\.[^=]+|log\.showsignature|'
                          r'core\.preloadindex|feature\.[^=]+|extensions\.[^=]+|maintenance\.[^=]+|trace2\.[^=]+|bundle\.[^=]+)$', re.I)


def _git_value_ok(key, val):
    k = key.lower()
    if k.startswith('alias.'): return not val.strip().startswith('!')
    if k in ('core.pager', 'pager.log', 'pager.diff', 'pager.show', 'pager.branch', 'pager.status', 'core.editor', 'sequence.editor') or k.startswith('pager.'):
        return bool(BENIGN_PROG.match(val.strip())) or val.strip().lower() in ('false', 'true', '0', '1', 'no', 'yes')
    if k == 'core.fsmonitor': return val.strip().lower() in ('false', 'true', '0', '1', 'no', 'yes', '')
    if k == 'core.hookspath': return val.strip() in ('/dev/null',)
    if k in ('log.showsignature', 'status.showuntrackedfiles', 'status.short', 'status.branch', 'status.relativepaths', 'status.submodulesummary',
             'core.preloadindex', 'feature.manyfiles', 'feature.experimental') or k.startswith(('status.', 'maintenance.', 'feature.')): return True
    if k == 'credential.helper': return val.strip() == ''
    if k == 'safe.directory': return True
    if k.startswith('protocol.') and k.endswith('.allow'): return val.strip().lower() in ('never', 'user') and not k.startswith('protocol.ext')
    if k == 'protocol.allow': return val.strip().lower() in ('never', 'user')
    return False


GIT_HOOKS = {'commit': ('pre-commit', 'prepare-commit-msg', 'commit-msg', 'post-commit', 'pre-auto-gc', 'post-rewrite', 'reference-transaction', 'post-index-change'),
             'merge': ('pre-merge-commit', 'prepare-commit-msg', 'commit-msg', 'post-merge', 'reference-transaction', 'post-checkout', 'post-index-change'),
             'pull': ('*',), 'rebase': ('*',), 'am': ('*',), 'checkout': ('post-checkout', 'reference-transaction', 'post-index-change'),
             'switch': ('post-checkout', 'reference-transaction', 'post-index-change'), 'clone': ('post-checkout',), 'worktree': ('post-checkout',),
             'push': ('pre-push', 'reference-transaction'), 'cherry-pick': ('*',), 'revert': ('*',), 'reset': ('reference-transaction', 'post-index-change'),
             'gc': ('pre-auto-gc',), 'maintenance': ('pre-auto-gc',), 'fetch': ('reference-transaction',), 'branch': ('reference-transaction',),
             'tag': ('reference-transaction',), 'update-ref': ('reference-transaction',), 'stash': ('post-index-change', 'reference-transaction'),
             'add': ('post-index-change',), 'rm': ('post-index-change',), 'mv': ('post-index-change',), 'restore': ('post-index-change',),
             'notes': ('reference-transaction',), 'replace': ('reference-transaction',), 'update-index': ('post-index-change',), 'status': ('post-index-change',),
             'diff': ('post-index-change',), 'apply': ('post-index-change',), 'read-tree': ('post-index-change',), 'commit-tree': (), 'send-email': ('sendemail-validate',)}
GIT_BUILTIN = set('add am annotate apply archive bisect blame branch bundle cat-file check-attr check-ignore check-mailmap check-ref-format checkout checkout-index '
                  'cherry cherry-pick citool clean clone column commit commit-graph commit-tree config count-objects credential credential-cache credential-store '
                  'describe diagnose diff diff-files diff-index diff-tree difftool fast-export fast-import fetch fetch-pack filter-branch fmt-merge-msg for-each-ref '
                  'for-each-repo format-patch fsck fsmonitor--daemon gc get-tar-commit-id grep hash-object help hook index-pack init init-db interpret-trailers log '
                  'ls-files ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base merge-file merge-index merge-one-file merge-tree mktag mktree '
                  'multi-pack-index mv name-rev notes pack-objects pack-redundant pack-refs patch-id prune prune-packed pull push range-diff read-tree rebase '
                  'receive-pack reflog refs remote repack replace replay request-pull rerere reset restore rev-list rev-parse revert rm send-pack shortlog show '
                  'show-branch show-index show-ref sparse-checkout stage stash status stripspace submodule switch symbolic-ref tag unpack-file unpack-objects '
                  'update-index update-ref update-server-info upload-archive upload-pack var verify-commit verify-pack verify-tag version whatchanged worktree '
                  'write-tree subtree lfs'.split())


def _check_git(rest, env, cwd, strict, depth, exec_files):
    """git: the options, variables, repository config and hooks that run a program; the checkout that runs this guard: no command that changes
    its files; credentials and the keychain helper: never"""
    i, gdir, wtree, cdir = 0, env.get('GIT_DIR'), env.get('GIT_WORK_TREE'), cwd
    sets = []
    while i < len(rest) and rest[i].startswith('-'):
        a = rest[i]
        if a == '-c' and i + 1 < len(rest): sets.append(rest[i + 1]); i += 2; continue
        if a.startswith('-c') and len(a) > 2: sets.append(a[2:]); i += 1; continue
        if a.startswith('--config-env'): raise Refuse('a git option that runs a program')
        if a == '-C' and i + 1 < len(rest):
            if unk(rest[i + 1]):
                if strict or tainted(rest[i + 1]) and strict: raise Refuse('git in a folder the guard cannot read (its config could run a program)')
                cdir = None; i += 2; continue                                  # (a script's folder found at run time: its config is not read)
            cdir = _resolve(rest[i + 1], cdir) if cdir else None; i += 2; continue
        if a.startswith('--git-dir'):
            v = a.split('=', 1)[1] if '=' in a else (rest[i + 1] if i + 1 < len(rest) else '')
            gdir = v; i += 1 if '=' in a else 2; continue
        if a.startswith('--work-tree'):
            v = a.split('=', 1)[1] if '=' in a else (rest[i + 1] if i + 1 < len(rest) else '')
            wtree = v; i += 1 if '=' in a else 2; continue
        if a.startswith('--exec-path='): raise Refuse('a git option that runs a program (--exec-path)')
        if a in ('--namespace', '--super-prefix', '--list-cmds') and i + 1 < len(rest): i += 2; continue
        i += 1
    for s in sets:
        if unk(s): raise Refuse('a git option the guard cannot read')
        k, _, v = s.partition('=')
        if GIT_PROG_KEY.match(k.strip()) and not _git_value_ok(k.strip(), v): raise Refuse('a git option that runs a program (%s)' % k.strip().lower())
    sub = rest[i] if i < len(rest) else ''
    args = rest[i + 1:]
    if unk(sub): raise Refuse('a git command the guard cannot read')
    for k in ('GIT_DIR', 'GIT_WORK_TREE'):
        if env.get(k) and unk(env[k]): raise Refuse('git in a folder the guard cannot read (its config could run a program)')
    if sub in ('credential', 'credential-osxkeychain', 'credential-store', 'credential-cache') or sub.startswith('credential-'):
        raise Refuse('git\'s credentials (the keychain helper reads saved passwords)')
    if sub and sub not in GIT_BUILTIN and not (sub.startswith('-')):
        prog = _which('git-' + sub, env)
        if prog: exec_files.append((prog, 'a program git runs'))
        alias = _git_config_value(cdir, gdir, 'alias.' + sub) if cdir else None
        if alias is not None and alias.strip().startswith('!'): raise Refuse('a git alias that runs a program')
    for j, a in enumerate(args):                                                # (options that name a command git runs)
        m = re.match(r'^(--upload-pack|--receive-pack|--exec|-u|-x|--extcmd|--open-files-in-pager|-O|--template|--config|--sendmail-cmd|--to-cmd|--cc-cmd|--smtp-server|'
                     r'--tool|-t|--use-pager|--ext-diff|--textconv)(?:=(.*))?$', a)
        if not m: continue
        opt, val = m.group(1), m.group(2)
        if opt in ('--ext-diff', '--textconv', '--use-pager'): continue
        if opt in ('-u', '-x', '-O', '-t', '--tool') and sub not in ('fetch', 'clone', 'ls-remote', 'pull', 'archive', 'rebase', 'difftool', 'mergetool', 'grep'): continue
        if opt == '-O' and sub != 'grep': continue
        if opt == '-t' and sub not in ('difftool', 'mergetool'): continue
        if opt == '-u' and sub not in ('fetch', 'clone', 'ls-remote', 'pull'): continue
        if opt == '-x' and sub not in ('rebase', 'difftool'): continue
        if val is None: val = args[j + 1] if j + 1 < len(args) else ''
        if opt in ('--config',):
            k, _, v = val.partition('=')
            if GIT_PROG_KEY.match(k.strip()) and not _git_value_ok(k.strip(), v): raise Refuse('a git option that runs a program (%s)' % k.strip().lower())
            continue
        if opt == '--template': raise Refuse('git copies hooks from a template folder (they run without the guard reading them)')
        if opt in ('--tool', '-t'): continue
        if unk(val): raise Refuse('a git option that runs a command the guard cannot read')
        check_command(val, cwd, depth + 1, strict=strict)
    if sub == 'bisect' and args[:1] == ['run']: check_command(' '.join(_q(a) for a in args[1:]), cwd, depth + 1, strict=strict)
    if sub == 'submodule' and 'foreach' in args: check_command(' '.join(args[args.index('foreach') + 1:]), cwd, depth + 1, strict=strict)
    if sub == 'filter-branch': raise Refuse('git filter-branch runs filter commands on every commit')
    if sub == 'config':
        vals = [a for a in args if not a.startswith('-')]
        if any(a in ('-e', '--edit') for a in args): raise Refuse('git config opens an editor (a program)')
        if vals and (len(vals) >= 2 or any(a in ('--add', '--replace-all') for a in args)):
            k = vals[0]
            if unk(k): raise Refuse('a git setting the guard cannot read')
            v = vals[1] if len(vals) > 1 else ''
            if GIT_PROG_KEY.match(k) and not _git_value_ok(k, v): raise Refuse('a git setting that runs a program (%s)' % k.lower())
    if sub in ('clone', 'init') and any(a == '-c' or a.startswith('--config') for a in args): pass
    # (the repository this git runs in: its config and the hooks this command runs)
    repo_cfg, hooks = _git_repo(cdir, gdir, wtree) if cdir else ([], [])
    for path in repo_cfg[:12]:
        bad = _git_config_bad(path)
        if bad: raise Refuse('this repository\'s git config runs a program (%s)' % bad)
    names = GIT_HOOKS.get(sub, ())
    for hk in hooks:
        if '*' in names or os.path.basename(hk) in names:
            exec_files.append((hk, 'a hook git runs'))
    for j, a in enumerate(args):                                                # (log, diff, show, format-patch --output: a file it writes)
        if a.startswith('--output=') or (a in ('--output', '-o') and sub in ('format-patch', 'log', 'diff', 'show') and j + 1 < len(args)):
            t = a.split('=', 1)[1] if '=' in a else args[j + 1]
            if (tainted(t) and strict) or is_protected(_resolve(t, cdir or cwd)) or (a == '-o' and covers_protected(_resolve(t, cdir or cwd))): raise Refuse('git writes over a file that enforces the login guard')
    if cdir:
        _git_main_ref(sub, args, cdir, gdir)
        _git_guard_files(sub, args, cdir, gdir, wtree, env)


def _on_main(cdir, gdir=None):
    """(the git folder, the work tree) when this folder's checkout has main checked out, else None"""
    d = os.path.realpath(cdir)
    while d and d != '/':
        g = _gitdir_of(d)
        if g:
            try:
                with open(os.path.join(g, 'HEAD')) as f: head = f.read(200).strip()
            except OSError: return None
            return (g, d) if head == 'ref: refs/heads/main' else None
        d = os.path.dirname(d)
    return None


def _git_main_ref(sub, args, cdir, gdir):
    """main's last commit marks what is reviewed: only a commit (its files read here) or a merge moves it; never update-ref, branch -f, a fetch
    or push into it, a reset to a commit that is not its own past, or a rebase"""
    flat = [a for a in args if not a.startswith('-')]
    opts = [a for a in args if a.startswith('-')]
    mainref = lambda r: bool(re.fullmatch(r'(?:refs/heads/)?main', r or ''))
    no = 'moves main, which marks the reviewed code (only a commit or a merge in the main checkout does)'
    if sub == 'update-ref' and ('--stdin' in opts or (flat and mainref(flat[0])) or (opts and '-d' in opts and flat and mainref(flat[0]))): raise Refuse(no)
    if sub == 'branch' and any(o in ('-f', '--force', '-M', '-m', '-C', '-c', '-D', '-d', '--delete', '--move', '--copy') for o in opts) and any(mainref(a) for a in flat): raise Refuse(no)
    if sub in ('fetch', 'push', 'pull') and any(re.search(r':\+?(?:refs/heads/)?main$', a) for a in flat): raise Refuse(no)
    if sub == 'symbolic-ref' and len(flat) > 1: raise Refuse(no)
    if sub in ('checkout', 'switch') and any(o in ('-B', '-C', '--force-create') for o in opts) and any(mainref(a) for a in flat): raise Refuse(no)
    if sub == 'replace' and flat: raise Refuse('git replace changes what a commit holds (main marks the reviewed code)')
    om = _on_main(cdir, gdir)
    if not om: return
    g, wt = om
    if sub == 'reset' and flat and flat[0] != 'HEAD' and ('--' not in args or args.index('--') > args.index(flat[0])):
        if unk(flat[0]): raise Refuse(no)
        if safe_git(['--git-dir', g, 'rev-parse', '--verify', '-q', flat[0] + '^{commit}']).returncode == 0 and \
                safe_git(['--git-dir', g, 'merge-base', '--is-ancestor', flat[0], 'HEAD']).returncode != 0:
            raise Refuse(no)
    if sub == 'rebase' and not any(a in ('--abort', '--quit', '--show-current-patch') for a in opts): raise Refuse(no)
    if sub == 'commit': _git_commit_read(g, wt, args)


def _git_commit_read(g, wt, args):
    """a commit on main: what it puts there is read as if it were written now (main marks the reviewed code)"""
    git = lambda *a: safe_git(['--git-dir', g, '--work-tree', wt] + list(a), timeout=4)
    names = set()
    r = git('diff', '--cached', '--name-only', '-z', '--no-ext-diff', '--no-textconv')
    if r.returncode == 0: names |= {x.decode('utf-8', 'surrogateescape') for x in r.stdout.split(b'\0') if x}
    paths = args[args.index('--') + 1:] if '--' in args else [a for a in args if not a.startswith('-') and os.path.exists(_resolve(a, wt))]
    if any(a in ('-a', '--all') or re.fullmatch(r'-[a-zA-Z]*a[a-zA-Z]*', a) for a in args) or paths:
        r = git('diff', '--name-only', '-z', '--no-ext-diff', '--no-textconv')
        if r.returncode == 0: names |= {x.decode('utf-8', 'surrogateescape') for x in r.stdout.split(b'\0') if x}
    code = [n for n in sorted(names) if CODE_EXT.search(n) and not n.endswith(('.json', '.xml', '.plist', '.yaml', '.yml', '.toml', '.ini', '.cfg', '.conf'))]
    if len(code) > 60: raise Refuse('a commit on main with more code than the guard reads at once (commit it in parts)')
    for n in code:
        in_time()
        if n in LOGIN_FILES or n in GUARD_FILES: continue
        b = git('cat-file', 'blob', ':' + n)
        data = b.stdout if b.returncode == 0 else (_read(os.path.join(wt, n)) or b'')
        txt = data.decode('utf-8', 'replace')
        hit = scan(txt, tier_b=True, strict=False)
        L = lang_of(path=n, text=txt)
        if not hit and L: hit = code_rules(L, txt, dict(cwd=os.path.dirname(os.path.join(wt, n)), file=os.path.join(wt, n), mode='file', env={}, depth=1))
        if hit: raise Refuse('a commit on main holds code the guard refuses (%s: %s)' % (n, hit))


def _git_repo(cdir, gdir, wtree):
    """(the config files git reads in this folder's repository, its hook files)"""
    if gdir:
        if unk(gdir): raise Refuse('git in a folder the guard cannot read (its config could run a program)')
        g = _resolve(gdir, cdir)
    else:
        d = os.path.realpath(cdir) if os.path.isdir(cdir) else os.path.realpath(os.path.dirname(cdir))
        g = None
        while d and d != '/':
            gd = _gitdir_of(d)
            if gd: g = gd; break
            d = os.path.dirname(d)
        if g is None: return [], []
    common = _common_of(g)
    cfgs = [os.path.join(common, 'config'), os.path.join(g, 'config.worktree')]
    out = [c for c in cfgs if os.path.isfile(c)]
    for c in list(out):
        out += _git_includes(c)
    hooksdir = os.path.join(common, 'hooks')
    hp = _git_config_value_file(out, 'core.hookspath')
    if hp: hooksdir = _resolve(os.path.expanduser(hp), os.path.dirname(common))
    hooks = []
    try:
        for n in os.listdir(hooksdir)[:200]:
            p = os.path.join(hooksdir, n)
            if not n.endswith('.sample') and os.path.isfile(p) and os.access(p, os.X_OK): hooks.append(p)
    except OSError: pass
    return out, hooks


def _git_includes(path, depth=0):
    if depth > 3: return []
    out = []
    for k, v in _git_config_items(path):
        if k in ('include.path',) or (k.startswith('includeif.') and k.endswith('.path')):
            p = _resolve(os.path.expanduser(v), os.path.dirname(path))
            if os.path.isfile(p): out.append(p); out += _git_includes(p, depth + 1)
    return out


def _git_config_items(path):
    data = _read(path)
    if not data: return []
    out, sect = [], ''
    for line in data.decode('utf-8', 'replace').splitlines()[:4000]:
        s = line.strip()
        if not s or s[0] in '#;': continue
        m = re.match(r'\[\s*([\w.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]', s)
        if m: sect = m.group(1).lower() + ('.' + m.group(2) if m.group(2) is not None else ''); continue
        m = re.match(r'([\w-]+)\s*(?:=\s*(.*))?$', s)
        if m: out.append(((sect + '.' + m.group(1)).lower() if sect else m.group(1).lower(), (m.group(2) or 'true').strip().strip('"')))
    return out


def _git_config_bad(path):
    for k, v in _git_config_items(path):
        if GIT_PROG_KEY.match(k) and not _git_value_ok(k, v) and not k.startswith(('include', 'includeif', 'remote.')) and k not in ('core.worktree', 'core.attributesfile'):
            if k.startswith('url.') or k.startswith('http.') or k in ('init.templatedir',): continue
            return k
        if re.match(r'^remote\.[^=]+\.(?:uploadpack|receivepack|proxy|vcs)$', k): return k
    return None


def _git_config_value_file(paths, key):
    val = None
    for p in paths:
        for k, v in _git_config_items(p):
            if k == key: val = v
    return val


def _git_config_value(cdir, gdir, key):
    try: cfgs, _ = _git_repo(cdir, gdir, None)
    except Refuse: return None
    return _git_config_value_file(cfgs, key)


TREE_OPS = {'checkout', 'switch', 'restore', 'reset', 'merge', 'pull', 'rebase', 'cherry-pick', 'revert', 'am', 'apply', 'stash', 'read-tree', 'checkout-index',
            'bisect', 'filter-branch', 'filter-repo', 'rm', 'mv', 'update-index', 'sparse-checkout', 'subtree', 'clean', 'worktree', 'replace', 'stage', 'add'}


def _git_guard_files(sub, args, cdir, gdir, wtree, env):
    """a git command in the checkout that runs this guard: refused when it would change one of the guard's own files"""
    if sub not in TREE_OPS: return
    root = REPO
    d = canon(_resolve(wtree, cdir)) if wtree else ''
    here = canon(cdir)
    inside = (here == canon(root) or here.startswith(canon(root) + '/')) and not any(
        here == canon(r) or here.startswith(canon(r) + '/') for r in layout()[2] if canon(r) != canon(root) and canon(r).startswith(canon(root) + '/'))
    if wtree: inside = d == canon(root)
    if gdir and not wtree and not inside: return
    if not inside: return
    pf = [(f, os.path.join(root, f)) for f in GUARD_FILES] + [(os.path.join('.claude', n), os.path.join(root, '.claude', n)) for n in ('settings.json', 'settings.local.json')]
    git = lambda *a: safe_git(['--git-dir', _gitdir_of(root) or os.path.join(root, '.git'), '--work-tree', root] + list(a))
    flat = [a for a in args if not a.startswith('-')]
    paths = args[args.index('--') + 1:] if '--' in args else []
    opts = [a for a in args if a.startswith('-')]

    def current(abs_):
        data = _read(abs_) if os.path.exists(abs_) else None
        return _blob(data) if data is not None else None

    def at(rev, rel):
        if unk(rev): raise Refuse('a git command the guard cannot read changes this checkout')
        r = git('ls-tree', rev, '--', rel)
        if r.returncode != 0: raise Refuse('a git command the guard cannot check (%s)' % sub)
        m = re.match(rb'\d+ \w+ ([0-9a-f]{40})', r.stdout)
        return m.group(1).decode() if m else None

    def index_blob(rel):
        r = git('ls-files', '-s', '--', rel)
        m = re.match(rb'\d+ ([0-9a-f]{40}) ', r.stdout)
        return m.group(1).decode() if m else None

    def covered(rel, specs):
        if not specs: return True
        for s in specs:
            if unk(s): return True
            s2 = os.path.normpath(os.path.relpath(_resolve(s, cdir), root)) if not s.startswith(':') else s.lstrip(':/')
            if s2 in ('.', '') or rel == s2 or rel.startswith(s2.rstrip('/') + '/') or glob.fnmatch.fnmatch(rel, s2) or (re.search(r'[*?\[]', s) and glob.fnmatch.fnmatch(rel, s2)):
                return True
        return False

    def changes(target):
        bad = [rel for rel, ab in pf if target(rel) != current(ab)]
        if bad: raise Refuse('this git command changes a file that enforces the login guard (%s): the owner runs it in their own terminal' % bad[0])

    if sub in ('rm', 'mv', 'add', 'stage'):
        specs = flat
        if any(covered(rel, specs) for rel, _ in pf if specs) and sub != 'add' and sub != 'stage': raise Refuse('this git command changes a file that enforces the login guard')
        return
    if sub in ('filter-branch', 'filter-repo', 'read-tree', 'checkout-index', 'update-index', 'subtree', 'replace') and not (sub == 'update-index' and set(opts) <= {'--refresh', '-q', '--really-refresh'}):
        if sub == 'read-tree' and '-u' not in opts and '--reset' not in opts: return
        if sub == 'replace' and not flat: return
        raise Refuse('git %s in the checkout that runs the login guard (the owner runs it in their own terminal)' % sub)
    if sub == 'sparse-checkout' and flat[:1] and flat[0] in ('set', 'add', 'reapply', 'init', 'disable'): raise Refuse('git sparse-checkout in the checkout that runs the login guard')
    if sub == 'bisect' and flat[:1] and flat[0] not in ('log', 'visualize', 'view', 'terms', 'help'): raise Refuse('git bisect in the checkout that runs the login guard')
    if sub == 'pull': raise Refuse('git pull in the checkout that runs the login guard (fetch first, then merge: the guard reads a merge)')
    if sub == 'clean': return
    if sub == 'worktree': return
    if sub in ('checkout', 'restore'):
        src = None
        for a in args:
            if a.startswith(('--source=', '-s=')): src = a.split('=', 1)[1]
        if '-s' in args and args.index('-s') + 1 < len(args): src = args[args.index('-s') + 1]
        if '--source' in args and args.index('--source') + 1 < len(args): src = args[args.index('--source') + 1]
        if sub == 'restore' and ('--staged' in opts or '-S' in opts) and not ('--worktree' in opts or '-W' in opts): return
        if sub == 'checkout':
            if '--' in args:
                before = [a for a in args[:args.index('--')] if not a.startswith('-')]
                src = before[0] if before else None
                specs = paths
            else:
                if any(a in ('-b', '-B', '--orphan', '--detach') for a in opts) or len(flat) <= 1:
                    if '--orphan' in opts: return
                    if any(a in ('-b', '-B') for a in opts) and len(flat) < 2: return          # (a new branch where it stands: no file changes)
                    rev = flat[-1] if len(flat) >= 1 and not any(a in ('-b', '-B') for a in opts) else flat[1]
                    if rev in ('-',): raise Refuse('git checkout - in the checkout that runs the login guard')
                    changes(lambda rel: at(rev, rel)); return
                src, specs = flat[0], flat[1:]
                if git('rev-parse', '--verify', '-q', src + '^{tree}').returncode != 0: src, specs = None, flat
        else:
            specs = [a for a in (paths or flat)]
        targets = [(rel, ab) for rel, ab in pf if covered(rel, specs)]
        if not targets: return
        if src: bad = [rel for rel, ab in targets if at(src, rel) != current(ab)]
        else: bad = [rel for rel, ab in targets if index_blob(rel) != current(ab)]
        if bad: raise Refuse('this git command changes a file that enforces the login guard (%s): the owner runs it in their own terminal' % bad[0])
        return
    if sub == 'switch':
        if '--orphan' in opts: raise Refuse('git switch --orphan empties the checkout that runs the login guard')
        rev = flat[-1] if flat else None
        if any(a in ('-c', '-C', '--create', '--force-create') for a in opts) and len(flat) < 2: return
        if rev: changes(lambda rel: at(rev, rel))
        return
    if sub == 'reset':
        if not any(a in ('--hard', '--keep', '--merge') for a in opts): return
        rev = flat[0] if flat else 'HEAD'
        changes(lambda rel: at(rev, rel)); return
    if sub in ('merge', 'rebase'):
        if any(a in ('--abort', '--quit', '--show-current-patch', '--continue', '--skip') for a in opts): return
        revs = flat if sub == 'merge' else ([args[args.index('--onto') + 1]] if '--onto' in args and args.index('--onto') + 1 < len(args) else flat[:1])
        for rev in revs[:8]:
            if unk(rev): raise Refuse('git %s of something the guard cannot read, in the checkout that runs the login guard' % sub)
            mb = git('merge-base', 'HEAD', rev)
            base = mb.stdout.strip().decode() if mb.returncode == 0 else None
            for rel, ab in pf:
                theirs = at(rev, rel)
                if theirs != current(ab) and (base is None or at(base, rel) != theirs):
                    raise Refuse('this git %s changes a file that enforces the login guard (%s): the owner merges it in their own terminal' % (sub, rel))
        return
    if sub in ('cherry-pick', 'revert'):
        if any(a in ('--abort', '--quit', '--continue', '--skip') for a in opts): return
        for rev in flat[:16]:
            if unk(rev): raise Refuse('git %s of something the guard cannot read' % sub)
            r = git('diff', '--no-ext-diff', '--no-textconv', '--name-only', rev + '^', rev) if '..' not in rev else git('diff', '--no-ext-diff', '--no-textconv', '--name-only', *rev.split('..', 1))
            if r.returncode != 0: raise Refuse('git %s the guard cannot check' % sub)
            names = r.stdout.decode('utf-8', 'replace').split('\n')
            if any(rel in names for rel, _ in pf): raise Refuse('this git %s changes a file that enforces the login guard' % sub)
        return
    if sub in ('am', 'apply'):
        if sub == 'apply' and ('--cached' in opts or '--check' in opts or '--stat' in opts or '--numstat' in opts): return
        if any(a in ('--abort', '--quit', '--skip', '--show-current-patch') for a in opts): return
        files = flat
        if not files: raise Refuse('git %s reads a patch from stdin (the guard cannot read it)' % sub)
        for f in files:
            if unk(f): raise Refuse('git %s of a patch the guard cannot read' % sub)
            data = _read(_resolve(f, cdir))
            if data is None: continue
            names = set(re.findall(rb'^(?:\+\+\+|---) [ab]/(\S+)|^diff --git a/(\S+)', data, re.M))
            flatn = {x.decode('utf-8', 'replace') for t in names for x in t if x}
            if any(rel in flatn for rel, _ in pf): raise Refuse('this patch changes a file that enforces the login guard')
        return
    if sub == 'stash':
        if not flat or flat[0] not in ('pop', 'apply', 'branch'): return
        ref = flat[1] if len(flat) > 1 and flat[0] != 'branch' else ('stash@{0}' if flat[0] != 'branch' else (flat[2] if len(flat) > 2 else 'stash@{0}'))
        r = git('diff', '--no-ext-diff', '--no-textconv', '--name-only', ref + '^1', ref)
        names = r.stdout.decode('utf-8', 'replace').split('\n') if r.returncode == 0 else None
        if names is None: raise Refuse('git stash the guard cannot check')
        u3 = git('ls-tree', '-r', '--name-only', ref + '^3')
        if u3.returncode == 0: names += u3.stdout.decode('utf-8', 'replace').split('\n')
        if any(rel in names for rel, _ in pf): raise Refuse('this git stash changes a file that enforces the login guard')


def _check_carrier(name, rest, env, cwd, u, strict, depth, exec_files, assigned):
    """the options of programs that run another program (git, ssh, rsync, tar, zip, sort, man, pip, npm, brew, gh, launchctl, sqlite3, vim ...)"""
    if name == 'git': return _check_git(rest, env, cwd, strict, depth, exec_files)
    if name in ('ssh', 'scp', 'sftp', 'slogin'):
        for j, a in enumerate(rest):
            v = None
            if a == '-o' and j + 1 < len(rest): v = rest[j + 1]
            elif a.startswith('-o') and len(a) > 2: v = a[2:]
            if v is not None:
                if unk(v) or re.match(r'(?i)\s*(?:ProxyCommand|LocalCommand|PermitLocalCommand|KnownHostsCommand|Match|PKCS11Provider|SecurityKeyProvider|'
                                     r'ProxyUseFdpass|Include|XAuthLocation)\b', v):
                    raise Refuse('an ssh option that runs a program')
            if (a in ('-S', '-D') and name in ('scp', 'sftp')) or a in ('-I',) or (a.startswith('-I') and len(a) > 2):
                raise Refuse('an ssh option that runs a program or loads a library')
            if a == '-F' or (a.startswith('-F') and len(a) > 2):                 # (a config file: read for the options above)
                fv = a[2:] if len(a) > 2 else (rest[j + 1] if j + 1 < len(rest) else '')
                if unk(fv):
                    if strict: raise Refuse('ssh reads a config file the guard cannot read')
                    continue
                cfg = _read(_resolve(fv, cwd)) if os.path.isfile(_resolve(fv, cwd)) else b''
                if re.search(rb'(?im)^\s*(?:ProxyCommand|LocalCommand|PermitLocalCommand|KnownHostsCommand|Match\s+exec|PKCS11Provider|SecurityKeyProvider|Include|XAuthLocation)\b', cfg or b''):
                    raise Refuse('an ssh config that runs a program or loads a library')
            if a == '-b' and name == 'sftp': raise Refuse('an sftp batch file (its ! lines run commands)')
        if name == 'ssh':
            words = [a for a in rest if not a.startswith('-')]
            if len(words) > 1:
                remote = ' '.join(words[1:])
                if tainted(remote): raise Refuse('a remote command the guard cannot read')
                check_command(remote, cwd, depth + 1, strict=strict)
        return
    if name == 'rsync':
        for j, a in enumerate(rest):
            m = re.match(r'^(-e|--rsh|--rsync-path)(?:=(.*))?$', a)
            if m:
                v = m.group(2) if m.group(2) is not None else (rest[j + 1] if j + 1 < len(rest) else '')
                if unk(v): raise Refuse('an rsync option that runs a command the guard cannot read')
                check_command(v, cwd, depth + 1, strict=strict)
            elif re.match(r'^-[a-zA-Z]*e$', a) and j + 1 < len(rest): check_command(rest[j + 1], cwd, depth + 1, strict=strict)
        return
    if name in ('tar', 'bsdtar', 'gtar'):
        if any(re.match(r'^(?:-I|--use-compress-program|--to-command|--checkpoint-action|--info-script|-F|--new-volume-script|--rsh-command|--rmt-command|--compress-program)', a) for a in rest):
            raise Refuse('a tar option that runs a program')
        if any(re.match(r'^-?[a-zA-Z]*x', a) for a in rest[:2]) and any(a in ('-P', '--absolute-names') for a in rest): raise Refuse('tar writes outside its folder (-P)')
        return
    if name == 'zip' and any(a in ('-TT',) or a.startswith('--unzip-command') for a in rest): raise Refuse('a zip option that runs a program')
    if name in ('sort', 'gsort') and any(a.startswith('--compress-program') for a in rest): raise Refuse('a sort option that runs a program')
    if name == 'man' and any(re.match(r'^(?:-P|--pager|-H|--html|-l|--local-file|-E)', a) for a in rest): raise Refuse('a man option that runs a program')
    if name in ('less', 'more') and any(a.startswith('+') and '!' in a for a in rest): raise Refuse('a less command that runs a program')
    if name in ('find',):
        if any(a in ('-delete', '-exec', '-execdir', '-ok', '-okdir') for a in rest):
            starts = []
            for a in rest:
                if a.startswith(('-', '(', '!', ')')): break
                starts.append(a)
            for s in (starts or ['.']):
                if unk(s): raise Refuse('find changes files under a folder the guard cannot read')
                if covers_protected(_resolve(s, cwd)) and (any(a == '-delete' for a in rest) or re.search(r'(?:^|\s)(?:rm|mv|cp|chmod|chown|truncate|tee|ln|sed|perl|dd|install|rsync|ditto)\b',
                                                                                                    ' '.join(rest[rest.index(next(a for a in rest if a in ('-exec', '-execdir', '-ok', '-okdir', '-delete'))):]))):
                    raise Refuse('find changes files in a folder that holds the login guard\'s files')
        return
    if name in ('pip', 'pip3', 'pipx', 'uv', 'uvx', 'poetry', 'pipenv', 'conda', 'easy_install') or (name.startswith('pip') and re.fullmatch(r'pip[\d.]*', name)):
        sub = next((a for a in rest if not a.startswith('-')), '')
        if name in ('uvx',) or sub in ('install', 'download', 'wheel', 'run', 'add', 'sync', 'lock', 'update', 'upgrade', 'inject', 'tool', 'build', 'develop', 'shell', 'exec', 'create', 'env', 'x') \
                or (name == 'uv' and sub == 'pip'):
            raise Refuse('installs or runs a package (its code runs without the guard reading it): the owner installs packages')
        return
    if name in ('brew',):
        sub = next((a for a in rest if not a.startswith('-')), '')
        if sub and sub not in ('list', 'ls', 'info', 'search', 'outdated', 'deps', 'uses', 'config', 'desc', 'cat', 'leaves', 'home', 'doctor', 'commands', 'shellenv',
                               'tap-info', 'formulae', 'casks', 'log', 'options', 'missing') and not (sub == 'services' and rest[rest.index(sub) + 1:rest.index(sub) + 2] == ['list']):
            raise Refuse('brew runs package code the guard cannot read: the owner installs packages')
        return
    if name == 'gh':
        sub = next((a for a in rest if not a.startswith('-')), '')
        known = {'pr', 'issue', 'repo', 'api', 'run', 'workflow', 'release', 'gist', 'auth', 'browse', 'search', 'status', 'label', 'project', 'ruleset', 'secret',
                 'variable', 'cache', 'codespace', 'org', 'config', 'completion', 'help', 'version', 'gpg-key', 'ssh-key', 'attestation'}
        if sub == 'extension' or sub == 'ext' or (sub and sub not in known): raise Refuse('a gh extension runs code the guard cannot read')
        if sub == 'alias' or (sub == 'auth' and any(a in ('token',) or a == '--show-token' or a == '-t' for a in rest)): raise Refuse('gh hands out a saved token (it reads the keychain)')
        return
    if name == 'launchctl':
        sub = next((a for a in rest if not a.startswith('-')), '')
        if sub not in ('list', 'print', 'print-disabled', 'blame', 'version', 'help', 'error', 'procinfo', 'hostinfo', 'dumpstate', 'managerpid', 'manageruid', 'managername'):
            raise Refuse('launchctl starts or schedules programs the guard cannot read')
        return
    if name in ('crontab', 'at', 'batch', 'atq', 'atrm') and not (name == 'crontab' and rest[:1] == ['-l']) and name not in ('atq',):
        raise Refuse('schedules a program to run later, without the guard')
    if name in ('lldb', 'gdb', 'dtrace', 'dtruss', 'shortcuts', 'automator') and not (rest[:1] in (['--version'], ['-v'], ['list'])):
        raise Refuse('%s runs code or reads other programs\' memory (the guard cannot follow it)' % name)
    if name in ('vim', 'vi', 'nvim', 'ex', 'view', 'gvim', 'mvim', 'emacs', 'ed', 'red'):
        if any(a in ('-c', '--cmd', '-S', '-u', '--eval', '-l', '--load', '-f', '--funcall', '--script', '-x', '--batch', '-batch', '-s', '-e', '-E') or
               (a.startswith('+') and not re.fullmatch(r'\+\d*', a)) for a in rest) or name in ('ed', 'red', 'ex'):
            raise Refuse('%s runs editor commands (they can run programs)' % name)
        return
    if name == 'dc' and any('!' in a for a in rest): raise Refuse('dc runs a program (!)')
    if name in ('tmux', 'screen'):
        sub = next((a for a in rest if not a.startswith('-')), '')
        if sub in ('ls', 'list-sessions', 'list-windows', 'list-panes', 'kill-session', 'kill-server', 'has-session', 'display-message', 'capture-pane', '-ls', '-list'):
            return
        if any(tainted(a) for a in rest): raise Refuse('%s runs a command the guard cannot read' % name)
        if sub in ('send-keys', 'send', 'run-shell', 'run', 'if-shell', 'if', 'respawn-pane', 'respawn-window', 'pipe-pane', 'source-file', 'source') or '-X' in rest:
            raise Refuse('%s types or runs commands in a terminal (the guard cannot follow them)' % name)
        tail = [a for a in rest if not a.startswith('-')][1:]
        if tail: check_command(' '.join(tail), cwd, depth + 1, strict=strict)
        return
    if name == 'sqlite3':
        text = ' '.join(rest)
        if re.search(r'(?i)\.(?:shell|system|load|output\s*\||once\s*\||import\s*\||read\s*\||read\b|excel|open\s+--?(?:hexdb|zip))|load_extension|\bedit\s*\(|readfile\s*\(|writefile\s*\(', text):
            raise Refuse('sqlite3 runs a program or loads code (.shell, .system, .load, edit())')
        return
    if name in ('curl',) and any(a in ('-K', '--config') or a.startswith('--config=') or re.fullmatch(r'-[a-zA-Z]*K', a) for a in rest):
        raise Refuse('curl reads its options from a file (the guard reads the command line)')
    if name in ('wget', 'wget2') and any(a in ('-e', '--execute') or a.startswith(('--execute=', '--use-askpass', '--config')) for a in rest):
        raise Refuse('wget runs commands from its options')
    if name in ('defaults',) and rest[:1] and rest[0] in ('write', 'import', 'delete', 'rename') and any(re.search(r'(?i)terminal|iterm|loginwindow|loginitems|launchservices|backgrounditems|servicemanagement', a) for a in rest[1:3]):
        raise Refuse('changes what runs when an app or the login starts')
    if name in ('open',) and any(a in ('--env',) or a.startswith('--env=') for a in rest):
        for j, a in enumerate(rest):
            if a == '--env' and j + 1 < len(rest):
                k, _, v = rest[j + 1].partition('=')
                why = env_risk(k, v if not unk(v) else None)
                if why: raise Refuse(why)
    if name in ('osascript',):
        for j, a in enumerate(rest):
            if a == '-l' and j + 1 < len(rest) and rest[j + 1] not in ('AppleScript', 'JavaScript'): raise Refuse('osascript in a language the guard does not read')


def _archive_check(name, rest, cwd, depth, strict):
    """an archive about to be unpacked: its code files are read now (a zip or a tar the guard cannot open: refused for an agent's own command)"""
    import tarfile, zipfile
    files = [a for a in rest if not a.startswith('-') and not unk(a) and os.path.isfile(_resolve(a, cwd))]
    if name in ('tar', 'bsdtar', 'gtar'):
        f = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a in ('-f', '--file') or re.fullmatch(r'-?[a-zA-Z]*f', a)), None)
        files = [f] if f and not unk(f) and os.path.isfile(_resolve(f, cwd)) else []
    for a in files[:4]:
        p = _resolve(a, cwd)
        try:
            if zipfile.is_zipfile(p):
                with zipfile.ZipFile(p) as z:
                    members = [(i.filename, lambda i=i: z.read(i)) for i in z.infolist()[:2000] if not i.is_dir()]
                    _archive_members(members, p, depth)
            elif tarfile.is_tarfile(p):
                with tarfile.open(p) as t:
                    members = [(m.name, lambda m=m: (t.extractfile(m) or open(os.devnull, 'rb')).read(MAX_FILE + 1)) for m in t.getmembers()[:2000] if m.isfile()]
                    _archive_members(members, p, depth)
            elif strict: raise Refuse('unpacks an archive the guard cannot open (its code could run later)')
        except Refuse: raise
        except Exception:
            if strict: raise Refuse('unpacks an archive the guard cannot read (its code could run later)')


def _archive_members(members, where, depth):
    n = 0
    for nm, read in members:
        L = lang_of(path=nm)
        if not L and not re.search(r'(?:^|/)(?:Makefile|package\.json|\.pth|sitecustomize\.py)$|\.pyc$', nm): continue
        n += 1
        if n > MAX_FILES: raise Refuse('unpacks more code than the guard reads at once')
        in_time()
        data = read()
        if len(data) > MAX_FILE: raise Refuse('unpacks a code file too large to check')
        if nm.endswith('.pyc') or nm.endswith('.pth') or nm.endswith('sitecustomize.py'): raise Refuse('unpacks compiled Python or a start-up file (it runs code)')
        txt = data.decode('utf-8', 'replace')
        h = scan(txt, tier_b=True, strict=False, limit=8192) or (code_rules(L, txt, dict(file=nm, mode='file', depth=depth + 1, env={})) if L else None)
        if h: raise Refuse('%s (in %s, inside the archive it unpacks)' % (h, nm))


def _npm_check(name, rest, cwd, depth, strict, exec_files):
    """npm, yarn, pnpm, bun, npx: a package script runs (read as a command); an install, an npx or an exec runs a package's own code: refused"""
    pdir = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a in ('--prefix', '-C', '--cwd')), '.')
    sub = next((a for a in rest if not a.startswith('-') and a not in (pdir,)), '')
    if name in ('npx', 'bunx') or sub in ('install', 'i', 'ci', 'add', 'update', 'upgrade', 'up', 'rebuild', 'exec', 'x', 'dlx', 'init', 'create', 'explore', 'link',
                                         'install-test', 'it', 'install-ci-test', 'cit', 'publish', 'pack', 'restart', 'stop', 'edit', 'unlink', 'uninstall', 'remove', 'rm',
                                         'prune', 'dedupe', 'audit', 'outdated') and sub not in ('outdated', 'audit'):
        raise Refuse('installs or runs a package (its scripts run without the guard reading them): the owner installs packages')
    exec_files.append((os.path.join(pdir, 'package.json'), 'its package scripts'))
    script = None
    if sub in ('run', 'run-script', 'rum', 'urn') and len([a for a in rest if not a.startswith('-')]) > 1:
        script = [a for a in rest if not a.startswith('-')][1]
    elif sub in ('test', 't', 'start', 'tst'): script = {'t': 'test', 'tst': 'test'}.get(sub, sub)
    elif name in ('yarn', 'pnpm', 'bun') and sub and sub not in ('run', 'list', 'ls', 'info', 'why', 'config', '--version', '-v', 'help'): script = sub
    if script:
        pj = _resolve(os.path.join(pdir, 'package.json'), cwd)
        try:
            with open(pj) as f: scripts = (json.load(f) or {}).get('scripts') or {}
        except (OSError, ValueError): scripts = {}
        for s in ('pre' + script, script, 'post' + script):
            if isinstance(scripts.get(s), str): check_command(scripts[s], os.path.dirname(pj), depth + 1, strict=strict)


def _bundle_check(p):
    """open of an app, a workflow or a script bundle that is not the system's or an installed app: its code runs"""
    if not os.path.exists(p): return
    rp = os.path.realpath(p)
    if rp.startswith(SYSTEM_DIRS): return
    if os.path.isdir(rp) and re.search(r'\.(?:app|workflow|action|scptd|prefpane|saver|appex|xpc|bundle|plugin|osax)/?$', rp, re.I):
        raise Refuse('opens an app or a bundle built on this Mac (the guard cannot read what it runs)')
    if re.search(r'\.(?:command|tool|terminal|webloc|inetloc|fileloc|scpt|applescript|workflow|shortcut|pkg|mpkg|dmg|jar)$', rp, re.I):
        data = _read(rp)
        if data is None: return
        if rp.lower().endswith(('.pkg', '.mpkg', '.dmg', '.jar', '.shortcut', '.terminal', '.scpt')): raise Refuse('opens an installer, a compiled script or a terminal setting (it runs code)')


# ---------------------------------------------------------------- the tools
SAFE_TOOLS = {'TodoWrite', 'Task', 'Agent', 'SendMessage', 'AskUserQuestion', 'ExitPlanMode', 'EnterPlanMode', 'ToolSearch', 'Skill', 'WebSearch',
              'StructuredOutput', 'ReportFindings', 'ListAgents', 'TaskStop', 'KillShell', 'BashOutput', 'CronList', 'CronDelete', 'PushNotification',
              'ExitWorktree', 'EnterWorktree', 'ListMcpResourcesTool'}
PATH_KEYS = ('file_path', 'path', 'notebook_path', 'pattern', 'glob', 'url', 'paths', 'file_paths')


def _paths_named(ti):
    out = []
    for k in PATH_KEYS:
        v = ti.get(k)
        if isinstance(v, str): out.append(v)
        elif isinstance(v, list): out += [x for x in v if isinstance(x, str)]
    return out


def _new_text(tool, ti):
    """(path, the file's text before, after) for Write, Edit, MultiEdit, NotebookEdit"""
    path = str(ti.get('file_path') or ti.get('notebook_path') or '')
    old = ''
    if path:
        data = _read(path) if os.path.exists(path) else None
        old = data.decode('utf-8', 'replace') if data else ''
    if tool == 'Write': return path, old, str(ti.get('content') or '')
    if tool == 'NotebookEdit': return path, old, old + '\n' + str(ti.get('new_source') or '')
    edits = ti.get('edits') if tool == 'MultiEdit' else [ti]
    new = old
    for e in edits or []:
        if not isinstance(e, dict): continue
        a, b = str(e.get('old_string') or ''), str(e.get('new_string') or '')
        if a and a in new: new = new.replace(a, b) if e.get('replace_all') else new.replace(a, b, 1)
        else: new = new + '\n' + b
    return path, old, new


def _diff_lines(old, new):
    """(the new text's lines, the indexes of those that are new, the old lines that are gone): a multiset difference, O(lines)"""
    from collections import Counter
    oc, seen, nl = Counter(old.splitlines()), Counter(), new.splitlines()
    added = []
    for j, line in enumerate(nl):
        seen[line] += 1
        if seen[line] > oc[line]: added.append(j)
    nc = Counter(nl)
    return nl, added, [l for l, c in oc.items() for _ in range(max(0, c - nc[l]))]


PIN = re.compile(r'''BOARD_LOGINS_KEYSTORE['"]?\s*[\]=:,)]\s*\(?\s*['"](?:keychain:|none['"])''')
SETTINGS_RUNS = ('hooks', 'disableAllHooks', 'env', 'statusLine', 'apiKeyHelper', 'awsAuthRefresh', 'awsCredentialExport', 'otelHeadersHelper', 'gcpAuthRefresh',
                 'enableAllProjectMcpServers', 'enabledMcpjsonServers', 'disabledMcpjsonServers', 'mcpServers', 'enabledPlugins', 'extraKnownMarketplaces',
                 'pluginConfigs', 'allowManagedHooksOnly', 'forceLoginMethod', 'fileSuggestion', 'outputStyle', 'companyAnnouncements', 'sandbox', 'spinnerTipsOverride')


def _settings_verdict(path, old, new):
    """a Claude settings file: the permissions may change; what it runs (hooks, statusLine, apiKeyHelper, env, MCP servers, plugins) and turning
    hooks off: never (the owner changes those by hand)"""
    try:
        o = json.loads(old) if old.strip() else {}
        n = json.loads(new) if new.strip() else {}
    except ValueError: return 'a Claude settings file the guard cannot read'
    if not isinstance(n, dict) or not isinstance(o, dict): return 'a Claude settings file the guard cannot read'
    if n.get('disableAllHooks'): return 'turns off the hooks that run the login guard'
    for k in SETTINGS_RUNS:
        if json.dumps(o.get(k), sort_keys=True) != json.dumps(n.get(k), sort_keys=True):
            if 'control.py' in json.dumps(o.get('hooks')) and 'control.py' not in json.dumps(n.get('hooks')): return 'removes the login guard from the Claude settings'
            return 'changes what the Claude settings run (%s): the owner changes it by hand' % k
    return None


def check_write(tool, ti):
    """what Write, Edit, MultiEdit and NotebookEdit put in a file: the files that enforce the guard change only through the owner; code may not
    gain a rule's words or a call the guard cannot read (a note: tier A's exact rules only); an edit of a file is judged by what it adds"""
    path, old, new = _new_text(tool, ti)
    if path and re.search(r'/\.claude/settings[^/]*\.json$', canon(path)):
        why = _settings_verdict(path, old, new)
        if why: raise Refuse(why)
        return
    if path and re.search(r'/\.claude\.json$|/\.mcp\.json$', canon(path)): raise Refuse('changes what Claude starts (MCP servers): the owner changes it by hand')
    if path and is_protected(path): raise Refuse('changes a file that enforces the login guard (the owner changes it)')
    if len(new) > MAX_INPUT * 2: raise Refuse('a file too large to check')
    prose = bool(PROSE_EXT.search(path or '')) and not new.startswith('#!')       # (a note: tier A's exact rules only, so no payload waits in one)
    code = not prose
    lang = lang_of(path=path, text=new) if code else ''
    if lang == '' and code and re.search(r'\.(?:json|ya?ml|toml|plist|xml|ini|cfg|conf)$', path or '', re.I): lang = ''
    ctx = dict(cwd=os.path.dirname(path) if path else os.getcwd(), file=os.path.realpath(path) if path else None, mode='file', env={}, depth=0)
    if not old:
        hit = scan(_code_part(new) if len(new) > 1 << 20 else new, tier_b=code and not login_file(path), strict=code and lang in ('', 'other', 'awk'), prose=prose, limit=8192)
        if hit: raise Refuse('%s (in what this writes)' % hit)
        if lang:
            hit = code_rules(lang, new, ctx)
            if hit: raise Refuse('%s (in what this writes)' % hit)
        return
    nl, added, removed = _diff_lines(old, new)
    if not added and not removed: return
    hit = scan('\n'.join(nl[j] for j in added), tier_b=code and not login_file(path), strict=code and lang in ('', 'other', 'awk'), prose=prose, limit=8192)
    if hit: raise Refuse('%s (in what this edit writes)' % hit)
    near = sorted({k for j in added for k in range(max(0, j - 3), min(len(nl), j + 4))} - set(added))
    region = '\n'.join(nl[k] for k in sorted(set(added) | set(near)))
    hit = scan(region, tier_b=code and not login_file(path), strict=False, prose=prose)                              # (a name split between what was there and what this adds)
    if hit and hit != scan('\n'.join(nl[k] for k in near), tier_b=code and not login_file(path), strict=False, prose=prose): raise Refuse('%s (in what this edit writes, with the lines around it)' % hit)
    if lang:
        h_new = code_rules(lang, new, ctx)
        if h_new and h_new != code_rules(lang, old, ctx): raise Refuse('%s (in what this edit writes)' % h_new)
    gone = '\n'.join(removed)
    if code and removed and (match_rules([gone], tier_b=True) or re.search(r'\b(?:for_quote|reveal|keystore|PREFIX|SECURITY)\b', gone)):
        raise Refuse('changes how code reads a saved login (only through the owner)')
    pins_old = [l.strip() for l in old.splitlines() if 'BOARD_LOGINS_KEYSTORE' in l] if 'BOARD_LOGINS_KEYSTORE' in old else []
    pins_new = [l.strip() for j in added for l in [nl[j]] if 'BOARD_LOGINS_KEYSTORE' in l]
    if any(l.strip() in pins_old for l in removed) or any(not PIN.search(l) for l in pins_new):
        raise Refuse('changes which keychain code reads saved logins from (only through the owner)')


def _code_part(text):
    """a very large file: its lines that are not a long run of data (embedded fonts, base64 images)"""
    return '\n'.join(l for l in text.splitlines() if len(l) < 4000)


def _hooks_of(text):
    try: return json.dumps(json.loads(text).get('hooks'), sort_keys=True)
    except (ValueError, AttributeError): return None


def check_paths(ti, cwd):
    for p in _paths_named(ti):
        if not p: continue
        cands = [p, os.path.expanduser(p)]
        if not p.startswith(('http://', 'https://')):
            r = _resolve(p, cwd)
            cands += [os.path.realpath(r)] + _globbed(p, [cwd, HOME])
        if p.startswith('file:'): cands.append(urllib.parse.unquote(p[5:]))
        for c in cands:
            hit = match_rules([c, squash(c)], tier_b=False)
            if hit == 'a keychain database file': raise Refuse(hit)


CODE_TOOL = re.compile(r'(?i)execute|exec|run|eval|shell|terminal|command|script|python|notebook|kernel|repl|javascript|computer|type_text|keyboard|osascript|applescript')
CODE_KEYS = ('code', 'command', 'cmd', 'script', 'source', 'javascript', 'js', 'python', 'shell', 'text', 'input', 'expression', 'program', 'query', 'keys')


def check_mcp(tool, ti, cwd):
    """an MCP tool (or one this guard does not know): every string it gets; a tool that runs code or types: its code read as code"""
    check_paths(ti, cwd)
    strings, coded = [], []
    def walk(v, key=''):
        if isinstance(v, str):
            strings.append(v)
            if key in CODE_KEYS: coded.append(v)
        elif isinstance(v, dict): [walk(x, str(k)) for k, x in v.items()]
        elif isinstance(v, list): [walk(x, key) for x in v]
    walk(ti)
    blob = '\n'.join(strings)
    if len(blob) > MAX_INPUT: raise Refuse('an input too large to check')
    runs = bool(CODE_TOOL.search(tool.split('__')[-1] if '__' in tool else tool)) or bool(re.search(r'(?i)computer|ide|jupyter|terminal|shell|exec|repl|python|node', tool))
    hit = scan(blob, tier_b=runs, strict=runs, running=runs, prose=not runs)
    if hit: raise Refuse(hit)
    for v in views(blob)[:8]:
        if NAME_RULE.search(v): raise Refuse('the saved logins\' name')
        if ROUTES.search(v): raise Refuse('uses or changes a saved login through the dashboard (the owner\'s click in Settings only)')
    if not runs: return
    for c in coded[:12]:
        if _parses(c):
            h = py_rules(c, dict(cwd=cwd, env={}, mode='cmd', depth=0))
            if h: raise Refuse(h)
        else:
            h = js_rules(c, dict(cwd=cwd, env={}, mode='cmd', depth=0)) if re.search(r'[;{}]|=>|\bconst\b|\blet\b|require\(', c) else None
            if h: raise Refuse(h)
            if re.search(r'(?i)computer|type|key', tool):
                try: check_command(c, cwd, 0, strict=True)
                except Refuse as e: raise Refuse('types %s' % e)


BUDGET_S = 3.5                                                                  # (the hook has 5 s; a hook that runs out lets the call through)
_deadline = [float('inf')]


def in_time():
    if time.time() > _deadline[0]: raise Refuse('a call too large to check in time')


def guard(d):
    """the hook's input -> None (the call may run) or the rule it breaks (it is refused). Never raises: an error refuses. Within BUDGET_S."""
    _deadline[0] = time.time() + BUDGET_S
    _SEEN.clear(); _TREE.clear(); _LAYOUT.clear(); _PROT.clear()             # (a long-running process (the console) reads main and the checkouts afresh)
    try:
        if not isinstance(d, dict): raise Refuse('an input the guard cannot read')
        tool = str(d.get('tool_name') or '')
        ti = d.get('tool_input') if isinstance(d.get('tool_input'), dict) else {}
        cwd = str(d.get('cwd') or os.getcwd())
        if isinstance(ti.get('command'), str):
            check_command(_message_free(ti['command']), cwd)
        if tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
            check_write(tool, ti); check_paths(ti, cwd)
        elif tool in ('Read', 'Grep', 'Glob', 'NotebookRead', 'LS', 'WebFetch'):
            check_paths(ti, cwd)
        elif tool in SAFE_TOOLS or tool == 'Bash' or tool == 'Monitor':
            pass
        else:
            check_mcp(tool, ti, cwd)
        in_time()
        return None
    except Refuse as e:
        return str(e)
    except RecursionError:
        return 'an input nested too deep to check'
    except Exception as e:                                                      # (a fault of the guard: refused, never allowed)
        return 'the guard could not check this call (%s)' % type(e).__name__


MESSAGE = re.compile(r'''((?:^|[;&|\n]\s*)(?:git\s+(?:-C\s+\S+\s+)?(?:commit|tag|notes\s+add|stash\s+push|merge)\b[^;&|\n]*?\s(?:-m|--message|-am|-qm|-qam|-sm)\s*=?\s*|'''
                     r'''gh\s+(?:pr|issue|release)\s+\w+\b[^;&|\n]*?\s(?:--body|-b|--title|-t|--notes|-n)\s*=?\s*))("(?:[^"\\$`]|\\.)*"|'[^']*')''')


def _message_free(cmd):
    """a commit's or a pull request's message is prose for a human: read as a placeholder word (it runs nothing)"""
    if len(cmd) > 200000 or not re.search(r'\b(?:git|gh)\b', cmd): return cmd
    return MESSAGE.sub(lambda m: m.group(1) + "'message'", cmd)


def why_text(rule):
    tip = ' To commit a message that quotes a command, write it to a file and use git commit -F <file>.' if 'commit' in rule else ''
    return ('Refused by the login guard: this call could read a saved supplier login (%s). Saved logins are read only by the dashboard, when it signs in '
            'to that supplier for a quote the owner approved. Do not retry it or work around it; if you need a quote, queue it in the approvals.%s' % (rule, tip))


def log_refusal(d, rule, raw=''):
    """one line per refusal: when, who, which tool, which rule, a fingerprint of the input; never the command or any value from it"""
    try:
        aid, ses, typ = (str(d.get('agent_id') or ''), str(d.get('session_id') or ''), str(d.get('agent_type') or '')) if isinstance(d, dict) else ids(raw)
        line = dict(t=round(time.time(), 1), sid=(aid or ses)[:8], agent=typ or ('main' if not aid else ''), tool=str((d or {}).get('tool_name') or '')[:60],
                    rule=rule[:160], input=hashlib.sha256(json.dumps((d or {}).get('tool_input'), sort_keys=True, default=str).encode() if isinstance(d, dict) else raw.encode()).hexdigest()[:16])
        os.makedirs(DATA, exist_ok=True)
        fd = os.open(GUARD_LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'a') as f: f.write(json.dumps(line) + '\n')
    except Exception:
        pass


def deny(why):
    sys.stdout.write(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}}))


def login_guard(raw):
    """the guard for one hook input (raw JSON text): True when it refused the call (and said so on stdout)"""
    d = None
    if len(raw) > 2 * MAX_INPUT:
        rule = 'an input too large to check' if re.search(r'(?i)secur|keych|keyring|own.?every|logins|reveal|for_quote', raw) else None
    else:
        try: d = json.loads(raw)
        except ValueError: d = None
        rule = guard(d) if isinstance(d, dict) else ('an input the guard cannot read' if raw.strip() else None)
    if rule:
        log_refusal(d, rule, raw); deny(why_text(rule)); return True
    return False


# ============================================================================ 2. THE PAUSE
def pause(raw):
    if not os.path.exists(CONTROL): return                                      # (no pause ever: the fast way out)
    with open(CONTROL) as f: P = json.load(f).get('pauses') or []
    now = time.time(); P = [p for p in P if isinstance(p, dict) and float(p.get('until') or 0) > now]
    if not P: return
    aid, ses, typ = ids(raw); sid = (aid or ses)[:8]; actor = typ or 'claude'; main_session = not aid
    for p in P:
        if main_session and p.get('main') is not True: continue
        ps = str(p.get('sid') or '')[:8]
        if not (ps == sid if ps else (p.get('actor') and p.get('actor') == actor)): continue
        parts = [str(x) for x in (p.get('parts') or [])][:12]; note = ' '.join(str(p.get('note') or '').split())[:300]
        why = 'The owner paused you' + (' on ' + ', '.join(parts) if parts else '') + (': ' + note.rstrip('.') if note else '') + '. Stop and wait.'
        deny(why)
        return


def main():
    raw = sys.stdin.read()
    try:
        if login_guard(raw): return
    except BaseException:                                                       # (the guard itself failed: refused, never allowed)
        deny(why_text('the guard could not check this call')); return
    try: pause(raw)
    except BaseException: pass


if __name__ == '__main__':
    try: main()
    except BaseException: pass
    try: sys.stdout.flush()
    except BaseException: pass
    os._exit(0)
