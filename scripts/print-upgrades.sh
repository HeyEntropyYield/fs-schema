#!/usr/bin/env bash
# free: index latest, ranges ignored
# restricted: what uv lock --upgrade would change under the current ranges
set -euo pipefail

mode="${1:?usage: print-upgrades.sh free|restricted}"
cd "$(dirname "$0")/.."

case "$mode" in
  free)
    uv tree --format json --outdated --frozen --color never --no-progress --preview-features json-output \
      | python3 -c 'import json, sys; print("\n".join(sorted(
      f"{v[0]} {v[1]} -> {v[2]}" for v in (
        (n.get("name"), n.get("version"), n.get("latest_version"))
        for n in json.load(sys.stdin)["resolution"].values()
      ) if all(v) )))'
    ;;
  restricted)
    uv lock --upgrade --dry-run --color never --no-progress 2>&1 \
      | { grep '^Update ' || echo '(none)'; }
    ;;
  *)
    echo "usage: print-upgrades.sh free|restricted" >&2
    exit 2
    ;;
esac
