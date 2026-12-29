#!/usr/bin/env python3
"""Build the whole-wiki worklist (phase 2, approved 2026-12-27, Special:Diff/4716743).

    ../../tools/aksha_creds.sh ../venv/bin/python ../build_allworklist.py   (from runner/repo; read-only)

All main-namespace articles that are not redirects, minus:
  * every title in the CX worklist (data/cx_full_list.xlsx) or any batch's results.jsonl
  * disambiguation pages, protected pages (edit protection of any level)
  * stubs under MIN_BYTES (written to data/allarticles_stubs.tsv for a later pass)
ordered by page views over the last 60 days, most read first.

Output data/allarticles.tsv:  row <TAB> title <TAB> views60 <TAB> bytes
Rows continue the CX numbering (12137 onwards) so cursor.json's next_row keeps working.
"""
import glob, json, sys, time, unicodedata, urllib.parse, urllib.request
from pathlib import Path
import openpyxl
sys.path.insert(0, '.')
import wiki

API = 'https://ml.wikipedia.org/w/api.php'
UA = {'User-Agent': 'AksharaBot-worklist/1.0 (ml.wikipedia translation cleanup)'}
MIN_BYTES = 1000
FIRST_ROW = 12137
HOME = Path.home() / 'translation-cleanup-batches'
N = lambda t: unicodedata.normalize('NFC', t.replace('_', ' ')).strip()


def call(params, post=False):
    """Logged-in AksharaBot session (higher API limits); waits out 429s and maxlag."""
    params = dict(params, format='json', formatversion=2, maxlag=5)
    for attempt in range(10):
        try:
            r = (wiki.session.post(API, data=params, timeout=90) if post
                 else wiki.session.get(API, params=params, timeout=90))
            if r.status_code == 429:
                raise RuntimeError('429, Retry-After ' + r.headers.get('Retry-After', '?'))
            r.raise_for_status()
            j = r.json()
            if j.get('error', {}).get('code') == 'maxlag':
                raise RuntimeError('maxlag')
            if 'error' in j:
                raise SystemExit(f"API error: {j['error']}")
            return j
        except SystemExit:
            raise
        except Exception as e:                                  # noqa: BLE001
            wait = 60 * (attempt + 1) if '429' in str(e) else 5 * (attempt + 1)
            print(f'  retry in {wait}s: {e}', file=sys.stderr, flush=True)
            time.sleep(wait)
    raise SystemExit('API keeps failing')


def done_titles():
    seen = set()
    rows = openpyxl.load_workbook('data/cx_full_list.xlsx', read_only=True).worksheets[0].iter_rows(values_only=True)
    for r in rows:
        if r and isinstance(r[0], (int, float)) and r[1]:
            seen.add(N(str(r[1])))
    for p in glob.glob(str(HOME / 'batch*/results.jsonl')) + glob.glob('batches/batch*/results.jsonl'):
        for line in open(p, encoding='utf-8'):
            try:
                seen.add(N(json.loads(line)['title']))
            except (ValueError, KeyError):
                pass
    return seen


def main():
    print('logged in as', wiki.login(), flush=True)
    seen = done_titles()
    print(f'{len(seen)} titles already handled', flush=True)
    pages, cont = {}, {}
    n_dab = n_prot = n_seen = 0
    while True:
        j = call(dict(action='query', generator='allpages', gapnamespace=0, gapfilterredir='nonredirects',
                      gaplimit=500, prop='info|pageprops', inprop='protection', ppprop='disambiguation', **cont))
        for p in j.get('query', {}).get('pages', []):
            t = N(p['title'])
            if t in seen:
                n_seen += 1
            elif 'disambiguation' in p.get('pageprops', {}):
                n_dab += 1
            elif any(pr['type'] == 'edit' for pr in p.get('protection', [])):
                n_prot += 1
            else:
                pages[t] = p.get('length', 0)
        if 'continue' not in j:
            break
        cont = dict(j['continue'])
        if len(pages) // 5000 != getattr(main, '_last', -1):
            main._last = len(pages) // 5000
            print(f'  listed {len(pages)} so far', flush=True)
        time.sleep(1)
    stubs = {t: b for t, b in pages.items() if b < MIN_BYTES}
    keep = [t for t in pages if pages[t] >= MIN_BYTES]
    print(f'candidates {len(keep)}; skipped: done {n_seen}, disambiguation {n_dab}, protected {n_prot}, '
          f'stubs {len(stubs)}', flush=True)

    views = {}
    for i in range(0, len(keep), 50):
        chunk = keep[i:i + 50]
        j = call(dict(action='query', prop='pageviews', pvipdays=60, titles='|'.join(chunk)), post=True)
        for p in j.get('query', {}).get('pages', []):
            views[N(p['title'])] = sum(v or 0 for v in (p.get('pageviews') or {}).values())
        if i % 5000 == 0:
            print(f'  views {i}/{len(keep)}', flush=True)
        time.sleep(1)
    keep.sort(key=lambda t: (-views.get(t, 0), t))
    with open('data/allarticles.tsv', 'w', encoding='utf-8') as f:
        f.write('# row\ttitle\tviews60\tbytes — whole-wiki worklist, most read first (build_allworklist.py, '
                + time.strftime('%Y-%m-%d') + ')\n')
        for k, t in enumerate(keep):
            f.write(f'{FIRST_ROW + k}\t{t}\t{views.get(t, 0)}\t{pages[t]}\n')
    with open('data/allarticles_stubs.tsv', 'w', encoding='utf-8') as f:
        for t in sorted(stubs):
            f.write(f'{t}\t{stubs[t]}\n')
    print(f'wrote data/allarticles.tsv: {len(keep)} rows {FIRST_ROW}–{FIRST_ROW + len(keep) - 1}', flush=True)


if __name__ == '__main__':
    main()
