'use strict';
const byId = id => document.getElementById(id);
const scope = document.querySelector('meta[name="scope"]').content;
const token = document.querySelector('meta[name="project-token"]').content;
const pid = location.pathname.split('/')[2];
const base = '/p/' + pid + '/';
const projectURL = id => '/p/' + encodeURIComponent(id) + '/';
// (10 Dec, layout) the brief is a pop-up on the project page: /p/<id>/?brief=<section>; (13 Dec) the board is a project like any other: its page is
// /p/folding-board/ too, and '/' opens this page on every device (serve.py)
const briefURL = (id, section = 'open') => projectURL(id) + '?brief=' + section;
const element = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
function report(message) {
  byId('error').textContent = message;
  byId('error').hidden = !message;
}
async function request(path, data, extra = {}) {
  const options = data === undefined ? {} : {method:'POST', headers:{'Content-Type':'application/json','X-Project-Token':token,...extra}, body:JSON.stringify(data)};
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'Request failed. Please try again.');
  return result;
}
function action(node, event, fn) {
  node.addEventListener(event, async e => {
    e.preventDefault();
    const button = e.submitter || (node.tagName === 'BUTTON' ? node : null);
    if (button) button.disabled = true;
    report('');
    try { await fn(e); } catch (err) { report(err.message); }
    finally { if (button) button.disabled = false; }
  });
}
let lastLibrary = '';
function icon(name){return UIKit.element(name,{class:'pi'});}          // (15 Dec: the kit's icons, ui-kit.js)
function table(labels){
  const t=element('table',undefined,'project-table'),row=t.createTHead().insertRow();
  for(const name of labels){const th=element('th',name);th.scope='col';row.append(th);}
  t.createTBody();return t;
}
// (12 Dec, D12) archiving hides a project from this list; the Archived list at the bottom restores it (nothing else changes)
function shelve(p,archived){
  const b=element('button',archived?undefined:'Restore','btn'+(archived?' ib lib-archive':' lib-restore'));b.type='button';
  if(archived){b.append(icon('archive'));b.title='Archive';}
  b.setAttribute('aria-label',(archived?'Archive ':'Restore ')+p.name);
  action(b,'click',async()=>{await request('/projects/archive',{id:p.id,archived});lastLibrary='';await refresh();});
  return b;
}
// (13 Dec) projects can be deleted, not only archived or restored: Delete beside Restore asks first
// (Cancel has the focus); the server deletes the project with everything only it has (projects.delete). The board has none.
function removal(p){
  const b=element('button','Delete','btn lib-delete');b.type='button';b.setAttribute('aria-label','Delete '+p.name);
  action(b,'click',async()=>{
    if(!await BoardDialogs.confirm('Delete '+p.name+'?',{detail:'It is deleted with everything in it. This cannot be undone.',ok:'Delete',origin:b}))return;
    await request('/projects/delete',{id:p.id});lastLibrary='';await refresh();
  });
  return b;
}
function projectLink(p){
  const a=element('a',undefined,'card');a.href=p.revision || p.entries?projectURL(p.id):briefURL(p.id);
  const preview=p.modelPreview || (p.preview?projectURL(p.id)+'media/'+p.preview+'?preview=1':'');
  const fallback=element('span',undefined,'lib-icon');fallback.append(icon('folder'));
  if(preview){const im=element('img');im.alt='';im.loading='lazy';im.src=preview;im.onerror=()=>im.replaceWith(fallback);a.append(im);}else a.append(fallback);
  a.append(element('strong',p.name));return a;
}
function libraryCards(rows){
  const snapshot=JSON.stringify(rows);
  if(snapshot===lastLibrary)return;
  lastLibrary=snapshot;
  if(!rows.length){          // (12 Dec) a fresh install: say what to do first instead of an empty table
    const note=element('div',undefined,'first-run');
    note.append(element('p','No projects yet. Press New project and show what you want to build.'),
      element('p','The example project, a folding electric board, appears here once its page is built: see "The example" in README.md.'));
    byId('cards').replaceChildren(note);return;
  }
  const t=table(['Project','References','Needs you','']);t.classList.add('lib-active');
  for(const p of rows.filter(p=>!p.archived)){
    const row=t.tBodies[0].insertRow();row.dataset.project=p.id;
    row.insertCell().append(projectLink(p));row.insertCell().textContent=p.reference_count||'—';
    const last=row.insertCell();
    if(p.pending){const link=element('a',p.pending+' pending');link.href=briefURL(p.id,'measurements');last.append(link);}
    else last.textContent='—';
    row.insertCell().append(shelve(p,true));
  }
  const shelved=rows.filter(p=>p.archived),parts=[t];
  if(shelved.length){
    const box=element('section',undefined,'lib-archived');box.id='archived';box.append(element('h2','Archived'));
    const list=table(['Project','']);
    for(const p of shelved){
      const row=list.tBodies[0].insertRow();row.dataset.project=p.id;row.insertCell().append(projectLink(p));
      const acts=row.insertCell();acts.append(shelve(p,false));if(p.id!=='folding-board')acts.append(removal(p));
    }
    box.append(list);parts.push(box);
  }
  byId('cards').replaceChildren(...parts);
}
function reference(e) {
  const card = element('article',undefined,'entry');
  if (e.kind === 'note') {
    card.append(element('p',e.content));
  } else {
    const src = base+'media/'+e.id;
    const player = element(e.mime.startsWith('video/')?'video':'img');
    if (player.tagName === 'VIDEO') { player.controls=true; player.playsInline=true; player.preload='metadata'; }
    else { player.loading='lazy'; player.alt=e.content; }
    player.src=src+(player.tagName==='IMG'?'?preview=1':'');
    const open=element('a',e.content); open.href=src;
    card.append(player,open,element('small',' · '+(e.size/1048576).toFixed(1)+' MiB'));
  }
  return card;
}
function question(q){
  return ProjectMeasurements.form(q,base,async answer=>{
    try{await request(base+'answer',answer);}finally{await refresh();}
  });
}
// Keep playing videos and partly typed measurements mounted across phone updates.
function reconcile(container, rows, render) {
  const keep=new Set();
  rows.forEach((row,index)=>{
    keep.add(row.id);
    let node=container.querySelector('[data-key="'+row.id+'"]');
    const revision=String(row.revision || 0);
    if(!node || node.dataset.revision!==revision){
      const next=render(row); next.dataset.key=row.id; next.dataset.revision=revision;
      if(node) node.replaceWith(next); node=next;
    }
    if(container.children[index]!==node) container.insertBefore(node,container.children[index] || null);
  });
  for(const node of [...container.children]) if(!keep.has(node.dataset.key)) node.remove();
}
let sequence=0,projectData,editingNote=false;
function answeredTable(rows){
  const wrap=byId('answered'),signature=JSON.stringify(rows);
  if(wrap.dataset.rows===signature)return;
  wrap.dataset.rows=signature;wrap.replaceChildren();if(!rows.length)return;
  const t=table(['Saved measurement','Value','']);
  for(const q of rows){
    const tr=t.tBodies[0].insertRow();tr.insertCell().textContent=q.title;tr.insertCell().textContent=ProjectMeasurements.reading(q.value,q.answer_unit);
    const cell=tr.insertCell(),button=element('button','Edit','btn');button.type='button';button.setAttribute('aria-label','Edit '+q.title);cell.append(button);
    const editRow=t.tBodies[0].insertRow(),editCell=editRow.insertCell();editCell.colSpan=3;editRow.hidden=true;
    button.onclick=()=>{editRow.hidden=!editRow.hidden;button.setAttribute('aria-expanded',String(!editRow.hidden));if(!editRow.hidden){if(!editCell.firstChild)editCell.append(question(q));editCell.querySelector('input').focus();}};
  }
  wrap.append(t);
}
// ---- DEVICES (13 Dec) at the right of the projects page: the paired devices (serve.py GET /api/devices), each with when it was last seen and Remove
// (asks first: POST /api/devices/revoke); on this Mac the pairing code as a QR to connect another device (POST /api/devices/pair: one use, 30 minutes;
// a new one before it ends and once a device used it). The dashboard's Settings, DEVICES pairs the same way. Calls with the dashboard's token
// (<meta name="board-token">, this page only).
const boardToken=document.querySelector('meta[name="board-token"]')?.content||'';
let devices=null,devicesBusy=false,pairLink=null,pairBusy=false,pairRetry=0,deviceRows='',pressing=false;
const ago=t=>{const s=Math.max(0,Date.now()/1000-(+t||0));return s<60?'just now':s<3600?Math.floor(s/60)+' min ago':s<86400?Math.floor(s/3600)+' h ago':Math.floor(s/86400)+(s<172800?' day ago':' days ago');};
const hhmm=t=>{const d=new Date(t*1000);return String(d.getHours()).padStart(2,'0')+':'+String(d.getMinutes()).padStart(2,'0');};
function deviceError(message){byId('device-error').textContent=message;byId('device-error').hidden=!message;}
async function boardPost(path,data){
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':boardToken},body:JSON.stringify(data)});
  const result=await response.json().catch(()=>({}));
  if(!response.ok)throw new Error(result.error||'Request failed. Please try again.');
  return result;
}
function deviceList(){
  if(pressing)return;          // (a press on Remove is never drawn over: the list is drawn when it ends)
  const rows=(devices.devices||[]).map(d=>[d.id,d.name,(d.id===devices.me?'This device · ':'')+'Seen '+ago(d.seen||d.t)]),signature=JSON.stringify(rows);
  if(signature===deviceRows)return;
  deviceRows=signature;
  if(!rows.length){byId('device-list').replaceChildren(element('li','No devices connected yet.','device-none'));return;}
  byId('device-list').replaceChildren(...rows.map(([id,name,seen])=>{
    const row=element('li'),text=element('div'),remove=element('button','Remove','btn');row.dataset.device=id;
    text.append(element('strong',name),element('small',seen));
    remove.type='button';remove.setAttribute('aria-label','Remove '+name);remove.onclick=()=>removeDevice(id,name,remove);
    row.append(text,remove);return row;
  }));
}
async function removeDevice(id,name,origin){
  const self=id===devices?.me;
  if(!await BoardDialogs.confirm('Remove '+name+'?',{detail:'It will no longer open your projects. To connect it again, scan a new code.',ok:'Remove',origin}))return;
  try{devices=await boardPost('/api/devices/revoke',{id});deviceError('');}
  catch(err){deviceError(err.message);return;}
  if(self){location.reload();return;}          // (this device removed itself: it is not paired any more)
  showDevices();
}
async function makePairing(){
  if(pairBusy||Date.now()<pairRetry)return;
  pairBusy=true;
  try{
    const reply=await boardPost('/api/devices/pair',{}),code=qrSVG(reply.links[0]);
    if(!code)throw new Error('The code could not be drawn.');
    pairLink=reply;byId('qr').innerHTML=code;byId('pair-exp').textContent='One use, until '+hhmm(reply.exp)+'.';deviceError('');
    // (13 Dec, the installable app) the same pairing as 6 characters to type: an app on a phone's home screen keeps its own cookies, so it pairs on its
    // 'Not paired' page with this code (one use with the QR's link, the same expiry); the line on how to install shows with it
    byId('pair-code').textContent=reply.short?reply.short.slice(0,3)+' '+reply.short.slice(3):'';byId('pair-short').hidden=byId('install-line').hidden=!reply.short;
  }catch(err){
    pairLink=null;pairRetry=Date.now()+30000;byId('qr').replaceChildren(icon('phone'));byId('pair-exp').textContent='';byId('pair-code').textContent='';byId('pair-short').hidden=byId('install-line').hidden=true;deviceError(err.message);
  }finally{pairBusy=false;}
}
function showDevices(){
  if(!devices)return;
  deviceList();
  byId('pairing').hidden=!devices.mac;byId('wifi-off').hidden=!!devices.lan?.on;          // (only this Mac makes a code)
}
async function loadDevices(){
  if(devicesBusy)return;
  devicesBusy=true;
  try{
    const response=await fetch('/api/devices',{cache:'no-store'}),data=await response.json();
    if(!response.ok)throw new Error(data.error||'The devices could not be read.');
    const known=new Set((devices?.devices||[]).map(d=>d.id)),joined=!!devices&&data.devices.some(d=>!known.has(d.id));
    devices=data;showDevices();
    if(data.mac&&(!pairLink||pairLink.exp*1000<Date.now()+60000||joined))await makePairing();
  }finally{devicesBusy=false;}
}
// (13 Dec) Settings open from the projects page too, with the devices in them: the gear beside the light/dark switch opens the builder's Settings
// (settings.js), with this page's DEVICES as its Devices tab: while that tab is open the DEVICES block (its list, its QR) is shown there, and it
// goes back to its place when Settings closes. On a phone the page has no DEVICES block of its own (projects.css): Settings is where they are.
function settingsHere(){
  const SET=window.BoardSettings,gear=byId('psetb'),home=byId('devices'),title=byId('devices-title');
  if(!SET||!gear)return;
  SET.theme={get:()=>document.documentElement.dataset.theme==='dark'?'dark':'light',
    set:t=>{applyProjectTheme(t==='dark');try{localStorage.setItem('folding-board-theme',t);}catch{}}};
  let moved=null;
  SET.tab('devices',{label:'Devices',order:60,mount:panel=>{moved=[...home.children].filter(n=>n!==title);panel.append(...moved);}});
  document.addEventListener('board-settings-open',e=>{
    gear.setAttribute('aria-pressed',String(e.detail.open));
    if(!e.detail.open&&moved){home.append(...moved);moved=null;}
  });
  gear.hidden=false;gear.addEventListener('click',()=>SET.open('',{origin:gear}));
}
function projectSection(){
  if(!projectData)return;
  const data=projectData,entries=data.references,questions=data.questions,pending=questions.filter(q=>q.value===null);
  const target=location.hash.slice(1);
  const measurement=target==='measurements'||target.startsWith('measure-');
  const current=measurement&&questions.length?'measurements':target==='references'&&entries.length?'references':'brief';
  for(const name of ['brief','references','measurements']){
    byId(name).hidden=name!==current;
    const link=byId('project-nav').querySelector('[href="#'+name+'"]');
    link.hidden=name==='references'?!entries.length:name==='measurements'?!questions.length:false;
    if(name===current)link.setAttribute('aria-current','page');else link.removeAttribute('aria-current');
  }
  byId('project-nav').hidden=!entries.length&&!questions.length;
  byId('ref-count').textContent=entries.length;byId('pending').textContent=questions.length;
  byId('measurement-task').hidden=!pending.length||current==='measurements';
  byId('task-count').textContent=pending.length;byId('all-questions').hidden=questions.length<2;
  if(current==='measurements'){
    reconcile(byId('questions'),pending,question);answeredTable(questions.filter(q=>q.value!==null));
    if(target.startsWith('measure-')&&byId('measurements').dataset.target!==target){
      const item=[...byId('questions').children].find(n=>n.dataset.key===target.slice(8));
      if(item){item.scrollIntoView({block:'nearest'});item.querySelector('input')?.focus({preventScroll:true});byId('measurements').dataset.target=target;}
    }
  }else if(pending.length)reconcile(byId('next-question'),[pending[0]],question);
}
function showBrief(entries,model){
  const first=entries.filter(e=>e.kind==='note').at(-1),media=entries.find(e=>e.mime),hasBrief=entries.length>0;
  if(document.activeElement===byId('text')&&byId('text').value.trim())editingNote=true;
  byId('brief').dataset.empty=String(!hasBrief);byId('brief-heading').textContent=hasBrief?'Project brief':'What are you building?';
  byId('save-note').firstChild.textContent=first?'Save note ':'Save brief ';
  byId('note').hidden=hasBrief&&!editingNote;byId('cancel-note').hidden=!hasBrief;
  byId('add-note').hidden=!hasBrief||editingNote;byId('brief-summary').hidden=!hasBrief||editingNote;
  byId('brief-description').textContent=first?.content||'';byId('brief-description').hidden=!first;
  const figure=byId('brief-view'),preview=projectData?.modelPreview,key=preview || media?.id || '';
  if(figure.dataset.key!==key){
    figure.dataset.key=key;figure.replaceChildren();figure.hidden=!key;
    if(key){
      const video=!preview && media?.mime.startsWith('video/'),item=element(video?'video':'img');
      if(video){item.controls=true;item.playsInline=true;item.preload='metadata';}else item.alt=preview?projectData.name+' CAD model':media.content;
      item.onerror=()=>{figure.hidden=true;};item.src=preview || base+'media/'+media.id+(video?'':'?preview=1');
      figure.append(item,element('figcaption',preview?'Current CAD model':media.content));
    }
  }
  byId('manufacturing-link').hidden=!['desktop','workspace'].includes(scope);          // (12 Dec: the BOM is in Manufacturing: no BOM link of its own)
}
async function refresh(){
  const ticket=++sequence;
  if(scope==='library')loadDevices().catch(err=>deviceError(err.message));          // (the devices beside the list: neither waits for the other)
  const data=await request(scope==='library'?'/projects/list':base+'detail');
  if(ticket!==sequence)return;
  if(scope==='library'){libraryCards(data);return;}
  const briefNote=data.entries.filter(entry=>entry.kind==='note').at(-1);
  data.references=data.entries.filter(entry=>entry!==briefNote);
  projectData=data;document.dispatchEvent(new CustomEvent('project-ready',{detail:{ready:data.workspaceReady}}));document.title=data.name+' · Own Everything';byId('title').textContent=data.name;
  byId('model').hidden=!data.model;if(data.model)byId('model').href=data.model;
  showBrief(data.entries,data.model);reconcile(byId('entries'),data.references,reference);projectSection();
}
function upload(file, count){
  return new Promise((resolve,reject)=>{
    const req=new XMLHttpRequest();
    req.open('POST',base+'upload?name='+encodeURIComponent(file.name));
    req.setRequestHeader('X-Project-Token',token);
    req.upload.onprogress=e=>{
      if(e.lengthComputable){ const pct=Math.round(e.loaded*100/e.total); byId('progress').value=pct; byId('status').textContent=count+' · '+file.name+' · '+pct+'%'; }
    };
    req.onerror=req.onabort=()=>reject(new Error('Upload interrupted. Select the file to try again.'));
    req.onload=()=>{
      if(req.status===201) return resolve();
      let message='Upload failed. Select the file to try again.';
      try { message=JSON.parse(req.responseText).error || message; } catch {}
      reject(new Error(message));
    };
    req.send(file);
  });
}
function applyProjectTheme(dark){
  document.documentElement.dataset.theme=dark?'dark':'light';
  byId('theme').setAttribute('aria-pressed',String(dark));
}
async function start(){
  const themeKey='folding-board-theme';
  try{applyProjectTheme(localStorage.getItem(themeKey)==='dark');}catch{applyProjectTheme(false);}
  byId('theme').onclick=()=>{
    const dark=document.documentElement.dataset.theme!=='dark';
    applyProjectTheme(dark);
    try{localStorage.setItem(themeKey,dark?'dark':'light');}catch{}
  };
  window.addEventListener('storage',e=>{if(e.key===themeKey)applyProjectTheme(e.newValue==='dark');});
  if(scope==='model'){
    byId('back').textContent='‹ Project'; byId('back').href=base; byId('back').hidden=false;
    const viewer=byId('model-frame'); viewer.src=base+'model-file'; viewer.hidden=false;
    return;
  }
  if(scope==='connect'){
    byId('connect').hidden=false;
    const code=location.hash.slice(1);
    let connecting=false;
    async function join(){
      if(connecting||document.hidden||document.prerendering)return;
      connecting=true;const button=byId('join');button.disabled=true;button.textContent='Connecting…';
      try{
        const reply=await request(base+'connect',{code},{'X-Project-Connect':'1'});location.replace(reply.next || base);
      }catch(err){
        try{const current=await request(base+'detail');location.replace(current.model || base);return;}catch{}
        report(err.message);button.textContent='Try again';button.disabled=false;
      }finally{connecting=false;}
    }
    byId('join').onclick=join;document.addEventListener('visibilitychange',join,{once:true});
    document.addEventListener('prerenderingchange',join,{once:true});join();
    return;
  }
  if(scope==='library'){
    // an old link to a place on the board ('/#ws=...') that '/' brought here: that place, on the board
    if(location.hash && !/^#settings=/.test(location.hash)){location.replace(projectURL('folding-board')+location.hash);return;}
    byId('library').hidden=false;
    byId('device-list').addEventListener('pointerdown',()=>{pressing=true;});
    for(const end of ['pointerup','pointercancel'])addEventListener(end,()=>{if(pressing){pressing=false;setTimeout(showDevices);}},true);          // (after its click)
    // (13 Dec) New project opens the capture page at once, which asks for the camera (new-project.js); the agent names the project from what is sent
    byId('new').addEventListener('click',()=>window.NewProject.open({origin:byId('new')}));
    // (11 Dec evening) Settings at its Workshop tab (settings.js), the one place of the workshop's settings, over this page; the focus comes back here
    const settings=byId('workshop-settings');
    action(settings,'click',()=>{window.BoardSettings.open('workshop',{origin:settings});});
    settingsHere();
    // (13 Dec) a restart from the platform itself, not only from a project: the board's item, 'The builder was updated' with RESTART, at the top of
    // this page while the server's code is stale: the same function as the board's (restart.js), with the dashboard's token
    if(typeof serverRestart==='function'){
      const box=byId('builder-update'),update=serverRestart(()=>({'X-Board-Token':boardToken}),()=>({}),()=>{box.innerHTML=update.item();box.hidden=!update.stale;});
      box.addEventListener('click',e=>{if(e.target.closest('[data-act=restart]'))update.restart();});
      update.watch();setInterval(update.watch,20000);document.addEventListener('visibilitychange',update.watch);
    }
  }else{
    document.body.classList.toggle('phone-project',scope==='phone');
    window.addEventListener('hashchange',()=>{byId('measurements').dataset.target='';projectSection();});
    byId('project').hidden=false;byId('back').hidden=scope!=='desktop';
    const input=byId('text');
    input.oninput=()=>{byId('save-note').disabled=!input.value.trim();};
    byId('add-note').onclick=()=>{editingNote=true;showBrief(projectData.entries,projectData.model);input.focus();};
    byId('cancel-note').onclick=()=>{editingNote=false;showBrief(projectData.entries,projectData.model);};
    action(byId('note'),'submit',async()=>{
      const saved=input.value;await request(base+'notes',{text:saved});
      if(input.value===saved){input.value='';editingNote=false;}
      byId('status').textContent='Saved.';await refresh();
      requestAnimationFrame(()=>{byId('save-note').disabled=!input.value.trim();});
    });
    const pickers=[...document.querySelectorAll('input[type=file]')];
    let uploading=false;
    async function addFiles(files){
      if(!files.length||uploading)return;uploading=true;report('');pickers.forEach(p=>p.disabled=true);byId('progress').hidden=false;
      try{
        for(const [index,file] of files.entries()){
          if(file.size>1024**3)throw new Error(file.name+' exceeds 1 GiB. Choose a smaller recording.');
          await upload(file,(index+1)+'/'+files.length);await refresh();
        }
        byId('status').textContent=files.length===1?'File added.':files.length+' files added.';
      }catch(err){byId('status').textContent='';report(err.message);}
      finally{uploading=false;pickers.forEach(p=>{p.value='';p.disabled=false;});byId('progress').hidden=true;}
    }
    for(const picker of pickers)picker.onchange=()=>addFiles([...picker.files]);
    const zone=byId('drop-zone');
    zone.ondragover=e=>{e.preventDefault();zone.classList.add('dragging');};zone.ondragleave=()=>zone.classList.remove('dragging');
    zone.ondrop=e=>{e.preventDefault();zone.classList.remove('dragging');addFiles([...e.dataTransfer.files]);};
  }
  const sync=async()=>{try{await refresh();}catch(err){report(err.message);}};
  await sync();
  setInterval(()=>{if(!document.hidden) sync();},3500);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden) sync();});
}
start().catch(err=>report(err.message));
