"""Install a reviewed public guide in the local workshop's content-addressed archive."""
import argparse
import fcntl
import hashlib
import os
from html.parser import HTMLParser
from pathlib import Path
import tempfile
import shutil
import subprocess

import common
import manufacturers


class GuideText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.chunks = []

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript','svg'):
            self.skip += 1
        if tag in ('p','tr','h1','h2','h3','li','section','div','br'):
            self.chunks.append('\n')

    def handle_endtag(self,tag):
        if tag in ('script','style','noscript','svg'):
            self.skip = max(0,self.skip-1)

    def handle_data(self,data):
        if not self.skip:
            self.chunks.append(' '.join(data.split())+' ')

    def readable(self):
        return '\n'.join(s.strip() for s in ''.join(self.chunks).splitlines() if s.strip())


def files(provider, key):
    record=next((p for p in manufacturers.directory() if p['id']==provider),None)
    if not record or key not in record['sources']:
        raise LookupError('Guide not registered.')
    ref=record['sources'][key]
    path=Path(common.DATA)/'supplier-guides'/ref['sha256']
    return ref,path.with_suffix('.'+ref.get('format','html')),path.with_suffix('.txt')


def archived(provider,key):
    _, original, index = files(provider,key)
    return original.is_file() and index.is_file()


def excerpt(provider,key,term='',start=1):
    """Return bounded, line-addressable text from a verified supplier snapshot."""
    ref, original, path = files(provider,key)
    answer = dict(url=ref['url'],sha256=ref['sha256'],reviewed=ref['reviewed'])
    if type(start) is not int or start < 1:
        raise ValueError('Choose a positive starting line.')
    if not isinstance(term,str) or len(term)>120:
        raise ValueError('Use a short document search term.')
    if not (original.is_file() and path.is_file()):
        try:
            ensure(provider,key)
        except (ValueError,OSError) as exc:
            return dict(answer,archived=False,reason=str(exc))
    lines=path.read_text().splitlines()
    # Long HTML and PDF text lines are chunked so continuation never drops text.
    lines=[line[i:i+500] for line in lines for i in range(0,max(len(line),1),500)]
    offset=start-1
    if term.strip():
        offset=next((i for i in range(offset,len(lines)) if term.casefold() in lines[i].casefold()),len(lines))
    if offset>=len(lines):
        return dict(answer,archived=True,lines=[],nextLine=None)
    end=min(len(lines),offset+12)
    return dict(answer,archived=True,lines=[dict(line=i+1,text=lines[i]) for i in range(offset,end)],
                nextLine=end+1 if end<len(lines) else None)


def install(provider,key,source):
    ref, original, txt = files(provider,key)
    store(ref, original, txt, Path(source).read_bytes())


def ensure(provider, key):
    """Fetch a registered source once for a fresh workshop. Validate its pinned bytes before indexing."""
    import public_document
    ref, original, txt = files(provider,key)
    if original.is_file() and txt.is_file():
        return
    original.parent.mkdir(parents=True,exist_ok=True)
    with original.with_suffix('.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        if original.is_file() and txt.is_file():
            return
        mirror=os.environ.get('BOARD_SUPPLIER_GUIDE_ARCHIVE')
        known=Path(mirror).expanduser()/original.name if mirror else None
        if original.is_file():
            raw=original.read_bytes()
        elif known and known.is_file():
            raw=known.read_bytes()
        else:
            status, _, raw, _ = public_document.read(ref['url'])
            if status!=200:
                raise ValueError(f'The supplier returned HTTP {status}. Open the source website or install its reviewed copy.')
        store(ref,original,txt,raw)


def store(ref, original, txt, raw):
    if hashlib.sha256(raw).hexdigest() != ref['sha256']:
        raise ValueError('Source changed. Review the rules and source digest before installing.')
    if original.suffix == '.pdf':
        if not raw.startswith(b'%PDF-'):
            raise ValueError('The registered source requires a PDF.')
        reader = shutil.which('pdftotext') or shutil.which('pdftotext', path='/opt/homebrew/bin:/usr/local/bin')          # (12 Dec: launchd's PATH has no Homebrew)
        if not reader:
            raise ValueError('Install Poppler to extract the text of a supplier PDF.')
        result = subprocess.run([reader,'-layout','-','-'],input=raw,capture_output=True,timeout=90)
        if result.returncode:
            raise ValueError('The supplier PDF could not be decoded.')
        readable = result.stdout.decode('utf-8',errors='replace').strip()
        if not readable:
            readable = 'Scanned drawing. Inspect the saved original for dimensions and notes.'
    else:
        content = GuideText()
        content.feed(raw.decode('utf-8',errors='replace'))
        readable = content.readable()
    original.parent.mkdir(parents=True,exist_ok=True)
    for path,data in ((original,raw),(txt,(ref['url']+'\n\n'+readable).encode())):
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as temp:
            temp.write(data)
        Path(temp.name).replace(path)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider')
    parser.add_argument('source_key')
    parser.add_argument('downloaded_file',nargs='?',help='Reviewed local file; omit to fetch the registered public URL.')
    a=parser.parse_args()
    if a.downloaded_file:
        install(a.provider,a.source_key,a.downloaded_file)
    else:
        ensure(a.provider,a.source_key)
