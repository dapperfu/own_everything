#!/usr/bin/env python3
"""quote_driver_jlccnc.py — JLCCNC's instant price for an APPROVED quote item of the approvals queue (9 Dec 2026). Its own headless Chrome and
profile (quote_browser.py); never signs in, makes an account, carts, orders, pays or types personal data. Never run it by hand on an item: the
approvals executor runs it after the owner's APPROVE. By hand only:   python3 v10/work/quote_driver_jlccnc.py --dry-run [--process sheet|cnc]
(loads the live form, opens the site's own demo part's Edit Specifications window and the Ship to panel, checks every selector; the upload step
refuses to run; nothing is uploaded or saved).

Its forms: sheet metal https://jlccnc.com/sheet-metal-quote, CNC https://jlccnc.com/cnc-machining-quote (3D printing is JLC3DP, another site: not
offered here). One page for the whole item:
  1. the form; the cookie banner rejected; a sign-in wall or a captcha stops the run ('needs an account', 'blocked'); a selector it needs that is
     gone: 'form changed: field X missing'
  2. Ship to: the destination (the item's ship_to, else BOARD_SHIP_TO in the local settings), English, the currency (default USD: JLCCNC is paid in USD), saved in this browser's own profile
  3. every part's model (STEP; a DXF only when there is no STEP) into the form's own upload field at once (20 at most); JLCCNC analyses each and
     adds a row. A row that keeps showing 'Manual Quote' is 'manual quote only': its engineers price it after an order is submitted, which needs an
     account (its page script: Submit Order without a sign-in goes to the sign-in); the other parts carry on
  4. a part whose material, surface finish or remark differs from the row's defaults: its Edit Specifications window (material family and type,
     finish No/Yes, the customs product description it needs to save, the remark), Save. A material JLCCNC does not offer: 'not offered'
     (no stand-ins); threads and zinc plating are listed in not_in_price (threads need a drawing upload in a further window: not automated)
  5. per quantity level (qty x sets, default 1 and 10 sets): every row's quantity, its price, then the Charge Details (total, build time) and the
     Shipping Estimate window for the destination (every carrier, price, days); the page and a screenshot as evidence (jlccnc_set1.html/.png, ...)
JLCCNC calls the shown price instant; 'Quotation will be completed in 2-4 hours' happens only after Submit Order (an account and an order: never)."""
import os, sys, re, json, time
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quote_browser as Q
from quote_browser import Stop, line, money, plain_finish

PRE = r'''const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'};
const txt=e=>(e&&(e.innerText||e.textContent)||'').replace(/\s+/g,' ').trim();
const NAME=/\.(step|stp|dxf|dwg|pdf|igs|iges)$/i;
const rows=()=>[...document.querySelectorAll('.break-words.font-bold')].filter(e=>NAME.test(txt(e))).map(n=>{let r=n;while(r&&!(r.querySelector&&r.querySelector('.el-input-number')))r=r.parentElement;return {name:txt(n),row:r}}).filter(x=>x.row);
const rowOf=nm=>{const x=rows().find(x=>x.name===nm);return x?x.row:null};
const priceOf=r=>{const e=r&&[...r.querySelectorAll('.font-bold')].find(e=>!NAME.test(txt(e))&&/[$€£]\s*\d|Manual Quote|Manuelles Angebot/i.test(txt(e)));return e?txt(e):''};
const dlg=()=>[...document.querySelectorAll('.el-dialog')].filter(vis).filter(d=>!/Upload technical drawing/i.test(d.getAttribute('aria-label')||'')).pop();
const formRow=(d,re)=>{const l=[...d.querySelectorAll('.form-label')].find(x=>re.test(txt(x)));if(!l)return null;let b=l.parentElement;return b};
const btns=(sc)=>sc?[...sc.querySelectorAll('button')].filter(vis):[];
const infoOf=r=>{const n=[...r.querySelectorAll('.break-words.font-bold')][0];const col=n?n.parentElement:r;const out=[];
 [...col.querySelectorAll('span')].filter(e=>![...e.children].some(c=>c.tagName==='SPAN')&&!e.closest('button')&&!e.closest('[role=tooltip]')).map(txt).forEach(t=>{if(t&&!out.includes(t)&&!NAME.test(t))out.push(t)});return out};'''
DIALOG = 'document.querySelector(".el-dialog.sheet-quote-goods_edit-dialog")||[...document.querySelectorAll(".el-dialog")].find(d=>/Edit Specifications|Spezifikationen/.test(d.textContent))'
FORM = {
    'upload': "document.querySelector('input.el-upload__input[type=file]')",
    'part row': "[...document.querySelectorAll('.break-words.font-bold')].some(e=>/\\.(step|stp)$/i.test(e.textContent.trim()))",
    'quantity': "document.querySelector('.el-input-number input.el-input__inner')",
    'price': "[...document.querySelectorAll('.font-bold')].some(e=>/[$€]\\s*\\d|Manual Quote/.test(e.textContent))",
    'edit specifications': "[...document.querySelectorAll('button')].some(b=>/Edit Specifications/.test(b.textContent))",
    'charge details': "[...document.querySelectorAll('*')].some(e=>e.children.length<3&&/^\\s*Charge Details\\s*$/.test(e.textContent))",
    'shipping estimate': "[...document.querySelectorAll('*')].some(e=>e.children.length<3&&/^\\s*Shipping Estimate\\s*$/.test(e.textContent))",
    'ship to': "document.querySelector('.jlc-wm-country')&&[...document.querySelectorAll('.jlc-wm-country button')].some(b=>/Save/.test(b.textContent))",
}
FAMILY = {'aluminum': ['Aluminum', 'Aluminium'], 'stainless steel': ['Stainless Steel', 'Edelstahl'], 'mild steel': ['Steel Alloy', 'Legierter Stahl'],
          'galvanized steel': ['Steel Alloy', 'Legierter Stahl'], 'copper': ['Copper', 'Kupfer'], 'brass': ['Brass', 'Messing'], 'titanium': ['Titanium', 'Titan']}
TYPE_WORD = {'galvanized steel': 'galvan'}          # (galvanized sheet is its own type at JLCCNC; mild steel 1018 or S235 has no type of its own: 'not offered')


class JLCCNC(Q.QuoteDriver):
    SERVICE, NAME = 'jlccnc', 'JLCCNC'
    URLS = dict(sheet='https://jlccnc.com/sheet-metal-quote', cnc='https://jlccnc.com/cnc-machining-quote')
    SELECTORS = dict(sheet=FORM, cnc=FORM)
    DENY = [(r'(addShopCart|checkoutCart|/cartOrder/|submitShoppingCart|/shopcart|shoppingCart/(add|submit|checkout|save)|(add|save|submit)ToCart|/order/(create|submit|place))', 'cart or order'),
            (r'(jlccnc\.com|jlcpcb\.com)/(login|register|signin|signup|sign-in|sign-up)(\b|/|\?)', 'sign-in'), (r'/payments?(/|\?|$)', 'payment'),
            (r'overseas-datasink\.jlcpcb\.com|/operate/registerTrace|/onlineVisitor/|/im-platform/|jlccnc\.com/im/', 'tracker or chat')]
    DRY_ALLOW = [r'jlccnc\.com/api/overseas-core-platform/secret/update', r'jlccnc\.com/api/overseas-shop-cart/v1/secret/update', r'/config/getConfigValueList',
                 r'passport\.jlcpcb\.com/checkLogins', r'jlcpcb\.com/api/overseas-core-platform/cross-cookie/relay/check',
                 r'/overseas3dpOrderPlatform/plateMetal/fileOffer/(quote|deliveryDate)$', r'/overseas3dpOrderPlatform/plateMetal/base/', r'/overseas3dpOrderPlatform/cncCart/calculate',
                 r'/overseas3dpOrderPlatform/(cncMaterial|cncTolerance|cncRoughness|materialCraftImageConfig)/', r'/overseas3dpOrderPlatform/tdpCart/get3dClearanceParamTree']          # (the CNC window's customs list)
    POST_HOSTS = [r'(^|\.)jlccnc\.com$', r'(^|\.)jlcpcb\.com$', r'^[a-z0-9-]+\.oss-[a-z0-9-]+\.aliyuncs\.com$']
    KEEP = r'jlccnc\.com/api/overseas3dpOrderPlatform/(plateMetal/fileOffer|plateMetal/file/analysis|cncCart/calculate|file/(analysis|poll))'
    STATUS = ('JLCCNC instant price, not signed in (its engineers complete a quotation 2-4 h after an order is submitted, which needs an account: '
              'never done here)')

    def ready_js(self, process): return "document.readyState==='complete'&&document.querySelector('input.el-upload__input')"

    def prepare(self, b, process, ctx):
        """the cookie banner rejected; Ship to: the destination, English, the currency (a dry run only looks: nothing saved)"""
        b.click("[...document.querySelectorAll('button')].find(x=>/^\\s*(Reject All|Alle ablehnen)\\s*$/.test(x.textContent))")
        if ctx.get('dry'): return
        self._ship_to(b, ctx)

    def _ship_to(self, b, ctx):
        name = {'US': 'United States Of America', 'GB': 'United Kingdom', 'NL': 'The Netherlands', 'CZ': 'Czech Republic'}.get(ctx['ship_to'], ctx['ship_to_name'])
        cur = ctx.get('currency') or 'USD'
        if (b.js("(document.cookie.match(/(?:^|; )iconCountryFlag=([A-Z]{2})/)||[])[1]||''") or '') == ctx['ship_to'] and \
           (b.js("(document.cookie.match(/(?:^|; )iconCountryExchangeRateFlag=([A-Z]{3})/)||[])[1]||''") or '') == cur:
            return True
        got = b.js(PRE_J('const c=document.querySelector(".jlc-wm-country");if(!c)return "no ship-to panel";const H=[...c.querySelectorAll(".el-collapse-item__header")];'
                         'if(H[0])H[0].click();const it=[...c.querySelectorAll(".h-126 > div")].find(x=>txt(x).toLowerCase()===%s.toLowerCase());if(!it)return "no country";it.click();'
                         'const lang=[...c.querySelectorAll(".el-collapse-item__content *")].find(x=>x.children.length===0&&/^English$/.test(txt(x)));if(lang)lang.click();'
                         'const cu=[...c.querySelectorAll(".el-collapse-item__content span")].find(x=>txt(x).startsWith(%s));if(cu)cu.click();'
                         'const s=[...c.querySelectorAll("button")].find(x=>/Save|Speichern/.test(txt(x)));if(!s)return "no save";setTimeout(()=>s.click(),50);return "saved"' % (json.dumps(name), json.dumps(cur))))
        if got == 'no country': raise Stop(Q.NOT_OFFERED, 'JLCCNC does not list %s as a destination' % name)
        if got != 'saved': raise Q.form_changed('ship to', got or 'the Ship to panel')
        Q.pause(2); b.wait("document.readyState==='complete'", 60); b.idle(2, 60); b.wait(self.ready_js('sheet'), 30)          # (the page reloads with the new Ship to)
        b.click("[...document.querySelectorAll('button')].find(x=>/^\\s*(Reject All|Alle ablehnen)\\s*$/.test(x.textContent))")
        flag = b.js("(document.cookie.match(/(?:^|; )iconCountryFlag=([A-Z]{2})/)||[])[1]||''") or ''
        if flag and flag != ctx['ship_to']: ctx['notes'].append('JLCCNC kept the destination %s after Ship to was set to %s' % (flag, name))
        if '/de/' in (b.js('location.pathname') or ''):
            b.goto(ctx['url'], timeout=90); b.idle(2, 45)
        return True

    # ---- the dry run's own checks: the demo part's window (opened, read, discarded) and the Ship to panel's lists (read, not saved)
    def dry_extra(self, b, process):
        out = dict(missing=[], extra_checked=[])
        demo = b.js(PRE_J('const x=rows()[0];return x?{name:x.name,price:priceOf(x.row),spec:infoOf(x.row).join(" · ")}:null'))
        out['demo'] = demo or 'no demo part on the page'
        if b.click(PRE_E('btns(rows()[0]&&rows()[0].row).find(x=>/Edit Specifications/.test(txt(x)))')):
            ok = b.wait(PRE_J('const d=dlg();return d&&/Material/.test(txt(d))&&/Qty|Menge/.test(txt(d))?1:0'), 30)
            b.idle(1.5, 30)
            got = b.js(PRE_J('const d=dlg();if(!d)return null;const m=formRow(d,/^Material$/);const ty=formRow(d,/^Type of/);const fi=formRow(d,/Surface Finish/);const th=formRow(d,/Threads/);'
                             'const q=formRow(d,/^Qty$/);const pd=formRow(d,/Product Desc/);const rk=[...d.querySelectorAll("span,div,label")].find(x=>x.children.length===0&&/(^|\\s)Remark$|^Anmerkung$/.test(txt(x)));'
                             'return {material:btns(m).map(txt).join("|"),type:!!(ty&&ty.querySelector(".el-select input")),finish:btns(fi).map(txt).join("|"),threads:btns(th).map(txt).join("|"),'
                             'quantity:!!(q&&q.querySelector(".el-input-number input")),product_desc:!!(pd&&pd.querySelector(".el-cascader input")),remark:!!rk,'
                             'price:[...d.querySelectorAll(".font-bold")].map(txt).find(t=>/[$€]\\s*\\d|Manual Quote/.test(t))||"",'
                             'save:[...d.querySelectorAll("button")].some(x=>/^\\s*(Save|Speichern)\\s*$/.test(txt(x)))}')) or {}
            out['demo_window'] = got
            for k in ('material', 'type', 'finish', 'threads', 'quantity', 'product_desc', 'remark', 'price', 'save'):
                out['extra_checked'].append('edit window: ' + k)
                if not (ok and got.get(k)): out['missing'].append('edit window: ' + k)
            if got.get('material') and not re.search(r'Aluminum|Aluminium', got['material']): out['missing'].append('edit window: Aluminum material button')
            self._close_dialog(b)
        else: out['missing'].append('demo part: Edit Specifications button')
        lists = b.js(PRE_J('const c=document.querySelector(".jlc-wm-country");if(!c)return null;const H=[...c.querySelectorAll(".el-collapse-item__header")];'
                           'return {countries:[...c.querySelectorAll(".h-126 > div")].map(txt).filter(Boolean).length,germany:[...c.querySelectorAll(".h-126 > div")].some(x=>txt(x)==="Germany"),'
                           'english:[...c.querySelectorAll(".el-collapse-item__content *")].some(x=>x.children.length===0&&txt(x)==="English"),'
                           'usd:[...c.querySelectorAll(".el-collapse-item__content span")].some(x=>/^USD/.test(txt(x))),sections:H.length}')) or {}
        out['country'] = lists
        for k in ('germany', 'english', 'usd'):
            out['extra_checked'].append('ship to: ' + k)
            if not lists.get(k): out['missing'].append('ship to: ' + k)
        out['account'] = 'Submit Order needs a sign-in (JLCCNC\'s page script: without one it keeps the parts and opens the sign-in); the instant price needs none'
        return out

    def _close_dialog(self, b):
        b.click(PRE_E('(dlg()||document).querySelector(".el-dialog__headerbtn")')); Q.pause(0.8)
        b.click("[...document.querySelectorAll('.el-message-box__wrapper button')].find(x=>/^\\s*(Discard|Verwerfen)\\s*$/.test(x.textContent))"); Q.pause(0.8)

    # ---- an approved item
    def quote(self, b, parts, ctx):
        process = ctx['process']
        b.goto(ctx['url'], timeout=90); b.idle(2, 45)
        self.gate(b)
        b.wait(self.ready_js(process), 30)
        self.prepare(b, process, ctx)
        self.gate(b)
        miss = self.missing(b, process, which=['upload', 'charge details', 'shipping estimate'])
        if miss: raise Q.form_changed(miss[0], 'JLCCNC %s form' % process)
        res = dict(lines=[], unpriced=[], shipping={}, readback={}, lead_time='')
        accept = (b.js("document.querySelector('input.el-upload__input').accept") or '').lower()
        send = []
        for p in parts:
            f = p['model'] or p['flat']; ext = os.path.splitext(f['name'])[1].lower()
            if accept and ext not in accept: res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='JLCCNC\'s %s form takes no %s file' % (process, ext))); continue
            send.append((p, f))
        if len(send) > 20: raise Stop(Q.NOT_OFFERED, 'JLCCNC takes 20 files at a time: queue the parts in smaller items (%d here)' % len(send))
        if not send: return res
        ctx['log']('JLCCNC: uploading %d file(s)' % len(send))
        b.set_files("document.querySelector('input.el-upload__input[type=file]')", [f['path'] for p, f in send])
        names = [f['name'] for p, f in send]
        t0 = time.time()
        while time.time() - t0 < 300:
            g = b.js(Q.GATE_JS) or {}
            if g.get('login'): raise Stop(Q.NEEDS_ACCOUNT, 'JLCCNC asked to sign in after the upload (%s)' % g['login'])
            st = b.js(PRE_J('const have=rows().map(x=>x.name);const want=%s;const busy=/Processing|Analy[sz]ing|Uploading|\\d+%%/.test(txt(document.querySelector(".sheet-quote-upload-module,.upload-container")));'
                            'return {have:want.filter(n=>have.includes(n)),busy:busy}' % json.dumps(names))) or {}
            if len(st.get('have') or []) == len(names) and not st.get('busy'): break
            Q.pause(2)
        b.idle(2.5, 120)
        rows, excluded = [], []
        for p, f in send:
            if not b.js(PRE_J('return rowOf(%s)?1:0' % json.dumps(f['name']))):
                err = b.js(PRE_J('return [...document.querySelectorAll(".el-message,.el-notification,.el-upload-list__item.is-error,[class*=error]")].filter(vis).map(txt).join(" | ").slice(0,200)')) or ''
                res['unpriced'].append(dict(part=p['part'], state=Q.NO_PRICE, why='JLCCNC did not list %s after its analysis%s' % (f['name'], (': ' + err) if err else '')))
                continue
            nip = self._configure(b, p, f, process, res)
            if nip is None: excluded.append(f['name']); continue
            rows.append(dict(p=p, f=f, not_in_price=nip, readback=self._readback(b, f['name'])))
        levels = max((len(r['p']['qtys']) for r in rows), default=0)
        for lv in range(levels):
            live = [r for r in rows if not r.get('dropped') and lv < len(r['p']['qtys'])]
            if not live: break
            for r in live: self._set_qty(b, r['f']['name'], r['p']['qtys'][lv])
            b.idle(2.5, 120)
            sets = 1
            for r in live:
                p = r['p']; q = p['qtys'][lv]; sets = max(1, q // max(1, p['qtys'][0]))
                got = self._price(b, r['f']['name'], first=(lv == 0))
                if got['amount'] is None:
                    if lv == 0:
                        r['dropped'] = True
                        manual = bool(re.search(r'Manual Quote|Manuelles', got['text'] or ''))
                        res['unpriced'].append(dict(part=p['part'], state=Q.MANUAL if manual else Q.NO_PRICE,
                                                    why=('JLCCNC shows "Manual Quote" for %s: its engineers price it after an order is submitted, which needs an account' % r['f']['name'])
                                                    if manual else 'no price shown for %s ("%s")' % (r['f']['name'], (got['text'] or '')[:60])))
                    else: ctx['notes'].append('%s: no instant price at %d pieces ("%s")' % (p['part'], q, got['text']))
                    continue
                res['lines'].append(line(p['part'], r['f']['name'], q, sets, lv, got['amount'], got['currency'], material=r['readback'].get('material') or p['material'],
                                         thickness_mm=p['thickness'] or None, finish=r['readback'].get('finish'), status='instant price', not_in_price=r['not_in_price']))
            self._exclude(b, excluded + [r['f']['name'] for r in rows if r.get('dropped')], ctx)
            panel = self._charges(b)
            ship = self._shipping(b, ctx)
            label = 'set%d' % sets
            res['shipping'][label] = dict(ship, charges=panel, parts=[r['p']['part'] for r in live if not r.get('dropped')])
            for l in res['lines']:
                if l['level'] == lv: l['lead_time'] = panel.get('build_time') or ''
            if lv == 0: res['lead_time'] = 'build %s, then %s by %s' % (panel.get('build_time') or '?', (ship.get('cheapest') or {}).get('days') or panel.get('ship_days') or '?', (ship.get('cheapest') or {}).get('carrier') or panel.get('carrier') or '?')
            ctx['note'] = 'quantity level %d (%s)' % (lv + 1, label)
            ev = self.evidence(b, ctx, label)
            for l in res['lines']:
                if l['level'] == lv: l['evidence'] = ev
        for r in rows: res['readback'][r['p']['part']] = r['readback']
        return res

    def _configure(self, b, p, f, process, res):
        """the row's specification as the record asks (its Edit Specifications window only when something differs); -> not_in_price, or None"""
        nip = []
        cur = self._readback(b, f['name'])
        fams = FAMILY.get(p['family']) if p['family'] else None
        if p['family'] and fams is None:
            res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='JLCCNC has no %s here' % (p['material'] or p['family']))); return None
        alloy = re.match(r'^(\d{4})-?([A-Z]\d{1,4})?$', p['grade'] or '', re.I)          # ('5052-H32': the type '5052', the temper 'H32')
        type_word = TYPE_WORD.get(p['family']) or (alloy.group(1) if alloy else (p['grade'] or ''))
        temper = (alloy.group(2) or '').upper() if alloy else ''
        need_mat = bool(p['family']) and (bool(temper) or not (re.search('|'.join(re.escape(x) for x in fams), cur.get('material') or '', re.I)
                                                               and (not type_word or type_word.lower() in (cur.get('material') or '').lower())))
        need_fin = not plain_finish(p['finish']) and not re.search(r'zinc|galvan', p['finish'], re.I)
        need = need_mat or need_fin or bool(p['remark'])
        if re.search(r'zinc', p['finish'], re.I): nip.append('finish "%s": JLCCNC offers no zinc plating: the price is without it' % p['finish'])
        if p['threads']: nip.append('%d thread(s) a piece: not in the price (JLCCNC asks for a drawing upload in a further window: not automated)' % p['threads'])
        if p['inserts']: nip.append('%d pressed-in nut(s) a piece: no option on JLCCNC\'s instant form: not in the price' % p['inserts'])
        if p['tolerance']: nip.append('tolerance ±%g mm: JLCCNC\'s instant form has no tolerance option for sheet metal' % p['tolerance'] if process == 'sheet' else 'tolerance ±%g mm: as the form\'s default' % p['tolerance'])
        if p['countersinks']: nip.append('%d countersink(s) a piece: as modelled' % p['countersinks'])
        if not need: return nip
        if not b.click(PRE_E('btns(rowOf(%s)).find(x=>/Edit Specifications|Spezifikationen/.test(txt(x)))' % json.dumps(f['name']))):
            raise Q.form_changed('Edit Specifications', f['name'])
        if not b.wait(PRE_J('const d=dlg();return d&&/Material/.test(txt(d))?1:0'), 30): raise Q.form_changed('the Edit Specifications window', f['name'])
        b.idle(1.5, 30)
        try:
            if need_mat:
                ok = b.js(PRE_J('const d=dlg();const m=formRow(d,/^Material$|^Werkstoff$/);const want=%s;const x=btns(m).find(e=>want.includes(txt(e)));if(!x)return btns(m).map(txt).join(", ")||"none";'
                                'if(!x.classList.contains("cur"))x.click();return 1' % json.dumps(fams)))
                if ok != 1:
                    res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='JLCCNC\'s %s form has no %s (materials: %s)' % (process, p['material'] or p['family'], ok))); self._close_dialog(b); return None
                b.idle(1.5, 30)
                if type_word:
                    b.click(PRE_E('(formRow(dlg(),/^Type of|^Typ von/)||dlg()).querySelector(".el-select input")')); Q.pause(0.8)
                    t = b.js(PRE_J('const L=[...document.querySelectorAll(".el-select-dropdown__item")].filter(vis);const w=%s.toLowerCase();const it=L.find(e=>txt(e).toLowerCase().includes(w));'
                                   'if(!it)return L.map(txt).join(", ")||"none";it.click();return 1' % json.dumps(type_word)))
                    if t != 1:
                        res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='JLCCNC has no %s (its types here: %s)' % (p['material'] or p['family'], t))); self._close_dialog(b); return None
                    b.idle(1.5, 30)
                    if temper:          # (the temper the drawing asks for must be the one JLCCNC states for its type: no silent O-temper 5052)
                        desc = b.js(PRE_J('return txt(dlg())')) or ''
                        if not re.search(r'(heat treatment|temper|zustand)\W{0,3}%s\b|-%s\b|\b%s\b' % ((re.escape(temper),) * 3), desc, re.I):
                            ys = re.search(r'(Yield Strength|Streckgrenze)\s*\(MPa\)\s*:?\s*([>≥]?\s*\d+(?:\s*-\s*\d+)?)', desc, re.I)
                            ty = b.js(PRE_J('const i=(formRow(dlg(),/^Type of|^Typ von/)||dlg()).querySelector(".el-select input");return i?i.value:""')) or type_word
                            res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='JLCCNC\'s %s states no %s temper (its data: yield %s MPa): not the material drawn' % (
                                ty, temper, ys.group(2).replace(' ', '') if ys else 'not stated')))
                            self._close_dialog(b); return None
            if need_fin:
                b.click(PRE_E('btns(formRow(dlg(),/Surface Finish|Oberfl/)).find(e=>/^(Yes|Ja)$/.test(txt(e)))')); Q.pause(0.8)
                b.click(PRE_E('[...(formRow(dlg(),/Surface Finish|Oberfl/)||dlg()).querySelectorAll(".el-select input")].pop()')); Q.pause(0.8)
                t = b.js(PRE_J('const L=[...document.querySelectorAll(".el-select-dropdown__item")].filter(vis);const w=%s.toLowerCase();const it=L.find(e=>w.includes(txt(e).toLowerCase())||txt(e).toLowerCase().includes(w));'
                               'if(!it)return L.map(txt).join(", ")||"none";it.click();return 1' % json.dumps(re.sub(r'\b(finish|coat(ed)?|ing)\b', '', p['finish'], flags=re.I).strip() or p['finish'])))
                if t != 1:
                    nip.append('finish "%s" is not offered (JLCCNC: %s): the price is without a finish' % (p['finish'], t))
                    b.click(PRE_E('btns(formRow(dlg(),/Surface Finish|Oberfl/)).find(e=>/^(No|Nein)$/.test(txt(e)))'))
                b.idle(1.5, 30)
            if p['remark']:
                b.click(PRE_E('[...dlg().querySelectorAll("span,div,label")].find(x=>x.children.length===0&&/(^|\\s)Remark$|^Anmerkung$/.test(txt(x)))')); Q.pause(0.5)
                b.put(PRE_E('[...dlg().querySelectorAll("textarea")][0]'), p['remark'][:500])
            self._product_desc(b, p, process)
            b.click(PRE_E('[...dlg().querySelectorAll("button")].find(x=>/^\\s*(Save|Speichern)\\s*$/.test(txt(x)))'))
            if not b.wait(PRE_J('const d=dlg();return !d||!/Edit Specifications|Spezifikationen/.test(txt(d))?1:0'), 20):
                msg = b.js(PRE_J('return [...document.querySelectorAll(".el-notification,.el-message,.el-form-item__error")].filter(vis).map(txt).join(" | ").slice(0,200)')) or ''
                self._close_dialog(b)
                nip.append('its Edit Specifications window did not save%s: the price is for JLCCNC\'s defaults' % ((': ' + msg) if msg else ''))
            b.idle(2, 60)
        except Stop:
            self._close_dialog(b); raise
        return nip

    def _product_desc(self, b, p, process):
        """the customs product description JLCCNC needs before it saves (a category, never personal): the record's customs_desc, else flat or bent"""
        have = b.js(PRE_J('const pd=formRow(dlg(),/Product Desc|Produktinfo/);const i=pd&&pd.querySelector(".el-cascader input");return i?i.value:"none"'))
        if have and have != 'none': return
        if have == 'none': return
        want = str(p.get('customs_desc') or '')
        cat = r'Bending|Welding' if p['bent'] else r'Flat'
        b.click(PRE_E('formRow(dlg(),/Product Desc|Produktinfo/).querySelector(".el-cascader input")')); Q.pause(0.8)
        b.click(PRE_E('[...document.querySelectorAll(".el-cascader-node")].filter(vis).find(e=>new RegExp(%s,"i").test(txt(e)))||[...document.querySelectorAll(".el-cascader-node")].filter(vis)[0]' % json.dumps(cat)))
        Q.pause(0.8)
        b.click(PRE_E('(()=>{const m=[...document.querySelectorAll(".el-cascader-menu")].filter(vis);const L=m.length>1?[...m[1].querySelectorAll(".el-cascader-node")]:[];'
                      'return L.find(e=>%s&&txt(e).includes(%s))||L.find(e=>new RegExp(%s,"i").test(txt(e)))||L[0]})()' % (
                          'true' if want else 'false', json.dumps(want), json.dumps(r'Bracket|Corner' if p['bent'] else r'Irregular|Plate|Board'))))
        Q.pause(0.8)

    def _readback(self, b, name):
        return b.js(PRE_J('const r=rowOf(%s);if(!r)return {};const t=infoOf(r);const dims=txt(r.closest(".place-border")||r.parentElement).match(/[\\d.]+ × [\\d.]+ × [\\d.]+ mm[^|]*?mm³/);'
                          'return {file:%s,material:t[0]||"",finish:t[1]||"",more:t.slice(2).join(" · "),size:dims?dims[0]:"",quantity:(r.querySelector(".el-input-number input")||{}).value||"",price:priceOf(r)}' % (json.dumps(name), json.dumps(name)))) or {}

    def _exclude(self, b, names, ctx):
        """a row that is not priced as asked leaves Charge Details and the shipping estimate: its own checkbox unticked"""
        for n in sorted(set(names)):
            got = b.js(PRE_J('const r=rowOf(%s);const box=r&&(r.closest(".place-border")||r.parentElement).querySelector(".el-checkbox");if(!box)return "none";'
                             'if(!/is-checked/.test(box.className))return "off";box.click();return "clicked"' % json.dumps(n)))
            if got == 'clicked': b.idle(1.5, 60)
            elif got == 'none': ctx['notes'].append('%s could not be left out of the charges and shipping (no checkbox)' % n)

    def _set_qty(self, b, name, q):
        b.put(PRE_E('(rowOf(%s)||document).querySelector(".el-input-number input")' % json.dumps(name)), str(q))

    def _price(self, b, name, first=False):
        got = self._price_once(b, name)
        if first and got['amount'] is None:          # ('Manual Quote' is also what a row shows until its price arrives)
            for _ in range(4):
                Q.pause(4); b.idle(2.5, 60)
                got = self._price_once(b, name)
                if got['amount'] is not None: break
        return got

    def _price_once(self, b, name):
        t = b.settle(PRE_J('const r=rowOf(%s);return r?priceOf(r)+"|"+((r.querySelector(".el-input-number input")||{}).value||""):"|"' % json.dumps(name)), 120, 2.5) or '|'
        text, qv = (t.split('|') + [''])[:2]
        amount, cur = money(text)
        return dict(text=text, amount=amount, currency=cur or 'USD', qty=qv)

    def _charges(self, b):
        return b.js(PRE_J('const c=[...document.querySelectorAll("*")].find(e=>e.children.length<3&&/^\\s*Charge Details\\s*$/.test(e.textContent));let p=c;for(let i=0;i<6&&p&&!/Shipping Estimate/.test(txt(p));i++)p=p.parentElement;'
                          'const t=p?txt(p):"";const g=re=>(t.match(re)||[])[1]||"";'
                          'return {text:t.slice(0,600),total:g(/Total Price\\s*([$€]\\s*[\\d.,]+)/),build_time:g(/Build time\\s*(?:\\S+\\s*)?((?:Standard|Economic|Fast|Express)?:?\\s*\\d+[^|]*?days?)/i),'
                          'shipping:g(/Shipping Estimate\\s*([$€]\\s*[\\d.,]+)/),carrier:g(/Shipping Estimate\\s*[$€]\\s*[\\d.,]+\\s*([^|]+?\\))/),ship_days:g(/(\\d+\\s*-\\s*\\d+ business days)/),'
                          'weight:g(/Weight\\s*([\\d.]+ kg)/),manual:/Submit order to get quotes/i.test(t)}')) or {}

    def _shipping(self, b, ctx):
        """the Shipping Estimate window: 'Shipping to' and every carrier with its price and days"""
        opened = b.click("[...document.querySelectorAll('span[title]')].find(s=>/UPS|DHL|FedEx|DDP|Express|Shipping|Post|Standard/i.test(s.title))?.parentElement")
        if not opened: return dict(error='no shipping estimate shown (no priced part, or the page changed)')
        b.wait(PRE_J('return [...document.querySelectorAll(".el-dialog")].filter(vis).some(d=>/Shipping to|Versand nach/.test(txt(d)))?1:0'), 20)
        b.idle(1.5, 30)
        got = b.js(PRE_J('const d=[...document.querySelectorAll(".el-dialog")].filter(vis).find(d=>/Shipping to|Versand nach/.test(txt(d)));if(!d)return null;'
                         'const to=txt(d.querySelector(".el-dialog__header > div")||d.querySelector(".el-dialog__header"));'
                         'const rws=[...d.querySelectorAll("tbody tr")].map(tr=>{const td=[...tr.querySelectorAll("td")].map(txt);return {carrier:td[1]||"",price_text:td[2]||"",days:td[3]||"",restriction:td[5]||td[4]||"",checked:!!tr.querySelector(".is-checked")}});'
                         'return {to:to,rows:rws}')) or {}
        b.click("[...document.querySelectorAll('.el-dialog')].filter(d=>/Shipping to|Versand nach/.test(d.textContent)).map(d=>d.querySelector('.el-dialog__headerbtn')).pop()")
        opts = []
        for r in got.get('rows') or []:
            pr, cu = money(r['price_text'])
            mine = bool(re.search(r'My (DHL|UPS|FedEx) Account', r['carrier'], re.I))          # (the buyer's own carrier account: a fee, not a price)
            opts.append(dict(carrier=r['carrier'], price=pr if not mine else None, currency=cu, days=r['days'].replace('business days', '').strip(),
                             available=pr is not None and not mine and not re.search(r'Sea Shipment', r['carrier'], re.I), restriction=r['restriction'][:80], selected=r['checked']))
        avail = [o for o in opts if o['available']]
        to = re.sub(r'^.*?(Shipping to|Versand nach):?\s*', '', got.get('to') or '').strip(' ×')
        return dict(to=to, code=ctx['ship_to'], options=opts, cheapest=min(avail, key=lambda o: o['price']) if avail else None,
                    error='' if to.lower().startswith(ctx['ship_to_name'].lower()[:5]) else 'the shipping window shows %s, not %s' % (to or '?', ctx['ship_to_name']))


def PRE_J(body): return '(()=>{' + PRE + body + '})()'


def PRE_E(expr): return '(()=>{' + PRE + 'return (' + expr + ')})()'


DRIVER = JLCCNC()

if __name__ == '__main__':
    sys.exit(Q.cli(JLCCNC))
