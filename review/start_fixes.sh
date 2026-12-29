#!/bin/sh
# Start (or resume) preparing one-click corrections, detached, keeping the Mac awake.
#   sh ~/translation-cleanup-batches/review/start_fixes.sh [gen_fixes.py options]
# Prepares suggestions only; nothing is saved to any article.
H=$HOME/translation-cleanup-batches
TOKF=$HOME/.config/wiki-bots/claude_oauth_token
[ -r "$TOKF" ] && { CLAUDE_CODE_OAUTH_TOKEN=$(cat "$TOKF"); export CLAUDE_CODE_OAUTH_TOKEN; }
PATH=$HOME/.local/bin:/opt/homebrew/bin:$PATH; export PATH
export CLI_MODEL=claude-opus-5-5 ENGINE=cli PYTHONUNBUFFERED=1
if pgrep -f "review/gen_fixes.py" >/dev/null; then echo "corrections are already being prepared (pid $(pgrep -f review/gen_fixes.py | head -1))"; exit 3; fi
cd $H/runner/repo || exit 1
nohup caffeinate -i ../../tools/aksha_creds.sh ../venv/bin/python ../../review/gen_fixes.py "$@" >> $H/review/fixes.log 2>&1 &
echo "Started (pid $!). Log: ~/translation-cleanup-batches/review/fixes.log"
