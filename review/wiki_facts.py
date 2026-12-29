#!/usr/bin/env python3
"""Fact issues as published on the batch result pages (…/<batch>/വസ്തുതാപ്രശ്നങ്ങൾ/N).
Used for articles whose batch results are not kept locally (the pilot and
batches 7-9). Writes review/wiki_facts.json: {title: {"b": page, "f": [issue, ...]}}.
Read-only; no login needed."""
import html, json, re, sys, time, unicodedata, urllib.parse, urllib.request
from pathlib import Path

OUT = Path.home() / 'translation-cleanup-batches' / 'review' / 'wiki_facts.json'
API = 'https://ml.wikipedia.org/w/api.php'
UA = {'User-Agent': 'translation-cleanup-review-helper/1.0'}
N = lambda t: re.sub(r'[\s_ ]+', ' ', unicodedata.normalize('NFC', t)).strip()


def q(p):
    u = API + '?' + urllib.parse.urlencode(dict(p, format='json', formatversion=2))
    for i in range(8):
        time.sleep(1.5)                               # stay well under the API rate limit
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60))
        except Exception:
            time.sleep(20 * (i + 1))
    raise SystemExit('wiki unreachable')


def pages():
    out, cont = [], {}
    while True:
        r = q(dict({'action': 'query', 'list': 'allpages', 'apnamespace': 4, 'aplimit': 500, 'apprefix': 'പരിഭാഷ ശുദ്ധീകരണം/'}, **cont))
        out += [x['title'] for x in r['query']['allpages']
                if '/വസ്തുതാപ്രശ്നങ്ങൾ' in x['title'] or (x['title'].count('/') == 1 and x['title'].endswith('ബാച്ച്'))]
        if 'continue' not in r:
            return out
        cont = r['continue']


def clean(s):
    s = re.sub(r'</?nowiki>', '', s)
    return html.unescape(s).strip()


def parse(text):
    out = []
    tables = [t for t in text.split('{|')[1:] if 'പ്രശ്നം' in t.split('\n|-', 1)[0] and 'diff' not in t.split('\n|-', 1)[0]]
    for row in (r for t in tables for r in re.split(r'\n\|-\s*\n', t.split('\n|}')[0])):
        m = re.match(r'\|\s*\d+\s*\|\|\s*\[\[([^\]|]+)(?:\|[^\]]*)?\]\]\s*\|\|\s*(.*?)\s*\|\|(.*)$', row.strip(), re.S)
        if m:
            out.append((N(m.group(1)), clean(m.group(2))))
    return out


def main():
    res = {}
    titles = pages()
    for i in range(0, len(titles), 5):                  # 5 per request keeps the URL short
        chunk = titles[i:i + 5]
        r = q({'action': 'query', 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main', 'titles': '|'.join(chunk)})
        for p in r['query']['pages']:
            if not p.get('revisions'):
                continue
            src = p['title'].split('/')[1]
            seen = {}
            for t, issue in parse(p['revisions'][0]['slots']['main']['content']):
                seen.setdefault(t, []).append(issue)
            for t, lst in seen.items():
                cur = res.get(t)
                if cur and cur['b'] == src:
                    cur['f'] += lst
                else:
                    res[t] = {'b': src, 'f': lst}
    # The pilot (3 articles) recorded its one fact issue in the observations table.
    r = q({'action': 'query', 'prop': 'revisions', 'rvprop': 'content', 'rvslots': 'main', 'titles': 'വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/പൈലറ്റ് നിരീക്ഷണങ്ങൾ'})
    for row in r['query']['pages'][0]['revisions'][0]['slots']['main']['content'].split('\n|-\n'):
        m = re.match(r'\|\s*\[\[([^\]|]+)', row.strip())
        last = row.strip().split('||')[-1].split('\n|}')[0]
        if m and "'''വസ്തുതാ" in last and N(m.group(1)) not in res:
            res[N(m.group(1))] = {'b': 'പൈലറ്റ്', 'f': [clean(re.sub(r"'''([^']+)'''", r'\1', last))]}
    OUT.write_text(json.dumps(res, ensure_ascii=False), encoding='utf-8')
    print(len(titles), 'fact pages;', len(res), 'articles;', sum(len(v['f']) for v in res.values()), 'issues')


main()
