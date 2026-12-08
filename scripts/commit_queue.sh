#!/usr/bin/env bash
# Commit queue/ changes from the render workflow, rebasing over anything the
# admin wrote meanwhile (e.g. "approve" or "mark posted").
set -euo pipefail
MSG="$1"
shift || true
git config user.name "filmmortal-render"
git config user.email "render@filmmortal.com"
# merge episode cards field by field (see scripts/merge_queue.py), never with conflict markers
git config merge.queuejson.name "episode card JSON merge"
git config merge.queuejson.driver "python3 scripts/merge_queue.py %O %A %B"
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
  # never leave a half-finished rebase behind: later steps read these files
  git rebase --abort 2>/dev/null || true
  sleep $((i * 3))
done
echo "could not push the queue update" >&2
exit 1
