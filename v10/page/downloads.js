// Keep a visible save action after generation, including when a browser suppresses an automatic download.
(function(){
  const pending=new WeakSet(), saved=new WeakMap(), failed=new WeakMap();
  const guideLink=a=>{const address=new URL(a.href,location.href);return address.origin===location.origin && /^\/p\/[0-9a-f]{20}\/history\/manual\.pdf$/.test(address.pathname);};
  // (12 Dec, the lane's checker: "a Cmd-click (or middle-click) on a revision's 'Download assembly PDF' link that is not ready opens no tab and shows nothing
  // for the whole build") a guide's PDF link opened in a new tab or window (Cmd- or Ctrl-click, Shift-click, a middle click) is the browser's own: the
  // link's download attribute, which made it a download that waited for the build with nothing to see, is set aside for that click, so the tab opens on
  // the dashboard's waiting page while the PDF is made and downloads it when it is ready (a ready one at once). 'Open link in new tab' is such a tab.
  function newTab(event){
    const a=event.target.closest?.('a[href]');
    if(!a || event.defaultPrevented || !/^https?:$/.test(location.protocol) || !guideLink(a))return;
    if(!(event.type==='auxclick'?event.button===1:event.button===0 && (event.ctrlKey || event.metaKey || event.shiftKey)))return;
    const name=a.getAttribute('download'),target=a.getAttribute('target');
    if(name==null && target)return;
    a.removeAttribute('download');if(!target)a.target='_blank';          // (a click that would open it here, Ctrl-click on a Mac: a tab too, never this page)
    setTimeout(()=>{if(name!=null && !a.hasAttribute('download'))a.setAttribute('download',name);if(!target)a.removeAttribute('target');});          // (after the browser has opened it)
  }
  document.addEventListener('click',newTab);document.addEventListener('auxclick',newTab);
  document.addEventListener('click',async event=>{
    const a=event.target.closest?.('a[href]');
    if(!a || event.defaultPrevented || event.button!==0 || event.ctrlKey || event.metaKey || event.shiftKey || !/^https?:$/.test(location.protocol))return;          // (Option-click, the browser's download: the same progress here)
    const dedicated=a.hasAttribute('data-pdf-download');
    const nativeGuide=guideLink(a);
    if(!nativeGuide)return;          // (11 Dec: the download still failed) a ready file downloads natively from the click itself: a save scripted after the fetch lost the click and browsers blocked it; only a guide built on request is fetched and saved here
    event.preventDefault();if(pending.has(a))return;
    const url=a.href,filename=a.download,label=a.dataset.label || a.textContent;a.dataset.label=label;
    let item=saved.get(a);
    try{
      pending.add(a);a.setAttribute('aria-busy','true');a.textContent='Preparing PDF…';a.parentElement.querySelector('[data-pdf-error]')?.remove();
      if(!item || item.url!==url){
        if(item){URL.revokeObjectURL(item.blob);saved.delete(a);}
        let r;
        do{
          const headers=nativeGuide?{Prefer:'respond-async'}:{};
          if(nativeGuide && failed.get(a)===url){headers['X-Guide-Retry']='1';failed.delete(a);}
          r=await fetch(url,{headers});
          if(nativeGuide && r.status===202){
            const status=await r.json();
            a.textContent=status.state==='queued'?'PDF queued…':'Preparing PDF…';
            await new Promise(resolve=>setTimeout(resolve,2000));
          }
        }while(nativeGuide && r.status===202);
        if(!r.ok){const info=await r.json().catch(()=>({}));throw Error(info.error||'Download unavailable.');}
        const blob=await r.blob();if(await blob.slice(0,5).text()!=='%PDF-')throw Error('The server did not return a PDF.');
        const name=filename || /filename="([^"]+)"/i.exec(r.headers.get('Content-Disposition')||'')?.[1] || 'Assembly.pdf';
        item={url,blob:URL.createObjectURL(blob),name,count:0};if(dedicated)saved.set(a,item);
      }
      item.count++;
      const link=document.createElement('a');link.href=item.blob;link.download=item.count===1?item.name:item.name.replace(/\.pdf$/i,' ('+item.count+').pdf');
      document.body.append(link);link.click();link.remove();
      if(!dedicated)setTimeout(()=>URL.revokeObjectURL(item.blob),60000);
      if(a.href===url)a.textContent=dedicated?'Download again':label;
    }catch(error){failed.set(a,url);a.textContent=label;if(!a.isConnected)return;let feedback=a.parentElement.querySelector('[data-pdf-error]');if(!feedback){feedback=document.createElement('p');feedback.dataset.pdfError='';feedback.setAttribute('role','alert');a.after(feedback);}feedback.textContent=error.message;}
    finally{pending.delete(a);a.removeAttribute('aria-busy');}
  });
})();
