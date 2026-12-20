// joints_twin.mjs — the node half of check_board_joints.py's twin question: reads {kin, states, parts, times} (JSON) on stdin, poses each
// state with the page's joints.js and writes its matrices (double precision), floor lifts, blocked rows and motion samples as JSON, for the
// check to compare with the Python model (v10/work/joint_model.py).
import Joints from '../page/joints.js';

let text = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (d) => { text += d; });
process.stdin.on('end', () => {
  const inp = JSON.parse(text), m = Joints.model(inp.kin), out = { poses: [], lifts: [], blocked: [], at: [], f32: true };
  for (const v of inp.states) {
    const B = Joints.pose(m, v, { exact: true }), o = {};
    for (const k of Object.keys(B)) o[k] = Array.from(B[k]);
    out.poses.push(o);
    out.lifts.push(Joints.floorLift(m, v, B, inp.parts));
    out.blocked.push(Object.fromEntries(m.rows.map((r) => [r.id, Joints.blocked(m, r.id, v)])));
    out.f32 = out.f32 && Object.values(Joints.pose(m, v)).every((M) => M instanceof Float32Array && M.length === 16);
  }
  for (const [id, t] of inp.times) out.at.push(Joints.at(m, id, t));
  process.stdout.write(JSON.stringify(out));
});
