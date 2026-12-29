#!/bin/sh
# One-off for 2026-11-14: spend the leftover weekly quota before the 13:00 reset.
# Sizes the batch so model work (~3.5 articles/min) should end by 12:40, max 400.
# A watchdog stops any model work still running at 12:57.
R=$HOME/translation-cleanup-batches/runner
now=$(date +%H:%M); h=$(date +%H | sed 's/^0//'); m=$(date +%M | sed 's/^0//')
left=$(( 12*60+40 - (h*60 + m) ))
n=$(( left * 7 / 2 / 50 * 50 )); [ $n -gt 400 ] && n=400
if [ $n -lt 50 ]; then echo "Too close to 13:00 for another batch ($left min left)."; exit 1; fi
echo "Starting a batch of $n articles at $now ($left min of model time before 12:40)"
{ $HOME/.local/bin/claude auth status | grep -q '"loggedIn": true' || security unlock-keychain $HOME/Library/Keychains/login.keychain-db; } \
  && sh $R/start_batch.sh $n
