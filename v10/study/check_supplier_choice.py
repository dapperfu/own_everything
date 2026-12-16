"""(11 Dec 22:10) The supplier of each making method, the supplier catalog and the sourcing aims, on a throwaway data folder.

By default the agent picks each method's supplier from the location, the instructions and the project's aims; a project installs only the
add-ons it needs from the catalog (a JSON), never all of them; the aims come from the brief and a couple of questions, never a question of
whom to manufacture with.
  P1 Agent decides is the default: a ranked pick with a one-line reason until the agent picks; the agent's pick with its reason; the owner's
     I pick stands over it; the same choice reaches choices() (the BOM and the order list) and clears the BOM's 'Select a manufacturer'.
  P3 the catalog validates; a project installs only the suppliers matching its destination, processes and reach aim; the panel lists only
     installed ones; a named catalog supplier installs; a supplier added from the chat without rules joins the project's own suppliers.
  P4 an aim card of the questions API: built from the aim, its answer becomes the aim; an unanswered card's fallback becomes it at the deadline.
(12 Dec, NEXT 2.4) The catalog is the suppliers repository's (supplier_catalog.py): this check reads a throw-away copy of the copy this computer
already keeps (so it runs offline), else fetches the repository into the throw-away folder (catalog_copy.py). It never runs on the builder's small
fallback alone: 'never the whole catalog' needs the whole catalog. With no copy and no way to fetch one it stops with the reason."""
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import manufacturers as m
    import projects as p
    import project_questions as Q
    import supplier_catalog as S
    import workshop as w
    p.initialize()
    assert S.check() == [], S.check()
    assert S.status()['kind'] == 'repository', 'the suppliers repository\'s catalog (a copy, or fetched now): ' + S.status()['source']
    assert S.installed() == {}, 'nothing installed before a project needs it'
    with p.database() as db:
        pid = p.create(db, 'Supplier choice check')
        w.schema(db)
        w.save(db, 'ship-to/'+pid, 0, m.destination(dict(country='DE', postcode='20095')))
        part = dict(name='Laser cut strap', features=[dict(id='sheet', type='block', args=dict(width=40, depth=30, height=3))], tip=1,
                    manufacturing=dict(material='EN AW-5754-H111', process='Laser cutting'))
        rid = cad.commit(db, pid, dict(base=0, component='strap', message='Cut a strap', definition=part), 'Test')
        dest = m.location(db, pid)[1]

        # P3: only the matching suppliers are installed, the panel lists only them
        state = m.stores(db, pid, rid, 'mine', 'frame', 'laser')
        have = set(S.installed())
        expected = set(S.match(dest, ['laser'], S.aims(db, pid)['aims']))
        assert have == expected and have, (have, expected)
        assert 'sendcutsend' not in have, 'a US/CA laser shop is not installed for Hamburg'
        assert not have & {'mcmaster-carr', 'home-depot', 'digikey'}, 'shops for other things or places stay in the catalog'
        assert len(have) < len(S.index()) / 4, 'never the whole catalog'
        assert {s['id'] for s in state['providers']} <= have
        for sid in have:
            folder = S.installed_folder()/sid
            assert (folder/'supplier.json').is_file() and (folder/'install.json').is_file()
            for rel in S.manifest(sid)['addons'].values():
                assert (folder/rel).is_file(), (sid, rel)

        # P1: Agent decides by default, ranked with a reason until the agent picks
        c = state['choice']
        assert (c['mode'], c['by']) == ('agent', 'ranking') and c['provider'] in have and c['reason'], c
        assert 'delivers to DE' in c['reason'] and 'EN AW-5754-H111 3 mm' in c['reason'], c['reason']
        ranked = state['choice']['ranked']
        assert ranked[0] == c['provider'] and len(ranked) >= 2
        assert m.resolve_choice(db, pid, 'laser', state['parts']) == c, 'deterministic'
        other = ranked[1]
        a = m.save_choice(db, pid, dict(process='laser', provider=other, by='agent', reason='Closest to DE that lists the strap stock', version=c['version']))
        assert a['mode'] == 'agent' and a['agent']['provider'] == other
        c = m.stores(db, pid, rid, 'mine', 'frame', 'laser')['choice']
        assert (c['provider'], c['by'], c['reason']) == (other, 'agent', 'Closest to DE that lists the strap stock'), c
        try:
            m.save_choice(db, pid, dict(process='laser', provider=other, by='agent', reason='', version=c['version']))
        except ValueError:
            pass
        else:
            raise AssertionError('an agent pick without its reason')
        o = m.save_choice(db, pid, dict(process='laser', mode='owner', provider=ranked[0], version=c['version']))
        c = m.stores(db, pid, rid, 'mine', 'frame', 'laser')['choice']
        assert (c['mode'], c['provider'], c['by']) == ('owner', ranked[0], 'owner'), c
        assert o['mode'] == 'owner'
        version = m.supplier_choice(db, pid, 'laser')['version']
        m.save_choice(db, pid, dict(process='laser', provider=ranked[-1], by='agent', reason='Another pick', version=version))
        assert m.stores(db, pid, rid, 'mine', 'frame', 'laser')['choice']['provider'] == ranked[0], 'the owner\'s pick stands over the agent\'s'
        version = m.supplier_choice(db, pid, 'laser')['version']
        m.save_choice(db, pid, dict(process='laser', mode='agent', version=version))
        c = m.stores(db, pid, rid, 'mine', 'frame', 'laser')['choice']
        assert (c['mode'], c['provider'], c['by']) == ('agent', ranked[-1], 'agent'), c
        # the same choice reaches the BOM and the order list
        ch = m.choices(db, pid, rid)['methods']['laser']
        assert (ch['provider'], ch['by'], ch['parts']) == (c['provider'], 'agent', ['strap']), ch
        import bom_tasks
        tasks = bom_tasks.get(db, pid, rid, 'mine')
        assert 'cad-route-strap' not in str(tasks), 'the method\'s supplier makes the strap: no Select a manufacturer'

        # P3 + P4: the reach aim narrows what is installed and ranked
        S.save_aims(db, pid, dict(aims=dict(reach=dict(value='Only my country', basis='the brief: source locally in Hamburg'))))
        local = S.match(dest, ['laser'], S.aims(db, pid)['aims'])
        assert local and set(local) < expected, (local, expected)
        assert all('DE' in S.manifest(k)['based'] for k in local)
        version = m.supplier_choice(db, pid, 'laser')['version']
        m.save_choice(db, pid, dict(process='laser', provider=ranked[0], by='agent', reason='r', version=version))
        w.save(db, 'supplier-choice/'+pid+'/laser', version+1, dict(mode='agent', provider='', agent={}))
        c = m.stores(db, pid, rid, 'mine', 'frame', 'laser')['choice']
        assert c['by'] == 'ranking' and c['provider'] in local and c['reason'].startswith('Based in DE'), c
        try:
            S.save_aims(db, pid, dict(aims=dict(reach=dict(value='Mars only'))))
        except ValueError:
            pass
        else:
            raise AssertionError('an aim outside its values')

        # P4: an aim card from the questions API; its answer, or its fallback at the deadline, becomes the aim
        assert S.aims(db, pid)['aims']['quantity']['source'] == 'default'
        p.entry(db, pid, p.uid(), 'note', 'A laser-cut strap for my bike rack, made close to Hamburg.')
        batch = Q.ask(db, pid, None, [dict(aim='quantity'), dict(aim='speed', assume=dict(value='Within two weeks', basis='the brief mentions a deadline'))])
        items = {i['title']: i for i in batch['items']}
        assert set(items) == {S.AIMS['quantity'][0], S.AIMS['speed'][0]}, items
        listing = Q.listing(db, pid)
        card = next(i for b in listing['batches'] for i in b['items'] if i['title'] == S.AIMS['quantity'][0])
        assert card['kind'] == 'choice' and card['options'] == S.AIMS['quantity'][1] and 'supplier' not in card['title'].lower()
        Q.answer(db, pid, dict(id=card['id'], revision=card['revision'], answer=dict(choice='A batch (more than 20)')))
        q = S.aims(db, pid)['aims']['quantity']
        assert (q['value'], q['source']) == ('A batch (more than 20)', 'answer'), q
        Q.assume_fallbacks(db, batch['batch'], 'deadline')
        s = S.aims(db, pid)['aims']['speed']
        assert (s['value'], s['source'], s['basis']) == ('Within two weeks', 'assumed', 'the brief mentions a deadline'), s
        try:
            Q.ask(db, pid, None, [dict(aim='which-supplier')])
        except ValueError:
            pass
        else:
            raise AssertionError('only the questionnaire\'s aims')

        # P2 + P3: a supplier the owner asks to add: in the catalog it installs; outside it, without rules, it joins the project's own suppliers
        before = set(S.installed())
        assert S.add_local(db, pid, dict(manifest=dict(id='sendcutsend')))['installed'] == ['sendcutsend']
        assert set(S.installed()) == before | {'sendcutsend'}
        man = dict(schema='own-everything/supplier@1', id='kiez-laser', name='Kiez Laser', site='https://kiez-laser.example', processes=['laser'],
                   delivery=dict(countries=['DE']), sources=[dict(url='https://kiez-laser.example/materials', reviewed='2026-12-11')])
        own = S.add_local(db, pid, dict(manifest=man))['own']['items']
        assert [(x['name'], x['url'], x['processes']) for x in own] == [('Kiez Laser', 'https://kiez-laser.example', ['laser'])]
        assert 'kiez-laser' not in S.installed() and not (Path(S.REPO)/'suppliers'/'kiez-laser').exists(), 'stays in the local data'
        db.commit()
    print('PASS supplier choice: Agent decides by default (ranked, reason, the agent\'s pick, the owner\'s pick stands), the BOM reads it; '
          'only matching suppliers installed; aims from answers and fallbacks; Add supplier through the agent.')


if __name__ == '__main__':
    import catalog_copy
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp + '/data'
        os.makedirs(os.environ['BOARD_WORK_DATA'])
        catalog_copy.use()
        run()
