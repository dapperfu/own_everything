"""Drawing notes keep shop instructions and omit project-only media citations."""
from pathlib import Path
import sqlite3
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
import cad_history
from drawing_notes import public_notes

with sqlite3.connect(':memory:') as db:
    db.execute('CREATE TABLE entry(id TEXT, project TEXT, kind TEXT, content TEXT)')
    db.execute("INSERT INTO entry VALUES('1234567890abcdef0123','sample','media','bench clip.mp4')")
    notes=['Bench Clip.mp4 (1234567890abcdef0123), seconds. 0–5.46: 42 mm width. 5.46–7.80: Deburr edges.',
           'Hold at 80 °C for 12–14 seconds.', 'Cut 3 mm sheet. See bench clip.mp4.',
           'https://example.test/p/sample/media/1234567890abcdef0123?token=private']
    result=public_notes(db,'sample',notes)
    assert result==['42 mm width. Deburr edges.', 'Hold at 80 °C for 12–14 seconds.', 'Cut 3 mm sheet.'],result
    cad_history.validate_manufacturing(dict(notes=['Cut at 42 mm.'],provenance=['Input media, 0:05.']))
    try:cad_history.validate_manufacturing(dict(provenance='not a list'))
    except ValueError:pass
    else:raise AssertionError('Expected validated source entries.')
print('PASS public engineering notes and private project sources.')
