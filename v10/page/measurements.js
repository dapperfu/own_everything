(function(){
'use strict';
const element=(tag,text,cls)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;if(cls)node.className=cls;return node;};
const sketches = {
  diameter:['<circle cx="150" cy="72" r="52"/><circle cx="150" cy="72" r="10"/>',[98,72,202,72]],
  radius:['<circle cx="150" cy="72" r="52"/><circle cx="150" cy="72" r="4"/>',[150,72,202,72]],
  width:['<rect x="63" y="58" width="174" height="56" rx="8"/>',[63,42,237,42]],
  height:['<rect x="98" y="23" width="104" height="96" rx="8"/>',[80,23,80,119]],
  spacing:['<rect x="40" y="37" width="220" height="70" rx="12"/><circle cx="80" cy="72" r="10"/><circle cx="220" cy="72" r="10"/>',[80,72,220,72]]
};
const unitLabel=u=>({'1':'unitless',deg:'°'}[u] || u);
const reading=(value,unit)=>String(value)+(unit==='deg'?'':' ')+unitLabel(unit);
function drawGuide(q,base) {
  const template=sketches[q.guide],photo=Boolean(q.photo);
  if(!photo && !template)return null;
  const figure=element('figure');
  let coordinates=template?.[1] || [];
  if(photo){
    figure.className='photo-guide';
    const img=element('img');img.src=base+'media/'+q.photo+'?preview=1';img.alt=q.title;
    figure.append(img);coordinates=(q.points || []).map(n=>n*100);
    if(!coordinates.length)return figure;
  }
  const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox',photo?'0 0 100 100':'0 0 300 144');
  if(photo)svg.setAttribute('preserveAspectRatio','none');
  svg.setAttribute('role','img');
  const description=q.guide==='angle' && coordinates.length===6?'Two rays meeting at the marked vertex':
    q.guide==='force'&&coordinates.length===4?'Arrow in the direction of the applied force':
    coordinates.length===2?'Marked location':'Measure between the marked endpoints';
  svg.setAttribute('aria-label',q.title+'. '+description+'.');
  if(!photo)svg.innerHTML='<g fill="var(--line)" stroke="var(--muted)" stroke-width="2">'+template[0]+'</g>';
  const pairs=[];for(let i=0;i<coordinates.length;i+=2)pairs.push(coordinates.slice(i,i+2));
  function mark(type,attrs){
    const node=document.createElementNS(ns,type);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
    svg.append(node);
  }
  const stroke=line=>{
    for(const [color,width] of [['white',8],['var(--orange)',4]])mark('polyline',{points:line.map(p=>p.join(',')).join(' '),
      fill:'none',stroke:color,'stroke-width':width,'stroke-linecap':'round','stroke-linejoin':'round','vector-effect':'non-scaling-stroke'});
  };
  if(pairs.length>1)stroke(pairs);
  if(q.guide==='force' && pairs.length===2){
    const [[x,y],[ex,ey]]=pairs,dx=ex-x,dy=ey-y,n=Math.hypot(dx,dy),l=Math.min(6,n*.35),ux=dx/n,uy=dy/n;
    stroke([[ex-l*ux+l*.45*uy,ey-l*uy-l*.45*ux],[ex,ey],[ex-l*ux-l*.45*uy,ey-l*uy+l*.45*ux]]);
  }
  for(const [cx,cy] of pairs)mark('circle',{cx,cy,r:photo?1.7:4,fill:'var(--orange)',stroke:'white','stroke-width':2,'vector-effect':'non-scaling-stroke'});
  figure.append(svg);return figure;
}
function form(q,base,save) {
  if(q.kind && q.kind!=='number' && window.ProjectQuestions)return window.ProjectQuestions.form(q,base,save);          // (9 Dec: choice, yes/no, text, photo, location: questions.js)
  const card=element('article',undefined,'question');
  // (14 Dec: the span drawn on a frame of the video, short and to the point) its title, then the picture with the span marked, then at most one
  // short line of words
  card.append(element('h3',q.title));
  const figure=drawGuide(q,base);if(figure)card.append(figure);else card.classList.add('reading-only');
  if(q.instructions)card.append(element('p',q.instructions,'q-hint'));
  const quantity=q.quantity || {kind:'length',domain:'positive',title:'Length',units:['mm','cm','in']};
  const form=element('form',undefined,'actions');
  const input=element('input'); input.type='number'; input.step='any'; if(quantity.domain!=='signed')input.min='0'; input.required=true; input.inputMode='decimal'; input.placeholder=quantity.kind==='length'?'Length':'Value';input.title=quantity.title; input.setAttribute('aria-label',q.title);
  if(q.value!==null) input.value=q.value;
  const unit=element('select'); unit.setAttribute('aria-label','Measurement unit');
  for(const u of quantity.units)unit.add(new Option(unitLabel(u),u));
  unit.disabled=quantity.units.length===1;
  input.oninput=()=>input.setCustomValidity('');
  unit.value=q.answer_unit || q.unit;
  form.append(input,unit,element('button',q.value===null?'Save':'Update','btn primary'));
  const error=element('p',undefined,'measure-error');error.setAttribute('role','alert');card.append(error);
  form.onsubmit=async e=>{
    e.preventDefault();
    if(quantity.domain==='positive' && input.valueAsNumber<=0){input.setCustomValidity('Enter a positive '+quantity.title.toLowerCase()+'.');input.reportValidity();return;}
    const button=form.querySelector('button');button.disabled=true;error.textContent='';
    try{await save({id:q.id,revision:q.revision,value:input.valueAsNumber,unit:unit.value});}
    catch(err){error.textContent=err.message;}
    finally{button.disabled=false;}
  };
  if(q.value!==null) card.append(element('p','Saved measurement · '+reading(q.value,q.answer_unit)));
  card.append(form);
  return card;
}

let active=null;
async function open(project,id){
  active?.close();
  const base='/p/'+encodeURIComponent(project)+'/';
  const dialog=element('dialog',null,'measure-dialog'),head=element('header'),title=element('h2','Measurements');
  const close=element('button','×','btn');close.type='button';close.setAttribute('aria-label','Close measurements');close.onclick=()=>dialog.close();
  title.id='measure-dialog-title';dialog.setAttribute('aria-labelledby',title.id);head.append(title,close);
  const body=element('section','Loading…');dialog.append(head,body);document.body.append(dialog);active=dialog;
  dialog.onclose=()=>{if(active===dialog)active=null;dialog.remove();};
  BoardDialogs.open(dialog,{x:close});          // (11 Dec: the dialog standard, dialogs.js: X, Esc, a click outside; a typed value not saved asks first)
  async function load(){
    const response=await fetch(base+'questions');const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to load measurements.');
    if(!dialog.open)return;
    const rows=data.questions.filter(q=>q.value===null);rows.sort((a,b)=>Number(b.id===id)-Number(a.id===id));
    body.replaceChildren();
    if(!rows.length){body.textContent='All questions answered.';close.focus();return;}
    rows.forEach(q=>body.append(form(q,base,async answer=>{
      const r=await fetch(base+'answer',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':data.token},body:JSON.stringify(answer)});
      if(!r.ok){const problem=await r.json();if(r.status===409){await load();body.prepend(element('p',problem.error,'measure-error'));return;}throw Error(problem.error||'Could not save this measurement.');}
      document.dispatchEvent(new CustomEvent('measurement-saved',{detail:{project}}));await load();
    })));
    body.querySelector('input')?.focus({preventScroll:true});
  }
  try{await load();}catch(err){body.textContent=err.message;}
}
function mount(button,project){
  if(!button)return;button.onclick=()=>open(project);
  const update=async()=>{try{const r=await fetch('/p/'+project+'/pending');if(!r.ok)return;const d=await r.json();button.hidden=!d.count;button.textContent=d.count+' question'+(d.count===1?'':'s');}catch{}};
  update();document.addEventListener('measurement-saved',update);setInterval(()=>{if(!document.hidden)update();},10000);
}
document.addEventListener('click',event=>{const b=event.target.closest('[data-measure-project]');if(!b)return;event.preventDefault();open(b.dataset.measureProject,b.dataset.measureId);});
window.ProjectMeasurements={form,open,mount,reading};
})();
