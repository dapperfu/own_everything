// Orbit, snap and projection controls for the CAD viewport.
window.CADViews = (() => {
  const icon = key => UIKit.icon(key);          // (its icons: the kit's, ui-kit.js)
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const matrix = values => 'matrix3d('+values.map(n => +n.toFixed(6)).join(',')+')';
  function mount(corner,options) {
    corner.innerHTML = '<div class="vcs" id="vcs" tabindex="0" role="group" aria-label="Orbit cube. Arrow keys rotate. Enter snaps to the nearest face, edge or corner." title="Drag to orbit or choose a face, edge or corner"><div class="vcb" id="vcb"></div></div><div class="vbar">'+
      '<button class="ib" type="button" id="vhome" aria-label="Home view" title="Home view">'+icon('home')+'</button>'+
      '<button class="ib" type="button" id="vproj" aria-pressed="false" aria-label="Orthographic projection" title="Orthographic projection">'+icon('projection')+'</button></div>';
    const scene=corner.querySelector('.vcs'),cube=scene.firstElementChild,projection=corner.querySelector('#vproj');
    corner.querySelector('#vhome').onclick=options.home;
    // Both models use Y up. The board faces +X at its nose. Project front drawings look along +Z.
    const axes=options.frontX?[['front','back'],['top','bottom'],['right','left']]:[['right','left'],['top','bottom'],['front','back']];
    const directions={},cells=[];
    for (let axis=0;axis<3;axis++) for (const sign of [1,-1]) {
      const n=[0,0,0];n[axis]=sign;
      const up=axis===1?[0,0,-sign]:[0,1,0],right=cross(up,n);
      const face=document.createElement('div');face.className='vf '+['x','y','z'][axis];
      const u=[right[0],-right[1],right[2]],v=[-up[0],up[1],-up[2]],out=[n[0],-n[1],n[2]];
      face.style.transform=matrix([...u,0,...v,0,...out,0,...out.map(x=>27*x),1]);
      for(let j=-1;j<=1;j++) for(let i=-1;i<=1;i++) {
        const d=n.map((x,k)=>x+i*right[k]-j*up[k]);
        const key=d.map((x,k)=>x?axes[k][x>0?0:1]:'').filter(Boolean).join('-');
        directions[key]=d;
        const cell=document.createElement('i');cell.dataset.k=key;face.append(cell);cells.push(cell);
      }
      const label=document.createElement('b');label.textContent=axes[axis][sign>0?0:1].toUpperCase();face.append(label);cube.append(face);
    }
    let drag=null,transform='',previous=null,orthoState=false,direction=[1,1,1];
    projection.onclick=()=>options.project(!orthoState);
    scene.onkeydown=e=>{
      const delta={ArrowLeft:[-16,0],ArrowRight:[16,0],ArrowUp:[0,-16],ArrowDown:[0,16]}[e.key];
      if(!delta && e.key!=='Enter' && e.key!==' ')return;
      e.preventDefault();e.stopPropagation();options.start?.();
      if(delta){options.orbit(...delta);return;}
      let closest='',best=-Infinity;
      for(const [key,d] of Object.entries(directions)){
        const score=d.reduce((sum,v,i)=>sum+v*direction[i],0)/Math.hypot(...d);
        if(score>best){best=score;closest=key;}
      }
      options.view(closest);
    };
    scene.onpointerdown=e=>{
      if(e.button!==0||drag)return;
      const hit=document.elementFromPoint(e.clientX,e.clientY);
      drag={id:e.pointerId,x:e.clientX,y:e.clientY,dx:0,dy:0,moved:false,key:scene.contains(hit)?hit.closest('[data-k]')?.dataset.k:null};
      scene.setPointerCapture(e.pointerId);options.start?.();e.preventDefault();
    };
    scene.onpointermove=e=>{
      if(!drag||e.pointerId!==drag.id)return;
      drag.dx+=e.clientX-drag.x;drag.dy+=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;
      if(!drag.moved && Math.hypot(drag.dx,drag.dy)<4)return;
      drag.moved=true;scene.classList.add('drag');options.orbit(drag.dx,drag.dy);drag.dx=drag.dy=0;
    };
    scene.onlostpointercapture=scene.onpointercancel=()=>{drag=null;scene.classList.remove('drag');};
    scene.onpointerup=e=>{
      if(!drag||drag.id!==e.pointerId)return;
      const key=!drag.moved && drag.key;drag=null;scene.classList.remove('drag');
      if(key)options.view(key);
    };
    function sync(x,y,z){
      direction=z;
      const t=matrix([x[0],-y[0],z[0],0,-x[1],y[1],-z[1],0,x[2],-y[2],z[2],0,0,0,0,1]);
      if(t!==transform){cube.style.transform=t;transform=t;}
    }
    function state(key,ortho){
      if(key!==previous){
        for(const cell of cells)cell.classList.toggle('on',cell.dataset.k===key);
        previous=key;
      }
      projection.setAttribute('aria-pressed',String(ortho));
      projection.title='Orthographic projection';          // (10 Dec: the same name as its aria-label; aria-pressed says whether it is on)
      orthoState=ortho;
    }
    return {directions,sync,state};
  }
  return {mount};
})();
