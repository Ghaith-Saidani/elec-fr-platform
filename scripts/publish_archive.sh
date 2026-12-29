#!/usr/bin/env bash
# Commit the archive (source data and dashboard files) and push it to the `data` branch.
# Only pushes when PUBLISH_ARCHIVE=true, so that a local run cannot change GitHub.
set -euo pipefail

if [[ "${PUBLISH_ARCHIVE:-false}" != "true" ]]; then
    echo "PUBLISH_ARCHIVE is not true: nothing pushed"
    exit 0
fi

cd data
git add --all
if git diff --cached --quiet; then
    echo "Archive unchanged"
else
    git commit --quiet --message "data: daily update $(date -u +%Y-%m-%d)"
fi
# Outside the test above, so that a retry also pushes a commit left by a failed push.
git push origin HEAD:data
