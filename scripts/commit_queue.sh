#!/usr/bin/env bash
# Commit queue/ changes from the render workflow, rebasing over anything the
# admin wrote meanwhile (e.g. "approve" or "mark posted").
set -euo pipefail
MSG="$1"
shift || true
git config user.name "filmmortal-render"
git config user.email "render@filmmortal.com"
git add queue/
# optional extra paths to commit (the autopilot's story, research, photos, log)
for extra in "$@"; do if [ -e "$extra" ]; then git add "$extra"; fi; done
# the per-episode clip logs (source, in/out, sound confirmed); never the clip files themselves
for f in clips/*/clip-log.json clips/*/moments.json; do if [ -f "$f" ]; then git add "$f"; fi; done
if git diff --cached --quiet; then
  echo "queue unchanged"
  exit 0
fi
git commit -m "$MSG"
for i in 1 2 3 4; do
  if git pull --rebase origin "${GITHUB_REF_NAME:-main}" && git push origin "HEAD:${GITHUB_REF_NAME:-main}"; then
    exit 0
  fi
  sleep $((i * 3))
done
echo "could not push the queue update" >&2
exit 1
