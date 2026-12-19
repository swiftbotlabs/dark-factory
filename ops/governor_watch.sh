#!/bin/bash
# governor_watch.sh: keeps the NIM governor (8895 inside band-desk) alive. Built 2026-12-19 after R3 died at 06:15Z:
# the governors vanished (likely OOM during a VM memory crunch) and nothing restarted them, so every seat failed with
# ECONNREFUSED and the band stopped. Every 60 s: if nothing listens on 8895 in the sandbox, log it and run proxy.sh (NIM=1).
# Read-only otherwise. One line per state change in logs/governor-watch.txt.
LOG=/data/project/dark-factory/logs/governor-watch.txt; last=""
while true; do
  if podman exec band-desk sh -c 'ss -ltn | grep -q "127.0.0.1:8895 "' 2>/dev/null; then st=up; else st=down; fi
  if [ "$st" = down ]; then
    echo "$(date -u +%FT%TZ) governor 8895 DOWN -> restarting proxy.sh" >> $LOG
    podman exec --user band -e SENTRY_ENV=${SENTRY_ENV:-factory-r3} -e NIM=1 band-desk bash /home/band/ops/proxy.sh >> $LOG 2>&1
    sleep 5
    podman exec band-desk sh -c 'ss -ltn | grep -q "127.0.0.1:8895 "' 2>/dev/null && echo "$(date -u +%FT%TZ) governor 8895 back UP" >> $LOG || echo "$(date -u +%FT%TZ) governor restart FAILED" >> $LOG
  elif [ "$last" != up ]; then echo "$(date -u +%FT%TZ) governor 8895 up" >> $LOG; fi
  last=$st; sleep 60
done
