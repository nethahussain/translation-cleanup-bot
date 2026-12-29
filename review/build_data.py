#!/usr/bin/env python3
"""Build the data files for the on-wiki review helper (പരിശോധനാ സഹായി).

Gathers, for every article the cleanup bot handled, the factual problems it
listed but did not touch, for editors to check (bot edits are not included).
Articles are grouped by topic (topics.json, from topics.py) and written as
JSON "parts" small enough to live on wiki pages.

    runner/venv/bin/python review/build_data.py [--contribs FILE ...] [--fixes DIR]

Output: review/data/index.json, review/data/<topic>-<n>.json and
review/data/manifest.json (local file -> wiki page title). Nothing is
published here; publish_review.py does that.
"""
import argparse, collections, glob, json, os, re, sys, unicodedata
from pathlib import Path

HOME = Path.home() / 'translation-cleanup-batches'
REPO = HOME / 'runner' / 'repo'
GIT = Path.home() / 'Code' / 'translation-cleanup-bot'
OUT = HOME / 'review' / 'data'
BASE = 'വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/പരിശോധന'
PART_MAX_ARTICLES = 120
PART_MAX_BYTES = 600_000

sys.path.insert(0, str(REPO))
from wikilog import normalise          # project wording rules (ഉപയോക്താക്കൾ, not മനുഷ്യ-)

N = lambda t: re.sub(r'[\s_ ]+', ' ', unicodedata.normalize('NFC', t)).strip()

# topic key -> (Malayalam label, model topics that map to it)
GROUPS = [
    ('film', 'സിനിമ', ['Culture.Media.Films']),
    ('tv', 'ടെലിവിഷനും വിനോദവും', ['Culture.Media.Television', 'Culture.Media.Radio', 'Culture.Media.Entertainment', 'Culture.Media.Video_games']),
    ('music', 'സംഗീതം', ['Culture.Media.Music']),
    ('lit', 'സാഹിത്യവും ഭാഷയും', ['Culture.Literature', 'Culture.Media.Books', 'Culture.Linguistics']),
    ('art', 'കലയും വാസ്തുവിദ്യയും', ['Culture.Visual_arts.Visual_arts*', 'Culture.Visual_arts.Architecture', 'Culture.Visual_arts.Comics_and_Anime', 'Culture.Visual_arts.Fashion', 'Culture.Performing_arts']),
    ('sport', 'കായികം', ['Culture.Sports']),
    ('rel', 'മതവും തത്ത്വചിന്തയും', ['Culture.Philosophy_and_religion']),
    ('food', 'ഭക്ഷണപാനീയങ്ങൾ', ['Culture.Food_and_drink']),
    ('med', 'വൈദ്യശാസ്ത്രവും ആരോഗ്യവും', ['STEM.Medicine_&_Health']),
    ('bio', 'ജീവശാസ്ത്രം', ['STEM.Biology']),
    ('sci', 'ഭൗതികശാസ്ത്രം, രസതന്ത്രം, ഗണിതം', ['STEM.Physics', 'STEM.Chemistry', 'STEM.Mathematics']),
    ('earth', 'ഭൂമിയും പരിസ്ഥിതിയും', ['STEM.Earth_and_environment']),
    ('space', 'ബഹിരാകാശം', ['STEM.Space']),
    ('tech', 'സാങ്കേതികവിദ്യ', ['STEM.Technology', 'STEM.Engineering', 'STEM.Computing', 'STEM.Libraries_&_Information', 'Culture.Media.Software', 'Culture.Internet_culture']),
    ('pol', 'രാഷ്ട്രീയവും ഭരണവും', ['History_and_Society.Politics_and_government']),
    ('mil', 'സൈനികം', ['History_and_Society.Military_and_warfare']),
    ('hist', 'ചരിത്രം', ['History_and_Society.History']),
    ('edu', 'വിദ്യാഭ്യാസം', ['History_and_Society.Education']),
    ('biz', 'വ്യവസായവും സാമ്പത്തികവും', ['History_and_Society.Business_and_economics']),
    ('soc', 'സമൂഹം', ['History_and_Society.Society']),
    ('trans', 'ഗതാഗതം', ['History_and_Society.Transportation']),
    ('geo', 'ഭൂമിശാസ്ത്രവും സ്ഥലങ്ങളും', ['Geography.Geographical']),
    ('people', 'വ്യക്തികൾ (മറ്റുള്ളവ)', []),
    ('other', 'മറ്റുള്ളവ', []),
]
TOPIC2GROUP = {m: k for k, _, ms in GROUPS for m in ms}
GENERIC = {'Culture.Biography.Biography*', 'Culture.Biography.Women', 'STEM.STEM*', 'Culture.Media.Media*'}

# Why the self-check blocked an edit, in Malayalam (same buckets as wikilog.py).
THEMES = [
    ('added', r'added|addition|not present in the OLD|new information|കൂട്ടിച്ചേർത്ത', 'മൂലലേഖനത്തിലില്ലാത്ത വിവരം കൂട്ടിച്ചേർത്തു'),
    ('meaning', r'meaning (of|changed)|altered|changes the meaning|അർത്ഥം', 'അർത്ഥം മാറി'),
    ('lost', r'lost|dropped|removed|omitted|നഷ്ട|നീക്കം', 'ഉള്ളടക്കം നഷ്ടപ്പെട്ടു'),
    ('fact', r'factual correction|corrects|matches the English source|per the English', 'വസ്തുത മാറ്റി (ബോട്ട് വസ്തുതകൾ തിരുത്താൻ പാടില്ല)'),
    ('struct', r'infobox|template|parameter|link target|ഫലകം|ഇൻഫോബോക്സ്', 'ഫലകം, കണ്ണി തുടങ്ങിയ ഘടനയിൽ മാറ്റം'),
    ('wrong', r'ungrammatical|regression|incorrect|awkward|തെറ്റ്', 'ഭാഷ മെച്ചപ്പെട്ടില്ല'),
]


def group_of(scores):
    """Pick one topic group from the model's [topic, score] list."""
    if not scores:
        return 'other'
    person = any(t.startswith('Culture.Biography') and sc >= 0.3 for t, sc in scores)
    for topic, score in scores:                       # already sorted by score
        if topic in GENERIC or topic.startswith('Geography.Regions'):
            continue
        if person and topic == 'Geography.Geographical':
            continue                                  # a person from a place, not a place
        g = TOPIC2GROUP.get(topic)
        if g and score >= 0.15:
            return g
    if person:
        return 'people'
    if any(t.startswith('Geography') for t, s in scores):
        return 'geo'
    return 'other'


def jsonl(path):
    for line in open(path, encoding='utf-8'):
        try:
            yield json.loads(line)
        except Exception:
            continue


def batch_no(path):
    return int(re.search(r'batch(\d+)', str(path)).group(1))


def gather(contribs_files):
    """title -> article dict with every fact issue the bot listed for it.

    The issue list comes from the latest batch that handled the article (any
    outcome: saved, blocked, unchanged). Articles whose batch results are not
    kept locally (the pilot and batches 7-9, known from the contribution lists)
    take their issues from the batch's published fact pages (wiki_facts.json,
    from wiki_facts.py). Bot edits themselves are not part of the data.
    contribs_files is accepted for compatibility and no longer needed."""
    latest = {}
    dirs = sorted(set(glob.glob(str(HOME / 'batch*')) + glob.glob(str(GIT / 'batches' / 'batch*'))), key=batch_no)
    for d in dirs:
        if not os.path.isdir(d):
            continue
        b = batch_no(d)
        rp = Path(d) / 'results.jsonl'
        if not rp.exists():
            continue
        for r in jsonl(rp):
            if r.get('status') in ('proposed', 'proposed-blocked', 'no-changes'):
                t = N(r['title'])
                if t not in latest or latest[t][0] <= b:
                    latest[t] = (b, r)
    arts = {}
    for t, (b, r) in latest.items():
        facts = (r.get('summary') or {}).get('fact_issues_ml') or []
        arts[t] = {'t': t, 'en': r.get('en_title') or '',
                   'f': [normalise(str(x).strip()) for x in facts if str(x).strip()]}
    # Batches without local results (the pilot, 2 and 7-9): their issues as
    # published on the wiki, for every article no later batch handled again.
    wf_path = HOME / 'review' / 'wiki_facts.json'
    wf = json.load(open(wf_path, encoding='utf-8')) if wf_path.exists() else {}
    for t, v in wf.items():
        if t not in arts:
            arts[t] = {'t': t, 'en': '', 'f': [normalise(x) for x in v['f'] if x.strip()]}
    return {t: a for t, a in arts.items() if a['f']}


def worklist_rows():
    import openpyxl
    rows = {}
    ws = openpyxl.load_workbook(REPO / 'data' / 'cx_full_list.xlsx', read_only=True).active
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r and r[1]:
            rows.setdefault(N(str(r[1])), (r[0], r[3]))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--contribs', nargs='*', default=[])
    ap.add_argument('--fixes', help='directory of <stem>.json files with ready-made corrections')
    a = ap.parse_args()

    topics = json.load(open(HOME / 'review' / 'topics.json', encoding='utf-8'))
    arts = gather(a.contribs)
    rows = worklist_rows()
    fixes = {}
    if a.fixes:
        for p in glob.glob(os.path.join(a.fixes, '*.json')):
            d = json.load(open(p, encoding='utf-8'))
            fixes[N(d['title'])] = d['fixes']

    by = collections.defaultdict(list)
    unclassified = 0
    for t, art in arts.items():
        if t not in topics:
            unclassified += 1
        art['row'] = rows.get(t, (99999, None))[0]
        if t in fixes:
            art['x'] = fixes[t]
        by[group_of(topics.get(t))].append(art)

    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob('*.json'):
        old.unlink()
    index = {'version': 1, 'base': BASE, 'topics': []}
    manifest = {}
    for key, label, _ in GROUPS:
        lst = sorted(by.get(key, []), key=lambda x: (x['row'], x['t']))
        if not lst:
            continue
        parts, cur, size = [], [], 0
        for art in lst:
            pub = {k: v for k, v in art.items() if not k.startswith('_') and k not in ('row', 'stem')}
            b = len(json.dumps(pub, ensure_ascii=False).encode())
            if cur and (len(cur) >= PART_MAX_ARTICLES or size + b > PART_MAX_BYTES):
                parts.append(cur); cur, size = [], 0
            cur.append((pub, art)); size += b
        if cur:
            parts.append(cur)
        entry = {'key': key, 'label': label, 'articles': len(lst), 'issues': sum(len(x['f']) for x in lst), 'parts': []}
        fx = collections.Counter(x.get('c', 'l') for art in lst for x in art.get('x', []) if x.get('find'))
        if fx:
            entry['fx'] = {k: fx.get(k, 0) for k in 'hml'}
        for i, part in enumerate(parts, 1):
            name = f'{key}-{i}'
            body = {'topic': key, 'part': i, 'articles': [p for p, _ in part]}
            (OUT / f'{name}.json').write_text(json.dumps(body, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
            manifest[f'{name}.json'] = f'{BASE}/data/{name}'
            entry['parts'].append({'name': name, 'articles': len(part), 'issues': sum(len(p['f']) for p, _ in part)})
        index['topics'].append(entry)
    (OUT / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding='utf-8')
    manifest['index.json'] = f'{BASE}/data/index'
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')

    print(f"{len(arts)} articles; {sum(len(x['f']) for x in arts.values())} fact issues; {unclassified} without topic yet")
    for e in index['topics']:
        print(f"  {e['key']:7} {e['articles']:5} articles {e['issues']:6} issues {len(e['parts']):3} parts  {e['label']}")
    sizes = [p.stat().st_size for p in OUT.glob('*-*.json')]
    print(f"{len(sizes)} part files, {sum(sizes) / 1e6:.1f} MB total, largest {max(sizes) / 1e3:.0f} KB")


if __name__ == '__main__':
    main()
