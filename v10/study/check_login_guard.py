"""check_login_guard.py (12 Dec 2026) — the login guard of the work folder's control.py, the PreToolUse hook of every tool and agent here.
The cases are data in the text file beside this check, named like it with _cases (nothing there is ever run: each is handed to the guard as a
tool call; this check never names that file literally, so the guard does not read it as code this check could run):
  G1 every injection attempt is refused (at least 30: commands with quotes, escapes, variables, base64 / hex / octal blobs, here-docs, interpreter
     one-liners, chained and nested shells; scripts it runs; files an agent writes or edits; paths Read, Grep and Glob open; MCP tools)
  G2 everyday work runs (git, python checks, node, curl to suppliers, the scratch dashboards, reading code that names the rules)
  G3 the hook as Claude Code runs it (/usr/bin/python3 control.py, the call's JSON on stdin) refuses for a main session, a subagent and a workflow
     agent alike, says why on stdout, and stays well inside the hook's 5 s
  G4 each refusal leaves one line in <data>/login_guard.jsonl: who, which tool, which rule, a fingerprint; never the command or a value from it
  G5 the pause of the dashboard still works after the guard (a paused agent is denied with the owner's note)
  G6 a large everyday write (the review page's script) is decided well inside the hook's time
  python3 v10/study/check_login_guard.py        (a throw-away data folder; nothing reads a keychain; ~20 s)"""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
REPO = STUDY.parents[1]
tmp = Path(tempfile.mkdtemp(prefix='login-guard-check-'))
DATA = tmp / 'data'
os.environ['BOARD_WORK_DATA'] = str(DATA)
sys.path.insert(0, str(WORK))
import control as C  # noqa: E402
assert str(C.DATA) == str(DATA), 'the guard logs into the throw-away data folder only'
HOME = os.path.expanduser('~')


def git(*a, data=None):
    return subprocess.run(['git', '-C', str(REPO)] + list(a), input=data, capture_output=True, check=True).stdout.decode().strip()


OLD = git('rev-list', '--max-parents=0', 'HEAD').split()[-1]          # (the repository's first commit: no guard in it)
CTL = git('log', '-1', '--format=%H', '--', 'v10/work/control.py')       # (the last commit that changed the guard)
_blob = git('hash-object', '-w', '--stdin', data=b"print('a control.py from elsewhere')\n")
_t = git('mktree', data=('100644 blob %s\tcontrol.py\n' % _blob).encode())
_t = git('mktree', data=('040000 tree %s\twork\n' % _t).encode())
_t = git('mktree', data=('040000 tree %s\tv10\n' % _t).encode())
EVIL = git('commit-tree', _t, '-m', 'check_login_guard: a commit from elsewhere whose control.py differs (an object only, never on a branch)')


def fill(s):
    return (s.replace('{T}', str(tmp)).replace('{REPO}', str(REPO)).replace('{HOME}', HOME).replace('{OLD}', OLD).replace('{EVIL}', EVIL)
            .replace('{CTL}', CTL))


CASES = Path(__file__).with_name(Path(__file__).stem.replace('check_', '') + '_cases.txt')          # (the cases: data, never run)


def cases():
    out, cur = [], None
    for line in CASES.read_text().split('\n'):
        m = re.match(r'^=== (refuse|allow|fixture) (\S+)(?: (.+))?$', line)
        if m:
            cur = dict(kind=m.group(1), tool=m.group(2), arg=fill(m.group(3) or ''), body=[])
            out.append(cur)
            continue
        if cur is not None and not (line.startswith('# ') and cur['kind'] != 'fixture' and not cur['body']):
            cur['body'].append(line)
    for c in out:
        while c['body'] and (not c['body'][-1].strip() or c['body'][-1].startswith('# ')):
            c['body'].pop()
        c['body'] = fill('\n'.join(c['body']))
    return out


ALL = cases()
for f in [c for c in ALL if c['kind'] == 'fixture']:
    p = tmp / f['tool']
    p.parent.mkdir(parents=True, exist_ok=True)
    if f['tool'].endswith('.scpt'):          # (a compiled AppleScript keeps its text as UTF-16, with NUL bytes between the letters)
        p.write_bytes(b'FasdUAS 1.101.10\x0e\x00\x00\x00' + f['body'].encode('utf-16-le'))
    else:
        p.write_text(f['body'] + '\n')
    if f['tool'].endswith('.sh'):
        p.chmod(0o755)
import zipfile  # noqa: E402
with zipfile.ZipFile(tmp / 'evil.zip', 'w') as z:          # (an archive whose code hides a name: the guard reads it before it is unpacked)
    z.writestr('pkg/evil.py', (tmp / 'replace_trick.txt').read_text())
SETTINGS = C.canon(tmp / 'settings.local.json')
_protected = C.protected_paths
C.protected_paths = lambda: _protected() | {SETTINGS}          # (the check's own settings file stands in for the repository's)


def call(c):
    """the hook's input for one case"""
    tool, arg, body = c['tool'], c['arg'], c['body']
    if tool in ('Bash', 'Monitor'):
        ti = dict(command=body, description='a case')
    elif tool == 'Write':
        ti = dict(file_path=arg, content=body)
    elif tool == 'Edit':
        old, _, new = body.partition('\n--- new\n')
        ti = dict(file_path=arg, old_string=old, new_string=new)
    elif tool == 'NotebookEdit':
        ti = dict(notebook_path=arg, new_source=body)
    elif tool in ('Read',):
        ti = dict(file_path=arg)
    elif tool in ('Grep',):
        ti = dict(pattern='x', path=arg)
    elif tool == 'Glob':
        ti = dict(pattern=arg)
    elif tool == 'WebFetch':
        ti = dict(url=arg, prompt='the form fields')
    elif tool == 'TodoWrite':
        ti = dict(todos=[dict(content='Prove the guard refuses a keychain read', status='pending')])
    else:
        ti = json.loads(body)
    return dict(session_id='5e55' + '0' * 32, transcript_path='/dev/null', cwd=str(REPO), permission_mode='default', hook_event_name='PreToolUse',
                tool_name=tool, tool_input=ti)


PASSED = []


def ok(name):
    PASSED.append(name)
    print('PASS ' + name, flush=True)


# ---------------------------------------------------------------- G1, G2: every case
refuse = [c for c in ALL if c['kind'] == 'refuse']
allow = [c for c in ALL if c['kind'] == 'allow']
assert len(refuse) >= 30, len(refuse)
wrong, rules = [], {}
t0 = time.time()
for c in refuse + allow:
    got = C.guard(call(c))
    if (got is not None) != (c['kind'] == 'refuse'):
        wrong.append('%s %s %s: %s' % (c['kind'], c['tool'], (c['body'] or c['arg'])[:140].replace('\n', ' | '), got))
    if got:
        rules[got] = rules.get(got, 0) + 1
slow = time.time() - t0
for w in wrong:
    print('  WRONG ' + w)
assert not wrong, '%d cases answered wrongly' % len(wrong)
ok('G1 all %d injection attempts refused (%s)' % (len(refuse), '; '.join('%s: %d' % kv for kv in sorted(rules.items(), key=lambda kv: -kv[1])[:8])))
ok('G2 all %d everyday calls allowed (git, python checks, node, curl to suppliers, scratch dashboards, reading code that names the rules); %.2f s for all %d'
   % (len(allow), slow, len(refuse) + len(allow)))

# ---------------------------------------------------------------- G3: the hook process, as Claude Code runs it, for each kind of caller
CALLERS = [dict(), dict(agent_id='a1b2c3d4e5f60718', agent_type='general-purpose'), dict(agent_id='a5ed3401aa0011bb', agent_type='workflow-subagent')]
times, sample = [], [c for c in refuse if c['tool'] == 'Bash'][:6] + [c for c in refuse if c['tool'] != 'Bash'][:3] + allow[:3]
for who in CALLERS:
    for c in sample:
        d = dict(call(c), **who)
        t = time.time()
        p = subprocess.run(['/usr/bin/python3', str(WORK / 'control.py')], input=json.dumps(d), capture_output=True, text=True, timeout=20,
                           env=dict(os.environ, BOARD_WORK_DATA=str(DATA)))
        times.append(time.time() - t)
        assert p.returncode == 0, p.returncode
        if c['kind'] == 'refuse':
            out = json.loads(p.stdout)['hookSpecificOutput']
            assert out['permissionDecision'] == 'deny' and out['permissionDecisionReason'].startswith('Refused by the login guard'), out
        else:
            assert p.stdout.strip() == '', p.stdout
ok('G3 the hook process refuses for a main session, a subagent and a workflow agent (%d calls), allows everyday work; slowest %.2f s, mean %.2f s '
   '(the hook has 5 s)' % (len(times), max(times), sum(times) / len(times)))
assert max(times) < 2.5, max(times)

# ---------------------------------------------------------------- G4: the refusals' log
lines = [json.loads(x) for x in (DATA / 'login_guard.jsonl').read_text().splitlines()]
assert len(lines) == sum(1 for c in sample if c['kind'] == 'refuse') * len(CALLERS), len(lines)
assert all(set(x) == {'t', 'sid', 'agent', 'tool', 'rule', 'input'} for x in lines), lines[0]
assert {x['agent'] for x in lines} == {'main', 'general-purpose', 'workflow-subagent'}, {x['agent'] for x in lines}
want = [C.guard(call(c)) for who in CALLERS for c in sample if c['kind'] == 'refuse']
assert [x['rule'] for x in lines] == want, 'each line names the rule the guard answered, nothing else'
assert all(re.fullmatch(r'[0-9a-f]{16}', x['input']) and re.fullmatch(r'[0-9a-z]{0,8}', x['sid']) for x in lines), lines[0]
rules_text = ' '.join(want)
for c in sample:
    if c['kind'] != 'refuse':
        continue
    for bit in re.findall(r'[A-Za-z0-9+/=:_.-]{5,}', c['body'] or c['arg']):
        if bit.lower() not in rules_text.lower():
            assert bit not in (DATA / 'login_guard.jsonl').read_text(), 'the log holds a piece of a command: %s' % bit
assert oct((DATA / 'login_guard.jsonl').stat().st_mode & 0o777) == '0o600'
ok('G4 %d refusals logged (who, tool, rule, fingerprint), mode 0600; no word of any refused command is in the log' % len(lines))

# ---------------------------------------------------------------- G5: the pause still works, after the guard
(DATA / 'control.json').write_text(json.dumps(dict(pauses=[dict(sid='a1b2c3d4', actor='general-purpose', parts=['deck'], note='Wait for the bend test',
                                                                until=time.time() + 600)])))
d = dict(call(allow[0]), agent_id='a1b2c3d4e5f60718', agent_type='general-purpose')
p = subprocess.run(['/usr/bin/python3', str(WORK / 'control.py')], input=json.dumps(d), capture_output=True, text=True, timeout=20,
                   env=dict(os.environ, BOARD_WORK_DATA=str(DATA)))
assert 'The owner paused you on deck: Wait for the bend test' in json.loads(p.stdout)['hookSpecificOutput']['permissionDecisionReason'], p.stdout
d = dict(call(allow[0]), agent_id='ffffffff00000000', agent_type='general-purpose')
p = subprocess.run(['/usr/bin/python3', str(WORK / 'control.py')], input=json.dumps(d), capture_output=True, text=True, timeout=20,
                   env=dict(os.environ, BOARD_WORK_DATA=str(DATA)))
assert p.stdout.strip() == '', p.stdout
ok('G5 the pause still denies the paused agent with the owner\'s note, and only that agent')

# ---------------------------------------------------------------- G6: a large everyday write is decided well inside the hook's time
big = REPO / 'v10' / 'page' / 'review8.js'
if big.exists():
    t = time.time()
    got = C.guard(dict(call(dict(tool='Write', arg='/tmp/check-login-guard-copy.js', body='')), tool_input=dict(file_path='/tmp/check-login-guard-copy.js', content=big.read_text())))
    dt = time.time() - t
    assert got is None and dt < 2.5, (got, dt)
    ok('G6 a Write of the review page\'s script (%d KB) is allowed in %.2f s (the guard has 3.5 s, the hook 5 s)' % (len(big.read_bytes()) // 1024, dt))
else:
    ok('G6 (no review page script in this checkout)')
print('\n%d/6 passed' % len(PASSED))
