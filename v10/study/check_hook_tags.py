"""Regression: an agent job's part tags come from its prompt's TAGS line only, and never from plain words.

A prompt with "TAGS: kind=agent ws=design" once got parts=['button'] because the word "button" is also a CAD part id, which put a false ring on
that part in the viewer. Run with BOARD_WORK_DATA pointing at a scratch folder (check_builder.py does)."""
import json
import os
from pathlib import Path
import sys
import tempfile

WORK = Path(__file__).resolve().parents[1] / "work"
sys.path.insert(0, str(WORK))
import local_settings as LS          # (12 Dec: the hook names the owner from the local settings: the same here)
scratch = tempfile.mkdtemp(prefix="hook-tags-")
os.environ.setdefault("BOARD_WORK_DATA", scratch)
os.environ["BOARD_JOB_DIRECTORY"] = os.path.join(scratch, "jobs")
os.environ.setdefault("BOARD_WORK_EVENTS", os.path.join(scratch, "events.jsonl"))
import common as W  # noqa: E402
import hook  # noqa: E402

IDS = {"button", "deck", "hinge", "qz_deck_l", "qz_7", "qz_rail_r2", "fork"}

# A TAGS line is the whole truth: no parts named means no parts, whatever words the prompt uses.
tags = hook.prompt_tags("TAGS: kind=agent ws=design\nCheck every button, deck and hinge in the panel; also qz_deck_l.", IDS)
assert "parts" not in tags, tags
assert tags["workspace"] == "design", tags
tags = hook.prompt_tags("Fix the viewer.\nTAGS: parts=hinge,qz_deck_l ws=analysis\nThe button and qz_7 are fine.", IDS)
assert tags["parts"] == ["hinge", "qz_deck_l"], tags

# Without a TAGS line: only id-looking tokens that exist in the part map.
tags = hook.prompt_tags("Open every button and the deck, check the fork. Then look at qz_deck_l, qz_7 and widget_9.", IDS)
assert tags.get("parts") == ["qz_deck_l", "qz_7"], tags
tags = hook.prompt_tags("Recheck `hinge` and \"fork\" after qz_rail_r2 moves; don't touch the button.", IDS)
assert sorted(tags.get("parts")) == ["fork", "hinge", "qz_rail_r2"], tags
assert hook.prompt_tags("Click the button, then the deck.", IDS) == {}, "plain words must never become part tags"

# End to end through the hook's Agent PreToolUse handler, with this part map.
W.part_map = lambda force=False: {"v10/model/cad8.py": sorted(IDS)}
for prompt, expected in (("TAGS: kind=agent ws=design\nOpen every button.", None), ("Open every button and fix qz_deck_l.", ["qz_deck_l"])):
    tool_use = "toolu_" + os.urandom(6).hex()
    payload = json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": tool_use, "session_id": "s" * 36,
                          "tool_input": {"description": "QA", "prompt": prompt}})
    hook.agent_job("PreToolUse", payload, payload, payload)
    job = W.job_load("agent_" + tool_use)
    assert job, "the agent job was not registered"
    assert job["tags"].get("parts") == expected, (prompt, job["tags"])
# An edit to a non-CAD file: only id-looking quoted tokens are its parts.
import tempfile as _t
folder = _t.mkdtemp()
partmap = os.path.join(folder, "cad_parts.json")
json.dump({"v10/model/cad8.py": sorted(IDS)}, open(partmap, "w"))
hook.PARTMAP = partmap
source = os.path.join(folder, "check_x.py")
new_text = 'members = ["pin", "button", "qz_deck_l"]\n'
open(source, "w").write(new_text)
found = hook.parts_of("Write", {"file_path": source, "content": new_text}, source, "v10/study/check_x.py")
assert found == ["qz_deck_l"], found

# (10 Dec) A Workflow run registers as an agent job (its TAGS line opens a prompt string in the script), and the dashboard's sweep follows
# its journal: n of N agents returned, done only when all returned and the journal has been quiet.
import time  # noqa: E402
run = "wf_" + os.urandom(4).hex() + "-qa1"
wdir = os.path.join(scratch, "workflows", run)
os.makedirs(wdir)
script = ("export const meta = {\n  name: 'qa-flow',\n  description: \"QA of the owner's order (design x)\",\n}\n"
          "const CONTEXT = `TAGS: kind=review ws=bom parts=qz_7\n\nRead the deck.`\n")
payload = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Workflow", "tool_use_id": "toolu_" + os.urandom(6).hex(), "session_id": "s" * 36,
                      "tool_input": {"script": script},
                      "tool_response": "Workflow launched in background. Task ID: t123\nTranscript dir: %s\nRun ID: %s\n" % (wdir, run)})
hook.workflow_job(payload, payload, payload)
jid = "workflow_" + run[3:]
job = W.job_load(jid)
assert job and job["title"] == "Workflow: QA of the owner's order (design x)", job
# (a job made in an agent's worktree also carries that worktree's name, common.WT: so does this check when it runs in one)
assert job["tags"] == {"kind": "review", "workspace": "bom", "parts": ["qz_7"], **({"worktree": W.WT} if W.WT else {})}, job["tags"]
assert job["workflow_dir"] == wdir and job["workflow_task"] == "t123" and job["state"] == "running", job
journal = os.path.join(wdir, "journal.jsonl")
def write(*records):
    with open(journal, "a") as f:
        f.write("".join(json.dumps(r) + "\n" for r in records))
write({"type": "launched"}, {"type": "started", "agentId": "a1", "label": "review:x"}, {"type": "started", "agentId": "a2", "label": "review:y"})
import serve  # noqa: E402
serve.workflow_follow(W.job_load(jid))
job = W.job_load(jid)
# (10 Dec) the run keeps n of N but never says it to the owner: each agent it started has its own job (its own task), titled by its label
assert job["state"] == "running" and job["progress"] == {"n": 0, "N": 2} and "agents returned" not in job["step"], job
assert [W.job_load("wfa_a1")["title"], W.job_load("wfa_a2")["title"]] == ["review:x", "review:y"] and W.job_load("wfa_a1")["parent"] == jid
write({"type": "result", "agentId": "a1"}, {"type": "result", "agentId": "a2"})
serve.workflow_follow(W.job_load(jid))
assert W.job_load(jid)["state"] == "running", "ended inside the quiet window (a pipeline's next agent may still start)"
assert W.job_load("wfa_a1")["state"] == "done", "an agent whose result is in has ended"
old = time.time() - 600
os.utime(journal, (old, old))
serve.workflow_follow(W.job_load(jid))
job = W.job_load(jid)
assert job["state"] == "done" and job["result"] == "all 2 agents returned" and job["progress"] == {"n": 2, "N": 2}, job

# The same from a structured tool response (ids as JSON keys, no folder named): the folder comes from the session's transcript path; a workflow's
# own agent never claims the run's job (its parts are added to it) and its SubagentStop never ends it (09:40 10 Dec: it did both).
run2 = "wf_" + os.urandom(4).hex() + "-qa2"
session = "s" * 36
tpath = os.path.join(scratch, "proj", session + ".jsonl")
wdir2 = os.path.join(scratch, "proj", session, "subagents", "workflows", run2)
os.makedirs(wdir2)
payload = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Workflow", "tool_use_id": "toolu_" + os.urandom(6).hex(), "session_id": session,
                      "transcript_path": tpath, "tool_input": {"script": script}, "tool_response": {"taskId": "t456", "runId": run2, "status": "launched"}})
hook.workflow_job(payload, payload, payload)
jid2 = "workflow_" + run2[3:]
job = W.job_load(jid2)
assert job and job["workflow_dir"] == wdir2 and job["workflow_task"] == "t456", job
open(os.path.join(wdir2, "agent-a77777777777777.meta.json"), "w").write(json.dumps({"description": "stress campaign", "worktreePath": "/x/wt/wf_qa-1"}))
open(os.path.join(wdir2, "agent-a77777777777777.jsonl"), "w").write(json.dumps({"type": "user", "message": {"content": "Go.\n  TAGS: kind=fea ws=analysis parts=qz_7\nThen."}}) + "\n")
step = json.dumps({"session_id": session, "agent_id": "a77777777777777"})
hook.agent_step("a77777777777777", step, {"text": "Edit qz_7", "parts": ["qz_7", "qz_deck_l"]})
job = W.job_load(jid2)
# (10 Dec) a workflow's agent gets ITS OWN job (its own TAGS line and label): the run's job never takes its parts, steps or stop
assert not job.get("agent") and "qz_deck_l" not in job["tags"].get("parts", []) and job["state"] == "running", job
own = W.job_load("wfa_a77777777777777")
assert own["agent"] == "a77777777777777" and own["title"] == "stress campaign" and own["parent"] == jid2, own
assert own["tags"]["workspace"] == "analysis" and own["tags"]["kind"] == "fea" and own["tags"]["worktree"] == "wf_qa-1" and set(own["tags"]["parts"]) == {"qz_7", "qz_deck_l"}, own["tags"]
hook.agent_stop(json.dumps({"hook_event_name": "SubagentStop", "session_id": session, "agent_id": "a77777777777777"}))
assert W.job_load(jid2)["state"] == "running", "a workflow agent's stop ended the run's job"
assert W.job_load("wfa_a77777777777777")["state"] == "done", "the agent's own job ends with its stop"

# (10 Dec) A long description (over 200 characters) is still the title, cut at a word for the dashboard.
run3 = "wf_" + os.urandom(4).hex() + "-qa3"
long_desc = "Builder UX pass A, round 2: fix the regressions the re-verification proved (folded panel, expand button, transparent hover, rows moving under the pointer, label mismatch, vacuous tests, flaky checks), then two independent browser verifiers"
payload = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "Workflow", "tool_use_id": "toolu_" + os.urandom(6).hex(), "session_id": "s" * 36,
                      "tool_input": {"script": "export const meta = {\n  name: 'ux-fix',\n  description: '%s',\n}\n" % long_desc},
                      "tool_response": "Workflow launched in background. Task ID: t789\nTranscript dir: %s\nRun ID: %s\n" % (os.path.join(scratch, "workflows", run3), run3)})
hook.workflow_job(payload, payload, payload)
title = W.job_load("workflow_" + run3[3:])["title"]
assert title.startswith("Workflow: Builder UX pass A, round 2") and title.endswith(" …") and len(title) <= 120, title

# (10 Dec) A SendMessage that resumes a background agent registers that agent again, tagged from its message's TAGS line.
tid = "toolu_" + os.urandom(6).hex()
payload = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "SendMessage", "tool_use_id": tid, "session_id": "s" * 36,
                      "tool_input": {"to": "a1234567890abcdef", "message": "Follow-up: fix qz_deck_l.\n\nTAGS: kind=cad ws=design parts=qz_deck_l\n"},
                      "tool_response": {"success": True, "message": "Resuming agent a1234567", "resumedAgentId": "a1234567890abcdef"}})
hook.resume_job(payload, payload, payload)
job = W.job_load("agent_" + tid)
assert job and job["agent"] == "a1234567890abcdef" and job["title"] == "Follow-up: fix qz_deck_l." and job["tags"].get("parts") == ["qz_deck_l"], job
# a second message to the same agent while its job is open runs that job again: one job per agent, never two
W.job_update("agent_" + tid, state="waiting")
again = json.dumps({"hook_event_name": "PostToolUse", "tool_name": "SendMessage", "tool_use_id": "toolu_" + os.urandom(6).hex(), "session_id": "s" * 36,
                    "tool_input": {"to": "a1234567890abcdef", "message": "Also report by message.\nTAGS: kind=cad parts=qz_7"},
                    "tool_response": {"success": True, "resumedAgentId": "a1234567890abcdef"}})
hook.resume_job(again, again, again)
mine = [j for j in W.job_list() if j.get("agent") == "a1234567890abcdef" and j.get("state") in ("running", "waiting")]
assert len(mine) == 1 and mine[0]["state"] == "running" and mine[0]["step"].startswith("resumed: Also report") and "qz_7" in mine[0]["tags"]["parts"], mine
# (10 Dec) The stress server's hours come from the campaigns' wait logs: a line appended later with an earlier time ('10:24' then '04:13') is a note,
# not midnight (the old walk counted 22.9 h on 8 Dec that never ran); only a drop of more than 12 h is midnight. The price follows the instance type.
import datetime  # noqa: E402
end = datetime.datetime(2026, 12, 9, 10, 30)
first, last = serve.wait_span(["01:09", "04:02", "10:24", "04:13", "10:25"], end)
assert (first.day, first.hour, first.minute, last.day, last.hour, last.minute) == (9, 1, 9, 9, 10, 25), (first, last)
first, last = serve.wait_span(["23:40", "23:55", "00:10", "02:00"], datetime.datetime(2026, 12, 9, 2, 5))
assert (first.day, first.hour, last.day, last.hour) == (8, 23, 9, 2), (first, last)
assert serve.wait_span([], end) is None
# (12 Dec) serve.RATE, the fixed AWS price table, is gone: a server's cost per hour is now the owner's own
# setting in Compute (compute.py, check_compute.py covers it)
# ---------------- (10 Dec) TASKS: what the owner sees. Their sources, the platform's standard, pictures, PAUSE and MESSAGE ----------------
import contextlib  # noqa: E402
import io  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
import log  # noqa: E402
for f in os.listdir(W.JOBS_DIR):          # (a clean registry for what follows)
    if f.endswith(".json"): os.remove(os.path.join(W.JOBS_DIR, f))
def run_log(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()): rc = log.main(list(argv))          # (stderr: 'not in the page's model yet', these ids are made up)
    return rc, out.getvalue()
def refused(*argv):
    try: run_log(*argv)
    except ValueError as e: return str(e)
    raise AssertionError("not refused: %s" % (argv,))
ENV = dict(os.environ, BOARD_WORK_DATA=W.DATA, BOARD_WORK_EVENTS=W.EVENTS, BOARD_JOB_DIRECTORY=W.JOBS_DIR)
def hook_run(payload):          # the hook as Claude Code runs it: a process with the event on stdin
    return subprocess.run([sys.executable, str(WORK / "hook.py")], input=json.dumps(payload), capture_output=True, text=True, env=ENV, timeout=60).stdout

# THE STANDARD: the tools refuse a task that breaks it, saying exactly what to add
assert "plain words" in refused("task", "start", "Fix qz_deck_l now", "--ws", "design", "--now", "editing")
assert "at most 6 plain words" in refused("task", "start", "one two three four five six seven", "--ws", "design", "--now", "x")
assert "add --ws" in refused("task", "start", "Check the bolts", "--now", "reading")
assert "add --now" in refused("task", "start", "Check the bolts", "--ws", "design")
assert "at most 80" in refused("task", "start", "Check the bolts", "--ws", "design", "--now", "x" * 81)
assert "plain words" in refused("task", "start", "1 of 3 agents returned", "--ws", "design", "--now", "x")
assert "--progress" in refused("task", "start", "Check the bolts", "--ws", "design", "--now", "x", "--progress", "3")
# declared tasks: ONE agent with TWO tasks, bound to it by the hook (from what log.py printed, and from the id in 'task update <id>')
rc, said = run_log("task", "start", "Stress test the front half", "--ws", "analysis", "--parts", "qz_7,qz_deck_l", "--now", "LC3 of 22 solving", "--progress", "0.1")
ta = said.split()[1]; assert rc == 0 and ta.startswith("t_") and said.startswith("task " + ta + " · Stress test the front half · analysis"), said
rc, said = run_log("task", "start", "Check the deck brackets", "--ws", "design", "--parts", "qz_rail_r2", "--now", "reading the datasheet")
tb = said.split()[1]
agent_job = W.job_create("Front work", kind="agent", tags="ws=design", owner_pid=None, id="agent_qa_front", agent="a5555555555555555")
for cmd, out in (('python3 v10/work/log.py task start "Stress test the front half" --ws analysis --parts qz_7,qz_deck_l --now "LC3 of 22 solving"', "task %s · Stress test the front half" % ta),
                 ("python3 v10/work/log.py task update %s --now 'reading'" % tb, "")):
    hook_run({"hook_event_name": "PostToolUse", "tool_name": "Bash", "session_id": "s" * 36, "agent_id": "a5555555555555555", "agent_type": "general-purpose",
              "tool_input": {"command": cmd, "description": "Open a task"}, "tool_response": {"stdout": out, "stderr": ""}})
for t in (ta, tb):
    task = W.task_load(t); assert [b["sid"] for b in task["by"]] == ["a5555555"] and task["jobs"] == ["agent_qa_front"], task
# two declared tasks on ONE part, by two agents
rc, said = run_log("task", "start", "Seal the battery box", "--ws", "design", "--parts", "qz_7", "--now", "fitting the gasket"); tc = said.split()[1]
rc, said = run_log("task", "start", "Move the fuse holder", "--ws", "design", "--parts", "qz_7", "--now", "clearing the lid"); td = said.split()[1]
W.task_bind(tc, dict(sid="b6666666", actor="general-purpose")); W.task_bind(td, dict(sid="c7777777", actor="general-purpose"))
hook_run({"hook_event_name": "PostToolUse", "tool_name": "Bash", "session_id": "s" * 36, "agent_id": "a5555555555555555", "tool_input": {"command": "python3 v10/work/log.py task list"},
          "tool_response": {"stdout": "task %s · Seal the battery box\ntask %s · Move the fuse holder" % (tc, td)}})
assert [b["sid"] for b in W.task_load(tc)["by"]] == ["b6666666"], "log.py task list names tasks: it binds none"
# log.py focus maps onto a task (one per actor); no ids ends it
run_log("focus", "qz_rail_r2", "--what", "moving the rail 2 mm up", "--actor", "box agent")
f = W.task_load("focus_box_agent"); assert (f["title"], f["ws"], f["parts"], f["state"]) == ("Moving the rail 2 mm up", "design", ["qz_rail_r2"], "working"), f
run_log("focus", "--actor", "box agent"); assert W.task_load("focus_box_agent")["state"] == "done"
# fallback tasks from jobs: a workflow's agents each from their own TAGS line and label (never the run's line); a stress campaign's waiter and run with its
# agent are ONE task with case progress; builder work has no tab; one agent's declared tasks leave its job no fallback
wdir3 = os.path.join(scratch, "workflows", "wf_qa-3"); os.makedirs(wdir3)
open(os.path.join(wdir3, "journal.jsonl"), "w").write("".join(json.dumps(r) + "\n" for r in ({"type": "launched"}, {"type": "started", "agentId": "a8888888888888888", "label": "stress campaign"},
                                                                                         {"type": "started", "agentId": "a9999999999999999", "label": "cost pass"})))
for a, tags, wt in (("a8888888888888888", "kind=fea ws=analysis parts=qz_7", "wf_qa-3-1"), ("a9999999999999999", "kind=order ws=bom", "wf_qa-3-2")):
    open(os.path.join(wdir3, "agent-%s.meta.json" % a), "w").write(json.dumps({"description": "x", "worktreePath": "/x/" + wt}))
    open(os.path.join(wdir3, "agent-%s.jsonl" % a), "w").write(json.dumps({"type": "user", "message": {"content": "Relayed.\\n"}}) + "\n" + json.dumps({"type": "user", "message": {"content": "Work.\\n  TAGS: " + tags + "\\nGo."}}) + "\n")
W.job_create("Workflow: V9 finish (1 of 3 agents returned; newest: cost pass)", kind="agent", tags="kind=review ws=analysis", owner_pid=None, id="workflow_qa-3", workflow_run="wf_qa-3", workflow_dir=wdir3)
serve.workflow_follow(W.job_load("workflow_qa-3"))
waiter = W.job_create("Stress campaign 10 Dec: front half, 22 cases on design 13c84d61 (waiter qa3)", kind="stress", owner_pid=None, id="stress_qa3_campaign",
                      tags=dict(half=["front"], base="qa3", parts=["qz_7"], worktree="wf_qa-3-1", workspace="analysis"))
W.job_create("Stress run qa3", kind="stress", owner_pid=None, id="stress_qa3", parent=waiter["id"], tags=dict(half=["front"], parts=["qz_7"], workspace="analysis"), progress=dict(n=5, N=22),
             step="front 6 running", cases={"front:0": {"state": "done", "result": "pass", "margin": 1.4, "case": "LC1"}, "front:5": {"state": "running", "case": "LC6"}})
W.job_create("Build: tasks lane", kind="agent", tags="kind=builder", owner_pid=None, id="agent_qa_builder", agent="abbbbbbbbbbbbbbbb", step="Bash: Seed the scratch dashboard")
V = {t["id"]: t for t in W.task_view(W.job_list(since=time.time() - 3600), W.task_list(since=time.time() - 3600))}
assert {ta, tb, tc, td} <= set(V) and "job.agent_qa_front" not in V, sorted(V)
assert not [t for t in V.values() if "workflow_qa-3" in t["jobs"]], "a Workflow's run is never a task"
camp = [t for t in V.values() if "stress_qa3_campaign" in t["jobs"]]
assert len(camp) == 1 and set(camp[0]["jobs"]) == {"wfa_a8888888888888888", "stress_qa3_campaign", "stress_qa3"}, camp
c = camp[0]; assert (c["title"], c["ws"], c["parts"], c["n"], c["N"], c["half"], c["design"], [b["sid"] for b in c["by"]]) == ("Stress test front half", "analysis", ["qz_7"], 5, 22, ["front"], "13c84d61", ["a8888888"]), c
cost = V["job.wfa_a9999999999999999"]; assert (cost["title"], cost["ws"], cost["by"][0]["sid"]) == ("Cost pass", "bom", "a9999999"), cost
b = V["job.agent_qa_builder"]; assert b["builder"] and b["ws"] == "" and not b["parts"] and b["now"] == "Seed the scratch dashboard", b
assert [V[tc]["parts"], V[td]["parts"]] == [["qz_7"], ["qz_7"]], "two tasks on one part stay two"
assert not any(re.search(r"agents returned|Workflow|newest", t["title"] + t["now"]) for t in V.values()), [(t["title"], t["now"]) for t in V.values()]
# the builder's own CAD tools (project_chat.py edit): the agent's short message becomes its job's task title (common.next_task_title), its parts and tab from the call
W.next_task_title("Widen the deck by 2 mm, per the brief: qz_7.py")
cad = W.job_create("Rebuild component", kind="script", tags=dict(workspace="design", parts=["qz_deck_l"]), owner_pid=None, id="script_qa_edit")
assert cad["task_title"] == "Widen the deck by 2 mm", cad.get("task_title")
t = {x["id"]: x for x in W.task_view([cad], [])}["job.script_qa_edit"]          # (alone: in a worktree every test job carries its name, and so an owner)
assert (t["title"], t["ws"], t["parts"]) == ("Widen the deck by 2 mm", "design", ["qz_deck_l"]), t
assert "task_title" not in W.job_create("Check round", kind="check", owner_pid=None, id="check_qa_next"), "a title is used once"
# a picture on a task: log.py pic --task, else the open task on the same parts; the card shows the newest (a feed entry the page can load)
png = os.path.join(scratch, "pics", "case3_stress.png"); os.makedirs(os.path.dirname(png)); open(png, "wb").write(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
run_log("pic", png, "--task", ta, "--parts", "qz_7", "--kind", "stress", "--what", "LC3 von Mises")
png2 = os.path.join(scratch, "pics", "brackets_render.png"); open(png2, "wb").write(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
run_log("pic", png2, "--parts", "qz_rail_r2", "--kind", "render")
assert W.task_load(ta)["pics"][-1]["file"] == os.path.abspath(png) and W.task_load(tb)["pics"][-1]["file"] == os.path.abspath(png2)
feed = [dict(t=time.time(), kind="image", file=png, img=dict(r="scratch", p="pics/case3_stress.png", m=int(time.time()), b=72), meta=W.pic_meta(png))]
V = {t["id"]: t for t in W.task_view(W.job_list(since=time.time() - 3600), W.task_list(since=time.time() - 3600), images=feed)}
assert V[ta]["pic"]["img"]["p"] == "pics/case3_stress.png" and V[ta]["pic"]["meta"]["kind"] == "stress", V[ta]["pic"]
# PAUSE: a task's pause pauses the agents serving it (control.py denies their tool calls) and shows on the task; RESUME lifts it
W.control(dict(action="pause", task=ta, targets=V[ta]["by"], label=V[ta]["title"], parts=V[ta]["parts"], minutes=30))
deny = subprocess.run([sys.executable, str(WORK / "control.py")], input=json.dumps({"agent_id": "a5555555555555555", "session_id": "s" * 36, "tool_name": "Bash", "tool_input": {}}),
                      capture_output=True, text=True, env=ENV, timeout=30).stdout
assert '"deny"' in deny and "Stress test the front half" in deny, deny
P = W.read_control()["pauses"]; V = {t["id"]: t for t in W.task_view(W.job_list(since=time.time() - 3600), W.task_list(since=time.time() - 3600), P)}
assert V[ta]["paused"]["task"] == ta and V[tb].get("paused"), "a paused agent: each of its tasks shows paused"
W.control(dict(action="resume", task=ta)); assert not W.read_control()["pauses"]
# MESSAGE: the chip's hidden context goes with the owner's words to the MAIN session (the coordinator), through the inbox and this hook, once
main = "m" + "1" * 35
W.message(dict(to=dict(sid=main[:8], actor="claude", main=True, label="Coordinator"), text="Do this test with LC2 too.",
               tasks=[dict(id=ta, title="Stress test the front half", ws="analysis", parts=["qz_7", "qz_deck_l"], by=[dict(sid="a5555555", actor="general-purpose", label="Front work")], jobs=["agent_qa_front"])]))
said = hook_run({"hook_event_name": "PostToolUse", "tool_name": "Read", "session_id": main, "tool_input": {"file_path": "/x"}})
ctx = json.loads(said)["hookSpecificOutput"]["additionalContext"]
assert ctx.startswith('Message from ' + LS.owner() + ' about the task "Stress test the front half" (task %s; Analysis tab; parts qz_7, qz_deck_l; agents serving it: a5555555 (Front work); jobs agent_qa_front): Do this test with LC2 too.' % ta), ctx
assert hook_run({"hook_event_name": "PostToolUse", "tool_name": "Read", "session_id": main, "tool_input": {"file_path": "/x"}}) == "", "delivered once"

# ---------------- (10 Dec, round 2: what the independent verifier proved) ----------------
for f in os.listdir(W.JOBS_DIR):          # (a clean registry again)
    if f.endswith(".json"): os.remove(os.path.join(W.JOBS_DIR, f))
# T1/T4: ONE agent's two campaigns stay TWO tasks. Its front campaign (waiter + run, finished this morning on design 13c84d61) is DONE with its own half,
# design and 22/22; its rear campaign (the wait for the rear geometry, then the waiter and its run, now on ff8aab6d) is the agent's running task.
# (The live registry at 19:29 merged them into one 'front + plain + rear' task at 0/44 on the front's design, and the front never reached DONE.)
wdir4 = os.path.join(scratch, "workflows", "wf_qa-4"); os.makedirs(wdir4)
open(os.path.join(wdir4, "agent-a4444444444444444.meta.json"), "w").write(json.dumps({"description": "stress campaign", "worktreePath": "/x/wf_qa-4-1"}))
open(os.path.join(wdir4, "agent-a4444444444444444.jsonl"), "w").write(json.dumps({"type": "user", "message": {"content": "Go.\\n  TAGS: kind=fea ws=analysis parts=qz_7,qz_deck_l\\n"}}) + "\n")
run4 = W.job_create("Workflow: V9 finish", kind="agent", tags="kind=fea ws=analysis", owner_pid=None, id="workflow_qa-4", workflow_run="wf_qa-4", workflow_dir=wdir4)
camp_agent = W.workflow_agent_job(run4, "a4444444444444444", "stress campaign")
front_w = W.job_create("Stress campaign 10 Dec: front half, 22 cases on design 13c84d61 (waiter f4)", kind="stress", owner_pid=None, id="stress_qa4_front",
                       tags=dict(half=["front"], base="f4", parts=["qz_7"], worktree="wf_qa-4-1", workspace="analysis"))
W.job_create("Stress run f4", kind="stress", owner_pid=None, id="stress_qa4_f4", parent="stress_qa4_front", tags=dict(half=["front"], base="f4", parts=["qz_7"]),
             progress=dict(n=22, N=22), cases={"front:%d" % i: {"state": "done", "result": "pass", "margin": 1.2} for i in range(22)})
W.job_end("stress_qa4_f4", "done", "22 cases"); W.job_end("stress_qa4_front", "done", "merged and fetched")
W.job_create("Stress campaign 10 Dec: waiting for the rear geometry", kind="stress", owner_pid=None, id="stress_qa4_wait", tags=dict(half=["plain", "rear"], parts=["qz_deck_l"], worktree="wf_qa-4-1"))
W.job_end("stress_qa4_wait", "done", "geometry ready")
W.job_create("Stress campaign 10 Dec: rear and plain rear plates, 44 cases on design ff8aab6d (waiter r4)", kind="stress", owner_pid=None, id="stress_qa4_rear",
             tags=dict(half=["plain", "rear"], base="r4", parts=["qz_deck_l"], worktree="wf_qa-4-1"))
W.job_create("Stress run r4", kind="stress", owner_pid=None, id="stress_qa4_r4", parent="stress_qa4_rear", tags=dict(half=["plain", "rear"], base="r4", parts=["qz_deck_l"]),
             progress=dict(n=9, N=44), step="rear 10 pass: LC2 side load", cases={"rear:0": {"state": "done", "result": "pass", "margin": 1.4}, "rear:1": {"state": "running"}})
for i, made, ended in (("stress_qa4_wait", -30500, -14000), ("stress_qa4_front", -30200, -21000), ("stress_qa4_f4", -30100, -21100), ("stress_qa4_rear", -13000, None), ("stress_qa4_r4", -12900, None)):
    W.job_update(i, created=round(time.time() + made, 1), **({"ended": round(time.time() + ended, 1)} if ended else {}))          # (the day's real order: the wait for the rear began first)
V = [t for t in W.task_view(W.job_list(since=time.time() - 86400), []) if set(t["jobs"]) & {"stress_qa4_front", "stress_qa4_rear", "stress_qa4_wait", camp_agent["id"]}]
assert len(V) == 2, "two campaigns, two tasks: %s" % [(t["title"], t["jobs"]) for t in V]
front, rear = sorted(V, key=lambda t: t["state"] != "done")
assert (front["state"], front["half"], front["design"], front["n"], front["N"]) == ("done", ["front"], "13c84d61", 22, 22) and not {"stress_qa4_rear", "stress_qa4_r4"} & set(front["jobs"]), front
assert (rear["state"], rear["half"], rear["design"], rear["n"], rear["N"], rear["title"]) == ("working", ["plain", "rear"], "ff8aab6d", 9, 44, "Stress test rear and plain halves"), rear
assert camp_agent["id"] in rear["jobs"] and "stress_qa4_wait" in rear["jobs"] and rear["by"][0]["sid"] == "a4444444", "the agent and its current work are one task: " + str(rear["jobs"])
assert rear["id"] == "job.stress_qa4_wait" and front["id"] == "job.stress_qa4_front", ("a task's id is its work's first job (stable when the agent moves on)", rear["id"], front["id"])
# T1: a task's 'now' is never a raw command: a Bash call with no description says the kind of work (with one, its words)
agent9 = W.job_create("Check the brackets", kind="agent", tags="kind=cad ws=design parts=qz_7", owner_pid=None, id="agent_qa_now", agent="a9191919191919191")
for desc, want in (("", "Running the checks"), ("Run the builder suite", "Run the builder suite")):
    hook_run({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s" * 36, "agent_id": "a9191919191919191",
              "tool_input": {"command": "cd /Users/you/folding-board/.claude/worktrees/wf_271/v10 && nice -n 10 python3 study/check_builder.py", "description": desc}})
    t = {x["id"]: x for x in W.task_view(W.job_list(since=time.time() - 3600), [])}["job.agent_qa_now"]
    assert t["now"] == want, (desc, t["now"])
assert W.plain_now("Bash: cd /Users/you/folding-board/.claude/worktrees/wf_271/v10 && no…") == "Running a command" and W.plain_now("front 6 running: LC6 twist") == "front 6 running: LC6 twist"
# T1: two tasks started in the same second never share an id (16 random bits did: the second start silently reopened and overwrote the first)
real_urandom, real_strftime, calls = W.os.urandom, W.time.strftime, []
W.os.urandom = lambda n: (calls.append(n), b"\x8d\x6e\x8d\x6e"[:n] if len(calls) <= 2 else real_urandom(n))[1]
W.time.strftime = lambda fmt, *a: "20261210_194550" if fmt == "%Y%m%d_%H%M%S" else real_strftime(fmt, *a)
try:
    t1 = W.task_start("Check the left rail", "design", "reading the drawing", ["qz_7"]); t2 = W.task_start("Check the right rail", "design", "reading the drawing", ["qz_7"])
finally:
    W.os.urandom, W.time.strftime = real_urandom, real_strftime
assert t1["id"] != t2["id"] and W.task_load(t1["id"])["title"] == "Check the left rail" and W.task_load(t2["id"])["title"] == "Check the right rail", (t1["id"], t2["id"])
# T3: no tab is guessed. An Agent call whose TAGS line names no tab gets none (its words said 'stress' and once put it on Analysis); in a Workflow that
# builds the builder, a part-less agent (a verifier: kind=review, with or without ws=design) is builder work; a board agent with parts keeps its tab
tool_use = "toolu_" + os.urandom(6).hex()
hook.agent_job("PreToolUse", *[json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_use_id": tool_use, "session_id": "s" * 36,
                                           "tool_input": {"description": "Verify tasks", "prompt": "TAGS: kind=review\nVerify the stress campaign rows and the BOM prices."}})] * 3)
assert "workspace" not in W.job_load("agent_" + tool_use)["tags"] or not W.job_load("agent_" + tool_use)["tags"]["workspace"], W.job_load("agent_" + tool_use)["tags"]
W.job_update("agent_" + tool_use, agent="a7070707070707070")
wdir5 = os.path.join(scratch, "workflows", "wf_qa-5"); os.makedirs(wdir5)
for a, tags in (("a5050505050505050", "kind=builder"), ("a5151515151515151", "kind=review"), ("a5252525252525252", "kind=review ws=design")):
    open(os.path.join(wdir5, "agent-%s.jsonl" % a), "w").write(json.dumps({"type": "user", "message": {"content": "Work.\\n  TAGS: " + tags + "\\n"}}) + "\n")
run5 = W.job_create("Workflow: builder pass", kind="agent", tags="kind=review", owner_pid=None, id="workflow_qa-5", workflow_run="wf_qa-5", workflow_dir=wdir5)
for a, label in (("a5050505050505050", "build: tasks"), ("a5151515151515151", "verify: tasks"), ("a5252525252525252", "verify: panel")): W.workflow_agent_job(run5, a, label)
board_agent = W.job_create("Reverify fasteners", kind="agent", tags="kind=review ws=design parts=qz_7", owner_pid=None, id="agent_qa_board", agent="a6060606060606060")
V = {t["id"]: t for t in W.task_view(W.job_list(since=time.time() - 3600), [])}
assert (V["job.agent_" + tool_use]["ws"], V["job.agent_" + tool_use]["builder"]) == ("", False), V["job.agent_" + tool_use]
for a in ("a5050505050505050", "a5151515151515151", "a5252525252525252"):
    assert V["job.wfa_" + a]["builder"] and V["job.wfa_" + a]["ws"] == "", V["job.wfa_" + a]
assert V["job.agent_qa_board"]["ws"] == "design" and not V["job.agent_qa_board"]["builder"], V["job.agent_qa_board"]
ev = [dict(t=time.time() - 9, kind="edit", parts=["qz_7"], sid="e1e1e1e1", actor="claude", stage="checks", text="Edit check_x.py"),          # (a session's edits, no job: a check that
      dict(t=time.time() - 5, kind="edit", parts=["qz_7"], sid="e2e2e2e2", actor="claude", stage="CAD", text="Edit cad8.py")]               #  quotes a part id is builder work; the CAD is on Design)
E = {t["id"]: t for t in W.task_view([], [], events=ev)}
assert (E["edit.e1e1e1e1"]["ws"], E["edit.e1e1e1e1"]["builder"], E["edit.e2e2e2e2"]["ws"]) == ("", True, "design"), (E["edit.e1e1e1e1"], E["edit.e2e2e2e2"])
# T10: one agent serving two tasks, paused from one of them: RESUME on the other card resumes it (it said 'no such pause' and stayed paused)
P1 = W.control(dict(action="pause", task=ta, targets=[dict(sid="a5555555", actor="general-purpose")], label="Stress test the front half", minutes=30))["pauses"]
V = {t["id"]: t for t in W.task_view([], W.task_list(since=time.time() - 3600), P1)}
assert V[ta].get("paused") and V[tb].get("paused"), "its agent is paused: both of its tasks show it"
W.control(dict(action="resume", task=tb, targets=V[tb]["by"], label="Check the deck brackets"))
assert not W.read_control()["pauses"], W.read_control()
# T9/T10: the builder's own project agent. Its edit and design_step calls take the agent's short message as their task's title (design_step read
# 'Design step'), and the owner's PAUSE on a project task holds it: every tool call answers 'paused' until RESUME
import asyncio  # noqa: E402
pfolder = os.path.join(scratch, "projects", "p1", "work"); pjobs = os.path.join(pfolder, "jobs"); os.makedirs(pjobs)
class Tool:
    def __init__(self, name, fn): self.name, self.handler = name, fn
def tracked_job(title):          # (what project_chat's tracked() does first: register the call's job)
    async def fn(args): return W.job_create(title, kind="script", tags=dict(workspace="design", parts=["qz_7"]), parent="chat-1", owner_pid=None, directory=pjobs)
    return fn
W.job_create("Claude conversation", kind="agent", id="chat-1", directory=pjobs, owner_pid=None)
tools = W.task_tools([Tool("design_step", tracked_job("Design step")), Tool("edit", tracked_job("Rebuild component")), Tool("render", tracked_job("Render"))], pjobs)
j1 = asyncio.run(tools[0].handler({"json": json.dumps({"message": "Raise the backrest by 20 mm, per the brief", "changes": []})}))
j2 = asyncio.run(tools[1].handler({"json": json.dumps({"message": "Widen the seat"})}))
assert (j1.get("task_title"), j2.get("task_title")) == ("Raise the backrest by 20 mm", "Widen the seat"), (j1.get("task_title"), j2.get("task_title"))
assert "task_title" not in asyncio.run(tools[2].handler({})), "only edit and design_step name their task"
PV = {t["id"]: t for t in W.task_view(W.job_list(directory=pjobs), [])}
assert PV["job." + j1["id"]]["title"] == "Raise the backrest by 20 mm" and PV["job." + j1["id"]]["by"] == [dict(sid="", actor="project", main=False, label="Project agent")], PV
W.control(dict(action="pause", task="job." + j1["id"], targets=PV["job." + j1["id"]]["by"], label="Raise the backrest", minutes=30), data=pfolder)
held = asyncio.run(tools[1].handler({"json": "{}"}))
assert held.get("isError") and "paused" in held["content"][0]["text"], held
assert {t["id"]: t for t in W.task_view(W.job_list(directory=pjobs), [], W.read_control(pfolder)["pauses"])}["job." + j1["id"]].get("paused"), "the project task shows paused"
assert not W.read_control()["pauses"], "a project's pause stays in its own folder"
W.control(dict(action="resume", task="job." + j1["id"], targets=[dict(sid="", actor="project")]), data=pfolder)
assert not asyncio.run(tools[1].handler({"json": "{}"})).get("isError"), "RESUME: its tools run again"
# MESSAGE: the tasks' context goes before the owner's words whatever the sender line says (main's 'From the coordinator' change keeps it)
m = dict(id="m1", to=dict(sid="", actor="claude", main=True, label="Coordinator: VS Code"), text="Add LC2.", tasks=[dict(id=ta, title="Stress test the front half", ws="analysis")], src="x")
assert hook.said(m, "main").startswith('Message from ' + LS.owner() + ' for Coordinator: VS Code (it has ended; you are the main session) about the task "Stress test the front half" (task %s; Analysis tab' % ta) and hook.said(m, "main").endswith(": Add LC2."), hook.said(m, "main")
# T11 (20 Dec): RUNNING shows only live work. An open task with no running job, no step of an agent serving it and no update for 2 h is idle (its last sign
# of life); the main session's steps keep none alive (it serves every task it declared); a task waiting on the owner (blocked) is never idle
t0 = time.time()
def dt(i, state="working", age=3 * 3600, by=(), jobs=()):
    return dict(id=i, title="Task " + i, ws="design", parts=[], now="x", state=state, created=t0 - age - 60, updated=t0 - age, by=list(by), jobs=list(jobs))
MAIN, SUB = dict(sid="c0c0c0c0", actor="claude", main=True, label=""), dict(sid="f1f1f1f1", actor="general-purpose", main=False, label="Seal")
live_job = dict(id="script_qa_idle", kind="script", state="running", title="Long run", tags={}, created=t0 - 4 * 3600, updated=t0 - 3 * 3600)
I = {t["id"]: t for t in W.task_view([live_job], [dt("t_old", by=[MAIN]), dt("t_served", by=[MAIN, SUB]), dt("t_job", jobs=["script_qa_idle"]), dt("t_fresh", age=600),
                                                   dt("t_wait", state="blocked"), dt("t_end", state="done")],
                                     events=[dict(t=t0 - 30, kind="run", sid="c0c0c0c0", actor="claude"), dict(t=t0 - 60, kind="run", sid="f1f1f1f1", actor="general-purpose")])}
assert I["t_old"].get("idle") == round(t0 - 3 * 3600, 1), I["t_old"]
assert not any(I[k].get("idle") for k in ("t_served", "t_job", "t_fresh", "t_wait", "t_end")), {k: I[k].get("idle") for k in I}
print("hook tags: TAGS line only; plain words never part tags (prompts and edits); workflow runs and resumed agents are registered and followed; server hours read from wait logs without phantom days; "
      "idle tasks (no sign of life for 2 h; the main session's steps keep none alive; never a blocked one); "
      "tasks: the standard's refusals, declared tasks bound to their agent, focus as a task, fallbacks per workflow agent, one stress campaign, builder work off the tabs, pictures, PAUSE, MESSAGE context")
