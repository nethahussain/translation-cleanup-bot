"""Classify bot-handled ml.wikipedia articles by topic with the Wikimedia
outlink topic model (LiftWing). Cached in topics.json; safe to re-run."""
import json, glob, os, re, sys, time, unicodedata, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
HOME = os.path.expanduser('~/translation-cleanup-batches')
OUT = os.path.join(HOME, 'review', 'topics.json')
URL = 'https://api.wikimedia.org/service/lw/inference/v1/models/outlink-topic-model:predict'
N = lambda t: re.sub(r'[\s_ ]+', ' ', unicodedata.normalize('NFC', t)).strip()

def titles():
    s = set()
    for p in glob.glob(HOME + '/batch*/results.jsonl') + glob.glob(os.path.expanduser('~/Code/translation-cleanup-bot/batches/batch*/results.jsonl')):
        for l in open(p):
            try: r = json.loads(l)
            except Exception: continue
            if r.get('status') in ('proposed', 'proposed-blocked', 'saved', 'no-changes'): s.add(N(r['title']))
    extra = sys.argv[1:]
    for p in extra:
        for e in json.load(open(p)):
            if e.get('ns', 0) == 0: s.add(N(e['title']))
    return sorted(s)

def one(t):
    body = json.dumps({'page_title': t, 'lang': 'ml', 'threshold': 0.1}).encode()
    for attempt in range(6):
        try:
            rq = urllib.request.Request(URL, body, {'Content-Type': 'application/json', 'User-Agent': 'mlwiki-translation-cleanup-review/0.1 (topic lookup)'})
            with urllib.request.urlopen(rq, timeout=40) as f:
                r = json.load(f)
            return t, [[x['topic'], round(x['score'], 3)] for x in r['prediction']['results']]
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return t, []
            time.sleep(15 * (attempt + 1) if e.code == 429 else 3)
        except Exception:
            time.sleep(3)
    return t, None

def main():
    done = json.load(open(OUT)) if os.path.exists(OUT) else {}
    todo = [t for t in titles() if done.get(t) is None]
    print(len(done), 'cached,', len(todo), 'to do', flush=True)
    with ThreadPoolExecutor(4) as ex:
        for i, (t, res) in enumerate(ex.map(one, todo), 1):
            if res is not None: done[t] = res
            if i % 200 == 0 or i == len(todo):
                json.dump(done, open(OUT + '.tmp', 'w'), ensure_ascii=False); os.replace(OUT + '.tmp', OUT)
                print(i, '/', len(todo), 'failed so far', sum(1 for x in todo[:i] if done.get(x) is None), flush=True)
    print('DONE', len(done))
main()
