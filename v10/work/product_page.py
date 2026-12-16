"""Render one actual page for the agent in the existing CAD image environment."""
import io
import json
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import tempfile
import zipfile
from urllib.parse import urljoin,urlsplit

from PIL import Image,ImageOps
from project_inspection import poppler

MAX_TEXT=16000


def extract_text(data):
    return ' '.join(data.split())


class Catalog(HTMLParser):
    def __init__(self,url):
        super().__init__()
        self.url=url;self.skip=0;self.chunks=[];self.links=[];self.anchor=None;self.anchor_text=[]

    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ('script','style','svg','noscript'):self.skip+=1
        if tag=='a':self.anchor=a.get('href');self.anchor_text=[]
        if tag=='img':
            alt=a.get('alt','')
            if self.anchor and alt:self.anchor_text.append(alt)
            if alt:self.add_link(a.get('src'),alt)
        if tag in ('br','p','h1','h2','tr','div','li'):self.chunks.append('\n')

    def handle_endtag(self,tag):
        if tag in ('script','style','svg','noscript'):self.skip=max(0,self.skip-1)
        if tag=='a':
            self.add_link(self.anchor,' '.join(self.anchor_text));self.anchor=None
        if tag in ('p','tr','h1','h2','div','li'):self.chunks.append('\n')

    def handle_data(self,data):
        if not self.skip:
            self.chunks.append(data+' ')
            if self.anchor:self.anchor_text.append(data)

    def add_link(self,href,label):
        if not href:return
        target=urljoin(self.url,href);label=extract_text(label)
        if urlsplit(target).scheme=='https' and label and re.search(r'dimension|drawing|datasheet|sketch|zeichnung|schéma|dessin|schita|schiță|\.pdf\b|\.(?:png|jpe?g)\b',label+' '+target,re.I):
            item=dict(url=target,label=label[:140])
            if item not in self.links:self.links.append(item)


def render(source, mime, url, term, page, preview):
    data=source.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            members=[i for i in archive.infolist() if not i.is_dir() and Path(i.filename).suffix.lower() in ('.step','.stp')]
            if len(members)!=1 or members[0].file_size>24*1024*1024 or members[0].flag_bits&1:
                return dict(format='CAD archive',pages=1,visual=False,text='',parts=[i.filename for i in members[:24]])
            with archive.open(members[0]) as entry:data=entry.read(24*1024*1024+1)
            if len(data)>24*1024*1024:raise ValueError('Choose a smaller single-part supplier STEP.')
            source=preview.parent/'extracted.step'
            source.write_bytes(data)
    if data.lstrip().upper().startswith(b'ISO-10303-21;'):
        if page!=1:raise ValueError('A STEP object has one measurement view.')
        from product_step import inspect
        return inspect(source,preview)
    if data.lstrip().startswith(b'%PDF-'):
        details=poppler('pdfinfo',source,timeout=12)
        total=int(re.search(rb'^Pages:\s*(\d+)',details,re.M)[1])
        if not 1<=page<=total:raise ValueError('Select a page from 1 to '+str(total)+'.')
        page_args=['-f',str(page),'-l',str(page)]
        text=poppler('pdftotext',*page_args,'-layout',source,'-',timeout=15).decode(errors='replace')[:MAX_TEXT]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'page'
            poppler('pdftoppm',*page_args,'-singlefile','-scale-to','1400','-jpeg',source,out,timeout=18)
            preview.write_bytes(out.with_suffix('.jpg').read_bytes())
        return dict(format='PDF',pages=total,text=text,visual=True)
    if page!=1:raise ValueError('This document has one page.')
    if 'html' in mime.lower() or re.search(br'<(?:!doctype\s+html|html)\b',data[:2048],re.I):
        content=Catalog(url);content.feed(data.decode('utf-8',errors='replace'))
        text='\n'.join(filter(None,(extract_text(x) for x in ''.join(content.chunks).splitlines())))
        found=text.casefold().find(term.casefold()) if term else -1
        start=max(0,found-1500)
        return dict(format='catalog page',pages=1,text=text[start:start+MAX_TEXT],links=content.links[:24],visual=False)
    try:
        with Image.open(io.BytesIO(data)) as original:
            width,height=original.size
            if width*height>32_000_000:raise ValueError('Choose a smaller drawing or the product PDF.')
            image=ImageOps.exif_transpose(original).convert('RGB');image.thumbnail((1400,1400))
            image.save(preview,'JPEG',quality=84)
            return dict(format='image',pages=1,width=width,height=height,text='',visual=True)
    except (OSError,Image.DecompressionBombError):
        return dict(format='unsupported',pages=1,text='',visual=False)


if __name__=='__main__':
    if sys.argv[1]=='--regions':
        with Image.open(sys.argv[2]) as image:
            result=[]
            for region in json.loads(sys.argv[3]):
                box=tuple(round(x*image.size[i%2]) for i,x in enumerate(region))
                if box[2]-box[0]<4 or box[3]-box[1]<4:
                    result.append(False)
                    continue
                histogram=image.crop(box).convert('L').histogram()
                samples=sum(histogram)
                occupied=[n for n,count in enumerate(histogram) if count>=max(1,samples*.0002)]
                result.append(bool(occupied and occupied[-1]-occupied[0]>=25))
        print(json.dumps(result));sys.exit(0)
    source,mime,url,term,page,preview=sys.argv[1:]
    print(json.dumps(render(Path(source),mime,url,term,int(page),Path(preview)),ensure_ascii=False))
