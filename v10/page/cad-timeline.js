// The same feature rail drives the native board and the project component viewer.
window.CADTimeline=(()=>{
  const names={start:'Start',block:'Block',cylinder:'Cylinder',profile:'Profile',pad:'Sketch pad',hole:'Hole',boss:'Cylindrical boss',counterbore:'Counterbore',countersink:'Countersink',chamfer:'Chamfer',fillet:'Fillet',revision:'Revision',
    pocket:'Pocket',revolve:'Revolve',sweep:'Sweep',shell:'Shell',linear_pattern:'Linear pattern',circular_pattern:'Circular pattern',mirror:'Mirror',combine:'Combine',script:'CadQuery script'};
  // (15 Dec) its icons: the kit's (ui-kit.js): a feature's own ('feature-<type>', 20 x 20; Revision's for a type without one) and the shared
  // ones (undo, redo, previous, next, chat: Design's; the end); a 20 x 20 drawing's line 1.5 wide, a 16 x 16 one's 1.2, so both weigh the same
  function icon(type){
    const k=UIKit.ICONS['feature-'+type]?'feature-'+type:type==='previous'?'prev':UIKit.ICONS[type]?type:'feature-revision',w=UIKit.box(k)==='0 0 20 20'?'1.5':'1.2';
    return UIKit.icon(k,{fill:'none',stroke:'currentColor','stroke-width':w,'stroke-linecap':'round','stroke-linejoin':'round'});
  }
  function commands(available,apply,scope,report){
    const root=document.createElement('span'),buttons={};let busy=false;
    root.className='tl-history';root.setAttribute('role','group');root.setAttribute('aria-label','Undo and redo');
    for(const direction of ['undo','redo']){
      const b=buttons[direction]=document.createElement('button');b.type='button';
      b.className='ib';b.dataset.cadCommand=direction;b.innerHTML=icon(direction);root.append(b);
      b.onclick=()=>run(direction);
    }
    function sync(){
      for(const [direction,b] of Object.entries(buttons)){
        const action=available(direction);
        const label=direction==='undo'?'Undo':'Redo';
        b.disabled=busy||!action;
        b.title=label+' · '+(action?.label||'No change available');
        b.setAttribute('aria-label',label+' '+(action?.label||'CAD change'));
        b.setAttribute('aria-keyshortcuts',direction==='undo'?'Control+Z Meta+Z':'Control+Shift+Z Meta+Shift+Z Control+Y');
      }
    }
    async function run(direction,chosen){
      const action=chosen||available(direction);if(busy||!action)return;
      busy=true;sync();
      try{await apply(direction,action);}catch(error){report(error.message);}finally{busy=false;sync();}
    }
    document.addEventListener('keydown',e=>{
      if(e.defaultPrevented||e.repeat||e.isComposing||e.altKey||(!e.ctrlKey&&!e.metaKey)||!scope(e)||document.body.classList.contains('in-machine'))return;          // (15 Dec: not on a printer's page: its bed's changes are not the view's history)
      const path=e.composedPath();          // (13 Dec: inside a text field the keys keep their text meaning; a list such as the scenario's takes them as the view's)
      if(path.some(n=>n.isContentEditable||n.matches?.('input:not([type=range],[type=checkbox],[type=radio],[type=button],[type=color]),textarea,[role=textbox],[role=combobox],dialog[open]')))return;
      const key=e.key.toLowerCase(),direction=key==='z'?(e.shiftKey?'redo':'undo'):
        (key==='y' && e.ctrlKey&&!e.metaKey&&!e.shiftKey?'redo':null);
      if(!direction)return;
      const action=available(direction,{keyboard:true});
      if(!action)return;
      e.preventDefault();run(direction,action);
    });
    sync();return {root,sync};
  }
  function reference(project,revision,c,index){
    const f=c.features[index];if(!f)return null;
    const args=Object.fromEntries(Object.entries({...f.dimensions,...f.args}).filter(([key])=>key!=='rings'));
    const url='/p/'+encodeURIComponent(project)+'/history?'+new URLSearchParams({rev:String(revision),part:c.id,feature:f.id});
    return {project,revision,component:c.id,feature:f.id,type:f.type,args,url,...(c.instanceOf?{master:c.instanceOf}:{})};
  }
  function message(ref){return 'CAD feature · '+ref.component+' / '+ref.feature+' ('+ref.type+')'+(ref.master?' · shared definition '+ref.master:'')+' · revision '+ref.revision+'\n'+JSON.stringify(ref.args)+'\n'+ref.url;}
  function mount(root,handlers){
    root.classList.add('cad-timeline');
    root.innerHTML='<div class="tl-tools"><strong>Timeline</strong><span class="tl-options"></span><span class="tl-label" role="status"></span><button type="button" class="tl-chat" aria-label="Attach selected feature to chat">'+icon('chat')+'<span>Ask chat</span></button></div><div class="tl-bottom"><button type="button" class="tl-prev" aria-label="Previous step">'+icon('previous')+'</button><div class="tl-scroll"><div class="tl-strip"><div class="tl-marks"></div><input class="tl-range" type="range" min="0" step="1" aria-label="Timeline position"></div></div><button type="button" class="tl-next" aria-label="Next step">'+icon('next')+'</button><button type="button" class="tl-end" aria-label="Return to saved position" title="Return to saved position">'+icon('end')+'</button></div>';
    const get=s=>root.querySelector(s),marks=get('.tl-marks'),range=get('.tl-range'),strip=get('.tl-strip'),status=get('.tl-label');
    let items=[],at=0,saved=0;
    // (10 Dec, layout round 2) a step's line, readable everywhere (a phone, the keyboard): a revision leads with its number, when and who (never cut),
    // then what changed, which wraps instead of being cut; a step without those parts is its one label
    function show(item,peek=false){
      status.classList.toggle('tl-peek',peek);
      if(item?.what==null){status.classList.remove('tl-rich');status.textContent=item?.label||'';return;}
      const meta=document.createElement('span'),what=document.createElement('span');
      meta.className='tl-meta';
      [item.head,item.when,item.who].filter(Boolean).forEach((t,i)=>{if(i)meta.append(' · ');const part=document.createElement('span');part.textContent=t;meta.append(part);});          // (it wraps between its parts)
      what.className='tl-what';what.textContent=item.what;
      status.classList.add('tl-rich');status.replaceChildren(meta,what);
    }
    function selected(index,scroll){
      at=index;range.value=index;
      const item=items[at];
      [...marks.children].forEach((b,i)=>{b.setAttribute('aria-current',String(i===at));b.classList.toggle('tl-later',i>at);});
      show(item);range.setAttribute('aria-valuetext',item?.label||'');
      get('.tl-prev').disabled=!items.length||at===0;get('.tl-next').disabled=at>=items.length-1;
      get('.tl-end').disabled=!items.length||at===saved;get('.tl-chat').hidden=!item?.ref;
      if(scroll&&marks.children[at]){const sc=get('.tl-scroll'),b=marks.children[at];sc.scrollLeft=b.offsetLeft+b.offsetWidth/2-sc.clientWidth/2;}
    }
    function visit(i,scroll=true){
      if(!items[i])return;
      selected(i,scroll);handlers.visit(i,items[i]);
    }
    function set(list,tip,index=tip){
      items=list;saved=tip;marks.replaceChildren();
      list.forEach((item,i)=>{const b=document.createElement('button');b.type='button';b.title=item.ref?item.label+' · '+item.ref.feature:item.label;b.setAttribute('aria-label',item.label);b.innerHTML=icon(item.type);b.onclick=()=>visit(i);
        b.onfocus=()=>{if(i!==at && b.matches(':focus-visible'))show(items[i],true);};b.onblur=()=>{if(status.classList.contains('tl-peek'))show(items[at]);};          // (the keyboard reads a mark's line before choosing it)
        marks.append(b);});
      strip.style.setProperty('--steps',String(Math.max(1,list.length)));range.max=Math.max(0,list.length-1);range.disabled=list.length<2;
      selected(index,true);
    }
    get('.tl-prev').onclick=()=>visit(at-1);get('.tl-next').onclick=()=>visit(at+1);get('.tl-end').onclick=()=>visit(saved);
    get('.tl-chat').onclick=()=>{if(items[at]?.ref)handlers.chat(items[at].ref);};
    range.oninput=()=>visit(range.valueAsNumber,false);
    return {set,visit,status:t=>{status.classList.remove('tl-rich','tl-peek');status.textContent=t;},options:get('.tl-options'),root};
  }
  function features(project,rev,c){
    return [{type:'start',label:'0 · Before first feature'},...c.features.map((f,i)=>({type:f.type,label:(i+1)+' · '+(names[f.type]||f.type)+(typeof f.args.size==='number'?' · '+f.args.size+' mm':''),ref:reference(project,rev,c,i)}))];
  }
  // Serialize outstanding renders and collapse intermediate drag positions. A late response
  // cannot replace a different selected component, revision or step.
  // (11 Dec: sliding lagged and sometimes went blank) the step asked for always goes first; when nothing is asked, the component's other steps are
  // built in the background, one at a time, so the slider soon answers at once; a failed step keeps the last picture and says why
  function playback(base,show,status){
    let epoch=0,job=null,running=false,timer,cache=new Map(),warm=[];
    function cancel(){epoch++;job=null;warm=[];clearTimeout(timer);cache.clear();show(null);}
    function keep(url,mesh){cache.set(url,mesh);if(cache.size>200)cache.delete(cache.keys().next().value);}
    async function run(){
      if(running||(!job&&!warm.length))return;running=true;
      try{
        while(job||warm.length){
          if(job){
            const q=job;job=null;
            try{
              let mesh=cache.get(q.url);
              if(!mesh){const r=await fetch(q.url);if(!r.ok)throw Error((await r.json()).error||'Preview unavailable');mesh=await r.json();}
              keep(q.url,mesh);if(epoch!==q.id)continue;
              show(mesh);status(q.label);
            }catch(e){if(epoch===q.id)status('Preview unavailable · '+e.message,false);}
          }else{
            const url=warm.shift();if(cache.has(url))continue;
            try{const r=await fetch(url);if(r.ok)keep(url,await r.json());}catch(e){/* a step that fails is asked again on the next visit */}
          }
        }
      }finally{running=false;}
    }
    function warmAll(rev,c){
      const urls=[];for(let k=1;k<c.tip;k++)urls.push(base+'/preview?'+new URLSearchParams({rev,part:c.id,tip:k}));
      const sig=rev+'|'+c.id;if(warm.sig!==sig){warm=urls.filter(u=>!cache.has(u));warm.sig=sig;}
    }
    function request(rev,c,i,label,exact=false){          // exact: the view draws another revision than this one, so its saved end is fetched too
      const id=++epoch;job=null;clearTimeout(timer);
      if(i===c.tip && !exact){show(null);status(label);return;}
      if(i===0){show({v:[],f:[],volume:0});status(label);return;}
      const url=base+'/preview?'+new URLSearchParams({rev,part:c.id,tip:i});
      warmAll(rev,c);
      if(cache.has(url)){show(cache.get(url));status(label);setTimeout(run,65);return;}
      status(label+' · building',false);job={id,url,label};timer=setTimeout(run,65);
    }
    return {request,cancel};
  }
  return {mount,features,reference,message,playback,icon,commands};
})();
