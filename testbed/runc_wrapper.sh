#!/bin/sh
# Installed in place of k3s's bundled runc (the real binary renamed runc.real) in the testbed VM only.
# That VM refuses negative oom_score_adj, which the CRI sets on pod sandboxes; clamp it to 0, then exec runc.
prev=""
for a in "$@"; do
  if [ "$prev" = "--bundle" ] || [ "$prev" = "-b" ]; then
    [ -f "$a/config.json" ] && sed -i 's/"oomScoreAdj":-[0-9]*/"oomScoreAdj":0/' "$a/config.json"
  fi
  prev="$a"
done
exec "$(dirname "$0")/runc.real" "$@"
