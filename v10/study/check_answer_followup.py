"""Owner measurement answers continue the design: one follow-up turn per batch (when no reading is left open) once the generator has
worked on the project, none before the first turn and none while a queued turn will read the new values anyway. Run with BOARD_WORK_DATA in a scratch folder."""
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
os.environ.setdefault("BOARD_WORK_DATA", tempfile.mkdtemp(prefix="answer-followup-"))
import projects as P  # noqa: E402
import project_http  # noqa: E402

P.initialize()
with P.database() as db:
    pid = P.create(db, "Answer follow-up")
    P.entry(db, pid, P.uid(), "note", "A shelf bracket for a 22 mm rail.")
    q = P.ask(db, pid, "Rail diameter", "Measure across the rail with calipers.", "diameter")
    db.commit()
    P.answer(db, pid, dict(id=q, revision=0, value=22.2, unit="mm")); db.commit()
    assert not project_http.continue_after_answer(db, pid, dict(id=q)), "no generator turn yet: nothing to continue"
    db.execute("INSERT INTO project_message(project,text,nonce,provider,state,created) VALUES(?,?,?,?,?,?)",
               (pid, "Design it", "first-turn-000001", "claude", "done", time.time())); db.commit()
    time.sleep(0.01)
    q2 = P.ask(db, pid, "Rail gap to wall", "Measure from the wall to the rail.", "spacing"); db.commit()
    P.answer(db, pid, dict(id=q, revision=1, value=22.4, unit="mm")); db.commit()
    assert not project_http.continue_after_answer(db, pid, dict(id=q)), "one reading of two: wait for the batch"
    P.answer(db, pid, dict(id=q2, revision=0, value=35, unit="mm")); db.commit()
    assert project_http.continue_after_answer(db, pid, dict(id=q2)), "the last open reading queues one follow-up"
    row = db.execute("SELECT text,state FROM project_message WHERE project=? ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    assert row["state"] == "queued" and "Rail diameter = 22.4 mm" in row["text"] and "Rail gap to wall = 35 mm" in row["text"] and "ASSUMED" in row["text"], dict(row)
    queued_id = db.execute("SELECT id FROM project_message WHERE project=? AND state='queued'", (pid,)).fetchone()[0]
    pinned = db.execute("SELECT version FROM brief_turn WHERE message=?", (queued_id,)).fetchone()[0]
    P.answer(db, pid, dict(id=q2, revision=1, value=36, unit="mm")); db.commit()
    assert not project_http.continue_after_answer(db, pid, dict(id=q2)), "no second turn while one is queued"
    import project_brief
    moved = db.execute("SELECT version FROM brief_turn WHERE message=?", (queued_id,)).fetchone()[0]
    assert moved > pinned and moved == project_brief.snapshot(db, pid)["version"], "the queued turn takes the newest reading"
    sources = project_brief.turn_sources(db, pid, queued_id)
    assert any(s.get("kind") == "measurement" and s.get("value") == 36 for s in sources), sources
    assert db.execute("SELECT count(*) FROM project_message WHERE project=?", (pid,)).fetchone()[0] == 2
print("answer follow-up: one queued turn per batch of answers after the first generator turn")
