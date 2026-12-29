#!/bin/sh
# Start (or resume) a batch DETACHED from the terminal, so it survives an SSH
# disconnect and keeps the Mac awake while it runs.
#   sh ~/translation-cleanup-batches/runner/start_batch.sh [COUNT]   (default 100)
# Resumes the in_progress batch if cursor.json has one; otherwise prepares a new one.
R=$HOME/translation-cleanup-batches/runner
COUNT=${1:-100}
# Log in with the long-lived token from `claude setup-token` when it is saved
# (tools/save_claude_token.sh), so batches never need the login keychain.
TOKF=$HOME/.config/wiki-bots/claude_oauth_token
[ -r "$TOKF" ] && { CLAUDE_CODE_OAUTH_TOKEN=$(cat "$TOKF"); export CLAUDE_CODE_OAUTH_TOKEN; }
if kill -0 "$(cat $R/run.lock/pid 2>/dev/null)" 2>/dev/null; then
  echo "A batch is already running (pid $(cat $R/run.lock/pid)). Check: sh $R/status.sh"; exit 3
fi
if [ -n "$CLAUDE_CODE_OAUTH_TOKEN" ]; then
  $HOME/.local/bin/claude -p "Reply with just OK" </dev/null 2>/dev/null | grep -q OK || { echo "the saved Claude token did not work (expired or revoked?) — run tools/save_claude_token.sh again"; exit 2; }
elif ! $HOME/.local/bin/claude auth status 2>/dev/null | grep -q '"loggedIn": true'; then
  echo "claude CLI is not logged in (over SSH this is often the locked login keychain)."
  echo "Fix: security unlock-keychain ~/Library/Keychains/login.keychain-db   then re-check: ~/.local/bin/claude auth status"
  echo "If still logged out: ~/.local/bin/claude auth login   (paste the code from the browser)"
  exit 2
fi
N=$($R/venv/bin/python -c "import json;print(json.load(open('$R/cursor.json')).get('in_progress',''))")
if [ -n "$N" ]; then
  echo "Resuming unfinished batch $N"
else
  cd $R/repo || exit 1
  N=$($R/venv/bin/python $R/prepare_batch.py "$COUNT" | tee /dev/stderr | tail -1) || exit 1
  case "$N" in ''|*[!0-9]*) echo "prepare_batch.py failed"; exit 1;; esac
fi
mkdir -p $HOME/translation-cleanup-batches/batch$N
nohup caffeinate -i sh $R/run_batch.sh $N > $HOME/translation-cleanup-batches/batch$N/nohup.out 2>&1 &
echo "Started batch $N in the background (pid $!). Safe to disconnect."
echo "Progress: sh $R/status.sh     Log: ~/translation-cleanup-batches/batch$N/run$N.log"
