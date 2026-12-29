#!/usr/bin/env python3
"""Prepare one-click corrections for the factual problems the bot listed.

This only PREPARES suggestions (files under review/fixes/). It never edits an
article: a correction is saved only when an editor clicks its button in the
review helper, from that editor's own account.

For each article: read the live wikitext, freeze infoboxes out (the project
never touches them), and ask the model, for every listed problem, for
  find     an exact passage of the article (must occur exactly once)
  replace  the corrected passage
  note     a short Malayalam note for the editor: the old claim, the corrected
           claim, and a caution when the English article may itself be wrong
Anything that fails validation is kept as a note-only entry (no find), so the
helper never offers a one-click fix it cannot apply cleanly.

Start with review/start_fixes.sh (detached, keeps the Mac awake). Safe to
stop and restart: finished articles are skipped. When the usage limit is hit
it waits, probing every 10 minutes, and carries on by itself.

Output: review/fixes/<stem>.json  ->  build_data.py --fixes review/fixes
"""
import argparse, hashlib, json, os, re, subprocess, sys, threading, time, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, os.getcwd())
import config, infobox, wiki
from wikilog import normalise

HOME = Path.home() / 'translation-cleanup-batches'
REPO = HOME / 'runner' / 'repo'
OUT = HOME / 'review' / 'fixes'
MAX_CHARS = 180_000          # larger articles are left for hand correction
N = lambda t: re.sub(r'[\s_ ]+', ' ', unicodedata.normalize('NFC', t)).strip()

SYSTEM = """You prepare one-click corrections for editors of Malayalam Wikipedia.

You get a Malayalam article's wikitext, the English Wikipedia article it was translated from, and a numbered list of factual problems an earlier review found (places where the Malayalam article disagrees with, or lost something from, the English source). An editor will read your note and, if they agree, apply your correction with one click. They, not you, decide.

For EVERY numbered problem return one entry:

- "i": the problem's number.
- "find": a passage copied EXACTLY, character for character, from the Malayalam wikitext. It must occur exactly once in the article, so include just enough surrounding words to be unique — a phrase or one sentence, never more than a short paragraph. Never include a <frozen-infobox …/> placeholder, and never cut a template, link or <ref> in half.
- "replace": what that passage should become. Two kinds of correction are possible:
  (a) A wrong claim: "find" is the passage containing it; "replace" is the same passage with only the error corrected.
  (b) A fact, or a citation, that the English article has and the Malayalam article lacks: "find" is the existing sentence it belongs right after (or the sentence that needs the citation); "replace" is that sentence unchanged, followed by the addition — at most two short Malayalam sentences that state the missing fact faithfully from the English source, and/or the English article's reference for it. Copy a reference only if it is complete in the English source (a whole <ref>…</ref> with its content, not a bare <ref name="…"/> pointing elsewhere), and copy it exactly.
  Base every correction on the English source you were given, not on your own knowledge; if you believe the English source is itself wrong, say so in the note instead of writing your own version into "replace".
  In both kinds: natural Malayalam, keep every link, template, reference and piece of markup you do not need to change, add nothing that is not in the English source, and do not rewrite style.
- "note": one or two short Malayalam sentences (at most 250 characters) for the editor: what the article says now (or lacks), what the English article says, and how far to trust it. English Wikipedia can be wrong. Say so plainly when the English claim has no citation, when the English article contradicts itself, when the figure is the kind that goes out of date, or when the Malayalam version may be following a different but legitimate source — and tell the editor to check the source before applying. If the English claim is cited, say that it is.

- "confidence": how sure you are that applying this correction makes the article right — "high", "medium" or "low". Editors filter on this, so be strict:
  "high": the Malayalam is plainly a slip (mistranslation, miscopied number/date/name, typo, broken markup) and the correct version is certain — the English claim is cited or is not the kind of thing that can be in doubt.
  "medium": the English version is plausible and nothing contradicts it, but it is uncited or you could not fully confirm it; or you are adding a missing fact that the English article does cite.
  "low": the English claim is uncited and could itself be wrong or out of date, sources may conflict, or you are adding something without a citation.

Give a correction whenever a concrete one exists, and use "confidence" to say how safe it is — editors can choose to see only high-confidence corrections, so an honest "low" is useful and better than no correction. Set "find" and "replace" to null (and still write the note) only when there is nothing sound to offer: the claim is inside an infobox, a whole section or a long passage is missing, the Malayalam article's own cited source supports its version against the English one, a category or a link target on Malayalam Wikipedia would have to be checked first, the article has already been corrected, or you cannot tell which passage is meant.

Write for Wikipedia editors: call them ഉപയോക്താക്കൾ, never "മനുഷ്യ" anything.

Reply with JSON only, no commentary: {"fixes": [{"i": 1, "find": "...", "replace": "...", "confidence": "high", "note": "..."}, ...]}"""


def user_prompt(title, text, en, facts, only=None):
    lines = '\n'.join(f'{i}. {f}' for i, f in enumerate(facts, 1) if only is None or i - 1 in only)
    return (f'ARTICLE TITLE: {title}\n\n=== MALAYALAM WIKITEXT ===\n{text}\n\n'
            f'=== ENGLISH SOURCE ===\n{en or "(not available)"}\n\n=== FACTUAL PROBLEMS ===\n{lines}\n')


# ---- model call, with a shared pause when the usage limit is hit ----------

class Limit(Exception):
    pass


_gate = threading.Event(); _gate.set()
_probe_lock = threading.Lock()
LIMIT_RE = re.compile(r'limit|429|overload|rate.?limit|empty result|\(exit 1\):\s*$', re.I)


def cli(prompt, timeout=1800):
    p = subprocess.run(['claude', '-p', '--model', config.CLI_MODEL, '--output-format', 'json'],
                       input=prompt, capture_output=True, text=True, timeout=timeout)
    if p.returncode != 0:
        raise Limit(f'claude CLI failed (exit {p.returncode}): {p.stderr[-300:]}')
    d = json.loads(p.stdout)
    if d.get('is_error') or not str(d.get('result') or '').strip():
        raise Limit(f'claude CLI error: {str(d)[:300]}')
    return d['result'], d.get('usage') or {}


def wait_for_model():
    """One thread probes every 10 minutes; the others wait on the gate."""
    if not _probe_lock.acquire(blocking=False):
        _gate.wait(); return
    try:
        _gate.clear()
        while True:
            print(time.strftime('%H:%M:%S'), 'model unavailable (usage limit?) — waiting 10 min', flush=True)
            time.sleep(600)
            try:
                cli('Reply with just OK', timeout=120)
                print(time.strftime('%H:%M:%S'), 'model available again', flush=True)
                return
            except Exception:
                continue
    finally:
        _gate.set(); _probe_lock.release()


def ask(prompt):
    for _ in range(4):
        _gate.wait()
        try:
            return cli(prompt)
        except subprocess.TimeoutExpired:
            raise RuntimeError('timed out')
        except Limit as e:
            if LIMIT_RE.search(str(e)):
                wait_for_model(); continue
            raise RuntimeError(str(e))
    raise RuntimeError('model still unavailable after waiting')


# ---- validation ----------------------------------------------------------

def strip_fences(text):
    m = re.search(r'\{.*\}', text, re.S)
    return m.group(0) if m else text


def balanced(a, b):
    """The replacement must keep markup well-formed: nothing structural removed,
    and whatever it adds must be opened and closed."""
    pairs = (('{{', '}}'), ('[[', ']]'), ('{|', '|}'))
    if any(b.count(o) < a.count(o) or b.count(c) < a.count(c) for o, c in pairs):
        return False
    if any(b.count(o) - a.count(o) != b.count(c) - a.count(c) for o, c in pairs):
        return False
    refs = lambda t: (len(re.findall(r'<ref[\s>]', t)), len(re.findall(r'</ref>', t)) + len(re.findall(r'<ref[^>]*/>', t)))
    (ao, ac), (bo, bc) = refs(a), refs(b)
    return bo >= ao and bo - ao == bc - ac


def validate(fx, frozen, full, n_facts):
    out, rejected = {}, 0
    for f in fx:
        try:
            i = int(f['i']) - 1
        except Exception:
            continue
        if not 0 <= i < n_facts or i in out:
            continue
        note = normalise(str(f.get('note') or '').strip())[:400]
        find, rep = f.get('find'), f.get('replace')
        e = {'i': i}
        if isinstance(find, str) and isinstance(rep, str) and find.strip():
            ok = (find != rep and len(find) <= 1200 and len(rep) <= len(find) + 1500 and '<frozen-infobox' not in find + rep
                  and frozen.count(find) == 1 and full.count(find) == 1 and balanced(find, rep)
                  and len(re.findall(r'<ref[^>]*/>', rep)) <= len(re.findall(r'<ref[^>]*/>', find)))
            if ok:
                e['find'], e['replace'] = find, rep
                e['c'] = {'high': 'h', 'medium': 'm', 'low': 'l'}.get(str(f.get('confidence', '')).lower(), 'l')
            else:
                rejected += 1
        if note:
            e['note'] = note
        if len(e) > 1:
            out[i] = e
    return [out[i] for i in sorted(out)], rejected


# ---- per article ---------------------------------------------------------

_en_cache = {}


def load_en_cache():
    """title -> English source the bot compared against (from the batch caches)."""
    for d in sorted(REPO.glob('batches/batch*/cache')):
        for p in d.glob('*.json'):
            try:
                c = json.load(open(p, encoding='utf-8'))
            except Exception:
                continue
            if c.get('en_source'):
                _en_cache[N(c['title'])] = c['en_source']


def one(job):
    title, facts = job
    dest = OUT / (re.sub(r'[^\w\-]+', '_', title)[:150] + '.json')
    # \w drops Malayalam vowel signs, so different titles can share a stem: give the second one a hash.
    if dest.exists() and json.loads(dest.read_text(encoding='utf-8')).get('title') != title:
        dest = dest.with_name(dest.stem + '_' + hashlib.sha1(title.encode()).hexdigest()[:8] + '.json')
    if dest.exists():
        return title, 'cached', {}
    try:
        page = wiki.get_page(title)
    except Exception as e:                            # noqa: BLE001
        return title, f'error: fetch: {e}'[:160], {}
    if not page or not page.get('text'):
        return title, 'missing', {}
    full = page['text']
    if full.lstrip().upper().startswith(('#REDIRECT', '#തിരിച്ചുവിടുക')):
        return title, 'redirect', {}
    if len(full) > MAX_CHARS:
        dest.write_text(json.dumps({'title': title, 'revid': page.get('revid'), 'fixes': [], 'skipped': 'too-large'}, ensure_ascii=False), encoding='utf-8')
        return title, 'too-large', {}
    frozen, _boxes = infobox.freeze(full)
    en = _en_cache.get(title)
    if en is None:
        try:
            en = wiki.get_en_source(title)
        except Exception:
            en = None
    try:
        raw, usage = ask(SYSTEM + '\n\n=====\n\n' + user_prompt(title, frozen, en, facts))
        fx = json.loads(strip_fences(raw)).get('fixes', [])
    except Exception as e:                            # noqa: BLE001 - logged, retried on the next pass/run
        return title, f'error: {e}'[:160], {}
    fixes, rejected = validate(fx, frozen, full, len(facts))
    # Every problem should carry a note for the editor: ask once more for any the reply skipped.
    missing = set(range(len(facts))) - {f['i'] for f in fixes if f.get('note')}
    if missing:
        try:
            raw2, usage2 = ask(SYSTEM + '\n\n=====\n\n' + user_prompt(title, frozen, en, facts, only=missing))
            more, rej2 = validate(json.loads(strip_fences(raw2)).get('fixes', []), frozen, full, len(facts))
            have = {f['i']: f for f in fixes}
            for f in more:
                if f['i'] in missing:
                    have[f['i']] = f
            fixes, rejected = [have[i] for i in sorted(have)], rejected + rej2
            usage = {k: (usage.get(k) or 0) + (usage2.get(k) or 0) for k in set(usage) | set(usage2) if isinstance(usage.get(k, 0) or 0, (int, float))}
        except Exception:                             # noqa: BLE001 - keep what the first reply gave
            pass
    dest.write_text(json.dumps({'title': title, 'revid': page.get('revid'), 'facts': len(facts), 'rejected': rejected,
                                'usage': {k: usage.get(k) for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens')},
                                'fixes': fixes}, ensure_ascii=False, indent=1), encoding='utf-8')
    return title, f"{sum(1 for f in fixes if f.get('find'))}/{len(facts)} one-click", usage


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--titles', help='only these (text file, one title per line)')
    ap.add_argument('--exclude', help='skip these (TSV/text file, title in first column)')
    ap.add_argument('--limit', type=int)
    ap.add_argument('--workers', type=int, default=8)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    arts = {}
    for p in sorted((HOME / 'review' / 'data').glob('*-*.json')):
        if p.name.endswith('-proposals.json'):
            continue
        for x in json.load(open(p, encoding='utf-8'))['articles']:
            if x['f']:
                arts[x['t']] = x['f']
    def col(path):
        return {N(l.split('\t')[0]) for l in open(path, encoding='utf-8') if l.strip() and not l.startswith('#')}
    if a.titles:
        want = col(a.titles); arts = {t: f for t, f in arts.items() if t in want}
    if a.exclude:
        skip = col(a.exclude); arts = {t: f for t, f in arts.items() if t not in skip}
    jobs = sorted(arts.items())
    if a.limit:
        jobs = jobs[::max(1, len(jobs) // a.limit)][:a.limit]      # spread across the alphabet
    print(time.strftime('%F %T'), f'{len(jobs)} articles with listed problems; model {config.CLI_MODEL}; {a.workers} workers', flush=True)
    load_en_cache()
    print(time.strftime('%T'), f'{len(_en_cache)} cached English sources', flush=True)
    wiki.login()
    for attempt in range(1, 4):
        errors, tok = [], 0
        with ThreadPoolExecutor(a.workers) as ex:
            for k, (t, res, usage) in enumerate(ex.map(one, jobs), 1):
                if res != 'cached':
                    print(time.strftime('%T'), f'[{k}/{len(jobs)}] {res:20} {t}', flush=True)
                if res.startswith('error'):
                    errors.append((t, arts[t]))
        print(time.strftime('%T'), f'pass {attempt} done: {len(errors)} errors', flush=True)
        if not errors:
            break
        jobs = errors
        time.sleep(60)
    print(time.strftime('%F %T'), 'DONE' if not errors else f'DONE with {len(errors)} errors left (rerun to retry)', flush=True)


if __name__ == '__main__':
    main()
