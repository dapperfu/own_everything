/* The project brief: ONE pop-up on the project page (10 Dec, layout lane). The header shows the project's title and the brief's one-line summary;
   a click on that summary opens this dialog, which holds everything the retired brief page had: the owner's description and notes, the pictures and
   videos (open them large, add more from this computer, the phone's camera or a paired phone), the measurements, the AI working brief with its
   versions, and every original input. /p/<id>/brief, a paired phone and the chat's 'Brief vN' links all land here. */
(() => {
  'use strict';
  const launch=document.getElementById('brief-open');
  if(!launch || !/^https?:$/.test(location.protocol))return;
  const match=location.pathname.match(/^\/p\/([a-z0-9-]+)\//);
  const id=match?.[1] || window.BOARD?.project?.id || (window.BOARD?'folding-board':'');
  if(!id || ['phone','connect','library'].includes(document.querySelector('meta[name=scope]')?.content))return;
  const base='/p/'+encodeURIComponent(id)+'/';
  const node=(name,text,cls)=>{const n=document.createElement(name);if(text!=null)n.textContent=text;if(cls)n.className=cls;return n;};
  const button=(label,fn,cls)=>{const n=node('button',label,cls);n.type='button';if(fn)n.onclick=fn;return n;};
  const svg=(name)=>UIKit.element(name==='plus'?'add':name);          // (the kit's icons, ui-kit.js: its Add is 'add')
  const iconButton=(name,label,fn,cls='ib')=>{const b=button('',fn,cls);b.append(svg(name));b.title=b.ariaLabel=label;b.setAttribute('aria-label',label);return b;};
  const when=t=>t?new Date(t*1000).toLocaleString(undefined,{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'}):'';
  const mediaURL=eid=>base+'media/'+encodeURIComponent(eid);
  const firstLine=text=>{const t=String(text||'').trim().split(/\n+/)[0];const m=t.match(/^(.{20,160}?[.!?])(\s|$)/);return (m?m[1]:t).slice(0,180);};
  const touch=matchMedia('(pointer: coarse)').matches;
  const names={note:'Note',media:'Picture or video',file:'File',prompt:'Message',measurement:'Measurement',answer:'Answer',import:'Description'};
  const labelOf={note:'Description',media:'Reference',file:'File',prompt:'Prompt',measurement:'Measurement',answer:'Answer',import:'Description'};

  // ---- the dialog ----
  const dialog=node('dialog',undefined,'brief-pop');dialog.id='project-brief-drawer';dialog.setAttribute('aria-labelledby','brief-title');
  const head=node('header','', 'bp-head'),titles=node('div',undefined,'bp-titles'),title=node('h2','Brief'),project=node('small',undefined,'bp-project');
  title.id='brief-title';titles.append(title,project);
  const versions=node('select',undefined,'bp-version');versions.setAttribute('aria-label','Brief version');
  const close=iconButton('close','Close the brief · Esc',()=>dialog.close(),'ib bp-close');
  head.append(titles,versions,close);
  const tabs=node('nav',undefined,'bp-tabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label','Brief sections');
  const TABS=[['brief','Brief'],['measurements','Measurements'],['inputs','Inputs']],tabButtons={};
  for(const [key,label] of TABS){const b=button(label,()=>switchTab(key));b.setAttribute('role','tab');b.id='brief-tab-'+key;b.dataset.tab=key;b.append(node('small'));tabButtons[key]=b;tabs.append(b);}
  tabs.addEventListener('keydown',e=>{const keys=TABS.map(t=>t[0]).filter(k=>!tabButtons[k].hidden),i=keys.indexOf(tab);
    const n={ArrowRight:(i+1)%keys.length,ArrowLeft:(i+keys.length-1)%keys.length,Home:0,End:keys.length-1}[e.key];
    if(n==null)return;e.preventDefault();switchTab(keys[n]);tabButtons[keys[n]].focus();});
  const status=node('p',undefined,'bp-status');status.setAttribute('role','status');
  const body=node('div',undefined,'bp-body');body.setAttribute('role','tabpanel');body.tabIndex=-1;
  const viewer=node('div',undefined,'bp-viewer');viewer.hidden=true;viewer.setAttribute('role','group');viewer.setAttribute('aria-label','Picture or video');
  dialog.append(head,tabs,status,body,viewer);document.body.append(dialog);

  let detail=null,record=null,tab='brief',selected=null,timer=0,ticket=0,token='',stamp='',dirty=false,target='',started='',startedAt=0;
  let noteOpen=false,descOpen=false,phoneOpen=false,invite=null,pairing=false,uploading=false,uploadText='',returnTo=launch,viewing=-1,lastSummary='';
  const typing=()=>{const a=document.activeElement;return dialog.contains(a) && a.matches('textarea,input:not([type=file]),select:not(.bp-version)') && !!(a.value||'').trim();};

  async function getJSON(path){const r=await fetch(base+path,{cache:'no-store'});const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||'Could not load the brief.');return d;}
  async function post(path,data){
    if(!token)token=(await getJSON('brief/record')).token;
    const r=await fetch(base+path,{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':token},body:JSON.stringify(data)});
    const d=await r.json().catch(()=>({}));if(!r.ok)throw Error(d.error||'Request failed. Try again.');return d;
  }
  // The owner's description: the first note (later notes add to it). The header shows its first sentence.
  const description=()=>(detail?.entries||[]).filter(e=>e.kind==='note').at(-1)||null;
  // (10 Dec, layout round 2) A brief is ANY of the owner's inputs the agents read (a note, a picture or video, a chat message, a measurement), not only a
  // typed description: a brief spoken into a video is a brief. Its one line: the owner's description, else their first message, else the AI working
  // brief's first requirement, else what the pictures and videos are.
  const firstMessage=()=>(record?.sources||[]).find(s=>s.kind==='prompt' && String(s.text||'').trim())||null;
  const hasBrief=()=>!!((detail?.entries||[]).length || (record?.sources||[]).length);
  function mediaWords(){
    const m=media(),v=m.filter(x=>String(x.mime||'').startsWith('video/')).length,p=m.length-v;
    return [v?v+(v===1?' video':' videos'):'',p?p+(p===1?' picture':' pictures'):''].filter(Boolean).join(' · ');
  }
  function briefLine(){
    const d=description();if(d)return {text:firstLine(d.content),full:d.content};
    const said=firstMessage();if(said)return {text:firstLine(said.text),full:said.text};
    const req=record?.requirements?.requirements?.[0]?.text;if(req)return {text:firstLine(req),full:req};
    const m=mediaWords();return m?{text:m,full:'The brief is in '+m}:null;
  }
  // (13 Dec) a preparation was started and has not ended (project_brief.state): the page says so until the brief is ready, and reads again meanwhile
  const preparing=()=>record?.state==='preparing' && record.version===record.current;
  let watch=0,named=window.BOARD?.project?.name||'';
  function summary(){
    const b=briefLine(),has=hasBrief(),busy=preparing(),text=busy?'Preparing the brief…':b?.text||'',line=document.getElementById('brief-line');
    if(busy && !dialog.open && !watch)watch=setInterval(()=>{if(!document.hidden && !dialog.open)refresh(false);},4000);
    else if(!busy && watch){clearInterval(watch);watch=0;}
    // the project's name as the server has it now: a new project's placeholder gives way to the name the brief agent wrote (review8.js shows it)
    if(detail?.name && id!=='folding-board' && detail.name!==named){named=detail.name;document.dispatchEvent(new CustomEvent('project-named',{detail:{name:named}}));}
    if(text+'|'+has===lastSummary && line?.dataset.ready)return;lastSummary=text+'|'+has;
    if(line){line.textContent=text||(has?'Brief':'Add the brief');line.dataset.ready='1';}
    launch.title=(b?b.full.slice(0,400):'What are you building? Add a description, pictures or videos')+'\n\nOpen the brief';
    launch.classList.toggle('empty',!has);launch.classList.toggle('preparing',busy);
  }
  function counts(){
    const q=detail?.questions||[],pending=q.filter(x=>x.value===null).length,sources=record?.sources?.length||0;
    const set=(k,n,hide)=>{const b=tabButtons[k];b.querySelector('small').textContent=n?String(n):'';b.hidden=!!hide;};
    set('brief',0);set('measurements',pending||q.length,!!detail && !q.length);set('inputs',sources,!!record && !sources);          // (a tab hides only once its data says it is empty)
    tabButtons.measurements.classList.toggle('needs',pending>0);
    if(tabButtons[tab].hidden)tab='brief';
    for(const [k] of TABS){const b=tabButtons[k],on=k===tab;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;}
    body.setAttribute('aria-labelledby',tabButtons[tab].id);
  }
  function switchTab(next){if(next!==tab){tab=next;stamp='';}render(true);}

  // ---- the BRIEF tab: description, pictures and videos, what needs the owner, the AI working brief ----
  function section(cls,heading,count,...tools){
    const s=node('section',undefined,'bp-sec '+cls),h=node('div',undefined,'bp-sh'),t=node('h3',heading);
    if(count)t.append(node('small',String(count)));h.append(t,...tools);s.append(h);return s;
  }
  function describe(){
    const d=description(),notes=(detail?.entries||[]).filter(e=>e.kind==='note' && e!==d),has=hasBrief(),said=d?null:firstMessage();
    const add=has?button('Add note',()=>{noteOpen=true;render(true);dialog.querySelector('.bp-note textarea')?.focus();},'btn bp-addnote'):null;
    if(add){add.prepend(svg('plus'));add.hidden=noteOpen;}
    const s=section('bp-desc',has?'Description':'What are you building?',0,...(add?[add]:[]));
    const words=d?d.content:said?.text;
    if(words){
      const p=node('p',words,'bp-text');s.append(p);
      if(!descOpen){p.classList.add('bp-clamp');requestAnimationFrame(()=>{if(p.isConnected && p.scrollHeight>p.clientHeight+2){
        const more=button('Show all',()=>{descOpen=true;p.classList.remove('bp-clamp');more.remove();},'bp-link bp-more');p.after(more);}});}
      if(!d)s.append(node('small','Your first message'+(said.created?' · '+when(said.created):''),'bp-muted bp-source'));          // (no typed description: the owner's own words from the chat)
    }else if(has){const m=mediaWords();s.append(node('p',m?'No written description: the brief is in the '+(m.includes('video')?'video':'pictures')+' below.':'No written description yet.','bp-muted'));}
    if(!has || noteOpen){
      const f=node('form',undefined,'bp-note'),area=node('textarea');area.rows=d?3:5;area.maxLength=20000;area.required=true;
      area.placeholder=d?'Add to the brief: a change, a constraint, something you noticed':'Describe the part: what it should do, what it must fit, how it is used';
      area.setAttribute('aria-label',d?'New note':'Project description');
      const save=node('button',has?'Save note':'Save brief','btn primary');save.disabled=true;area.oninput=()=>{save.disabled=!area.value.trim();};
      const row=node('div',undefined,'bp-row');
      if(has)row.append(button('Cancel',()=>{noteOpen=false;render(true);},'btn'));
      row.append(save);f.append(area,row);
      f.onsubmit=async e=>{e.preventDefault();save.disabled=true;
        try{await post('notes',{text:area.value});area.value='';noteOpen=false;say('Saved.');await refresh(true);document.dispatchEvent(new CustomEvent('project-brief-changed',{detail:{project:id}}));}
        catch(err){say(err.message);save.disabled=false;}};
      s.append(f);
    }
    if(notes.length){
      const list=node('ul',undefined,'bp-notes');
      for(const n of notes){const li=node('li');li.append(node('time',when(n.created)),node('p',n.content));list.append(li);}
      s.append(list);
    }
    return s;
  }
  const media=()=>(detail?.entries||[]).filter(e=>e.kind==='media');
  function gallery(){
    const items=media(),pick=node('input');pick.type='file';pick.multiple=true;pick.accept='image/*,video/*,.heic,.heif,.mov,.webm';pick.hidden=true;
    pick.onchange=()=>addFiles([...pick.files],pick);
    const tools=[];
    const add=button('Add',()=>pick.click(),'btn');add.prepend(svg('plus'));add.title='Add pictures or videos from this device';tools.push(add);
    if(detail?.canPair){const ph=button('Phone',()=>{phoneOpen=!phoneOpen;render(true);if(phoneOpen)pairPhone();},'btn');ph.prepend(svg('phone'));ph.setAttribute('aria-expanded',String(phoneOpen));ph.title='Add pictures and videos from your phone';tools.push(ph);}
    const s=section('bp-media','Pictures and videos',items.length,...tools);s.append(pick);
    const grid=node('div',undefined,'bp-grid');
    items.forEach((m,i)=>{
      const tile=button('',()=>show(i),'bp-tile');tile.title=m.content;tile.setAttribute('aria-label','Open '+m.content);
      if(m.mime.startsWith('video/')){const v=node('video');v.muted=true;v.playsInline=true;v.preload='metadata';v.src=mediaURL(m.id)+'#t=0.01';v.setAttribute('aria-hidden','true');tile.append(v,node('span','▶','bp-play'));}
      else{const im=node('img');im.alt='';im.loading='lazy';im.src=mediaURL(m.id)+'?preview=1';tile.append(im);}
      grid.append(tile);
    });
    const drop=button('',()=>pick.click(),'bp-tile bp-drop');drop.append(svg('plus'),node('span',items.length?'Add':'Add pictures or videos'));drop.title='Choose files, or drop them here';
    grid.append(drop);
    if(touch){for(const [kind,label,accept] of [['camera','Photo','image/*'],['video','Video','video/*']]){
      const cap=node('label',undefined,'bp-tile bp-drop'),input=node('input');input.type='file';input.accept=accept;input.setAttribute('capture','environment');input.hidden=true;
      input.onchange=()=>addFiles([...input.files],input);cap.append(svg(kind),node('span',label),input);grid.append(cap);}}
    s.append(grid);
    s.ondragover=e=>{if(!uploading){e.preventDefault();s.classList.add('dragging');}};s.ondragleave=()=>s.classList.remove('dragging');
    s.ondrop=e=>{e.preventDefault();s.classList.remove('dragging');addFiles([...e.dataTransfer.files]);};
    if(uploadText){const p=node('p',uploadText,'bp-upload');p.setAttribute('role','status');s.append(p);}
    if(phoneOpen && detail?.canPair){
      const panel=node('div',undefined,'bp-phone'),qr=node('div',undefined,'bp-qr'),text=node('div');
      if(invite?.svg)qr.innerHTML=invite.svg;else qr.append(svg('phone'));
      text.append(node('strong',invite?.mode==='capture'?'Scan to add pictures and videos':'Scan to open this project on your phone'),
        node('p',invite?.error || 'Use the phone’s camera on the same Wi-Fi. The link works once and expires in 30 minutes.'));
      if(invite?.error)text.append(button('Retry',()=>pairPhone(true),'btn'));
      panel.append(qr,text);s.append(panel);
    }
    return s;
  }
  function needs(){
    const pending=(detail?.questions||[]).filter(q=>q.value===null);if(!pending.length)return null;
    const b=button(pending.length===1?'1 measurement needs you':pending.length+' measurements need you',()=>switchTab('measurements'),'bp-needs');
    return b;
  }
  function requirements(){
    if(!record)return node('p','Loading the working brief…','bp-muted');
    const s=section('bp-req','Working brief',0);
    const parts=[];
    if(record.state==='ready')parts.push('AI brief · '+(record.provider==='claude'?'Claude':'Codex'));
    const use=(record.uses||[]).find(v=>v.version===record.version);
    if(use)parts.push((use.state==='pending'?'In use by ':'Used by ')+(use.provider==='claude'?'Claude':'Codex'));
    if(record.version && record.version!==record.current)parts.push('Earlier version v'+record.version);
    if(parts.length)s.append(node('p',parts.join(' · '),'bp-muted'));
    if(record.active?.version && record.active.version!==record.version){
      const a=button('The running turn uses v'+record.active.version,()=>{selected=record.active.version;stamp='';refresh(true);},'bp-link');s.append(a);
    }
    const sources=record.sources||[],labels=new Map(),n={};
    for(const src of sources){n[src.kind]=(n[src.kind]||0)+1;labels.set(src.key,labelOf[src.kind]+' '+n[src.kind]);}
    if(record.readings?.length){
      const t=node('table',undefined,'bp-table');t.createCaption().textContent='Owner measurements';
      const tb=t.createTBody();for(const m of record.readings){const r=tb.insertRow(),th=node('th',m.title);th.scope='row';r.append(th);r.insertCell().append(button(m.reading,()=>jump(m.source),'bp-link'));}
      s.append(t);
    }
    if(!sources.length){s.append(node('p','Add a description, a picture or a video to start the brief.','bp-muted'));return s;}
    if(!record.requirements){
      s.append(node('p',record.error || 'The AI version of the brief is being prepared; the inputs below are the brief until then.','bp-muted'));
      s.append(button('Read the inputs',()=>switchTab('inputs'),'btn'));
      if(record.state==='unavailable' && record.version===record.current)s.append(button('Retry',()=>prepare(true),'btn'));
      return s;
    }
    const lists=[['requirements','Requirements'],['open','Questions from the brief']];
    for(const [key,caption] of lists){
      const rows=record.requirements[key]||[];if(!rows.length)continue;
      s.append(node('h4',caption));const ul=node('ul',undefined,'bp-list');
      for(const item of rows){const li=node('li');li.append(node('p',item.text));const c=node('div',undefined,'bp-cites');
        for(const k of item.sources||[])c.append(button(labels.get(k)||k,()=>jump(k),'bp-link'));li.append(c);ul.append(li);}
      s.append(ul);
    }
    const missing=record.requirements.missing||[];
    if(missing.length){s.append(node('h4','Missing from the brief'));const ul=node('ul',undefined,'bp-list bp-missing');
      for(const m of missing){const li=node('li');li.append(node('p',m.text),node('small',m.why));ul.append(li);}s.append(ul);}
    if(!(record.requirements.requirements||[]).length && !(record.requirements.open||[]).length && !missing.length)s.append(node('p','No design requirements in these inputs yet.','bp-muted'));
    return s;
  }
  // ---- MEASUREMENTS: what needs the owner first, then the recorded values (each can be edited) ----
  function measurements(){
    const all=detail?.questions||[],pending=all.filter(q=>q.value===null),done=all.filter(q=>q.value!==null),wrap=node('div');
    const save=async answer=>{try{await post('answer',answer);document.dispatchEvent(new CustomEvent('measurement-saved',{detail:{project:id}}));}finally{stamp='';await refresh(true);}};
    if(pending.length){const s=section('bp-pending','Needs you',pending.length);for(const q of pending)s.append(window.ProjectMeasurements?ProjectMeasurements.form(q,base,save):node('p',q.title));wrap.append(s);}
    if(done.length){
      const s=section('bp-done','Recorded',done.length),t=node('table',undefined,'bp-table'),tb=t.createTBody();
      for(const q of done){
        const r=tb.insertRow(),th=node('th',q.title);th.scope='row';r.append(th);
        r.insertCell().textContent=window.ProjectMeasurements?ProjectMeasurements.reading(q.value,q.answer_unit):String(q.value);
        const edit=iconButton('edit','Edit '+q.title,null);const cell=r.insertCell();cell.append(edit);
        const er=tb.insertRow(),ec=er.insertCell();ec.colSpan=3;er.hidden=true;
        edit.onclick=()=>{er.hidden=!er.hidden;edit.setAttribute('aria-expanded',String(!er.hidden));if(!er.hidden){if(!ec.firstChild && window.ProjectMeasurements)ec.append(ProjectMeasurements.form(q,base,save));ec.querySelector('input')?.focus();}};
      }
      s.append(t);wrap.append(s);
    }
    if(!all.length)wrap.append(node('p','No measurements asked yet.','bp-muted'));
    return wrap;
  }
  // ---- INPUTS: every original input the agents read, newest first, each with its time ----
  function inputs(){
    const list=node('div',undefined,'bp-inputs'),seen={};
    const sources=(record?.sources||[]).slice();
    for(const s of sources){seen[s.kind]=(seen[s.kind]||0)+1;s.__n=seen[s.kind];}
    for(const s of sources.slice().reverse()){
      const sec=node('section');sec.dataset.key=s.key;sec.tabIndex=-1;
      const h=node('h4',(s.kind==='prompt'&&s.__n===1?'First message':s.kind==='note'&&s.__n===1?'Description':names[s.kind]||s.kind));
      if(s.created)h.append(node('time',when(s.created)));sec.append(h);
      if(s.kind==='media'){
        const i=media().findIndex(m=>m.id===s.id),tile=button('',()=>show(i),'bp-tile bp-wide');tile.setAttribute('aria-label','Open '+s.text);
        if(s.mime?.startsWith('video/')){const v=node('video');v.muted=true;v.playsInline=true;v.preload='metadata';v.src=mediaURL(s.id)+'#t=0.01';tile.append(v,node('span','▶','bp-play'));}
        else{const im=node('img');im.alt=s.text;im.loading='lazy';im.src=mediaURL(s.id)+'?preview=1';tile.append(im);}
        sec.append(tile,node('small',s.text,'bp-muted'));
      }else if(s.kind==='file'){          // (13 Dec) an attached file that is not a picture or a video: saved under its own name
        const a=node('a',s.text,'bp-link');a.href=mediaURL(s.id);a.download=s.text;sec.append(a);
      }else{
        if(s.text)sec.append(node('p',s.text));
        for(const eid of [s.photo,...(s.attachments||[])].filter(Boolean)){const ref=sources.find(x=>x.id===eid);if(ref)sec.append(button(ref.text,()=>jump(ref.key),'bp-link'));}
      }
      list.append(sec);
    }
    if(!sources.length)list.append(node('p','No inputs yet.','bp-muted'));
    return list;
  }
  function jump(key){target=key;switchTab('inputs');}
  function render(force){
    if(!dialog.open)return;
    counts();
    project.textContent=detail?.name||'';
    versions.replaceChildren();
    for(const v of record?.versions||[]){const o=node('option',(v.version===record.current?'Current · v':'Version ')+v.version);o.value=String(v.version);versions.add(o);}
    if(record)versions.value=String(record.version);versions.hidden=!(record?.versions?.length>1);
    const next=JSON.stringify([tab,noteOpen,phoneOpen,invite?.url||'',invite?.error||'',uploadText,detail&&[detail.entries,detail.questions,detail.canPair],record&&[record.version,record.current,record.state,record.requirements,record.readings,record.sources?.length,record.uses,record.active,record.error]]);
    if(!force && next===stamp)return;
    if(!force && typing()){dirty=true;return;}
    stamp=next;dirty=false;
    const keep=body.scrollTop;
    body.replaceChildren();
    if(!detail){body.append(node('p','Loading…','bp-muted'));return;}
    if(tab==='brief'){const n=needs();body.append(describe(),gallery());if(n)body.append(n);body.append(requirements());}
    else if(tab==='measurements')body.append(measurements());
    else body.append(inputs());
    if(target && tab==='inputs'){const s=[...body.querySelectorAll('[data-key]')].find(x=>x.dataset.key===target);target='';if(s){s.focus({preventScroll:true});s.scrollIntoView({block:'nearest'});}}
    else body.scrollTop=keep;
  }
  function say(text){status.textContent=text||'';}

  // ---- pictures and videos: upload with progress, then show them ----
  function upload(file,label){
    return new Promise((resolve,reject)=>{
      const req=new XMLHttpRequest();req.open('POST',base+'upload?name='+encodeURIComponent(file.name));req.setRequestHeader('X-Project-Token',token);
      req.upload.onprogress=e=>{if(e.lengthComputable){uploadText=label+' · '+file.name+' · '+Math.round(e.loaded*100/e.total)+' %';const p=body.querySelector('.bp-upload');if(p)p.textContent=uploadText;else render(true);}};
      req.onerror=req.onabort=()=>reject(Error('Upload interrupted. Choose the file again.'));
      req.onload=()=>{if(req.status===201)return resolve();let m='Upload failed. Choose the file again.';try{m=JSON.parse(req.responseText).error||m;}catch{}reject(Error(m));};
      req.send(file);
    });
  }
  async function addFiles(files,input){
    if(!files.length||uploading)return;uploading=true;say('');
    try{
      if(!token)token=(await getJSON('brief/record')).token;
      for(const [i,file] of files.entries()){
        if(file.size>1024**3)throw Error(file.name+' is over 1 GiB. Choose a shorter recording.');
        uploadText=(i+1)+'/'+files.length;render(true);await upload(file,(i+1)+'/'+files.length);
      }
      uploadText='';say(files.length===1?'Added '+files[0].name+'.':'Added '+files.length+' files.');
      document.dispatchEvent(new CustomEvent('project-brief-changed',{detail:{project:id}}));
    }catch(err){uploadText='';say(err.message);}
    finally{uploading=false;if(input)input.value='';stamp='';await refresh(true);}
  }
  // ---- a picture or video, large, inside the dialog (arrows step through them, Esc returns to the brief) ----
  function show(i){
    const items=media();if(!items[i])return;viewing=i;const m=items[i];
    viewer.replaceChildren();viewer.hidden=false;
    const bar=node('div',undefined,'bp-vbar'),cap=node('span',m.content),orig=node('a');orig.href=mediaURL(m.id);orig.target='_blank';orig.rel='noopener';orig.append(svg('open'));orig.title='Open the original file';orig.setAttribute('aria-label','Open the original file');orig.className='ib';
    const back=iconButton('close','Back to the brief · Esc',hide);
    bar.append(cap,node('small',(i+1)+' / '+items.length),orig,back);
    const stage=node('div',undefined,'bp-stage');
    if(m.mime.startsWith('video/')){const v=node('video');v.controls=true;v.playsInline=true;v.preload='metadata';v.src=mediaURL(m.id);stage.append(v);}
    else{const im=node('img');im.alt=m.content;im.src=mediaURL(m.id)+'?preview=1';stage.append(im);}
    const prev=iconButton('prev','Previous',()=>show(viewing-1),'ib bp-prev'),next=iconButton('next','Next',()=>show(viewing+1),'ib bp-next');
    prev.disabled=i===0;next.disabled=i===items.length-1;
    viewer.append(bar,stage,prev,next);back.focus();
  }
  function hide(){viewer.querySelectorAll('video').forEach(v=>v.pause());viewer.hidden=true;viewer.replaceChildren();const i=viewing;viewing=-1;body.querySelectorAll('.bp-media .bp-tile')[i]?.focus();}
  viewer.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'){e.preventDefault();show(viewing-1);}else if(e.key==='ArrowRight'){e.preventDefault();show(viewing+1);}});
  dialog.addEventListener('cancel',e=>{if(!viewer.hidden){e.preventDefault();hide();}});

  // ---- a phone: the pairing QR (made on the Mac only), its code script loads on first use ----
  let qrLoad=null;
  function qrScript(){
    if(typeof window.qrSVG==='function')return Promise.resolve();
    return qrLoad||(qrLoad=new Promise((ok,fail)=>{const s=document.createElement('script');s.src='/project-assets/qr8.js';s.onload=ok;s.onerror=()=>fail(Error('The QR code could not load.'));document.head.append(s);}));
  }
  async function pairPhone(force){
    if(pairing || (!force && invite?.url && invite.expires*1000>Date.now()+15000))return;
    pairing=true;
    try{await qrScript();const r=await post('invite',{});const code=window.qrSVG(r.url);if(!code)throw Error('The phone link could not be drawn.');invite={...r,svg:code};}
    catch(err){invite={error:err.message};}
    finally{pairing=false;stamp='';render(true);}
  }

  // ---- data ----
  async function prepare(retry=false){
    if(!record?.version || record.version!==record.current)return;
    started=String(record.version);startedAt=Date.now();
    try{await post('brief/prepare',{version:record.version,retry});if(retry){stamp='';await refresh(true);}}catch(err){say(err.message);started='';}
  }
  async function refresh(force){
    const n=++ticket;
    try{
      let [d,r]=await Promise.all([getJSON('detail'+(invite?.id?'?invite='+encodeURIComponent(invite.id):'')),dialog.open?getJSON('brief/record'+(selected?'?version='+selected:'')):Promise.resolve(record)]);
      if(n!==ticket)return;
      // (round 2) the header's line can come from the brief's other inputs (the chat, the AI brief), and (13 Dec) it says when the brief is being
      // prepared: read the brief once, and again while it is being prepared
      if(!dialog.open && (!r || preparing())){r=await getJSON('brief/record');if(n!==ticket)return;}
      detail=d;if(r){record=r;token=r.token||token;}
      summary();
      if(invite?.id && d.inviteActive===false && phoneOpen)pairPhone(true);
      if(dialog.open){
        render(force);
        if(record?.state==='pending' && record.version===record.current && (started!==String(record.version) || Date.now()-startedAt>45000))await prepare();
      }
    }catch(err){if(n===ticket && dialog.open)say(err.message);}
  }
  function open(which='brief',version=null,origin=launch,source=''){
    returnTo=origin||launch;selected=version;target=source;tab=({working:'brief',open:'brief',media:'brief',phone:'brief'})[which]||(['brief','measurements','inputs'].includes(which)?which:'brief');
    phoneOpen=which==='phone';noteOpen=false;descOpen=false;stamp='';say('');if(version!=null)record=null;
    if(!dialog.open)BoardDialogs.open(dialog,{origin:returnTo,x:close});          // (11 Dec: the dialog standard, dialogs.js)
    render(true);close.focus();refresh(true).then(()=>{if(which==='media')body.querySelector('.bp-media')?.scrollIntoView({block:'start'});if(phoneOpen)pairPhone();});
    clearInterval(timer);timer=setInterval(()=>{if(!document.hidden)refresh(false);},3500);
  }
  versions.onchange=()=>{selected=Number(versions.value)===record?.current?null:Number(versions.value);stamp='';refresh(true);};
  launch.hidden=false;launch.onclick=()=>open();
  dialog.addEventListener('focusout',()=>{if(dirty)setTimeout(()=>{if(dirty && !typing())render(true);},0);});
  dialog.addEventListener('close',()=>{
    clearInterval(timer);ticket++;hide();body.querySelectorAll('video').forEach(v=>v.pause());summary();          // (13 Dec: a brief being prepared is read again with the pop-up closed)
    const u=new URL(location.href);if(['brief','briefVersion','briefSource'].some(k=>u.searchParams.has(k))){for(const k of ['brief','briefVersion','briefSource'])u.searchParams.delete(k);history.replaceState(history.state,'',u);}
    (returnTo?.isConnected?returnTo:launch).focus();
  });
  // A 'Brief vN' link in the chat or Activity opens that version; an old link to the retired brief page opens this pop-up in place.
  document.addEventListener('click',e=>{
    if(e.defaultPrevented||e.button||e.metaKey||e.ctrlKey||e.altKey||e.shiftKey)return;
    const link=e.target.closest?.('a[data-brief-version]');
    if(link){e.preventDefault();open(link.dataset.briefSource?'inputs':'brief',Number(link.dataset.briefVersion),link,link.dataset.briefSource||'');return;}
    const old=e.target.closest?.('a[href]');if(!old)return;
    let u;try{u=new URL(old.href,location.href);}catch{return;}
    if(u.origin===location.origin && u.pathname===base+'brief'){e.preventDefault();open(u.hash==='#measurements'?'measurements':/pair|phone|device/i.test(old.textContent)?'phone':'brief',null,old);}
  });
  window.ProjectBrief={open,refresh:()=>refresh(false)};
  document.addEventListener('measurement-saved',()=>{if(dialog.open){stamp='';refresh(true);}});
  const params=new URL(location.href).searchParams,deep=params.get('brief');
  const hashTab=location.hash==='#measurements'?'measurements':location.hash==='#references'?'inputs':'';
  if(hashTab && deep){history.replaceState(history.state,'',location.pathname+location.search);}
  if(deep)open(hashTab||deep,/^[1-9]\d*$/.test(params.get('briefVersion')||'')?Number(params.get('briefVersion')):null,launch,params.get('briefSource')||'');
  else refresh(false);
})();
