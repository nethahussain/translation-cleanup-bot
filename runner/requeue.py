#!/usr/bin/env python3
"""Usage-limit guard for batchrun.py process.

    requeue.py count   <work dir>   -> prints how many articles ended in a
                                       model-unavailable error
    requeue.py requeue <work dir>   -> moves those articles' error records to
                                       requeued_errors.jsonl so batchrun.py's
                                       5-attempt cap starts afresh for them

Only errors that look like the model being unavailable (usage limit, 429,
overload, or the bare `exit 1` a limit produces) are requeued. Timeouts and
fetch-stage errors are left alone so genuinely broken articles don't burn more
tokens.
"""
import json, re, sys
from pathlib import Path

RETRYABLE = {"error", "not-cached"}


def is_limit(err):
    if not err or "timed out" in err:
        return False
    return bool(re.search(r"\(exit 1\):\s*$", err)
                or re.search(r"limit|429|overload|rate.?limit|empty result", err, re.I))


def main():
    mode, work = sys.argv[1], Path(sys.argv[2])
    path = work / "results.jsonl"
    recs = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    latest = {}
    for r in recs:
        latest[r["title"]] = r
    hit = {t for t, r in latest.items()
           if r.get("status") == "error" and is_limit(r.get("error", ""))}
    if mode == "count":
        print(len(hit))
        return
    keep = [r for r in recs if not (r["title"] in hit and r.get("status") in RETRYABLE)]
    moved = [r for r in recs if r["title"] in hit and r.get("status") in RETRYABLE]
    with open(work / "requeued_errors.jsonl", "a", encoding="utf-8") as f:
        for r in moved:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp = path.with_suffix(".jsonl.tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in keep), encoding="utf-8")
    tmp.replace(path)
    print(f"requeued {len(hit)} articles ({len(moved)} error records moved aside)")


if __name__ == "__main__":
    main()
