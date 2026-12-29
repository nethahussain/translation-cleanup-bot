#!/bin/sh
# Where the translation-cleanup project stands: cursor, running batch, last log lines.
R=$HOME/translation-cleanup-batches/runner
$R/venv/bin/python - "$R/cursor.json" <<'EOF'
import json, sys
c = json.load(open(sys.argv[1], encoding="utf-8"))
h = c.get("history", [])
print(f"next batch {c['next_batch']} at row {c['next_row']}" +
      (f"   IN PROGRESS: batch {c['in_progress']}" if c.get("in_progress") else ""))
for b in h[-3:]:
    print(f"  batch {b['batch']}: rows {b['rows']}, {b['saved']} saved, {b['blocked']} blocked, "
          f"{b['fact_issues']} fact issues")
EOF
P=$(cat $R/run.lock/pid 2>/dev/null)
if kill -0 "$P" 2>/dev/null; then
  N=$(ps -o command= -p "$P" | sed -n 's/.*run_batch.sh \([0-9]*\).*/\1/p')
  echo "RUNNING: batch $N (pid $P)"
  L=$HOME/translation-cleanup-batches/batch$N/run$N.log
  grep "^=== " $L | tail -1; tail -2 $L
else
  echo "no batch running"
fi
if [ -r $HOME/.config/wiki-bots/claude_oauth_token ]; then
  CLAUDE_CODE_OAUTH_TOKEN=$(cat $HOME/.config/wiki-bots/claude_oauth_token) $HOME/.local/bin/claude -p "Reply with just OK" </dev/null 2>/dev/null | grep -q OK \
    && echo "claude CLI: saved token works" || echo "claude CLI: saved token NOT working (run tools/save_claude_token.sh again)"
else
  $HOME/.local/bin/claude auth status 2>/dev/null | grep -q '"loggedIn": true' && echo "claude CLI: logged in" || echo "claude CLI: NOT logged in"
fi
