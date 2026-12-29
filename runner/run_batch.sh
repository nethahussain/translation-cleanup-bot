#!/bin/sh
# Run one prepared batch end to end (resumable — rerun with the same N after a failure):
#   fetch || process --follow (parallel) -> usage-limit guard -> save
#   -> wikilog -> publish (dry-run, real) -> harmonize -> verify -> advance cursor.json
# Usage: run_batch.sh N      (N from prepare_batch.py)
N=${1:?usage: run_batch.sh N}
R=$HOME/translation-cleanup-batches/runner
PY=$R/venv/bin/python
T=$HOME/translation-cleanup-batches/tools
W=batches/batch$N
LIST=batches/batch$N.tsv
CFG=batches/batch$N.json
D=$HOME/translation-cleanup-batches/batch$N
LOG=$D/run$N.log
cd $R/repo || exit 1
# Log in with the long-lived token from `claude setup-token` when it is saved
# (tools/save_claude_token.sh), so batches never need the login keychain.
TOKF=$HOME/.config/wiki-bots/claude_oauth_token
[ -r "$TOKF" ] && { CLAUDE_CODE_OAUTH_TOKEN=$(cat "$TOKF"); export CLAUDE_CODE_OAUTH_TOKEN; }
[ -f $CFG ] || { echo "no $CFG — run prepare_batch.py first"; exit 1; }
# one batch at a time: a second run while one is going exits with code 3
LOCK=$R/run.lock
if ! mkdir $LOCK 2>/dev/null; then
  if kill -0 "$(cat $LOCK/pid 2>/dev/null)" 2>/dev/null; then echo "ALREADY RUNNING (pid $(cat $LOCK/pid))"; exit 3; fi
  rm -rf $LOCK; mkdir $LOCK || exit 1
fi
echo $$ > $LOCK/pid
trap 'rm -rf $LOCK' EXIT
PREV=$($PY -c "import json;print(json.load(open('$CFG',encoding='utf-8'))['prev_page'])")
mkdir -p $W $D
cp -f $CFG $LIST $HOME/translation-cleanup-batches/
# model for this batch: "model_id" in the batch config (set by prepare_batch.py from
# $BATCH_MODEL); Opus 5.5 unless the operator asked for another model for this batch
MODEL=$($PY -c "import json;print(json.load(open('$CFG',encoding='utf-8')).get('model_id','claude-opus-5-5'))")
export CLI_MODEL=$MODEL PYTHONUNBUFFERED=1

sync_out() { for f in results.jsonl saved.jsonl summary.json requeued_errors.jsonl; do [ -f $W/$f ] && cp -f $W/$f $D/; done; }
( while sleep 300; do sync_out; done ) &
SYNCPID=$!
fail() { echo "=== FAILED at $1 $(date) ===" >> $LOG; sync_out; kill $SYNCPID 2>/dev/null; exit 1; }
stage() { echo "=== $1 $(date) ===" >> $LOG; }
process() { $PY batchrun.py process --work $W --list $LIST --workers 12 --follow >> $LOG 2>&1; }

# NO_MODEL=1: skip fetch, model work and the usage-limit guard — only save and publish
# what is already in results.jsonl (used after a batch is cut short and trimmed)
if [ -z "$NO_MODEL" ]; then
if [ -n "$CLAUDE_CODE_OAUTH_TOKEN" ]; then
  $HOME/.local/bin/claude -p "Reply with just OK" </dev/null 2>/dev/null | grep -q OK || fail "claude-token-not-working"
else
  $HOME/.local/bin/claude auth status 2>/dev/null | grep -q '"loggedIn": true' || fail "claude-cli-not-logged-in"
fi

stage "FETCH + PROCESS ($MODEL, parallel; fetch log: fetch$N.log)"
$T/aksha_creds.sh $PY batchrun.py fetch --work $W --list $LIST > $D/fetch$N.log 2>&1 &
FPID=$!
process &
PPID_=$!
wait $FPID; FST=$?
echo "=== FETCH finished (exit $FST) $(date) ===" >> $LOG
if [ $FST -ne 0 ]; then kill $PPID_ 2>/dev/null; fail fetch; fi
wait $PPID_ || fail process
sync_out

# Usage-limit guard: requeue articles that failed because the model was unavailable,
# once `claude -p` answers again (up to 3 rounds, 8 h max wait each).
for round in 1 2 3; do
  NE=$($PY -I $R/requeue.py count $W)
  [ "$NE" = "0" ] && break
  stage "GUARD round $round: $NE articles hit model-unavailable errors; waiting for the model"
  w=0
  until claude -p --model $MODEL "Reply with just OK" </dev/null >/dev/null 2>&1; do
    w=$((w+1)); [ $w -gt 48 ] && fail "guard-wait"; sleep 600
  done
  echo "  model available again $(date)" >> $LOG
  $PY -I $R/requeue.py requeue $W >> $LOG 2>&1 || fail requeue
  stage "PROCESS retry round $round"
  process || fail process-retry
  sync_out
done

else
  stage "NO_MODEL: skipping fetch, process and guard"
fi

# HOLD in the work dir: stop before saving so the operator can review the proposals.
# Remove the file (after holding back any proposal) and rerun start_batch.sh to save.
if [ -f $W/HOLD ]; then
  stage "HELD before save: review proposals, then remove $W/HOLD and rerun start_batch.sh"
  sync_out; kill $SYNCPID 2>/dev/null; exit 0
fi
stage "SAVE (AksharaBot, bot flag)"
$T/aksha_creds.sh $PY batchrun.py save --work $W --bot-flag >> $LOG 2>&1 || fail save
sync_out

stage "WIKILOG"
$PY wikilog.py --config $CFG >> $LOG 2>&1 || fail wikilog
sync_out
mkdir -p $D/wikitext && cp -f $W/wikitext/* $D/wikitext/ 2>/dev/null

stage "PUBLISH (Netha Hussain)"
$T/netha_creds.sh $PY publish.py --config $CFG --dry-run >> $LOG 2>&1 || fail publish-dry-run
$T/netha_creds.sh $PY publish.py --config $CFG >> $LOG 2>&1 || fail publish

stage "HARMONIZE"
$T/netha_creds.sh $PY harmonize_next.py --cfg $CFG --prev "$PREV" >> $LOG 2>&1 || fail harmonize

stage "VERIFY"
$PY - "$CFG" "$PREV" >> $LOG 2>&1 <<'EOF' || fail verify
import json, sys
sys.path.insert(0, ".")
import wiki, throttle
throttle.install(wiki.session, min_interval=2.0)
cfg = json.load(open(sys.argv[1], encoding="utf-8")); prev = sys.argv[2]
S = json.load(open(cfg["work"] + "/summary.json", encoding="utf-8"))
P = cfg["page"]; rel = "/" + P.split("/", 1)[1]
ok = True
for t in S["pages"]:
    pg = wiki.get_page(t); print(("ok   " if pg else "MISS ") + t); ok &= pg is not None
for t, needle in [(cfg["base"], f"[[{rel}|"),
                  (cfg["base"] + "/ടാസ്ക് ഫോഴ്സ്", f"[[{P}|"),
                  (prev, P)]:
    has = needle in (wiki.get_page(t) or {}).get("text", ""); print(("ok   " if has else "MISS ") + "link on " + t); ok &= has
print("VERIFY", "PASSED" if ok else "FAILED"); sys.exit(0 if ok else 1)
EOF

# advance the cursor only after a verified publish
$PY - "$CFG" "$R/cursor.json" >> $LOG 2>&1 <<'EOF' || fail cursor
import json, sys
cfg = json.load(open(sys.argv[1], encoding="utf-8"))
cur = json.load(open(sys.argv[2], encoding="utf-8"))
n = int(cfg["work"].rsplit("batch", 1)[1])
end = cur["next_row"] - 1 if cfg.get("revisit") else int(cfg["range"].split("–")[1])
S = json.load(open(cfg["work"] + "/summary.json", encoding="utf-8"))
cur.update(next_batch=n + 1, next_row=end + 1, prev_batch=n, prev_page=cfg["page"])
cur.pop("in_progress", None)
cur.setdefault("history", []).append({"batch": n, "rows": cfg["range"], "total": S["total"],
    "saved": S["saved"], "blocked": S["blocked"], "fact_issues": S["fact_issues"],
    "fact_articles": S["fact_articles"]})
json.dump(cur, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(f"cursor advanced: next batch {n+1} at row {end+1}")
EOF

sync_out
kill $SYNCPID 2>/dev/null
echo "=== DONE $(date) ===" >> $LOG
$PY batchrun.py status --work $W >> $LOG 2>&1
tail -25 $LOG
