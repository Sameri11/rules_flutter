#!/usr/bin/env bash
# Records memory use every 5 seconds (measurement only).
while :; do
  awk -v w="$(pgrep -fc -- '--persistent_worker' || true)" '/^MemAvailable/{a=$2} /^SwapTotal/{t=$2} /^SwapFree/{f=$2} END{print a, t-f, w}' /proc/meminfo
  sleep 5
done >> "$RUNNER_TEMP/mem.txt"
