"""Version the owner's inputs separately from CAD, solver output and assistant replies."""
import hashlib
import json
import os
import re
import sqlite3
import time

import projects as P
from project_measurements import display as display_measurement

SCHEMA = '''
CREATE TABLE IF NOT EXISTS brief_prompt(message INTEGER PRIMARY KEY REFERENCES project_message(id), text TEXT NOT NULL, attachments TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS brief_input(id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id), kind TEXT NOT NULL,
 source TEXT NOT NULL, content TEXT NOT NULL, created REAL NOT NULL, UNIQUE(project,source));
CREATE TABLE IF NOT EXISTS brief_version(project TEXT NOT NULL REFERENCES project(id), version INTEGER NOT NULL, digest TEXT NOT NULL,
 sources TEXT NOT NULL, created REAL NOT NULL, synthesis TEXT, provider TEXT, error TEXT, attempted REAL,
 PRIMARY KEY(project,version),UNIQUE(project,digest));
CREATE TABLE IF NOT EXISTS brief_console_turn(source TEXT PRIMARY KEY,project TEXT NOT NULL,version INTEGER NOT NULL,basis TEXT,
 FOREIGN KEY(project,version) REFERENCES brief_version(project,version));
CREATE TABLE IF NOT EXISTS brief_turn(message INTEGER PRIMARY KEY REFERENCES project_message(id), project TEXT NOT NULL, version INTEGER NOT NULL,
 basis TEXT, FOREIGN KEY(project,version) REFERENCES brief_version(project,version));
'''


def encoded(data):
    return json.dumps(data,ensure_ascii=False,separators=(',',':'),sort_keys=True)


def legacy_text(text, media):
    # Strip only the transport trailer emitted by message_assets for an actual project attachment.
    match=re.search(r'\n\nAttachment \[([a-f0-9]{20})\] [^\n]*\nOriginal file: [^\n]+',text)
    if not match or match[1] not in media:
        return text,[]
    ids=re.findall(r'(?:^|\n)Attachment \[([a-f0-9]{20})\] [^\n]*\nOriginal file:',text[match.start()+2:])
    return text[:match.start()],[eid for eid in ids if eid in media]


SNAP_NAME=re.compile(r'snap_[a-zA-Z0-9_-]+\.png')


def console_snapshot(row):
    """a board picture that came only with a console message (the legacy capture linked its snapshot as a media entry)"""
    return (row['project']==P.BOARD and row['kind']=='media' and bool(SNAP_NAME.fullmatch(row['content'] or ''))
            and row['id']==hashlib.sha256(('board snapshot '+row['content']).encode()).hexdigest()[:20])


def sources(db,pid):
    """the owner's inputs of one project, oldest first. (12 Dec, D8) a console message is no input, so a brief traces back to the owner's own
    messages; console messages captured before stay in the database (brief_input 'console:...' and their snapshots) and are left out here"""
    rows=[]
    media=set()
    for r in db.execute('SELECT * FROM entry WHERE project=? ORDER BY created,rowid',(pid,)):
        if console_snapshot(r) or r['kind']=='frame':continue          # (14 Dec: a question's frame of a video is the agent's, not an input)
        item=dict(key='entry:'+r['id'],kind=r['kind'],text=r['content'],created=r['created'])
        if r['kind']=='media':
            media.add(r['id'])
        if r['kind'] in ('media','file'):          # (13 Dec: an attachment that is not a picture or a video is an input too, under its own name)
            item.update(id=r['id'],mime=r['mime'],size=r['size'])
        if r['id']=='board-brief':item['kind']='import'
        rows.append(item)
    # (13 Dec) the first turn New project queues with Send (nonce 'start-<project>', new-project.js) is the platform's words, not the owner's: the
    # agent reads it in the conversation, the brief keeps only what the owner sent (and its preparation, started with Send, is the one the turn waits for)
    for r in db.execute('''SELECT m.id,m.created,m.text AS saved,p.text,p.attachments FROM project_message m
        LEFT JOIN brief_prompt p ON p.message=m.id WHERE m.project=? AND coalesce(m.nonce,'') NOT LIKE 'start-%' ORDER BY m.id''',(pid,)):
        text,attached=(r['text'],json.loads(r['attachments'])) if r['text'] is not None else legacy_text(r['saved'],media)
        rows.append(dict(key='message:'+str(r['id']),kind='prompt',text=text,attachments=attached,created=r['created']))
    seen=set()
    for r in db.execute("SELECT * FROM brief_input WHERE project=? AND source NOT LIKE 'console:%' ORDER BY id",(pid,)):
        item=json.loads(r['content']);item.update(key=r['source'],kind=r['kind'],created=r['created']);rows.append(item)
        if r['kind']=='measurement':seen.add(item['question'])
    try:          # (12 Dec, D9) a card asked twice took the owner's one answer (project_questions.settle): that copy is no input of its own
        copies={r[0] for r in db.execute('SELECT id FROM ask_same WHERE project=?',(pid,))}
    except sqlite3.OperationalError:
        copies=set()
    for r in db.execute('SELECT * FROM question WHERE project=? AND value IS NOT NULL',(pid,)):
        if r['id'] not in seen and r['id'] not in copies:
            # Older versions recorded question creation but no answer timestamp.
            rows.append(dict(key=f"measurement:{r['id']}:{r['revision']}",kind='measurement',question=r['id'],
                             text=f"{r['title']}: {r['value']:g} {r['answer_unit']}",created=None))
    return sorted(rows,key=lambda item:(item['created'] is None,item['created'] or 0,item['key']))


def remember(db,pid,kind,key,item,created=None):
    db.execute('INSERT OR IGNORE INTO brief_input(project,kind,source,content,created) VALUES(?,?,?,?,?)',
               (pid,kind,key,encoded(item),time.time() if created is None else created))


def capture_console(db,event):
    """(12 Dec, D8) a message typed in the board's console is no brief input:
    nothing is recorded. -> the console turn's key ('console:<conversation>:<seq>'), which console.py keeps beside the brief version that
    turn used (brief_console_turn), or None for an event that is not the owner's message"""
    seq=event.get('seq');text=event.get('x');created=event.get('t')
    if event.get('k')!='user' or type(seq) is not int or not isinstance(text,str) or not isinstance(created,(int,float)):return None
    return 'console:'+str(event.get('c',0))+':'+str(seq)


# (12 Dec, D8) where a brief and the requirements live:
# the dashboard's records (the projects database with every brief, answer and measurement, the project workspaces) and the owner's own
# requirement documents. The console agent edits none of them by itself: console.py asks the owner first (the ALLOW card in the page).
REQUIREMENT_DOCS=('docs/RULES.md','docs/STATUS.md','docs/NEXT.md','AGENTS.md')


def requirement_store(path,cwd=None):
    """why an edit of this file (relative to cwd, else the repository) changes a brief or the requirements (then the owner confirms it
    first), or None"""
    if not isinstance(path,str) or not path.strip():return None
    import common as W
    target,data=os.path.realpath(os.path.join(cwd or W.REPO,os.path.expanduser(path.strip()))),os.path.realpath(W.DATA)
    if target==data or target.startswith(data+os.sep):          # (the card names the file: data/projects holds the briefs, answers and measurements)
        rel=os.path.relpath(target,data)
        return "the dashboard's records: data/"+('' if rel=='.' else rel)+(' (the briefs, answers and measurements)' if rel.split(os.sep)[0]=='projects' else '')
    for doc in REQUIREMENT_DOCS:
        if target==os.path.realpath(os.path.join(W.REPO,doc)):return "the owner's requirements ("+doc+')'
    return None


def snapshot(db,pid):
    if not db.in_transaction:
        db.execute('BEGIN')
        saved=sources(db,pid)
        if not saved:return None
        digest=hashlib.sha256(encoded(saved).encode()).hexdigest()
        found=db.execute('SELECT * FROM brief_version WHERE project=? AND digest=?',(pid,digest)).fetchone()
        if found:return found
        # Upgrade only on an actual owner change. Read again inside the writer transaction.
        db.rollback();db.execute('BEGIN IMMEDIATE')
    items=sources(db,pid)
    if not items:return None
    payload=encoded(items);digest=hashlib.sha256(payload.encode()).hexdigest()
    db.execute('''INSERT OR IGNORE INTO brief_version(project,version,digest,sources,created)
        SELECT ?,COALESCE(MAX(version),0)+1,?,?,? FROM brief_version WHERE project=?''',(pid,digest,payload,time.time(),pid))
    return db.execute('SELECT * FROM brief_version WHERE project=? AND digest=?',(pid,digest)).fetchone()


def pin(db,pid,mid):
    row=snapshot(db,pid)
    db.execute('INSERT INTO brief_turn(message,project,version) VALUES(?,?,?)',(mid,pid,row['version']))
    return row['version']


def turn_version(db,pid,mid):
    row=db.execute('SELECT version FROM brief_turn WHERE project=? AND message=?',(pid,mid)).fetchone()
    if row:return row[0]
    # A worker queued before this feature cannot recover a contemporaneous snapshot.
    # Bind its actual execution to the available owner inputs, and never reconstruct past use.
    return pin(db,pid,mid)


def turn_sources(db,pid,mid):
    row=db.execute('''SELECT v.sources FROM brief_turn t JOIN brief_version v
        ON v.project=t.project AND v.version=t.version WHERE t.project=? AND t.message=?''',(pid,mid)).fetchone()
    return json.loads(row[0]) if row else None


def current_readings(sources,db=None,pid=None):
    """Keep actual owner readings available even if the AI words the requirement differently."""
    newest={}
    for s in sources:
        if s['kind']!='measurement':continue
        number=int(s['key'].rsplit(':',1)[-1])
        if s['question'] in newest and newest[s['question']][0]>=number:continue
        title,separator,reading=s['text'].rpartition(': ')
        item=dict(source=s['key'],title=s.get('title',title if separator else s['text']),
                  reading=reading if separator else s['text'])
        if db is not None and 'value' not in s:
            # Early sources stored display precision only. Use the actual numeric answer only
            # when its question and answer revision match, never a later correction.
            saved=db.execute('SELECT content FROM brief_input WHERE project=? AND source=?',(pid,s['key'])).fetchone()
            original=json.loads(saved[0]) if saved else {}
            if 'value' in original:s=dict(s,**original)
            else:
                q=db.execute('SELECT title,value,answer_unit,photo,points FROM question WHERE project=? AND id=? AND revision=?',
                             (pid,s['question'],number)).fetchone()
                if q and q['value'] is not None:s=dict(s,title=q['title'],value=q['value'],unit=q['answer_unit'],
                                                        photo=q['photo'],points=json.loads(q['points']) if q['points'] else None)
        if 'value' in s:
            item['reading']=display_measurement(s['value'],s['unit'])
        for key in ('value','unit','photo','points'):
            if s.get(key) is not None:item[key]=s[key]
        newest[s['question']]=(number,item)
    return [v for _,v in newest.values()]


def record_for_agent(row,db=None):
    items=json.loads(row['sources'])
    return dict(version=row['version'],sourceDigest=row['digest'],requirements=json.loads(row['synthesis']) if row['synthesis'] else None,
                inputs=items,readings=current_readings(items,db,row['project']))


def view(db,pid,requested=None):
    row=snapshot(db,pid)
    if row is None:return dict(current=0,version=0,sources=[],versions=[],uses=[],state='empty')
    current=row['version']
    if requested is not None:
        row=db.execute('SELECT * FROM brief_version WHERE project=? AND version=?',(pid,requested)).fetchone()
        if not row:raise LookupError('Brief version unavailable in this project.')
    record=record_for_agent(row,db);record['sources']=record.pop('inputs')
    versions=[dict(r) for r in db.execute('SELECT version,created FROM brief_version WHERE project=? ORDER BY version DESC',(pid,))]
    uses=[dict(r) for r in db.execute('''SELECT t.version,t.message,t.basis,m.state,m.provider FROM brief_turn t JOIN project_message m ON m.id=t.message
        WHERE t.project=? AND t.version=? AND t.basis IS NOT NULL ORDER BY m.id DESC LIMIT 20''',(pid,row['version']))]
    if pid==P.BOARD:
        uses.extend(dict(v) for v in db.execute("SELECT version,source AS message,basis,'sent' AS state,'claude' AS provider FROM brief_console_turn WHERE project=? AND version=? AND basis IS NOT NULL ORDER BY version DESC LIMIT 20",(pid,row['version'])))
        uses.sort(key=lambda v:v['version'],reverse=True)
    active=db.execute('''SELECT t.version,m.id AS message,t.basis,m.state,m.provider FROM project_message m LEFT JOIN brief_turn t ON m.id=t.message AND m.project=t.project
        WHERE m.project=? AND m.state='pending' ORDER BY m.id LIMIT 1''',(pid,)).fetchone()
    record.update(current=current,versions=versions,uses=uses,active=dict(active) if active else None,provider=row['provider'],error=row['error'],
                  state=state(row))
    return record


PREPARING=660          # (s) a preparation started (brief_editor.start or prepare) is taken as running this long: its agent's time limit and its start


def state(row):
    """ready (the AI brief is there), unavailable (it failed), preparing (13 Dec: a preparation was started and has not ended: the project's
    page says so until it is ready), else pending (none started yet: the brief pop-up starts one)"""
    if row['synthesis']:return 'ready'
    if row['error']:return 'unavailable'
    return 'preparing' if row['attempted'] and time.time()-row['attempted']<PREPARING else 'pending'
