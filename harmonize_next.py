#!/usr/bin/env python3
"""Generic Task Force / see-also updater for a just-published batch.

    netha_creds.sh venv/bin/python harmonize_next.py --cfg batches/batch15.json \
        --prev "വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/പതിനാലാം ബാച്ച്" [--dry-run]

Reads the live Task Force page and appends after whatever the LAST batch row is,
so no per-batch anchors need editing. Run from the repo dir (imports wiki).
"""
import argparse, json, re, sys
from pathlib import Path
sys.path.insert(0, ".")
import wiki, throttle
BASE = "വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം"; TF = f"{BASE}/ടാസ്ക് ഫോഴ്സ്"
FH = "ഉപയോക്താക്കൾ പരിശോധിക്കേണ്ട വസ്തുതാപ്രശ്നങ്ങൾ"; DOING = "{{" + "doing" + "}}"
ap = argparse.ArgumentParser(); ap.add_argument("--cfg", required=True); ap.add_argument("--prev", required=True)
ap.add_argument("--dry-run", action="store_true"); a = ap.parse_args()
cfg = json.loads(Path(a.cfg).read_text(encoding="utf-8"))
S = json.loads((Path(cfg["work"]) / "summary.json").read_text(encoding="utf-8"))
P, NAME = cfg["page"], cfg["name"]; LOC = NAME.replace("ബാച്ച്", "ബാച്ചിൽ")
def task_force(s):
    if f"[[{P}|" in s: print("  = Task Force already has this batch"); return s, False
    m = re.search(r"\|\| (\d+) ലേഖനങ്ങൾ \(", s); W = int(m.group(1))
    # a revisit batch (e.g. the long articles skipped earlier) re-processes
    # articles already counted in the workload, so the count does not grow
    HI = W if cfg.get("revisit") else W + S["total"]
    RANGE = cfg.get("revisit_label_ml") or f"{W+1}-{HI} ലേഖനങ്ങൾ"
    s = s.replace(m.group(0), f"|| {HI} ലേഖനങ്ങൾ (", 1)
    # workload link list: append after the last batch link before the closing "])"
    i = s.index(f"|| {HI} ലേഖനങ്ങൾ ("); j = s.index("]])", i) + 2
    s = s[:j] + f", [[{P}|{NAME}]]" + s[j:]
    # fact-article counts: insert before the trailing clause
    k = s.index(", പദ്ധതി പുരോഗമിക്കുന്നതിനനുസരിച്ച്")
    s = s[:k] + f", [[{P}|{LOC} {S['fact_articles']}]]" + s[k:]
    # fact-issue list table: append before the table's closing |}
    t = s.index("ബാക്കിയുള്ള വസ്തുതാപ്രശ്നങ്ങൾ"); e = s.index("\n|}", t)
    s = s[:e] + f"\n|-\n| [[{P}#{FH}|{NAME} ({RANGE})]] || {S['fact_issues']} ഇനങ്ങൾ ({S['fact_articles']} ലേഖനങ്ങളിൽ)" + s[e:]
    # batch status table
    t = s.index("ബാച്ചുകളുടെ സ്ഥിതി"); e = s.index("\n|}", t)
    s = s[:e] + f"\n|-\n| [[{P}|{NAME} (AksharaBot)]] || {S['total']} || {S['saved']} || {S['fact_articles']} ലേഖനങ്ങളിൽ || {DOING}" + s[e:]
    print(f"  ~ Task Force: workload {W}->{HI}, fact row ({RANGE}), status row added"); return s, True
def see_also(s):
    if P in s: print("  = prev page already links forward"); return s, False
    anchor = f"* [[{BASE}|പദ്ധതിരേഖ]]"
    if s.count(anchor) != 1: raise SystemExit("ANCHOR PROBLEM: see-also")
    print("  ~ prev page see-also"); return s.replace(anchor, f"* [[{P}|{NAME} ഫലരേഖ]]\n" + anchor), True
throttle.install(wiki.session, min_interval=1.0); print("logged in as", wiki.login())
for title, fn in [(TF, task_force), (a.prev, see_also)]:
    pg = wiki.get_page(title); new, ch = fn(pg["text"])
    if not ch: continue
    if a.dry_run: print(f"  ~ would update {title} ({len(pg['text'])} -> {len(new)} chars)"); continue
    rev = wiki.save(title, new, f"{NAME}ന്റെ വിവരങ്ങൾ ചേർത്തു", base_revid=pg["revid"], base_timestamp=pg["timestamp"])
    print(f"  * updated {title}  rev {rev}")
