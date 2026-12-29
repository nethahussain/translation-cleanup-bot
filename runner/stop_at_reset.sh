#!/bin/sh
# One batch, no model work after a deadline (the weekly reset).
#   nohup sh stop_at_reset.sh N 'YYYY-MM-DD HH:MM:SS' &
# Stops the batch as soon as it hits the usage limit (GUARD stage) or at the
# deadline, whichever comes first — unless model work is already over. Then it
# trims the batch to what the model finished and saves/publishes that with
# NO_MODEL=1 (no model tokens).
N=${1:?batch}; WHEN=${2:?deadline}
R=$HOME/translation-cleanup-batches/runner
D=$HOME/translation-cleanup-batches/batch$N
LOG=$D/run$N.log; WL=$D/stop_at_reset.log
DL=$(date -j -f '%Y-%m-%d %H:%M:%S' "$WHEN" +%s) || exit 1
say() { echo "$(date '+%H:%M:%S') $*" >> $WL; }
tree() { for c in $(pgrep -P $1); do tree $c; done; echo $1; }
say "watching batch $N; model work must stop by $WHEN"
while :; do
  if grep -q '^=== DONE' $LOG; then say "batch finished by itself"; exit 0; fi
  if grep -q '^=== SAVE' $LOG; then say "model work is over; the rest uses no model"; exit 0; fi
  if grep -q '^=== FAILED' $LOG; then reason=failed; break; fi
  if grep -q '^=== GUARD' $LOG; then reason="usage limit reached"; break; fi
  if [ "$(date +%s)" -ge "$DL" ]; then reason="deadline"; break; fi
  sleep 15
done
say "stopping model work: $reason"
pid=$(cat $R/run.lock/pid 2>/dev/null)
if [ -n "$pid" ] && kill -0 $pid 2>/dev/null; then
  pids=$(tree $pid); kill $pids 2>/dev/null; sleep 5; kill -9 $pids 2>/dev/null
fi
pkill -f "batchrun.py (process|fetch) --work batches/batch$N" 2>/dev/null
sleep 3
pkill -9 -f "batchrun.py (process|fetch) --work batches/batch$N" 2>/dev/null
rm -rf $R/run.lock
echo "=== STOPPED ($reason) $(date) ===" >> $LOG
say "stopped; left running: $(pgrep -f "batches/batch$N" | wc -l | tr -d ' ') processes"
[ "$reason" = failed ] && { say "chain had failed by itself — leaving it for a person"; exit 1; }
out=$($R/venv/bin/python $R/trim_to_settled.py $N 2>&1); rc=$?
say "trim: $out"
[ $rc -ne 0 ] && { say "not publishing (trim exit $rc) — batch stays in progress"; exit 1; }
say "saving and publishing without the model"
NO_MODEL=1 sh $R/run_batch.sh $N >> $D/nohup.out 2>&1
say "run_batch exit $?: $(grep -E '^=== (DONE|FAILED)|VERIFY (PASSED|FAILED)' $LOG | tail -2 | tr '\n' ' ')"
