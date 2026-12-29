#!/usr/bin/env python3
"""Cut a stopped batch down to the leading run of articles the model finished.

    trim_to_settled.py N [--dry]

Keeps the longest prefix of batchN.tsv whose articles are settled (any final
status, or an error that is not a usage-limit error and has used all 5
attempts), rewrites batchN.tsv / batchN.json (count, range, mt_range) and moves
the dropped articles' records out of results.jsonl. Originals are backed up in
~/translation-cleanup-batches/batchN/trim-backup-<time>/. Prints "KEPT k OF n".
Exit 3 if fewer than 10 articles are settled (nothing is changed).
"""
import json, re, shutil, sys, time, collections
from pathlib import Path

N = int(sys.argv[1]); DRY = "--dry" in sys.argv
ROOT = Path.home() / "translation-cleanup-batches"
REPO = ROOT / "runner/repo"
W = REPO / f"batches/batch{N}"; TSV = REPO / f"batches/batch{N}.tsv"; CFG = REPO / f"batches/batch{N}.json"


def is_limit(err):          # same test as requeue.py
    if not err or "timed out" in err:
        return False
    return bool(re.search(r"\(exit 1\):\s*$", err)
                or re.search(r"limit|429|overload|rate.?limit|empty result", err, re.I))


lines = TSV.read_text(encoding="utf-8").splitlines()
head = [l for l in lines if l.startswith("#")]
rows = [l for l in lines if l.strip() and not l.startswith("#")]
res = W / "results.jsonl"
recs = [json.loads(l) for l in res.read_text(encoding="utf-8").splitlines() if l.strip()] if res.exists() else []
latest = {}; errs = collections.Counter()
for r in recs:
    latest[r["title"]] = r
    errs[r["title"]] += r.get("status") == "error"


def settled(t):
    r = latest.get(t)
    if not r or r.get("status") == "not-cached":
        return False
    if r.get("status") == "error":
        return not is_limit(r.get("error", "")) and errs[t] >= 5
    return True


k = 0
for l in rows:
    if not settled(l.split("\t")[0]):
        break
    k += 1
print(f"KEPT {k} OF {len(rows)}")
if k < 10:
    sys.exit(3)
if DRY or k == len(rows):
    sys.exit(0)
bak = ROOT / f"batch{N}" / f"trim-backup-{time.strftime('%Y%m%d-%H%M%S')}"
bak.mkdir(parents=True)
for f in (TSV, CFG, res):
    shutil.copy2(f, bak / f.name)
keep = rows[:k]; kept = {l.split("\t")[0] for l in keep}
first, last = int(float(keep[0].split("\t")[3])), int(float(keep[-1].split("\t")[3]))
mt = [float(l.split("\t")[1]) for l in keep]
cfg = json.loads(CFG.read_text(encoding="utf-8"))
old_range, old_count = cfg["range"], cfg["count"]
cfg.update(count=k, range=f"{first}–{last}", mt_range=f"{min(mt)*100:.1f}%–{max(mt)*100:.1f}%")
cfg["_comment"] = cfg["_comment"] + f" Cut short from {old_count} ({old_range}) to {k}."
head = [h + f" — cut short to {k} (rows {first}–{last})" for h in head]


def put(path, text):
    tmp = path.with_name(path.name + ".tmp"); tmp.write_text(text, encoding="utf-8"); tmp.replace(path)


(bak / "dropped_records.jsonl").write_text(
    "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs if r["title"] not in kept), encoding="utf-8")
put(res, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs if r["title"] in kept))
put(TSV, "\n".join(head + keep) + "\n")
put(CFG, json.dumps(cfg, ensure_ascii=False, indent=2))
print(f"trimmed to rows {first}–{last}; backup in {bak}")
