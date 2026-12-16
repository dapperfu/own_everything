(function(){
  const id=location.pathname.split('/')[2],base='/p/'+encodeURIComponent(id)+'/';
  const token=document.querySelector('meta[name=project-token]')?.content;
  const scope=document.querySelector('meta[name=scope]')?.content;
  if(!id || ['connect','phone','library'].includes(scope))return;
  const bar=document.querySelector('.bar'),trigger=document.createElement('button'),chat=document.createElement('button');
  trigger.className=chat.className='btn';trigger.type=chat.type='button';trigger.hidden=true;
  chat.textContent='Console';if(scope==='desktop'||scope==='workspace'){chat.hidden=true;document.addEventListener('project-ready',e=>{chat.hidden=!e.detail.ready;});}bar.append(trigger,chat);ProjectMeasurements.mount(trigger,id);
  if(id==='folding-board'){
    chat.onclick=()=>location.assign(base+'#phone=chat');          // (13 Dec: the board's page is its project path, /p/folding-board/)
    document.addEventListener('cad-feature-chat',e=>{
      const r=e.detail;location.assign(base+'#'+new URLSearchParams({phone:'chat',cadrev:r.revision,cadpart:r.component,cadfeature:r.feature}));
    });
    return;
  }
  const dialog=document.createElement('dialog');dialog.className='measure-dialog project-chat';dialog.setAttribute('aria-label','Project console');
  dialog.innerHTML='<header><h2>Project console</h2><button class="btn" aria-label="Close console">×</button></header><section><div class="chat-log" aria-live="polite"></div><form><textarea rows="3" maxlength="20000" required aria-label="Project message" placeholder="Ask about this design"></textarea><button class="btn primary">Send</button></form><p role="status"></p></section>';
  document.body.append(dialog);
  const close=dialog.querySelector('header button'),log=dialog.querySelector('.chat-log'),form=dialog.querySelector('form'),input=form.querySelector('textarea'),send=form.querySelector('button'),status=dialog.querySelector('[role=status]');
  let timer=null,last='',writing=false,ticket=0,nonce=null,feature=null;
  const chip=document.createElement('span'),chipText=document.createElement('span'),remove=document.createElement('button');
  chip.hidden=true;chip.className='tl-ref';remove.type='button';remove.textContent='×';remove.setAttribute('aria-label','Remove feature reference');
  remove.onclick=()=>{feature=null;chip.hidden=true;nonce=null;};chip.append(chipText,remove);form.prepend(chip);
  document.addEventListener('cad-feature-chat',e=>{
    if(writing)return;feature=e.detail;nonce=null;chipText.textContent=feature.component+' / '+feature.feature+' · r'+feature.revision;chip.hidden=false;chat.click();
  });
  close.onclick=()=>dialog.close();
  async function refresh(){
    const t=++ticket;
    try{const r=await fetch(base+'chat');const data=await r.json();if(!r.ok)throw Error(data.error);
      if(t!==ticket || !dialog.open)return;
      const signature=JSON.stringify(data.messages),busy=data.messages.some(m=>m.state==='pending');
      if(last!==signature){
        last=signature;log.replaceChildren();
        for(const m of data.messages){for(const [role,text] of [['You',m.text],['Console',m.reply]]){
          if(!text)continue;const line=document.createElement('p'),label=document.createElement('b');label.textContent=role;
          if(role==='You' && m.briefVersion){const pin=document.createElement('a');pin.dataset.briefVersion=m.briefVersion;
            pin.className='brief-turn-link';pin.href=base+'?brief=working&briefVersion='+m.briefVersion;pin.textContent='Brief v'+m.briefVersion;
            label.append(' · ',pin);}
          line.append(label,document.createTextNode(text));log.append(line);
        }}log.scrollTop=log.scrollHeight;
      }
      const running=data.messages.find(m=>m.state==='pending');          // (9 Dec: the turn's phase and status, turns.js)
      send.disabled=busy||writing;status.textContent=busy?(window.TurnProgress&&running&&running.progress?TurnProgress.label(running,'Agent')+(running.progress.status?' · '+running.progress.status:''):'Working…'):'';
    }catch(e){status.textContent=e.message;}
  }
  chat.onclick=()=>{if(!dialog.open){BoardDialogs.open(dialog,{x:close});refresh();timer=setInterval(refresh,2000);}input.focus();};
  dialog.onclose=()=>{clearInterval(timer);ticket++;};
  input.oninput=()=>{nonce=null;};
  form.onsubmit=async e=>{
    e.preventDefault();if(writing||!input.value.trim())return;
    const draft=input.value,attached=feature;const message=draft+(attached?'\n\n'+CADTimeline.message(attached):'');nonce=nonce || Array.from(crypto.getRandomValues(new Uint32Array(4)),x=>x.toString(16).padStart(8,'0')).join('');
    writing=true;send.disabled=true;
    try{const r=await fetch(base+'chat',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':token},body:JSON.stringify({text:message,nonce})});
      if(!r.ok)throw Error((await r.json()).error);if(input.value===draft && feature===attached){input.value='';remove.click();nonce=null;}await refresh();
    }catch(e){status.textContent=e.message;}finally{writing=false;}
  };
})();
