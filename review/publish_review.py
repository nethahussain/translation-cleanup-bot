#!/usr/bin/env python3
"""Publish the review helper's pages to ml.wikipedia (as Netha Hussain).

    cd runner/repo && ../../tools/netha_creds.sh ../venv/bin/python ../../review/publish_review.py          # dry run
    cd runner/repo && ../../tools/netha_creds.sh ../venv/bin/python ../../review/publish_review.py --go

Creates/updates:  <BASE>                    landing page (landing.wikitext)
                  <BASE>/data/index, …      data pages (review/data/*.json)
                  <BASE>/status/<part>      empty shared review-state pages (only if missing)
Pages whose text is already identical are left alone. The user script itself
(review.js) is NOT published here: user .js pages can only be saved by their
owner in the browser.
"""
import glob, json, os, sys, time
from pathlib import Path
sys.path.insert(0, os.getcwd())
import wiki

HERE = Path(__file__).resolve().parent
DATA = HERE / 'data'
GO = '--go' in sys.argv
ONLY = next((a.split('=', 1)[1] for a in sys.argv if a.startswith('--only=')), None)   # e.g. --only=med-1
SUMMARY = 'പരിഭാഷ ശുദ്ധീകരണം: പരിശോധനാ സഹായിക്കുള്ള വിവരങ്ങൾ'
PAUSE = 6


def current(title):
    r = wiki._get({'action': 'query', 'prop': 'revisions', 'rvprop': 'content|ids|contentmodel', 'rvslots': 'main', 'titles': title})
    p = r['query']['pages'][0]
    if p.get('missing') or not p.get('revisions'):
        return None, None
    s = p['revisions'][0]['slots']['main']
    return s['content'], s.get('contentmodel')


def put(title, text, as_json):
    """Create or update one page. JSON pages use the json content model when the
    wiki allows it; otherwise the JSON is stored inside <pre> on a wikitext page."""
    old, model = current(title)
    wrapped = '<pre>' + text.replace('</', '<\\/') + '</pre>'
    if old is not None:
        new = text if (model == 'json' or not as_json) else wrapped
        if old.strip() == new.strip():
            return 'same'
        if model == 'json' and as_json:
            try:
                if json.loads(old) == json.loads(text):
                    return 'same'
            except ValueError:
                pass
        if not GO:
            return 'would update'
        post({'title': title, 'text': new, 'nocreate': 1})
        return 'updated'
    if not GO:
        return 'would create'
    if as_json:
        try:
            post({'title': title, 'text': text, 'createonly': 1, 'contentmodel': 'json'})
            return 'created (json)'
        except wiki.WikiError as e:
            if 'contentmodel' not in str(e) and 'permission' not in str(e).lower():
                raise
            post({'title': title, 'text': wrapped, 'createonly': 1})
            return 'created (pre)'
    post({'title': title, 'text': text, 'createonly': 1})
    return 'created'


def post(params):
    token = wiki._get({'action': 'query', 'meta': 'tokens', 'type': 'csrf'})['query']['tokens']['csrftoken']
    r = wiki._post({'action': 'edit', 'summary': SUMMARY, 'token': token, 'maxlag': 5, 'assert': 'user', **params})
    if r.get('edit', {}).get('result') != 'Success':
        raise wiki.WikiError(f'edit failed: {r}')
    time.sleep(PAUSE)


def main():
    print('logged in as', wiki.login(), '| LIVE' if GO else '| dry run')
    manifest = json.load(open(DATA / 'manifest.json', encoding='utf-8'))
    base = json.load(open(DATA / 'index.json', encoding='utf-8'))['base']
    jobs = []
    for fn, title in sorted(manifest.items()):
        name = fn[:-5]
        if ONLY and name not in (ONLY, 'index'):
            continue
        jobs.append((title, (DATA / fn).read_text(encoding='utf-8'), True))
        if name != 'index' and not name.endswith('-proposals'):
            jobs.append((f'{base}/status/{name}', None, True))
    jobs.append((base, (HERE / 'landing.wikitext').read_text(encoding='utf-8'), False))
    # Editors' marks live per part (status/<part>, keyed by article title). If a
    # rebuild moved a marked article to another part, its mark would vanish —
    # stop before publishing rather than lose anyone's work.
    lost = []
    # Titles anywhere in the new data; a marked title missing from all of it was
    # dropped because it no longer has fact problems to check, so nothing is lost.
    anywhere = set()
    for g in glob.glob(str(DATA / '*-*.json')):
        if not g.endswith('-proposals.json'):
            anywhere |= {a['t'] for a in json.load(open(g, encoding='utf-8'))['articles']}
    r = wiki._get({'action': 'query', 'list': 'allpages', 'apnamespace': 4, 'apminsize': 3, 'aplimit': 500,
                   'apprefix': base.split(':', 1)[1] + '/status/'})
    for pg in r['query']['allpages']:
        name = pg['title'].rsplit('/', 1)[1]
        old, _ = current(pg['title'])
        try:
            marked = set(json.loads(old or '{}'))
        except ValueError:
            continue
        f = DATA / f'{name}.json'
        have = {a['t'] for a in json.load(open(f, encoding='utf-8'))['articles']} if f.exists() else set()
        for t in sorted(marked - have):
            if t in anywhere:
                lost.append((name, t))
            else:
                print(f'mark kept on status/{name} for {t} (no fact problems now, not listed)')
    if lost:
        for name, t in lost:
            print(f'MARK WOULD BE LOST: status/{name} → {t}')
        sys.exit('refusing to publish: a rebuild moved reviewed articles between parts')
    counts = {}
    for title, text, as_json in jobs:
        if text is None:                              # status page: create empty, never overwrite
            res = 'exists' if current(title)[0] is not None else put(title, '{}', True)
        else:
            res = put(title, text, as_json)
        counts[res] = counts.get(res, 0) + 1
        if res not in ('same', 'exists'):
            print(f'{res:16} {title}  ({len((text or "{}").encode()) // 1000} KB)', flush=True)
    print(counts)


main()
