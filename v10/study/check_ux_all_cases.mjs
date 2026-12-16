// (13 Dec) The ALL CASES table of 12 Dec is gone from the board's Analysis: the selector that shows one case at a time makes it unneeded.
// This check holds that ruling (it replaces the table's own checks, AC1-AC4).
//   node v10/study/check_ux_all_cases.mjs <scratch-dashboard-url>
// AC1 The board's Analysis: no ALL CASES heading, fold or table anywhere on the left; the selector that shows one case at a time is there; no page error.
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args();          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const failed = await runTests(page, [
  ['AC1 the board\'s Analysis has no ALL CASES table; the case selector shows one case at a time', async () => {
    await page.goto(board + '#ws=analysis'); await sleep(1500);
    await page.until(`BoardViewer.ws()==='analysis'`, 'the Analysis workspace', 30000);
    const left = await page.js(`(()=>{const t=document.getElementById('tree');
      const heads=[...t.querySelectorAll('*')].filter(e=>e.getClientRects().length&&!e.children.length&&/^\\s*all cases\\s*$/i.test(e.textContent)).map(e=>e.tagName);
      const sel=[...t.querySelectorAll('select')].filter(s=>s.getClientRects().length).length;
      return {heads,sel,errors:0};})()`);
    assert.deepEqual(left.heads, [], 'no ALL CASES heading on the left: ' + JSON.stringify(left));
    assert.ok(left.sel >= 1, 'the selector that shows one case at a time: ' + JSON.stringify(left));
    assert.deepEqual(page.errors, [], 'no page error');
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
