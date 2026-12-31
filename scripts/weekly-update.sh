#!/usr/bin/env bash
# Redraws the graphics and pushes them when something changed.
set -euo pipefail
cd "$(dirname "$0")/.."
git pull --quiet --ff-only
python3 scripts/update_graphics.py
git add assets
if git diff --cached --quiet; then
  echo "Nothing changed."
  exit 0
fi
git commit --quiet -m "Update GitHub graphics"
git push --quiet
