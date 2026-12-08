#!/usr/bin/env bash
# Verify, build and publish a day's content. Usage: scripts/publish.sh [YYYY-MM-DD]
set -euo pipefail
cd "$(dirname "$0")/.."
DATE="${1:-$(date +%F)}"

python3 scripts/verify.py "$DATE"
python3 scripts/build.py

git add -A
if git diff --cached --quiet; then
  echo "Nothing to commit."
else
  git commit -m "Daily lab: $DATE"
fi
git push
echo "Published $DATE"
