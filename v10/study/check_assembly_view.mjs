// Browser regression for the installed station during bench preparation and insertion.
// Run with Node 22+ and Chrome. Pass a dashboard URL, set CHROME_BIN for Chromium,
// or set ASSEMBLY_SCREENSHOTS to a directory to keep the tested views.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { once } from 'node:events';
import { chromeBin } from './ux_cdp.mjs';

const base = process.argv[2] || 'http://127.0.0.1:8765';
const board = base.replace(/\/+$/, '') + '/p/folding-board/';          // (13 Dec: the board at its project path; '/' opens the Projects page)
const chrome = chromeBin();         // (12 Dec: ux_cdp.chromeBin, Chromium on Linux too)
const screenshots = process.env.ASSEMBLY_SCREENSHOTS;
const profile = await mkdtemp(join(tmpdir(), 'assembly-browser-'));
const child = spawn(chrome, ['--headless=new', '--mute-audio', '--disable-audio-output', '--remote-debugging-port=0', '--user-data-dir='+profile,
  '--no-first-run', '--no-default-browser-check', '--disable-background-networking',
  '--disable-component-update', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank'], {stdio:'ignore'});
const exited = once(child, 'exit');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const errors = [];
let ws;

function instrumentRenderer() {
  const viewer = window.BoardViewer;
  const gl = viewer.canvas.getContext('webgl') || viewer.canvas.getContext('webgl2');
  const viewport = gl.viewport.bind(gl), bind = gl.bindBuffer.bind(gl), draw = gl.drawElements.bind(gl);
  const bindFrame = gl.bindFramebuffer.bind(gl), clear = gl.clear.bind(gl);
  const owners = new Map(viewer.parts.filter(p => ['drv','bguard'].includes(p.id)).map(p => [p.g.ib,p.id]));
  let main = false, bound = null, offscreen = null;
  // (10 Dec) the selection's outline draws a mask offscreen and then restores the full viewport: a scene pass starts at its clear of the
  // screen, not at a viewport call, and only what is drawn on the screen counts (never the outline mask or the pick buffer)
  gl.bindFramebuffer = (target, buffer) => { offscreen = buffer; return bindFrame(target, buffer); };
  gl.clear = bits => {
    if (!offscreen && (bits & gl.COLOR_BUFFER_BIT)) { sceneDraws[main?'main':'detail']=[]; if (main) window.drawn.clear(); }
    return clear(bits);
  };
  let transform, color;
  const uniformMatrix = gl.uniformMatrix4fv.bind(gl), uniformColor = gl.uniform3fv.bind(gl);
  const sceneDraws = { main: [], detail: [] };
  gl.uniformMatrix4fv = (loc, transpose, value) => {
    const result = uniformMatrix(loc, transpose, value);
    transform = value;
    return result;
  };
  gl.uniform3fv = (loc, value) => {
    const result = uniformColor(loc, value);
    if (value.length===3) color=value;
    return result;
  };
  window.checkHardware = function() {
    const step = document.querySelector('#as-sub').selectedIndex-1;
    const {kit,rear}=viewer.viewpoint();
    const variants=window.BOARD.assembly.story.variants;
    const op=variants[(kit||'mine')+'-'+(rear||'frame')][+document.querySelector('#as-step').value].ops[step];
    for (const id of op.ids) {
      const part=viewer.parts.find(p=>p.id===id), box=viewer.box([id]);
      const centre=box.lo.map((v,i)=>(v+box.hi[i])/2);
      for(const name of ['main','detail']) {
        const present=sceneDraws[name].some(({buffer,m})=>{
          if(buffer!==part.g.ib)return false;
          const local=part.g.lo.map((x,i)=>(x+part.g.hi[i])/2);
          const world=centre.map((v,i)=>m[i]*local[0]+m[4+i]*local[1]+m[8+i]*local[2]+m[12+i]);
          return Math.hypot(...world.map((v,i)=>v-centre[i]))<.02;
        });
        if(!present)throw Error(id+' missing its orange mesh in '+name+' view');
      }
    }
  };
  window.drawn = new Set();
  window.checkDetachedBench = async function() {
    const {kit,rear}=viewer.viewpoint();
    const chapter=+document.querySelector('#as-step').value, sub=+document.querySelector('#as-sub').value;
    const op=BOARD.assembly.story.variants[kit+'-'+rear][chapter].ops[sub];
    const ring=op.prepare[0], carrier=op.carrier;
    const location=(pass,id)=>{
      const buffer=viewer.parts.find(p=>p.id===id).g.ib;
      return [...sceneDraws[pass].find(draw=>draw.buffer===buffer).m.slice(12,15)];
    };
    const redraw=()=>new Promise(resolve=>{viewer.redraw();requestAnimationFrame(()=>requestAnimationFrame(resolve));});
    const loose=location('detail',ring.id), bolt=location('main',carrier);
    try {
      op.prepOffStation='test-stop';
      await redraw();
      const expected=loose.map((v,i)=>v-ring.fromTip[i]);
      for(const [pass,id,position] of [['main',carrier,bolt],['detail',carrier,bolt],['main',ring.id,expected],['detail',ring.id,loose]]){
        if(Math.hypot(...location(pass,id).map((v,i)=>v-position[i]))>.02)
          throw Error('Obstructed washer preparation has the wrong position for '+id+' in '+pass);
      }
    } finally {delete op.prepOffStation;await redraw();}
  };
  gl.viewport = (x,y,w,h) => {
    if (!offscreen) main = w === viewer.canvas.width && h === viewer.canvas.height;
    return viewport(x,y,w,h);
  };
  gl.bindBuffer = (target, buffer) => {
    if (target === gl.ELEMENT_ARRAY_BUFFER) bound = buffer;
    return bind(target, buffer);
  };
  gl.drawElements = (...args) => {
    if(!offscreen && args[0]===gl.TRIANGLES && color?.[0]>.8 && color[1]<.5 && color[2]<.2 && transform)
      sceneDraws[main?'main':'detail'].push({buffer:bound,m:transform});
    if (!offscreen && main && owners.has(bound)) window.drawn.add(owners.get(bound));
    return draw(...args);
  };
  window.checkPrintMeshes = ids => {
    const expected=new Set(ids);
    const buffers=new Map(viewer.parts.map(p=>[p.g.ib,p.id]));
    const drawn=new Set(sceneDraws.main.map(row=>buffers.get(row.buffer)));
    // Print candidates in this published board each have their own production mesh.
    if(drawn.size!==expected.size || [...expected].some(id=>!drawn.has(id))){
      throw Error('Orange solids '+[...drawn]+' do not match print plan '+[...expected]);
    }
    for(const id of ['drv','bguard']){
      if(!window.drawn.has(id) || !viewer.anchor(id))throw Error('Missing installed context in Manufacturing: '+id);
    }
  };
  window.checkInsertionArrow = () => {
    const {kit,rear}=viewer.viewpoint(),chapter=+document.querySelector('#as-step').value;
    const sub=+document.querySelector('#as-sub').value;
    const op=window.BOARD.assembly.story.variants[kit+'-'+rear][chapter].ops[sub];
    const part=viewer.parts.find(p=>p.id===op.ids[0]);
    const drawn=sceneDraws.main.find(row=>row.buffer===part.g.ib);
    if(!drawn || !part.inst || !op.arrows?.length || op.turn)return false;
    const seat=op.arrows[0].at(-1),delta=seat.map((v,i)=>drawn.m[12+i]-part.inst[12+i]);
    const start=viewer.toScreen(seat.map((v,i)=>v+delta[i])),end=viewer.toScreen(seat);
    if(!start || !end || Math.hypot(start[0]-end[0],start[1]-end[1])<4)return false;
    const line=document.querySelector('.as-direction polyline');
    if(!line)throw Error('Missing insertion arrow');
    const at=line.points.getItem(0);
    if(Math.hypot(at.x-start[0],at.y-start[1])>1.5)throw Error('Arrow detached from moving fastener');
    return true;
  };
  window.checkStation = () => {
    const canvas = viewer.canvas, detail = document.querySelector('#as-detail');
    if (detail.hidden) throw Error('Joint detail missing');
    const inset = detail.getBoundingClientRect(), mainRect = canvas.getBoundingClientRect();
    for (const id of ['drv','bguard']) {
      if (!window.drawn.has(id) || !viewer.anchor(id)) throw Error('Installed component missing from main draw: '+id);
      const {lo,hi} = viewer.box([id]);
      for (let n=0; n<8; n++) {
        const p = viewer.toScreen(lo.map((v,k) => n & (1<<k) ? hi[k] : v));
        if (!p || p[0]<-1 || p[1]<-1 || p[0]>canvas.clientWidth+1 || p[1]>canvas.clientHeight+1)
          throw Error('Station cropped: '+id);
        if (canvas.clientHeight<560 && p[1]+mainRect.top > inset.top+1)
          throw Error('Inset covers the station: '+id);
      }
    }
  };
  window.detailPixels = () => {
    const canvas = document.querySelector('#as-detail canvas');
    const rgba = canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data;
    let orange = 0;
    for (let i=0; i<rgba.length; i+=4) {
      if (rgba[i]>70 && rgba[i]>rgba[i+1]*1.3 && rgba[i+1]>rgba[i+2]*1.15) orange++;
    }
    return orange;
  };
}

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
    for(let i=0;i<200;i++){if(await evaluate(expression))return;await sleep(100);}
    throw Error('Timed out waiting for '+expression+' '+errors.join('\n'));
  }
  await send('Runtime.enable');
  await send('Page.enable');
  if (screenshots) await mkdir(screenshots,{recursive:true});
  const delayedActivity=await send('Page.addScriptToEvaluateOnNewDocument',{source:`
    if(location.search==='?viewport=1280'){
      const original=window.fetch.bind(window);
      window.fetch=(url,...options)=>{
        if(url!=='/api/state')return original(url,...options);
        window.fetch=original;
        return new Promise((resolve,reject)=>{
          window.releaseFirstActivity=()=>original(url,...options).then(resolve,reject);
        });
      };
    }
  `});
  for (const [width,height,mobile] of [[1280,850,false],[390,844,true]]) {
    await send('Emulation.setDeviceMetricsOverride',{width,height,mobile,deviceScaleFactor:1});
    await send('Page.navigate',{url:board+'?viewport='+width+'#ws=assembly&kit=mine&rear=frame&chapter=2&step=1&theme='+(mobile?'dark':'light')});
    await waitFor("window.BoardViewer?.ready && document.querySelector('#as-sub')?.value==='0'");
    assert.equal(await evaluate('BoardViewer.theme()'),mobile?'dark':'light');
    if(!mobile){
      await waitFor("typeof releaseFirstActivity==='function'");
      assert.ok(await evaluate("!document.querySelector('#side').classList.contains('folded')"),'live console space reserved before first activity reply');
      const widthBefore=await evaluate("BoardViewer.side.open(false,true);BoardViewer.canvas.clientWidth");
      await evaluate('releaseFirstActivity()');
      await waitFor('window.BoardWork?.live()');
      assert.equal(await evaluate('BoardViewer.canvas.clientWidth'),widthBefore,'late activity keeps the panel width chosen during startup');
      await evaluate("BoardViewer.side.open(true,true);new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      await send('Page.removeScriptToEvaluateOnNewDocument',{identifier:delayedActivity.identifier});
    }
    await evaluate('('+instrumentRenderer.toString()+')()');
    // (9 Dec) the guard's five screws are one merged step now: walk every step the chapter has
    const steps=await evaluate("BOARD.assembly.story.variants['mine-frame'][1].ops.length");
    assert.ok(steps>=2 && await evaluate("BOARD.assembly.story.variants['mine-frame'][1].ops.slice(1).flatMap(o=>o.ids).filter(k=>k.startsWith('bhcs_M6x12_')).length")===5,'all five guard screws are fitted');
    for(let step=2;step<=steps;step++) {
      await evaluate("document.getElementById('as-next').click();new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
      await waitFor("document.querySelector('#as-sub').value==='"+(step-1)+"' && !!document.querySelector('.as-target') && window.drawn.size===2");
      await evaluate('checkStation();checkHardware()');
      if(step===2){
        await evaluate('checkDetachedBench()');
        if(!mobile){
          await evaluate(`(async()=>{
            const v=BoardViewer;const yaw=v.cam.yaw,pitch=v.cam.pitch;
            v.setOrtho(v.state.ortho);
            for(const open of [false,true]){
              v.side.open(open,false);
              await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
              checkStation();checkHardware();
              if(v.cam.yaw!==yaw || v.cam.pitch!==pitch)throw Error('Resizing the console rotated the installed station');
            }
          })()`);
        }
        const depthCues=await evaluate(`(async()=>{
          const v=BoardViewer,{kit,rear}=v.viewpoint(),op=BOARD.assembly.story.variants[kit+'-'+rear][1].ops[1];
          const arrow=op.arrows[0],end=arrow.at(-1),start=arrow.at(-2);
          const delta=end.map((x,i)=>x-start[i]),length=Math.hypot(...delta);
          const initial={yaw:v.cam.yaw,pitch:v.cam.pitch,ortho:v.state.ortho};
          const refresh=()=>new Promise(r=>{v.redraw();requestAnimationFrame(()=>requestAnimationFrame(r));});
          v.setOrtho(true);await refresh();
          const closeup=document.querySelector('#as-detail canvas'),before=closeup.toDataURL();
          const results=[];
          for(const sign of [1,-1]){
            const dir=delta.map(x=>sign*x/length);
            v.cam.yaw=Math.atan2(dir[2],dir[0]);v.cam.pitch=Math.asin(dir[1]);await refresh();
            if(before!==closeup.toDataURL())throw Error('The main camera rotated the hardware close-up');
            results.push(document.querySelector('.as-depth')?.dataset.depth);
          }
          v.cam.yaw=initial.yaw;v.cam.pitch=initial.pitch;v.setOrtho(initial.ortho);await refresh();
          return results;
        })()`);
        assert.deepEqual(depthCues,['toward','away'],'looking along the screw still shows its direction');
      }
      assert.ok(await evaluate("document.querySelectorAll('.as-direction').length>=1"),'fastener insertion direction appears on the main model');
      assert.ok(await evaluate('detailPixels()')>40,'real hardware visible in close-up');
      if (screenshots && (step===2 || step===steps)) {
        const shot=await send('Page.captureScreenshot',{format:'png'});
        await writeFile(join(screenshots,'guard-'+width+'-'+step+'.png'),Buffer.from(shot.data,'base64'));
      }
      if(step===2){
        const target=()=>document.querySelector('.as-target circle').getAttribute('cx');
        const before=await evaluate('('+target.toString()+')()');
        await evaluate("document.querySelector('#vcs').focus()");
        await send('Input.dispatchKeyEvent',{type:'keyDown',key:'ArrowRight',code:'ArrowRight'});
        await send('Input.dispatchKeyEvent',{type:'keyUp',key:'ArrowRight',code:'ArrowRight'});
        await waitFor("document.querySelector('.as-target circle').getAttribute('cx')!=="+JSON.stringify(before));
        assert.ok(await evaluate('checkHardware();checkInsertionArrow()'));
        await evaluate("document.querySelector('#as-sub').dispatchEvent(new Event('change'))");
      }
      const samples=await evaluate(`(async()=>{
        const states=[];let last;
        document.getElementById('as-once').click();
        const start=performance.now();
        do {
          await new Promise(requestAnimationFrame);
          const phase=document.querySelector('#as-phase').textContent;
          checkStation();checkInsertionArrow();
          if(phase!==last){states.push({phase,cam:BoardViewer.cam.dist});last=phase;}
          if(phase.includes('seated'))break;
        } while(performance.now()-start<5500);
        return states;
      })()`);
      assert.ok(samples.some(s=>s.phase.includes('Insert')) && samples.at(-1).phase.includes('seated'),'step '+step+': '+JSON.stringify(samples));
      assert.equal(new Set(samples.map(s=>s.cam)).size,1,'main camera stays with the build');
    }
    await waitFor("document.querySelector('#vproj').getAttribute('aria-pressed')===String(BoardViewer.state.ortho)");
    await evaluate("BoardViewer.setOrtho(false);const sub=document.querySelector('#as-sub');sub.value="+Math.min(2,steps-1)+";sub.dispatchEvent(new Event('change'));new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
    await waitFor("BoardViewer.state.ortho===false && window.drawn.size===2");
    await evaluate("checkStation();checkHardware();document.querySelector('#vhome').click()");
    await waitFor("!BoardViewer.flying()");
    assert.equal(await evaluate("BoardViewer.state.ortho"),false,'Home keeps perspective');
    await evaluate("BoardViewer.setOrtho(true);document.querySelector('#vhome').click()");
    await waitFor("!BoardViewer.flying()");
    assert.equal(await evaluate("BoardViewer.state.ortho"),true,'Home keeps orthographic');
    // (13 Dec) the Assembly panel: one View dropdown (the start position, the framing), not three; the kit and the rear plates are chosen on the
    // Design page only. No build notes and torque section. No MECHANICAL | ELECTRONICS switch (check_ux_wiring)
    const panel=await evaluate(`(()=>{const p=document.getElementById('ws-assembly');return {selects:[...p.querySelectorAll('select')].map(s=>s.id),
      summaries:[...p.querySelectorAll('details>summary')].map(s=>s.textContent.trim()),view:[...document.querySelectorAll('#as-options button')].map(b=>b.id),
      kit:!!p.querySelector('#as-kit,#as-rear,[data-kit]'),mode:!!document.getElementById('ew-mode')};})()`);
    assert.deepEqual(panel.selects,['as-step','as-sub'],'the guide\'s own lists only: no Kit or Rear plates choice');
    assert.deepEqual(panel.summaries.filter(t=>/view|configuration/i.test(t)),['View'],'one View dropdown: '+panel.summaries);
    assert.deepEqual(panel.view,['as-explode','as-full'],'it holds the start position and the framing');
    assert.ok(!panel.summaries.some(t=>/build notes|torque/i.test(t)) && !panel.kit && !panel.mode,'no build notes, no kit choice, no switch: '+JSON.stringify(panel));
    // a torque is on the screen, visible without looking for it: a step whose screw has a torque says it in words where the step is
    const torqueAt=await evaluate(`(()=>{const v=BOARD.assembly.story.variants[BoardViewer.assemblyState().key];
      for(let c=0;c<v.length;c++)for(let s=0;s<v[c].ops.length;s++)if(v[c].ops[s].torqueNm)return [c,s,v[c].ops[s].torqueNm];return null;})()`);
    assert.ok(torqueAt,'the guide has a step with a torque');
    await evaluate(`{const c=document.querySelector('#as-step');c.value=${torqueAt[0]};c.dispatchEvent(new Event('change'));
      const s=document.querySelector('#as-sub');s.value=${torqueAt[1]};s.dispatchEvent(new Event('change'));}`);
    const said=await evaluate(`(()=>{const e=[...document.querySelectorAll('#as-content .as-tools span')].find(x=>/^Tighten to /.test(x.textContent));if(!e)return null;
      e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return {text:e.textContent,shown:r.width>0&&r.top>=0&&r.bottom<=innerHeight,title:e.title};})()`);
    assert.ok(said && said.text==='Tighten to '+torqueAt[2]+' N·m' && said.shown && !said.title,'the torque in words, on the screen, no hover needed: '+JSON.stringify(said));
    // a click on one of the chapter's parts shows a very small panel at the bottom of the screen: the part's side view and its name, nothing more
    const row=await evaluate(`(()=>{const d=[...document.querySelectorAll('#as-extra details')].find(x=>x.querySelector('.as-parts li[data-members]'));if(!d)return null;
      d.open=true;const li=d.querySelector('.as-parts li[data-members]');li.scrollIntoView({block:'center'});const r=li.getBoundingClientRect();
      return {x:Math.round(r.left+Math.min(30,r.width/2)),y:Math.round(r.top+r.height/2),name:li.dataset.name,ids:JSON.parse(li.dataset.members)};})()`);
    assert.ok(row && row.name,'the chapter lists its parts');
    for(const type of ['mousePressed','mouseReleased'])await send('Input.dispatchMouseEvent',{type,x:row.x,y:row.y,button:'left',buttons:type==='mousePressed'?1:0,clickCount:1});
    await waitFor("!document.getElementById('as-part').hidden");
    const part=await evaluate(`(async()=>{const f=document.getElementById('as-part'),img=f.querySelector('img');if(img.src && !img.complete)await new Promise(r=>{img.onload=img.onerror=r;});
      const r=f.getBoundingClientRect(),c=BoardViewer.canvas.getBoundingClientRect(),d=document.getElementById('as-detail');
      return {name:f.querySelector('figcaption').textContent,shown:[...f.children].filter(k=>k.getClientRects().length).map(k=>k.tagName),side:img.naturalWidth>0 && /^data:image\\/png/.test(img.src),
        h:r.height,edges:[r.left-c.left,c.right-r.right,c.bottom-r.bottom].map(Math.round),sel:BoardViewer.selection(),free:BoardViewer.freeArea().height,ch:c.height,
        detail:d.hidden || !d.getClientRects().length ? true : d.getBoundingClientRect().bottom<=r.top+1};})()`);
    assert.equal(part.name,row.name,'the panel names the part');
    assert.deepEqual(part.shown,['IMG','FIGCAPTION'],'its side view and its name, nothing more');
    assert.ok(part.side,'the side view is drawn from the part\'s own shape');
    assert.ok(part.h>40 && part.h<=100,'a very small panel: '+part.h+' px');
    assert.ok(part.edges.every(e=>Math.abs(e)<=1),'at the bottom of the 3D view, across it: '+part.edges);
    assert.deepEqual(part.sel,row.ids,'the click chose the row\'s parts');
    assert.ok(part.free<=part.ch-part.h+1,'the 3D view frames in what the panel leaves: '+part.free+' of '+part.ch);
    assert.ok(part.detail,'the joint close-up stays above it');
    if(screenshots){const shot=await send('Page.captureScreenshot',{format:'png'});await writeFile(join(screenshots,'part-panel-'+width+'.png'),Buffer.from(shot.data,'base64'));}
    await evaluate("document.activeElement?.blur()");
    for(const type of ['keyDown','keyUp'])await send('Input.dispatchKeyEvent',{type,key:'Escape',code:'Escape',windowsVirtualKeyCode:27});
    await waitFor("document.getElementById('as-part').hidden && !BoardViewer.selection().length && BoardViewer.freeArea().height===BoardViewer.canvas.clientHeight");
    if(!mobile){          // the kit chosen on the Design page (its Configurations, as a hand does) is the guide's kit too
      const press=async sel=>{
        const p=await evaluate(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});e.scrollIntoView({block:'nearest'});const r=e.getBoundingClientRect();return {x:r.left+r.width/2,y:r.top+r.height/2};})()`);
        for(const type of ['mousePressed','mouseReleased'])await send('Input.dispatchMouseEvent',{type,x:p.x,y:p.y,button:'left',buttons:type==='mousePressed'?1:0,clickCount:1});
      };
      for(const kit of ['public','mine']){
        await press('#rail [data-ws=design]');await waitFor("BoardViewer.ws()==='design'");
        if(await evaluate("document.querySelector('#kin [data-ks=c]').getAttribute('aria-expanded')!=='true'"))await press('#kin [data-ks=c]');
        await press('#kit [data-v='+kit+']');
        await press('#rail [data-ws=assembly]');
        await waitFor("BoardViewer.ws()==='assembly' && BoardViewer.assemblyState()?.key==="+JSON.stringify(kit+'-frame'));
      }
    }
    console.log(width+'px: installed guard and drive plate visible through all five fasteners; one View dropdown, the torque in words, the part panel.');
  }
  await send('Emulation.setDeviceMetricsOverride',{width:1440,height:820,mobile:false,deviceScaleFactor:1});
  await send('Page.navigate',{url:board+'?viewport=inspector#ws=design'});
  await waitFor("window.BoardViewer?.ready && !!document.getElementById('feature-launch')");
  // (11 Dec: the timeline is closed when the page opens; its button opens it)
  await evaluate("document.querySelector('#feature-dock:not([hidden]) .tl-tracks') || document.getElementById('feature-launch').click()");
  await waitFor("document.querySelector('.tl-options select')?.options.length>1");
  assert.equal(await evaluate("document.querySelector('.tl-options select').value"),'','Opening Design leaves the timeline at assembly level');
  const sceneFits = `(() => {
    const v=BoardViewer,b=v.centre(),c=v.canvas;
    return Array.from({length:8},(_,i)=>v.toScreen(b.lo.map((n,k)=>i & (1<<k)?b.hi[k]:n)))
      .every(p=>p && p[0]>=0 && p[1]>=0 && p[0]<=c.clientWidth && p[1]<=c.clientHeight);
  })()`;
  await evaluate('BoardViewer.side.open(true,false);BoardViewer.home()');
  await waitFor('!BoardViewer.flying() && '+sceneFits);
  const camera=await evaluate('JSON.stringify(BoardViewer.viewpoint().app)');
  await evaluate("BoardViewer.select('mplate')");
  await waitFor("document.querySelector('.tl-options select').value==='mplate' && !!document.querySelector('.tl-marks [aria-current=true]')");
  assert.equal(await evaluate('JSON.stringify(BoardViewer.viewpoint().app)'),camera);
  assert.equal(await evaluate('BoardViewer.xray()'),null);
  assert.ok(await evaluate("document.querySelector('#panel').scrollHeight<=document.querySelector('#panel').clientHeight+1 && !!document.querySelector('#tl .is-selected [data-do=hide]')"));
  assert.ok(await evaluate("!document.querySelector('#view-presets,.cad-view-quick,#viso')"));
  const before=await evaluate('JSON.stringify(BoardViewer.cam)');
  const perspective=await evaluate('BoardViewer.state.ortho');
  await evaluate("document.querySelector('#vproj').click()");
  assert.equal(await evaluate('BoardViewer.state.ortho'),!perspective);
  assert.equal(await evaluate('JSON.stringify(BoardViewer.cam)'),before);
  await evaluate("document.querySelector('#vproj').click()");
  assert.equal(await evaluate('BoardViewer.state.ortho'),perspective);
  assert.equal(await evaluate('JSON.stringify(BoardViewer.cam)'),before);
  const pickCubeCell=async segments=>{
    const point=await evaluate(`(()=>{
      const r=document.querySelector('#vcs').getBoundingClientRect();
      for(let y=r.top;y<r.bottom;y+=2)for(let x=r.left;x<r.right;x+=2){
        const key=document.elementFromPoint(x,y)?.dataset?.k;
        if(key?.split('-').length===${segments})return {x,y,key};
      }
    })()`);
    assert.ok(point,'a visible '+segments+'-axis cube target');
    const {x,y,key}=point;
    await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',clickCount:1});
    await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',clickCount:1});
    await waitFor('BoardViewer.state.view==='+JSON.stringify(key)+' && !BoardViewer.flying()');
    assert.equal(await evaluate('BoardViewer.state.ortho'),perspective);
  };
  await pickCubeCell(3);
  await pickCubeCell(2);
  await pickCubeCell(1);
  await evaluate("document.querySelector('#pclose').click()");
  // (11 Dec: no 'No selection' box) clearing empties the selection; the Inspector stays its quiet title line instead of vanishing
  assert.ok(await evaluate("!BoardViewer.selection().length && !/No selection/.test(document.querySelector('#panel').textContent) && !document.querySelector('#pzoom')"));
  const designView=await evaluate('BoardViewer.viewpoint()');
  assert.equal(perspective,false,'Design opens in perspective');
  await evaluate(`(() => {
    const field=document.querySelector('#q'); field.value='front rim';
    field.dispatchEvent(new Event('input'));
    document.querySelector('#qres [data-i]').click();
  })()`);
  // (10 Dec, the one selection: a Find result selects its part and never X-rays it or moves the camera)
  await waitFor("BoardViewer.selection().join()==='frim' && !BoardViewer.flying()");
  assert.equal(await evaluate('BoardViewer.xray()'),null,'Find selects, it does not X-ray');
  // (11 Dec: the groups are the board's sections) the front rim's row is one part: its name, then its eye (a count shows only on a row of several)
  assert.deepEqual(await evaluate("[...document.querySelector('#tl .is-selected').children].slice(-2).map(n=>n.dataset.do||n.className)"),['sel','hide']);
  await evaluate("document.querySelector('#tl .is-selected [data-do=sel]').dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,button:2}));document.querySelector('#component-menu [data-cmd=transparent]').click()");
  assert.ok((await evaluate('BoardViewer.see()')).includes('frim'));
  await evaluate("document.querySelector('#tl .is-selected [data-do=sel]').dispatchEvent(new KeyboardEvent('keydown',{key:'F10',shiftKey:true,bubbles:true}));document.querySelector('#component-menu [data-cmd=transparent]').click();document.querySelector('#tl .is-selected [data-do=sel]').click()");
  assert.deepEqual(await evaluate('[BoardViewer.selection().join(),BoardViewer.xray()]'),['frim',null],'a row click selects (10 Dec: selecting never X-rays)');
  await evaluate("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))");
  assert.deepEqual(await evaluate('BoardViewer.viewpoint().app'),designView.app);
  await evaluate("BoardViewer.setView('right');BoardViewer.canvas.focus()");
  await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');
  assert.equal(await evaluate("!!document.querySelector('#tl [data-do=mode],#tl [data-do=menu]')"),false);
  const fork=await evaluate(`(()=>{
    const v=BoardViewer,b=v.box(['leg_r']),r=v.canvas.getBoundingClientRect();
    const corners=Array.from({length:8},(_,mask)=>v.toScreen(b.lo.map((value,i)=>mask&(1<<i)?b.hi[i]:value)));
    return [0,1].map((k)=>[Math.min(...corners.map(p=>p[k])),Math.max(...corners.map(p=>p[k]))].map(n=>n+(k?r.top:r.left)));
  })()`);
  // (10 Dec) the list of the components under the cursor opens on an Alt-click (or a still press of 500 ms), no longer on a held Cmd/Ctrl;
  // it stays open until a choice, Esc or a click elsewhere. Hovering a row previews it in X-ray; choosing one selects it (never X-rays it).
  const altClick=async p=>{for(const type of ['mousePressed','mouseReleased'])await send('Input.dispatchMouseEvent',{type,...p,button:'left',buttons:type==='mousePressed'?1:0,clickCount:1,modifiers:1});};
  const closeList=()=>send('Input.dispatchKeyEvent',{type:'keyDown',key:'Escape',code:'Escape',windowsVirtualKeyCode:27}).then(()=>send('Input.dispatchKeyEvent',{type:'keyUp',key:'Escape',code:'Escape',windowsVirtualKeyCode:27}));
  let through=[],point;
  for(const [u,v] of [[.5,.8],[.5,.5],[.5,.2],[.75,.8],[.25,.8],[.25,.5],[.75,.5]]){
    point={x:Math.round(fork[0][0]+u*(fork[0][1]-fork[0][0])),y:Math.round(fork[1][0]+v*(fork[1][1]-fork[1][0]))};
    await send('Input.dispatchMouseEvent',{type:'mouseMoved',...point});
    await altClick(point);
    await waitFor("!document.querySelector('#depth-menu').hidden");
    through=await evaluate("[...document.querySelectorAll('#depth-menu .depth-item')].map(e=>e.dataset.id)");
    if(through.includes('leg_r') && through.includes('frim') && through.includes('leg_l'))break;
    await closeList();
  }
  assert.ok(through.indexOf('leg_r')>=0 && through.indexOf('leg_r')<through.indexOf('frim') && through.indexOf('frim')<through.indexOf('leg_l'),'fork and wheel in physical depth order: '+through);
  const oldView=await evaluate('BoardViewer.viewpoint()');
  for(const part of ['leg_r','frim','leg_l']){
    const coords=await evaluate(`(()=>{const b=document.querySelector('#depth-menu [data-id="'+${JSON.stringify(part)}+'"] [data-depth=select]').getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}})()`);
    await send('Input.dispatchMouseEvent',{type:'mouseMoved',...coords});
    assert.equal(await evaluate('BoardViewer.xray()'),part);
    assert.deepEqual(await evaluate('BoardViewer.viewpoint().app'),oldView.app);
    assert.equal(await evaluate('BoardViewer.viewpoint().selected'),oldView.selected);
  }
  await closeList();
  assert.ok(await evaluate("document.querySelector('#depth-menu').hidden"));
  assert.deepEqual(await evaluate('BoardViewer.viewpoint()'),oldView);
  await send('Input.dispatchMouseEvent',{type:'mouseMoved',...point});await altClick(point);
  await waitFor("!document.querySelector('#depth-menu').hidden");
  await evaluate("document.querySelector('#depth-menu [data-id=leg_r] [data-depth=hide]').click();document.querySelector('#depth-menu [data-id=leg_l] [data-depth=select]').click()");
  assert.deepEqual(await evaluate('[BoardViewer.selection().join(),BoardViewer.xray()]'),['leg_l',null],'the chosen row is the selection');
  assert.ok((await evaluate('BoardViewer.viewpoint().hidden')).includes('leg_r'));
  // The actual picked fork surface belongs to this saved three-component selection.
  const contextParts=['leg_r','frim','leg_l'];
  const contextView={...oldView,selected:'leg_r',review:{...oldView.review,selection:contextParts}};
  await evaluate('BoardViewer.setViewpoint('+JSON.stringify(contextView)+')');
  await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');
  // (9 Dec) a live dashboard's work markers (an agent's 'Editing <part>' rings) can sit on the test's pick point: hide them here.
  await evaluate("document.querySelector('#wm')?.style.setProperty('display','none')");
  for(const type of ['mousePressed','mouseReleased'])await send('Input.dispatchMouseEvent',{type,...point,button:'right',clickCount:1});
  await waitFor("!document.querySelector('#component-menu').hidden");
  assert.deepEqual(await evaluate('BoardViewer.viewpoint().review.selection'),contextParts);
  assert.deepEqual(await evaluate("[...document.querySelectorAll('#component-menu button[data-cmd]')].map(b=>b.dataset.cmd).filter(c=>['hide','isolate','transparent','xray'].includes(c)).sort()"),['hide','isolate','transparent','xray']);
  await evaluate("document.querySelector('#component-menu [data-cmd=hide]').click()");
  assert.ok(contextParts.every(id=>!oldView.hidden.includes(id)));
  assert.deepEqual(await evaluate('BoardViewer.viewpoint().hidden'),[...oldView.hidden,...contextParts]);
  await evaluate('BoardViewer.setViewpoint('+JSON.stringify(designView)+')');
  console.log('Selection, camera fit and independent projection toggle passed.');
  await evaluate(`BoardViewer.select('frim');document.querySelector('#tl .is-selected [data-do=sel]').click();
    const search=document.querySelector('#q');search.value='mplate';search.dispatchEvent(new Event('input'));
    document.querySelector('#qres [data-i]').dispatchEvent(new MouseEvent('click',{bubbles:true,shiftKey:true}));
    document.querySelector('#vt [data-tool=move]').click();`);
  assert.deepEqual(await evaluate('BoardViewer.viewpoint().review.selection'),['frim','mplate']);
  const beforeMove=await evaluate("['frim','mplate'].map(id=>BoardViewer.box([id]).lo)");
  await evaluate("const moveField=document.querySelector('#gf0');moveField.value=15;moveField.dispatchEvent(new Event('input',{bubbles:true}));BoardViewer.canvas.focus()");
  const afterMove=await evaluate("['frim','mplate'].map(id=>BoardViewer.box([id]).lo)");
  for(const [j,point] of afterMove.entries())for(let i=0;i<3;i++)assert.ok(Math.abs(point[i]-beforeMove[j][i]-(i===0?15:0))<.001);
  const modifiers=(await evaluate("/Mac/.test(navigator.platform)"))?4:2;          // (Cmd on a Mac, else Ctrl)
  for(const [letter,command] of [['c','Copy'],['v','Paste']]){
    const code='Key'+letter.toUpperCase();
    await send('Input.dispatchKeyEvent',{type:'rawKeyDown',key:letter,code,modifiers,commands:[command]});
    await send('Input.dispatchKeyEvent',{type:'keyUp',key:letter,code});
  }
  await waitFor('BoardViewer.viewpoint().review.copies.length===2');
  const movedReview=await evaluate(`(async()=>{
    const blob=await (await fetch(BoardViewer.reviewImage(null,480))).blob();
    const saved=CADReviewImage.read(await blob.arrayBuffer());
    document.querySelector('#review-clear').click();
    const transfer=new DataTransfer();transfer.items.add(new File([blob],'review.png',{type:'image/png'}));
    const input=document.querySelector('#review-file');input.files=transfer.files;input.dispatchEvent(new Event('change'));
    return saved.review;
  })()`);
  await waitFor("document.querySelector('#review-status').textContent.startsWith('Opened')");
  assert.deepEqual(await evaluate('BoardViewer.viewpoint().review'),movedReview);
  assert.ok(await evaluate("BoardViewer.parts.every(p=>!p.reviewSource)"));
  await evaluate("document.querySelector('#review-clear').click();BoardViewer.setViewpoint("+JSON.stringify(designView)+")");
  console.log('Multi-selection, group Move, clipboard copies and portable review image passed.');

  await evaluate('('+instrumentRenderer.toString()+')()');
  await evaluate("BoardViewer.hide(['bguard']);BoardViewer.isolate(['drv']);BoardViewer.setSection(true);BoardViewer.setTool('rotate')");
  await evaluate("window.initialRenderer=BoardViewer;window.initialCanvas=BoardViewer.canvas;document.querySelector('#print-workspace').click()");
  // (12 Dec, demo audit MF20) the board's Manufacturing opens on All methods (3D printing first came with the unverified work of 6-8 Dec): the
  // print model below is 3D printing's, chosen with its tab
  await waitFor("document.querySelector('#method-tab-printing') && !document.querySelector('#ws-manufacturing [data-shop=workspace]').inert");
  await evaluate("document.querySelector('#method-tab-printing').click()");
  // (13 Dec, the Manufacturing layout: the methods as cards, the chosen method's components in the COMPONENTS dock under the 3D view)
  await waitFor("document.querySelector('#method-tab-printing[aria-selected=true]') && document.querySelectorAll('#print-parts button[data-part]').length>0 && window.BoardViewer===initialRenderer");
  const checkPrintModel=async()=>{
    assert.ok(await evaluate("BoardViewer.canvas===initialCanvas && document.querySelector('#print-workspace').getAttribute('aria-pressed')==='true'"),'the same canvas, the Manufacturing rail icon pressed');
    assert.ok(await evaluate("BoardViewer.canvas.getBoundingClientRect().height>100 && getComputedStyle(BoardViewer.canvas).visibility==='visible'"));
    assert.ok(await evaluate("document.querySelector('#ws-manufacturing').clientHeight>100"),'the Manufacturing panel shows');
    assert.ok(await evaluate("document.querySelectorAll('#print-parts button[data-part]').length===Number(document.querySelector('#method-tab-printing').dataset.count)"),'the 3D printing card counts the rows its list shows');
  };
  const printIds=await evaluate(`(async()=>{
    const timeline=await (await fetch('/p/folding-board/history/timeline?'+new URLSearchParams({design:BOARD.review.design,signature:BOARD.assembly.cadSignature}))).json();
    const plan=await (await fetch('/p/folding-board/manufacturing/state?'+new URLSearchParams({rev:timeline.revision,kit:BoardViewer.viewpoint().kit}))).json();
    return plan.rows.filter(r=>r.additive || (r.prototype && r.selected)).map(r=>r.id).filter(id=>BoardViewer.has(id));          // (14 Dec: a 3D printed component is orange whether or not it is on the beds now)
  })()`);
  await evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');
  await evaluate('checkPrintMeshes('+JSON.stringify(printIds)+')');
  await checkPrintModel();
  assert.ok(await evaluate("!BoardViewer.sec.on && BoardViewer.tool()==='select'"),'Manufacturing opens on the complete part shapes');
  await evaluate("document.querySelector('#print-parts button[data-part]').click()");
  assert.equal(await evaluate("document.querySelector('#print-parts button[data-part]').getAttribute('aria-pressed')"),'true');
  await evaluate("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))");
  // (10-11 Dec) a Manufacturing item selects its part: it keeps every printed part solid (the selection only tints and outlines), so the
  // chosen one shows in its own colour with the selection's tint and the other printed parts stay orange
  const chosen=await evaluate("document.querySelector('#print-parts button[data-part]').dataset.part");
  assert.deepEqual(await evaluate('BoardViewer.selection()'),[chosen]);
  await evaluate('checkPrintMeshes('+JSON.stringify(printIds.filter(id=>id!==chosen))+')');
  // (10 Dec, one selection for every list) a plain click on the selected row keeps it; Cmd-click (Ctrl elsewhere) toggles it off
  await evaluate("const mac=/Mac/.test(navigator.platform);document.querySelector('#print-parts button[data-part]').dispatchEvent(new MouseEvent('click',{bubbles:true,metaKey:mac,ctrlKey:!mac}))");
  assert.equal(await evaluate("document.querySelector('#print-parts button[data-part]').getAttribute('aria-pressed')"),'false');
  await evaluate("document.querySelector('#vt [data-tool=measure]').click()");
  const targets=await evaluate(`(()=>{
    const viewer=BoardViewer, canvas=viewer.canvas, rect=canvas.getBoundingClientRect(), points=[];
    for(const button of document.querySelectorAll('#print-parts button[data-part]')){
      const xy=viewer.toScreen(viewer.anchor(button.dataset.part));
      const x=Math.round(xy[0])+rect.left, y=Math.round(xy[1])+rect.top;
      if(document.elementFromPoint(x,y)!==canvas)continue;
      const hit=viewer.raycast(x-rect.left,y-rect.top);
      if(hit && (!points.length || Math.hypot(...hit.world.map((v,i)=>v-points[0].world[i]))>5))points.push({x,y,world:hit.world});
      if(points.length===2)break;
    }
    return points;
  })()`);
  assert.equal(targets.length,2,'two visible CAD surfaces');
  for(const {x,y} of targets){
    await send('Input.dispatchMouseEvent',{type:'mousePressed',x,y,button:'left',clickCount:1});
    await send('Input.dispatchMouseEvent',{type:'mouseReleased',x,y,button:'left',clickCount:1});
  }
  const length=Math.hypot(...targets[0].world.map((v,i)=>v-targets[1].world[i]));
  assert.ok(Math.abs(await evaluate('BoardViewer.measures()[0]')-length)<.05,'native ruler measures the picked CAD surfaces');
  await evaluate("document.querySelector('#secb').click()");
  await waitFor("BoardViewer.sec.on && !!document.querySelector('#gz .secp')");
  await evaluate("document.querySelector('#secb').click()");
  await send('Emulation.setDeviceMetricsOverride',{width:821,height:600,mobile:false,deviceScaleFactor:1});
  await waitFor('BoardViewer.canvas.clientWidth>=320 && BoardViewer.canvas.clientWidth<=821 && '+sceneFits);
  await checkPrintModel();
  await send('Emulation.setDeviceMetricsOverride',{width:390,height:844,mobile:true,deviceScaleFactor:1});
  await waitFor("BoardViewer.canvas.clientWidth===390");
  await checkPrintModel();
  await evaluate("const menu=document.querySelector('#as-mobile');menu.value='assembly';menu.dispatchEvent(new Event('change'))");
  assert.ok(await evaluate("BoardViewer===initialRenderer && document.querySelector('#ws-manufacturing').hidden"),'Assembly from the phone menu: the same renderer, Manufacturing hidden');
  assert.ok(await evaluate("!BoardViewer.sec.on && !BoardViewer.measures().length"),'Assembly starts with the complete station');
  const jointSub=Math.min(3,await evaluate("BOARD.assembly.story.variants['mine-frame'][1].ops.length-1"));          // (9 Dec: merged steps, fewer of them)
  await evaluate(`{const c=document.querySelector('#as-step');c.value=1;c.dispatchEvent(new Event('change'));
    const sub=document.querySelector('#as-sub');sub.value=${jointSub};sub.dispatchEvent(new Event('change'));
    document.querySelector('#as-explode').click();document.querySelector('#vproj').click();}`);
  const activeJoint="({chapter:document.querySelector('#as-step').value, step:document.querySelector('#as-sub').value, " +
    "amount:document.querySelector('#as-explode').getAttribute('aria-pressed'),projection:BoardViewer.state.ortho,camera:BoardViewer.viewpoint().app})";
  const lastJoint=await evaluate(activeJoint);
  // A slow workshop must leave the last plan and CAD visible, with its actions disabled until revalidated.
  await evaluate(`window.lastPrintCard=document.querySelector('#print-parts table.mfg-table');
    const originalFetch=window.fetch.bind(window);
    window.fetch=(url,...options)=>{
      if(!String(url).includes('/manufacturing/state?'))return originalFetch(url,...options);
      window.fetch=originalFetch;
      return new Promise((resolve,reject)=>{window.releasePrintRead=()=>originalFetch(url,...options).then(resolve,reject);});
    };`);
  await evaluate("menu.value='manufacturing';menu.dispatchEvent(new Event('change'))");
  await waitFor("typeof releasePrintRead==='function'");
  // (13 Dec: the new layout draws the method's list again from the model it holds: what must hold is what the owner sees, the last list still shown)
  assert.ok(await evaluate(`document.querySelector('#ws-manufacturing [data-shop=workspace]').inert &&
    lastPrintCard && !!document.querySelector('#print-parts table.mfg-table') &&
    BoardViewer===initialRenderer && document.querySelectorAll('#print-parts button[data-part]').length>0`),'a slow workshop read keeps the last list and the CAD, its actions disabled: '+JSON.stringify(await evaluate(`({inert:document.querySelector('#ws-manufacturing [data-shop=workspace]').inert,same:lastPrintCard===document.querySelector('#print-parts table.mfg-table'),renderer:BoardViewer===initialRenderer,rows:document.querySelectorAll('#print-parts button[data-part]').length})`)));
  await evaluate("releasePrintRead()");
  await waitFor("!document.querySelector('#ws-manufacturing [data-shop=workspace]').inert && !!document.querySelector('#print-parts table.mfg-table')");
  await evaluate("menu.value='assembly';menu.dispatchEvent(new Event('change'))");
  assert.deepEqual(await evaluate(activeJoint),lastJoint,'return to the exact joint, position and view');
  assert.equal(await evaluate("new URLSearchParams(location.hash.slice(1)).get('step')"),String(jointSub+1),'a shared link selects that joint');
  await evaluate("document.querySelector('#as-mobile').value='design';document.querySelector('#as-mobile').dispatchEvent(new Event('change'))");
  assert.ok(await evaluate("BoardViewer.viewpoint().hidden.includes('bguard') && BoardViewer.isolated().includes('drv')"),'Design visibility survives the round trip');
  assert.ok(await evaluate("BoardViewer.sec.on && BoardViewer.tool()==='rotate' && !BoardViewer.measures().length"),'Design inspection state survives the round trip');
  console.log('Manufacturing shares the live CAD renderer and highlighted print parts on desktop and phone.');
  await send('Page.navigate',{url:board+'?viewport=kit-regression#ws=design'});
  await waitFor("window.BoardViewer?.ready && document.querySelectorAll('#tl .tr').length>1");          // (11 Dec: the tree's groups are the board's sections; no grouping select)
  const check=await evaluate(`(async()=>{
    const v=BoardViewer,cam=()=>JSON.stringify(v.cam),a=cam();
    v.setKit('public');await new Promise(r=>setTimeout(r,500));
    if(a!==cam() || v.xray())throw Error('Camera changed during kit switch');
    v.setKit('mine');
    // (12 Dec: the BOM view merged into Manufacturing) the BOM is Manufacturing's All components, drawn once its model is read
    const until=async(f,what)=>{for(let i=0;i<600;i++){if(f())return;await new Promise(r=>setTimeout(r,150));}throw Error('Timed out: '+what);};
    const bom=()=>document.querySelector('#print-parts table.mfg-table[aria-label="All components"]');
    const toManufacturing=async()=>{
      document.querySelector('#print-workspace').click();
      await until(()=>document.querySelector('#method-tab-all') && !document.querySelector('#ws-manufacturing [data-shop=workspace]').inert,'the methods');
      if(document.getElementById('manufacturing-panel').dataset.method!=='all')document.querySelector('#method-tab-all').click();
      await until(bom,'the BOM');
    };
    await toManufacturing();
    const row=Array.from(document.querySelectorAll('#print-parts button[data-members]')).find(r=>JSON.parse(r.dataset.members).length>1);
    v.select(JSON.parse(row.dataset.members)[1]);
    if(!row.matches('.is-partial'))throw Error('Grouped component selection');          // (10 Dec: a row with some of its parts selected is partial)
    // (13 Dec) no kit choice in Manufacturing: it lists the kit (public or real) chosen on the Design page
    if(document.querySelector('#ws-manufacturing [data-kit],#ws-manufacturing .mfg-kit'))throw Error('A kit choice in Manufacturing');
    const designKit=async kit=>{document.querySelector('#rail [data-ws=design]').click();document.querySelector('#kit [data-v='+kit+']').click();await toManufacturing();};
    await designKit('public');
    await until(()=>v.viewpoint().kit==='public' && bom() && /NPB-240-48TB/.test(document.querySelector('#ws-manufacturing').innerText),'the public kit BOM');
    const txt=document.querySelector('#ws-manufacturing').innerText;
    if(!txt.includes('NPB-240-48TB')||!txt.includes('M12A-04BMMM')||txt.includes('Needs attention'))throw Error('Public kit BOM');
    await designKit('mine');
    await until(()=>v.viewpoint().kit==='mine' && bom() && !/NPB-240-48TB/.test(document.querySelector('#print-parts').textContent),"the personal kit's BOM");          // (a template literal: no backslash quote in the page's code)
    if(document.querySelector('#print-parts').textContent.includes('NPB-240-48TB'))throw Error('Public charger in personal BOM');
    v.side.open(true,false);v.side.tab('activity');
    return [document.querySelector('#kpb')===null,!!document.querySelector('#side #pane-activity')];
  })()`);
  // (11 Dec: NEEDS YOU holds only what the owner can act on, its own check is check_needs_inplace: here only that Activity opens)
  assert.deepEqual(check,[true,true]);
  await evaluate("document.querySelector('[data-ws=analysis]').click()");
  assert.ok(await evaluate("!document.querySelector('#ws-analysis').innerText.includes('Orange · applied load')"));
  await evaluate("document.querySelector('#print-workspace').click()");
  await waitFor("document.querySelectorAll('#ws-manufacturing [role=tab]').length===6");          // (10 Dec, layout: the making methods only; the catalog shops are in the BOM)
  await evaluate("document.querySelector('#method-tab-laser').click()");
  // (13 Dec: a card chooses its method; its components fill the COMPONENTS dock, its rules and suppliers are in its settings pop-up)
  await waitFor("document.querySelector('#method-tab-laser').getAttribute('aria-selected')==='true' && document.querySelectorAll('#print-parts button[data-part]').length>0 && /laser/i.test(document.querySelector('#mfg-dock')?.textContent||'')");
  await evaluate("document.querySelector('#method-tab-laser').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowDown',bubbles:true}))");
  await waitFor("document.querySelector('#method-tab-bend').getAttribute('aria-selected')==='true'");
  await evaluate("document.querySelector('#method-tab-all').click()");
  // (12 Dec: a table, not lists) All components is the BOM's one table: each line says its method
  await waitFor("document.querySelectorAll('#print-parts table.mfg-table').length===1 && document.querySelector('#print-parts table.mfg-table[aria-label=\"All components\"]') && document.querySelector('#print-parts').textContent.includes('Bending') && document.querySelector('#print-parts').textContent.includes('Laser cutting')");
  console.log('Passed kit camera, grouped BOM pick, kit purchasing, Activity, Analysis, manufacturing tabs and keyboard navigation');
  assert.deepEqual(errors,[]);
} finally {
  ws?.close();child.kill('SIGTERM');
  await exited;await rm(profile,{recursive:true,force:true,maxRetries:4,retryDelay:200});
}
