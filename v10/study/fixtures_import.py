"""fixtures_import.py <scratch data folder> (13 Dec 2026) — a scratch dashboard's UX fixtures (ui_serve.sh, after its clone of the live data).

The browser checks open fixture projects (ux_cdp.mjs FIXTURES: kart, tray, camera mount, clip, empty; spoken). On 13 Dec three of them left the live
projects and two were archived, so every check on a copy made after that failed on any branch. Their
copy as it was at 21:20 is kept in the live data folder's fixtures/ (local, ignored by git: its database holds only these projects, its folders their
files). This puts a fixture the copy lacks back INTO THE SCRATCH COPY ONLY, and shows each fixture archived or not as it was then. The owner's own
projects are never touched: this runs on the copy ui_serve.sh made, and only moves files inside that copy."""
import sqlite3
import sys
from pathlib import Path

data = Path(sys.argv[1])
store, projects = data / 'fixtures', data / 'projects'
if not (store / 'index.sqlite').is_file() or not (projects / 'index.sqlite').is_file():
    sys.exit(0)
con = sqlite3.connect(projects / 'index.sqlite')
con.execute('ATTACH DATABASE ? AS fx', (str(store / 'index.sqlite'),))
ids = [row[0] for row in con.execute('SELECT id FROM fx.project')]
missing = [i for i in ids if not con.execute('SELECT 1 FROM main.project WHERE id=?', (i,)).fetchone()]
for (table,) in con.execute("SELECT name FROM fx.sqlite_master WHERE type='table'").fetchall():
    theirs = [row[1] for row in con.execute('PRAGMA fx.table_info("%s")' % table)]
    ours = {row[1] for row in con.execute('PRAGMA main.table_info("%s")' % table)}
    key = 'id' if table == 'project' else 'project' if 'project' in theirs else None
    if not ours or not key:
        continue
    cols = ','.join('"%s"' % c for c in theirs if c in ours)
    for i in missing:          # (the project row first: the others name it)
        con.execute('INSERT OR IGNORE INTO main."%s" (%s) SELECT %s FROM fx."%s" WHERE "%s"=?' % (table, cols, cols, table, key), (i,))
for i, archived in con.execute('SELECT id, archived FROM fx.project').fetchall():
    con.execute('UPDATE main.project SET archived=? WHERE id=?', (archived, i))
con.commit()
con.close()
moved = 0
for sub in ('workspaces', 'guides', 'chats', 'reviews', 'supplier-document-checks', 'media'):
    for src in sorted((store / sub).glob('*')) if (store / sub).is_dir() else ():
        dst = projects / sub / src.name
        if not dst.exists():          # (a rename inside the copy: the clone already holds these files)
            dst.parent.mkdir(parents=True, exist_ok=True)
            src.rename(dst)
            moved += 1
print('UX fixtures: %d project(s) put back, %d as they were at 21:20 on 13 Dec, %d folder(s) or file(s)' % (len(missing), len(ids), moved))
