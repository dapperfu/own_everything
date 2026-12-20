// Read-only Chrome regression for native project calculations, applied loads and the initial manufacturing process.
// Pass a local project URL, optionally with ?rev=N. Node 22+ and Chrome or CHROME_BIN are required.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { once } from 'node:events';
import { chromeBin } from './ux_cdp.mjs';

const pages=process.argv.slice(2).map(text=>new URL(text));
if(!pages.length)throw Error('Pass one or more local native project workspace URLs.');
for(const page of pages)assert.ok(['localhost','127.0.0.1','[::1]'].includes(page.hostname) && /^\/p\/[a-f0-9]{20}\/$/.test(page.pathname),'Expected a local project URL');
const chrome = chromeBin();          // (12 Dec: ux_cdp.chromeBin, Chromium on Linux too)

const profile = await mkdtemp(join(tmpdir(), 'analysis-browser-'));
const child = spawn(chrome, ['--headless=new', '--mute-audio', '--disable-audio-output', '--remote-debugging-port=0', '--user-data-dir='+profile,
  '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
  '--disable-component-update', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank'], {stdio:'ignore'});
const exited = once(child, 'exit');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const errors = [];
let ws;

try {
  let target;
  for (let i=0; i<100 && !target; i++) {
    try {
      const [port] = (await readFile(join(profile,'DevToolsActivePort'),'utf8')).split('\n');
      [target] = await (await fetch('http://127.0.0.1:'+port+'/json/list')).json();
    } catch { await sleep(100); }
  }
  assert.ok(target?.webSocketDebuggerUrl, 'Chrome debugger available');
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((resolve,reject) => { ws.onopen=resolve; ws.onerror=reject; });
  let id=0;
  const calls = new Map();
  ws.onmessage = ({data}) => {
    const m=JSON.parse(data);
    if (m.id) {
      const call=calls.get(m.id); calls.delete(m.id);
      if (m.error) call.reject(Error(m.error.message)); else call.resolve(m.result);
    }
    if (m.method==='Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description);
  };
  function send(method,params={}) {
    return new Promise((resolve,reject) => {
      const n=++id; calls.set(n,{resolve,reject}); ws.send(JSON.stringify({id:n,method,params}));
    });
  }
  async function evaluate(expression) {
    const result=await send('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true,timeout:20000});
    if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
    return result.result.value;
  }
  async function waitFor(expression) {
    for(let i=0;i<600;i++){if(await evaluate(expression))return;await sleep(100);}
    throw Error('Timed out waiting for '+expression+' '+errors.join('\n'));
  }
  await send('Page.enable');
  await send('Runtime.enable');
  for(const entry of pages){
    const base=entry.origin+entry.pathname;
    const rid=entry.searchParams.get('rev') ?? (await (await fetch(base+'history/latest')).json()).revision;
    const response=await fetch(base+'history/analysis?rev='+rid);
    assert.ok(response.ok,'Load the specified project revision');
    const data=await response.json();
    const scope=new URL(base);scope.searchParams.set('rev',rid);scope.hash='ws=analysis';
    for(const mobile of [false,true]){
      await send('Emulation.setDeviceMetricsOverride',{width:mobile?390:1440,height:mobile?844:920,deviceScaleFactor:1,mobile});
      await send('Page.navigate',{url:'about:blank'});
      await waitFor('location.href==="about:blank"');
      await send('Page.navigate',{url:scope.href});
      await waitFor('!!document.querySelector("#analysis-tab-calculations") && window.BoardViewer?.ready');
      await evaluate('document.querySelector("#analysis-tab-calculations").click()');
      assert.ok(await evaluate('!document.querySelector("#analysis-pane-calculations").hidden'));
      const results=await evaluate(`Array.from(document.querySelectorAll("details.analysis-calculation"),d=>{
        const link=d.querySelector(":scope > a[href]");
        return {id:d.dataset.analysisCalculation,formula:d.querySelector("code").textContent,
                inputs:d.querySelectorAll("tbody tr").length,source:link?.href || null};
      })`);
      assert.equal(results.length,data.calculations.length);
      for(const check of data.calculations){
        const row=results.find(item=>item.id===check.id);
        assert.equal(row?.formula,check.expression);
        assert.equal(row.inputs,check.inputs.length);
        if(check.revision!==data.revision){
          assert.equal(new URL(row.source).pathname,entry.pathname);
          assert.equal(new URL(row.source).searchParams.get('rev'),String(check.revision));
        }
      }
      const geometry=data.geometryChecks || [];
      if(geometry.length){
        await evaluate('document.querySelector("#analysis-tab-geometry").click()');
        const cards=await evaluate(`Array.from(document.querySelectorAll('details.geometry-record'),row=>({
          id:row.dataset.analysisCheck,outcome:row.querySelector('summary strong').dataset.outcome,
          canShow:!!row.querySelector('button[data-show-geometry]'),href:row.querySelector('a[href]')?.href
        }))`);
        assert.equal(cards.length,geometry.length);
        for(const proof of geometry){
          const card=cards.find(row=>row.id===proof.recordId);
          assert.equal(card?.outcome,proof.status);
          assert.equal(card.canShow,proof.revision===data.revision);
          if(proof.revision!==data.revision){
            const address=new URL(card.href);
            assert.equal(address.pathname,entry.pathname);
            assert.equal(address.searchParams.get('rev'),String(proof.revision));
            assert.equal(new URLSearchParams(address.hash.slice(1)).get('check'),proof.recordId);
          }
        }
        for(const kind of ['support-stability','field-of-view']){
          const proof=geometry.find(row=>row.revision===data.revision && row.kind===kind);
          if(!proof)continue;
          await evaluate(`(()=>{const row=[...document.querySelectorAll('.geometry-record')].find(row=>row.dataset.analysisCheck===${JSON.stringify(proof.recordId)});row.open=true;row.querySelector('button[data-show-geometry]').click()})()`);
          const support=kind==='support-stability',selector=support?'.support-overlay polygon':'#project-optical-field polygon';
          await waitFor(`!!document.querySelector(${JSON.stringify(selector)})?.points.numberOfItems`);
          await waitFor(`document.querySelector('.geometry-record[data-analysis-check="'+CSS.escape(${JSON.stringify(proof.recordId)})+'"]')?.open`);
          const point=support?proof.supportHullMm[0]:proof.targetCornersMm[0];
          const distance=await evaluate(`(()=>{const p=window.BoardViewer.toScreen(${JSON.stringify(point)}),v=document.querySelector(${JSON.stringify(selector)}).points.getItem(0);return Math.hypot(p[0]-v.x,p[1]-v.y)})()`);
          assert.ok(distance<0.1,'The overlay follows the exact native support or optical geometry');
        }
        await evaluate('document.querySelector("#analysis-tab-calculations").click()');
        assert.ok(await evaluate('!document.querySelector(".support-overlay polygon,#project-optical-field")'));
      }
      assert.ok(await evaluate('document.documentElement.scrollWidth <= innerWidth+1'));
      await evaluate('document.querySelector("#analysis-tab-loads").click()');
      const cases=Object.keys(data.cases);
      if(cases.length){
        await evaluate(`(()=>{const control=document.querySelector('#project-analysis-case');control.value=${JSON.stringify('case-'+cases[0])};control.dispatchEvent(new Event('change'));})()`);
        if(data.cases[cases[0]].length)assert.equal(await evaluate('document.querySelector(".analysis-applied tbody").rows.length'),data.cases[cases[0]].length);
      }
      async function navigateResult(key,id,pose='riding'){
        const url=new URL(scope);
        if(pose!=='riding')url.searchParams.set('pose',pose);
        url.hash=new URLSearchParams({ws:'analysis',[key]:id}).toString();
        await send('Page.navigate',{url:url.href});
      }
      for(const row of data.calculations.filter(item=>item.revision===data.revision).slice(0,2)){
        await navigateResult('calc',row.id,row.pose);
        await waitFor(`document.querySelector('.analysis-calculation[open]')?.dataset.analysisCalculation===${JSON.stringify(row.id)}`);
      }
      for(const row of (data.loadChecks || []).slice(0,2)){
        await navigateResult('load',row.id,row.pose);
        await waitFor(`document.querySelector('#project-analysis-case')?.value===${JSON.stringify('load-'+row.id)}`);
        if(row.aboutMm.some(Boolean) && row.applied.length){
          await waitFor('!!document.querySelector("[data-moment-reference]")');
          const error=await evaluate(`(()=>{const screen=BoardViewer.toScreen(${JSON.stringify(row.aboutMm)}),m=document.querySelector('[data-moment-reference]').transform.baseVal.consolidate().matrix;return Math.hypot(m.e-screen[0],m.f-screen[1])})()`);
          assert.ok(error<.1,'The displayed moment is about the saved reference point');
        }
      }
      await navigateResult('load','missing-regression-result');
      await waitFor('document.querySelector("#analysis-pane-loads")?.innerText.includes("unavailable")');
      assert.ok(await evaluate('!document.querySelector(".analysis-balance,[data-native-force],[data-moment-reference]")'));
      await evaluate('window.BoardViewer.setWs("manufacturing")');
      // (13 Dec: the methods as cards with icons: .mfg-cards, the chosen card aria-selected)
      await waitFor('!!document.querySelector(".mfg-cards [aria-selected=true]")');
      const printState=await (await fetch(base+'manufacturing/state?kit=mine&rev='+rid)).json();
      const routes=new Set(printState.rows.flatMap(row=>[row.method,row.prototype&&row.selected?'printing':'']).filter(Boolean));
      assert.equal(await evaluate('document.querySelector(".mfg-cards [aria-selected=true]").id'),'method-tab-'+(routes.size===1?[...routes][0]:'all'));
      console.log(entry.pathname+' R'+rid+' '+(mobile?'phone':'desktop')+' · '+results.length+' recorded calculations · '+geometry.length+' geometry checks · '+cases.length+' load cases');
    }
  }
  assert.deepEqual(errors,[]);
} finally {
  ws?.close();child.kill('SIGTERM');
  await exited;await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:200});
}
