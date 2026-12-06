#!/usr/bin/env bash
# Tell filmmortal.com a render changed stage. The site checks the run and the queue
# file on GitHub itself (nothing here is trusted), then notifies the admins once per stage.
# Never fails the render.
SID="$1"
curl -sS -m 20 -X POST "${FM_STATUS_URL:-https://filmmortal.com/api/videos/status}" \
  -H "Content-Type: application/json" \
  -d "{\"id\": \"${SID}\", \"run_id\": ${GITHUB_RUN_ID:-0}}" || echo "status ping failed (admin page still shows the stage)"
exit 0
