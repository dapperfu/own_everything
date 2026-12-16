// Orthographic CAD profile and boundary conditions share one model-to-paper transform.
// (12 Dec) no buttons on the left that do things: chip(), a button with the chat icon, attaches a request to the chat (window.BoardWork.request: its
// title and context as a chip, the start of the sentence in the message box, for the owner to finish and send). Every Analysis action that would make
// or run something is one.
window.AnalysisView=(()=>{
  // A request asked again with other numbers (a foot moved since the first press) is ONE chip, with the numbers as they are now: work8.js keeps one chip per
  // id and never changes its context, so each context is its own id (a short hash of it), and the earlier chip of the same request, while it is still on the
  // message, is removed the way the owner removes one (its own ×)
  const ASKED=new Map();
  function hash(s){let h=2166136261;for(let i=0;i<s.length;i++){h^=s.charCodeAt(i);h=Math.imul(h,16777619);}return (h>>>0).toString(36);}
  function ask(request){
    const attach=window.BoardWork?.request;
    if(typeof attach!=='function')return 'The chat is still opening on this page: try again in a moment.';
    const key=request.kind+'.'+(request.method||''),context=String(request.context||''),r=Object.assign({},request,{method:hash(context)+'.'+(request.method||'')}),was=ASKED.get(key);
    if(was && was.method!==r.method){
      const old=[...document.querySelectorAll('#chsn .tchip')].find(t=>t.getAttribute('title')===was.tip),remove=old?.querySelector('button[data-tchip]');
      if(remove && !remove.disabled)remove.click();
    }
    if(attach(r)===false)return 'The chat is sending a message: try again when it is done.';
    ASKED.set(key,{method:r.method,tip:r.title+(context?' · '+context.slice(0,300):'')});
    return '';
  }
  function chip(label,request,options={}){
    const b=document.createElement('button');b.type='button';b.className='btn an-chip';if(options.id)b.id=options.id;
    b.title=options.title || 'Ask the agent in the chat';b.setAttribute('aria-label',label+' (in the chat)');
    b.innerHTML=UIKit.icon('chat');          // (the chat's own icon, the kit's: one function, one icon)
    const text=document.createElement('span');text.textContent=label;b.append(text);
    b.onclick=()=>{
      const r=typeof request==='function'?request():request,error=r?ask(r):'';
      let note=b.nextElementSibling?.classList.contains('an-note')?b.nextElementSibling:null;
      if(error){if(!note){note=document.createElement('small');note.className='an-note';note.setAttribute('role','status');b.after(note);}note.textContent=error;}
      else{note?.remove();b.blur();}
    };
    return b;
  }
  function path(rings,project){
    return (rings||[]).map(ring=>{
      const points=ring.map(project);
      return points.length>2 && points.every(Boolean)?'M'+points.map(p=>p.slice(0,2).map(n=>n.toFixed(2)).join(',')).join('L')+'Z':'';
    }).join('');
  }
  function graphic(profile,loads,label){
    if(!profile)return '';
    const dot=(a,b)=>a.reduce((s,n,i)=>s+n*b[i],0);
    const project=p=>[dot(p,profile.right)*profile.scale+profile.offset[0],dot(p,profile.down)*profile.scale+profile.offset[1]];
    let svg='<svg role="img" aria-label="Projected CAD and applied forces" viewBox="0 0 '+profile.size.join(' ')+'"><image width="'+profile.size[0]+'" height="'+profile.size[1]+'" href="data:image/png;base64,'+profile.image+'"/>';
    const largest=Math.max(1,...loads.map(f=>Math.hypot(...f.force)));
    for(const f of loads){
      const p=project(f.at),u=dot(f.force,profile.right),v=dot(f.force,profile.down),m=Math.hypot(u,v);
      const color=f.reaction?'var(--link,#196fa3)':'var(--orange,#c54520)';
      if(f.rings?.length)svg+='<path d="'+path(f.rings,project)+'" fill="'+color+'" fill-opacity=".29" fill-rule="evenodd" stroke="'+color+'" stroke-width=".8"/>';
      if(m<.01){
        if(Math.hypot(...f.force)<.01)continue;
        // right × down points into the paper; a cross is into the page.
        const a=profile.right,b=profile.down,into=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
        svg+='<g transform="translate('+p.join(' ')+')" stroke="'+color+'"><circle r="3.5" fill="white"/>'+(dot(f.force,into)>0?'<path d="M-2 -2l4 4m0 -4l-4 4"/>':'<circle r="1.25" fill="'+color+'"/>')+'</g>';continue;
      }
      const dx=u/m,dy=v/m,length=12+12*m/largest;
      const x=p[0],y=p[1],draw=(a,b)=>a.toFixed(2)+' '+b.toFixed(2);
      svg+='<g stroke="'+color+'" fill="none" stroke-width="1.9" stroke-linecap="round"><path d="M'+draw(x-length*dx,y-length*dy)+'L'+draw(x,y)+'l'+draw(-5*dx+2.5*dy,-5*dy-2.5*dx)+'M'+draw(x,y)+'l'+draw(-5*dx-2.5*dy,-5*dy+2.5*dx)+'"/></g>';
    }
    return svg+'</svg><figcaption>'+label+'</figcaption>';
  }
  function renderCalculations(host, records, revision, base, openKeys, linked, pose){
    const pinned=linked && records.find(item=>item.revision===revision && (item.pose||'riding')===pose && (item.id===linked || item.aliases?.includes(linked)));

    const tag=(name,text,css)=>{
      const el=document.createElement(name);if(text!=null)el.textContent=text;if(css)el.className=css;return el;
    };
    const number=n=>Number(n.toPrecision(5)).toLocaleString('en-US',{maximumSignificantDigits:5,useGrouping:false});
    const units={'1':'','mm2':'mm²','m2':'m²','mm3':'mm³','m3':'m³','mm4':'mm⁴','m4':'m⁴','N*m':'N·m','N*mm':'N·mm','kg/m3':'kg/m³','m/s2':'m/s²'};
    const measure=(value,unit)=>number(value)+' '+(units[unit]??unit);
    function record(item, target, historic){
      const details=tag('details',null,'analysis-calculation');
      details.dataset.analysisCalculation=item.id;details.open=linked?item===pinned:openKeys.has(item.id);
      const summary=tag('summary'),title=tag('span',item.title),value=tag('strong',measure(item.value,item.unit));
      summary.append(title,value);
      if(item.inputs.some(row=>row.newerReading))summary.append(tag('small',' · Earlier owner reading','analysis-unresolved'));
      details.append(summary,tag('code',item.expression));
      const table=tag('table',null,'analysis-inputs'),body=table.createTBody();table.setAttribute('aria-label','Calculation inputs');
      for(const row of item.inputs){
        const tr=body.insertRow(),th=tag('th',row.name);th.scope='row';
        const td=tr.insertCell();td.append(tag('strong',measure(row.value,row.unit)));
        const source=row.basis || (row.study?[row.part,row.metric,'solver']: [row.part,row.feature,row.parameter]).filter(Boolean).join(' / ');
        const hint=tag('small',source);
        if(row.measurement && row.briefVersion){
          const a=tag('a','Original reading'),url=new URL(base,location.origin);
          url.searchParams.set('rev',item.revision);url.searchParams.set('brief','inputs');url.searchParams.set('briefVersion',row.briefVersion);
          url.searchParams.set('briefSource',row.measurement);url.hash='ws=analysis';
          a.href=url.href;a.dataset.briefVersion=String(row.briefVersion);a.dataset.briefSource=row.measurement;hint.append(' · ',a);
        }
        td.append(hint);
        if(row.newerReading)td.append(tag('small','Latest reading · '+ProjectMeasurements.reading(row.newerReading.value,row.newerReading.unit)));
        tr.prepend(th);
      }
      details.append(table);
      if(historic){
        const a=tag('a','Open '+(item.revision?'R'+item.revision:'initial workspace'));
        const u=new URL(base,location.origin);u.searchParams.set('rev',item.revision);
        if(item.pose && item.pose!=='riding')u.searchParams.set('pose',item.pose);
        u.hash=new URLSearchParams({ws:'analysis',calc:item.id}).toString();a.href=u.href;details.append(a);
      }
      target.append(details);
    }
    // Every calculation the project made, once: its newest result (8 Dec: almost every agent edit is a new revision, so the panel
    // showed one 'current' calculation and hid the other sixteen under 'Earlier').
    const latest=new Map();
    for(const r of records){const key=r.title;const seen=latest.get(key);if(!seen || r.revision>seen.revision || (r.revision===seen.revision && (r.created||0)>(seen.created||0)))latest.set(key,r);}
    const shown=[...latest.values()].sort((a,b)=>(b.revision===revision)-(a.revision===revision) || b.revision-a.revision || a.title.localeCompare(b.title));
    let earlier=records.filter(r=>!shown.includes(r));
    const section=tag('section',null,'analysis-records');
    if(linked && !pinned)section.append(tag('p','This calculation is unavailable at the displayed revision and position.','analysis-unresolved'));
    if(pinned)record(pinned,section,false);
    let heading=null;
    for(const row of shown){
      if(row===pinned)continue;
      const label=row.revision===revision?(revision?'Checked at R'+revision:'Recorded before CAD'):'Last checked at an earlier revision';
      if(label!==heading){section.append(tag('h4',label));heading=label;}
      record(row,section,row.revision!==revision);
      if(row.revision!==revision)section.lastElementChild.querySelector('summary').append(tag('small',' · R'+row.revision,'muted'));
    }
    if(!records.length)section.append(tag('p','No saved calculations.','small muted'));
    if(earlier.length){
      const history=tag('details',null,'analysis-earlier');history.dataset.analysisCalculation='earlier';history.open=openKeys.has('earlier');
      history.append(tag('summary','Superseded results · '+earlier.length));
      const groups=new Map();
      for(const row of earlier){if(!groups.has(row.revision))groups.set(row.revision,[]);groups.get(row.revision).push(row);}
      for(const [rev,rows] of [...groups].sort((a,b)=>b[0]-a[0])){
        history.append(tag('h4',rev?'Revision '+rev:'Before CAD'));
        for(const row of rows)record(row,history,true);
      }
      section.append(history);
    }
    host.append(section);
  }

  function renderGeometry(host, records, revision, base, linked, openKeys, label, axes){
    const tag=(name,text,css)=>{
      const el=document.createElement(name);if(text!=null)el.textContent=text;if(css)el.className=css;return el;
    };
    const number=(v,unit='')=>Number.isFinite(v)?Number(v.toPrecision(5))+(unit?' '+unit:''):'Unspecified';
    function poseLabel(p,current){
      const fallback=p==='riding'?'As designed':p || 'Unspecified';
      if(!current || !axes?.length)return fallback;
      const indexes=p==='riding'?axes.map(a=>a.stations.indexOf(a.reference)):
        /^position-\d+(?:-\d+)*$/.test(p)?p.slice(9).split('-').map(Number):[];
      if(indexes.length!==axes.length || indexes.some((index,i)=>axes[i].stations[index]===undefined))return fallback;
      return axes.map((axis,i)=>axis.label+' '+axis.stations[indexes[i]]+(axis.kind==='pivot'?'°':' mm')).join(' · ');
    }
    const names={'clear':'Clear','obstructed':'Obstructed','conditional':'Friction unverified','meets inputs':'Meets stated inputs','fails inputs':'Fails stated inputs'};
    const q=n=>Array.isArray(n)?n.length:n;
    const point=v=>Array.isArray(v)?'['+v.map(n=>number(Math.abs(n)<1e-10?0:n)).join(', ')+']':'Unspecified';
    const range=(v,unit)=>Array.isArray(v)?v.map(n=>number(n)).join('–')+' '+unit:number(v,unit);
    function card(row,parent){
      const current=row.revision===revision,id=row.recordId;
      const details=tag('details',null,'geometry-record');
      details.dataset.analysisCheck=id;details.open=id===linked || openKeys.has(id);
      const summary=tag('summary'),outcome=tag('strong',names[row.status] || 'Unverified');
      outcome.dataset.outcome=row.status;
      const title=row.title || row.kind;
      summary.append(tag('span',row.pose && (row.pose!=='riding' || (current && axes?.length))?title+' · '+poseLabel(row.pose,current):title),outcome);details.append(summary);
      const t=tag('table',null,'analysis-inputs'),body=t.createTBody();t.setAttribute('aria-label','Geometric check results');
      const add=(name,value)=>{const r=body.insertRow(),th=tag('th',name);th.scope='row';r.append(th,tag('td',value));};
      add('Position',poseLabel(row.pose,current));
      if(row.kind==='field-of-view'){
        add('Field of view',number(row.horizontalDeg)+'° × '+number(row.verticalDeg)+'°');
        add('Depth',number(row.depthMm,'mm'));add('Parts checked',number(q(row.checkedParts)));
        if(row.sensor)add('Camera component',current?label(row.sensor):row.sensor);
        add('Optical origin',point(row.originMm)+' mm');
        if(row.targetPlane){add('Target plane point',point(row.targetPlane.pointMm)+' mm');add('Plane normal',point(row.targetPlane.normal));}
        for(const obstruction of row.obstructions || [])add((current?label(obstruction.part):obstruction.part)+' · overlap',number(obstruction.volumeMm3,'mm³'));
        for(const exclusion of row.excluded || [])add((current?label(exclusion.part):exclusion.part)+' · excluded',exclusion.reason);
      }else{
        add('Tipping margin',number(row.tipMarginNm,'N·m'));add('Restoring moment',number(row.gravityMomentNm,'N·m'));
        add('Pulling moment',number(row.appliedMomentNm,'N·m'));add('Horizontal pull',number(row.tugN,'N'));
        if(Array.isArray(row.massKg))add('Mass range',row.massKg.map(v=>number(v)).join('–')+' kg');
        if(row.tipFactor!=null)add('Tipping factor',number(row.tipFactor));
        add('Friction required',number(row.minFrictionRequired));
        add('Friction lower bound',row.frictionLowerBound==null?'Unverified':number(row.frictionLowerBound));
        if(row.frictionBasis)add('Friction source',row.frictionBasis);
        if(row.contacts?.length)add('Contacts',row.contacts.map(k=>current?label(k):k).join(', '));
      }
      details.append(t);
      if(row.massInputs?.length){
        const groups=tag('details');groups.append(tag('summary','Mass inputs · '+row.massInputs.length));
        const table=tag('table',null,'analysis-inputs');table.setAttribute('aria-label','Mass and density evidence');
        const body=table.createTBody();
        for(const input of row.massInputs){
          const tr=body.insertRow(),parts=(input.parts || []).map(k=>current?label(k):k);
          const names=tag('th',parts.join(', '));names.scope='row';
          const value=input.massKg==null?range(input.densityKgM3,'kg/m³'):range(input.massKg,'kg per component');
          const cell=tag('td');cell.append(tag('strong',value),tag('small',input.basis));
          if(input.centreBoundsMm)cell.append(tag('small','Local centre bounds '+input.centreBoundsMm.map(point).join(' to ')+' mm'));
          tr.append(names,cell);
        }
        groups.append(table);details.append(groups);
      }
      if(row.assumptions?.length){const list=tag('ul');for(const line of row.assumptions)list.append(tag('li',line));details.append(list);}
      if(current){
        const show=tag('button','Show in 3D','btn');show.type='button';show.dataset.showGeometry=id;
        show.onclick=()=>{
          const params=new URLSearchParams(location.hash.slice(1));params.set('ws','analysis');params.set('check',id);for(const field of ['study','calc','case','load'])params.delete(field);
          history.replaceState(history.state,'','#'+params);
          document.dispatchEvent(new CustomEvent('cad-show-geometry-check',{detail:row}));
        };
        details.append(show);
        if(row.kind==='support-stability'){
          const key=tag('div',null,'support-key');
          for(const [style,text] of [['area','Desk contact'],['edge','Tipping edge'],['point','Pull point']]){
            const mark=tag('span',text);mark.className=style;key.append(mark);
          }
          details.append(key);
          if(row.frictionLowerBound==null){          // (12 Dec: to the agent, as a request in the chat)
            details.append(chip('Review friction',{kind:'analysis-friction',method:String(id),title:'Review friction',label:title,
              context:'R'+revision+' · '+poseLabel(row.pose,current)+' · friction needed '+number(row.minFrictionRequired)+' · no friction source yet',
              text:'I would like you to review the friction of “'+title+'”: '}));
          }
        }
      }else{
        const a=tag('a','Open revision '+row.revision);
        const address=new URL(base,location.origin);address.searchParams.set('rev',row.revision);
        if(row.pose && row.pose!=='riding')address.searchParams.set('pose',row.pose);
        address.hash=new URLSearchParams({ws:'analysis',check:id}).toString();a.href=address.href;details.append(a);
      }
      parent.append(details);
    }
    const current=records.filter(row=>row.revision===revision),earlier=records.filter(row=>row.revision!==revision);
    if(linked && !records.some(row=>row.recordId===linked))host.append(tag('p','This check is unavailable in this project revision.','small muted'));
    const pinned=current.find(row=>row.recordId===linked);
    if(pinned)card(pinned,host);
    for(const row of current)if(row!==pinned)card(row,host);
    if(earlier.length){
      const old=tag('details',null,'analysis-earlier');old.dataset.analysisCheck='earlier-geometry';
      old.open=!current.length || openKeys.has('earlier-geometry') || earlier.some(r=>r.recordId===linked);
      old.append(tag('summary','Earlier geometric checks · '+earlier.length));
      for(const revision of [...new Set(earlier.map(row=>row.revision))].sort((a,b)=>b-a)){
        old.append(tag('h4','Revision '+revision));
        for(const row of earlier.filter(check=>check.revision===revision))card(row,old);
      }
      host.append(old);
    }
  }

  function supportProjection(record,project){
    const coord=p=>Array.isArray(p) && p.length===3 && p.every(Number.isFinite);
    const screen=p=>{
      if(!coord(p))return null;
      const s=project(p);return s && s.slice(0,2).every(Number.isFinite)?s.slice(0,2).map(n=>n.toFixed(2)).join(','):null;
    };
    if(!Array.isArray(record.supportHullMm) || record.supportHullMm.length<3 || record.pointsMm?.length!==2)return '';
    const hull=record.supportHullMm.map(screen),edge=record.pointsMm.map(screen),pull=screen(record.pullPointMm);
    if(!hull.every(Boolean) || !edge.every(Boolean) || !pull)return '';
    const colour=record.status==='fails inputs'?'#d34428':record.status==='conditional'?'#b86405':'#188260';
    return '<g data-support-projection="1"><polygon points="'+hull.join(' ')+'" fill="#158986" fill-opacity=".12" stroke="#158986" stroke-width="2" stroke-dasharray="4 3"><title>Ground contact boundary</title></polygon>'+
      '<polyline points="'+edge.join(' ')+'" fill="none" stroke="'+colour+'" stroke-width="4" stroke-linecap="round"><title>Limiting tipping edge</title></polyline>'+
      '<circle cx="'+pull.split(',')[0]+'" cy="'+pull.split(',')[1]+'" r="5" fill="#fff" stroke="#262626" stroke-width="2"><title>Pull application point</title></circle></g>';
  }
  return {path,graphic,renderCalculations,renderGeometry,supportProjection,chip,ask};
})();
