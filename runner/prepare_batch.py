#!/usr/bin/env python3
"""Build the next batch's .tsv/.json from cursor.json.

    venv/bin/python prepare_batch.py [COUNT]     (run from runner/repo)

Prints the batch number on the last line. Refuses if cursor.json says a batch
is already in progress, or if that batch's results page already exists on-wiki.
"""
import json, os, sys
from datetime import date
from pathlib import Path
import openpyxl

RUNNER = Path(__file__).resolve().parent
CURSOR = RUNNER / "cursor.json"
ORD = {19: "പത്തൊമ്പതാം", 20: "ഇരുപതാം", 21: "ഇരുപത്തിയൊന്നാം", 22: "ഇരുപത്തിരണ്ടാം",
       23: "ഇരുപത്തിമൂന്നാം", 24: "ഇരുപത്തിനാലാം", 25: "ഇരുപത്തിയഞ്ചാം", 26: "ഇരുപത്തിയാറാം",
       27: "ഇരുപത്തിയേഴാം", 28: "ഇരുപത്തിയെട്ടാം", 29: "ഇരുപത്തിയൊമ്പതാം", 30: "മുപ്പതാം",
       31: "മുപ്പത്തിയൊന്നാം", 32: "മുപ്പത്തിരണ്ടാം", 33: "മുപ്പത്തിമൂന്നാം", 34: "മുപ്പത്തിനാലാം",
       35: "മുപ്പത്തിയഞ്ചാം", 36: "മുപ്പത്തിയാറാം", 37: "മുപ്പത്തിയേഴാം", 38: "മുപ്പത്തിയെട്ടാം",
       39: "മുപ്പത്തിയൊമ്പതാം", 40: "നാൽപ്പതാം", 41: "നാൽപ്പത്തിയൊന്നാം", 42: "നാൽപ്പത്തിരണ്ടാം",
       43: "നാൽപ്പത്തിമൂന്നാം", 44: "നാൽപ്പത്തിനാലാം", 45: "നാൽപ്പത്തിയഞ്ചാം", 46: "നാൽപ്പത്തിയാറാം",
       47: "നാൽപ്പത്തിയേഴാം", 48: "നാൽപ്പത്തിയെട്ടാം", 49: "നാൽപ്പത്തിയൊമ്പതാം", 50: "അമ്പതാം",
       51: "അമ്പത്തിയൊന്നാം", 52: "അമ്പത്തിരണ്ടാം", 53: "അമ്പത്തിമൂന്നാം", 54: "അമ്പത്തിനാലാം",
       55: "അമ്പത്തിയഞ്ചാം", 56: "അമ്പത്തിയാറാം", 57: "അമ്പത്തിയേഴാം", 58: "അമ്പത്തിയെട്ടാം",
       59: "അമ്പത്തിയൊമ്പതാം", 60: "അറുപതാം"}
# Batches past 60 (phase 2, whole wiki): build the ordinal instead of listing it.
_U = ["", "ഒന്ന്", "രണ്ട്", "മൂന്ന്", "നാല്", "അഞ്ച്", "ആറ്", "ഏഴ്", "എട്ട്", "ഒമ്പത്"]
_UO = ["", "ഒന്നാം", "രണ്ടാം", "മൂന്നാം", "നാലാം", "അഞ്ചാം", "ആറാം", "ഏഴാം", "എട്ടാം", "ഒമ്പതാം"]
_TEENO = ["പത്താം", "പതിനൊന്നാം", "പന്ത്രണ്ടാം", "പതിമൂന്നാം", "പതിനാലാം", "പതിനഞ്ചാം",
          "പതിനാറാം", "പതിനേഴാം", "പതിനെട്ടാം", "പത്തൊമ്പതാം"]
_TO = {2: "ഇരുപതാം", 3: "മുപ്പതാം", 4: "നാൽപ്പതാം", 5: "അമ്പതാം", 6: "അറുപതാം",
       7: "എഴുപതാം", 8: "എൺപതാം", 9: "തൊണ്ണൂറാം"}
_TP = {2: "ഇരുപത്തി", 3: "മുപ്പത്തി", 4: "നാൽപ്പത്തി", 5: "അമ്പത്തി", 6: "അറുപത്തി",
       7: "എഴുപത്തി", 8: "എൺപത്തി", 9: "തൊണ്ണൂറ്റി"}
_HO = {1: "നൂറാം", 2: "ഇരുനൂറാം", 3: "മുന്നൂറാം", 4: "നാനൂറാം", 5: "അഞ്ഞൂറാം",
       6: "അറുനൂറാം", 7: "എഴുനൂറാം", 8: "എണ്ണൂറാം", 9: "തൊള്ളായിരാം"}
_HP = {1: "നൂറ്റി", 2: "ഇരുനൂറ്റി", 3: "മുന്നൂറ്റി", 4: "നാനൂറ്റി", 5: "അഞ്ഞൂറ്റി",
       6: "അറുനൂറ്റി", 7: "എഴുനൂറ്റി", 8: "എണ്ണൂറ്റി", 9: "തൊള്ളായിരത്തി"}
_GLIDE = {"ഒ": "യൊ", "അ": "യ", "ആ": "യാ", "ഏ": "യേ", "എ": "യെ", "ഇ": "യി"}


def _join(prefix, rest):
    """prefix ends in ി: a vowel-initial word takes a യ glide, പ/ത double."""
    if rest[0] in _GLIDE:
        return prefix + _GLIDE[rest[0]] + rest[1:]
    if rest[0] in "പത":
        return prefix + rest[0] + "്" + rest
    return prefix + rest


def _below100(n):
    if n < 10:
        return _UO[n]
    if n < 20:
        return _TEENO[n - 10]
    t, u = divmod(n, 10)
    return _TO[t] if u == 0 else _join(_TP[t], _UO[u])


def ordinal(n):
    if n in ORD:
        return ORD[n]
    if not 1 <= n <= 999:
        raise ValueError(n)
    h, r = divmod(n, 100)
    if h == 0:
        return _below100(r)
    return _HO[h] if r == 0 else _join(_HP[h], _below100(r))


CX_LAST_ROW = 12136          # rows after this come from data/allarticles.tsv (whole wiki)
RECENT_DAYS = 7              # skip articles edited this recently; they go to the deferred list

MODEL_LABELS = {"claude-opus-5-5": "Opus 5.5", "claude-fable-5-2": "Fable 5.2"}
MONTHS_ML = ["ജനുവരി", "ഫെബ്രുവരി", "മാർച്ച്", "ഏപ്രിൽ", "മേയ്", "ജൂൺ", "ജൂലൈ",
             "ഓഗസ്റ്റ്", "സെപ്റ്റംബർ", "ഒക്ടോബർ", "നവംബർ", "ഡിസംബർ"]


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 100
    cur = json.loads(CURSOR.read_text(encoding="utf-8"))
    if cur.get("in_progress"):
        sys.exit(f"batch {cur['in_progress']} is still marked in progress — finish or clear it first")
    n, start = cur["next_batch"], cur["next_row"]
    end = start + count - 1
    # Opus 5.5 unless the operator asks for another model for this one batch:
    #   BATCH_MODEL=claude-fable-5-2 sh start_batch.sh 200
    model_id = os.environ.get("BATCH_MODEL") or "claude-opus-5-5"
    if model_id not in MODEL_LABELS:
        sys.exit(f"unknown BATCH_MODEL {model_id!r}; known: {sorted(MODEL_LABELS)}")
    label = MODEL_LABELS[model_id]
    name = f"{ordinal(n)} ബാച്ച്"
    page = f"വിക്കിപീഡിയ:പരിഭാഷ ശുദ്ധീകരണം/{name}"

    sys.path.insert(0, ".")
    import wiki
    if wiki.get_page(page) is not None:
        sys.exit(f"{page} already exists on-wiki — cursor.json is out of date")

    if start <= CX_LAST_ROW:
        rows = list(openpyxl.load_workbook("data/cx_full_list.xlsx", read_only=True)
                    .worksheets[0].iter_rows(values_only=True))
        sel = [r for r in rows[1:] if isinstance(r[0], (int, float)) and start <= r[0] <= end]
        whole = False
    else:
        # whole-wiki worklist: row, title, views60, bytes (most read first)
        sel = []
        for line in open("data/allarticles.tsv", encoding="utf-8"):
            if line.startswith("#"):
                continue
            row, title, views, size = line.rstrip("\n").split("\t")
            if start <= int(row) <= end:
                sel.append((int(row), title, int(views), int(size)))
        whole = True
    if not sel:
        sys.exit(f"no worklist rows from {start}")
    end = int(sel[-1][0])
    assert [r[0] for r in sel] == list(range(start, end + 1)), "rows not contiguous"
    skipped = []
    carried = []
    if whole:
        # articles deferred by earlier batches come back once nobody has edited them for RECENT_DAYS
        dpath = Path("data/allarticles_deferred.tsv")
        drows = set()
        if dpath.exists():
            for line in dpath.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    drows.add(int(line.split("\t")[0]))
        if drows:
            for line in open("data/allarticles.tsv", encoding="utf-8"):
                if line.startswith("#"):
                    continue
                row, title, views, size = line.rstrip("\n").split("\t")
                if int(row) in drows and not start <= int(row) <= end:
                    carried.append((int(row), title, int(views), int(size)))
        sel = sel + carried
        # leave articles alone that someone edited in the last RECENT_DAYS days
        from datetime import datetime, timedelta, timezone
        cutoff = datetime.now(timezone.utc) - timedelta(days=RECENT_DAYS)
        last = {}
        for i in range(0, len(sel), 50):
            r = wiki._get({"action": "query", "prop": "revisions", "rvprop": "timestamp",
                           "titles": "|".join(x[1] for x in sel[i:i + 50])})
            for p in r["query"]["pages"]:
                if p.get("revisions"):
                    last[p["title"]] = p["revisions"][0]["timestamp"]
        recent = [x for x in sel if x[1] in last and
                  datetime.fromisoformat(last[x[1]].replace("Z", "+00:00")) > cutoff]
        # rewrite the deferred list: whatever is still recently edited, old or new
        with open("data/allarticles_deferred.tsv", "w", encoding="utf-8") as f:
            for x in recent:
                f.write(f"{x[0]}\t{x[1]}\t{last[x[1]]}\tbatch {n}\n")
        skipped = [x for x in recent if x not in carried]
        carried = [x for x in carried if x not in recent]
        sel = [x for x in sel if x not in recent]
    count = len(sel)
    with open(f"batches/batch{n}.tsv", "w", encoding="utf-8") as f:
        kind = "articles, most read first" if whole else "CX articles"
        f.write(f"# Batch {n} — {count} {kind} (rows {start}–{end}), AksharaBot, {label}\n")
        for r in sel:
            f.write(f"{r[1]}\t{r[3] if not whole else r[2]}\t\t{r[0]}\n")
    cfg = json.loads(Path(f"batches/batch{cur['prev_batch']}.json").read_text(encoding="utf-8"))
    for k in ("revisit", "revisit_label_ml", "intro_ml", "runner_note_ml"):
        cfg.pop(k, None)
    cfg.update({
        "_comment": f"Batch {n} — rows {start}-{end} ({count}), {label}. "
                    f"Articles by AksharaBot (bot flag); results pages by Netha Hussain; subpage list only.",
        "name": name, "page": page, "work": f"batches/batch{n}", "count": count,
        "range": f"{start}–{end}", "model": f"Claude {label}", "model_id": model_id,
        "prev_page": cur["prev_page"],
        "date_ml": f"{date.today().year} {MONTHS_ML[date.today().month - 1]}"})
    if whole:
        cfg["mt_range"] = ""
        cfg["intro_ml"] = (
            "ഉള്ളടക്കപരിഭാഷാ ലേഖനങ്ങൾ പൂർത്തിയായ ശേഷം, മലയാളം വിക്കിപീഡിയയിലെ മറ്റു ലേഖനങ്ങളിലേക്കും "
            "പ്രവർത്തനം വ്യാപിപ്പിക്കാനുള്ള [[Special:Diff/4716743|അനുമതി]] പ്രകാരമുള്ള ബാച്ചാണിത്. "
            "മുൻ ബാച്ചുകളിൽ ഉൾപ്പെടാത്ത ലേഖനങ്ങളെ കഴിഞ്ഞ 60 ദിവസത്തെ വായനക്കാരുടെ എണ്ണമനുസരിച്ച് "
            "ക്രമീകരിച്ച പട്ടികയിൽ നിന്ന് ഏറ്റവും കൂടുതൽ വായിക്കപ്പെടുന്ന അടുത്ത {count} ലേഖനങ്ങളാണ് "
            f"ഇത്തവണ എടുത്തത് (പട്ടികയിലെ ക്രമസംഖ്യ {start}–{end}). "
            + (f"കഴിഞ്ഞ {RECENT_DAYS} ദിവസത്തിനിടെ ഉപയോക്താക്കൾ തിരുത്തിയ {len(skipped)} ലേഖനങ്ങൾ "
               "തൽക്കാലം ഒഴിവാക്കി. " if skipped else "")
            + (f"മുൻ ബാച്ചുകളിൽ ഇതേ കാരണത്താൽ മാറ്റിവെച്ച {len(carried)} ലേഖനങ്ങളും ഇത്തവണ ഉൾപ്പെടുത്തി. "
               if carried else ""))
    else:
        mt = [r[3] for r in sel]
        cfg["mt_range"] = f"{min(mt)*100:.1f}%–{max(mt)*100:.1f}%"
    Path(f"batches/batch{n}.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    if whole:
        # most-read, editor-written articles: careful prompts (see prompts.enable_careful)
        Path(f"batches/batch{n}").mkdir(parents=True, exist_ok=True)
        Path(f"batches/batch{n}/CAREFUL").touch()
    cur["in_progress"] = n
    CURSOR.write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{name}: rows {start}–{end} ({count} articles"
          + (f", {len(skipped)} recently edited deferred" if skipped else "")
          + (f", {len(carried)} earlier deferrals included" if carried else "") + ")")
    print(n)


if __name__ == "__main__":
    main()
