"""Verify that changing the project preserves the published dashboard and replaces its CAD payload."""
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'work'))
import dashboard_document as D
from dashboard_document import board_document, exported_appearance, open_document


def split_document(page):
    # Compare every byte outside document data, including other title tags inside the JS.
    page=re.sub(r'(?<=id="cad-appearance">)[^<]*(?=</script>)', '', page, count=1)
    title = re.compile(r'(?<=<title>).*?(?=</title>)', re.S)
    code = re.compile(r'(?<=<script>window.BOARD=).*?(?=;</script>)', re.S)
    for field in (title, code, *(re.compile(r'(?<=id="'+key+'" type="application/octet-stream">)[^<]*')
                                for key in ('meshdata','stressdata'))):
        page, count = field.subn('', page, count=1)
        assert count == 1
    return page


def main():
    source = ROOT / 'FOLDING_BOARD_V9_FINAL.html'
    original = source.read_text()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'dashboard.html'
        example={'project':{'id':'starter','name':'Empty <workshop>','revision':0},'parts':{'parts':[]},'review':{'design':'r0'}}
        fresh=open_document(path,{'data':example,'mesh':'','stress':''})
        assert '<title>Empty &lt;workshop&gt;</title>' in fresh and 'id="brief-open"' in fresh
        assert 'id="feature-dock"' in fresh and 'data-ws="assembly"' in fresh and '@font-face' in fresh
        assert json.loads(re.search(r'<script>window.BOARD=(.*?);</script>',fresh,re.S)[1])==example

        path.write_text(original)
        palette=exported_appearance(path,path.stat().st_mtime_ns)
        assert palette['colors'] and palette['project']=='folding-board'
        board = board_document(path)
        # The board keeps its exported document fields inside the live shell (current page sources).
        assert D.export_fields(board) == D.export_fields(original), 'the board keeps its exported CAD, analysis and assembly data'
        fragments, _, tail = D.live_shell()
        assert all(f in board for f in fragments) and board.endswith(tail), 'the board is served in the live shell'
        for label in ('Second project', 'Empty <project>'):
            doc = {'project':{'name':label},'parts':{'parts':[]}}
            result = open_document(path, {'data':doc,'mesh':'','stress':''})
            assert 'id="cad-appearance">null</script>' in result
            assert split_document(board) == split_document(result), 'every project and the board share one shell'
            assert json.loads(re.search(r'<script>window.BOARD=(.*?);</script>',result,re.S)[1]) == doc
        # A fix to a page source reaches the board and every project without rebuilding the board export.
        import shutil, review_page
        pages = Path(tmp) / 'page'; shutil.copytree(D.PAGES, pages, ignore=shutil.ignore_patterns('__pycache__', '*.py'))
        here, root = review_page.HERE, D.PAGES
        try:
            review_page.HERE = D.PAGES = pages
            html = pages / 'review8.html'; html.write_text(html.read_text().replace('</header>', '<!--new header control--></header>', 1))
            assert '<!--new header control-->' in open_document(path, {'data':doc,'mesh':'','stress':''})
            assert '<!--new header control-->' in board_document(path)
        finally:
            review_page.HERE, D.PAGES = here, root
    print('The board and every project open in one live dashboard shell with identical application code, styles and controls.')


if __name__ == '__main__':
    main()
