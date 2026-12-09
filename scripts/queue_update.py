#!/usr/bin/env python3
"""
Write a render result back into queue/<id>.json (used by the render workflow).

    python3 scripts/queue_update.py rendered <story.json> <out_dir> <release_tag> <run_url>
    python3 scripts/queue_update.py error    <story.json> <run_url>
    python3 scripts/queue_update.py blocked  <story.json> <out_dir> <run_url>
    python3 scripts/queue_update.py started  <story.json> <run_url>
    python3 scripts/queue_update.py checked  <story.json> <out_dir> <run_url>
    python3 scripts/queue_update.py needclips <story.json> <needed.json> <run_url>

Every mode also records the render's stage in "progress" (started -> checked ->
landed, or blocked / error) with times, so the admin and the status ping always
show where a render really is.

Keeps everything the admin already wrote (status "approved"/"posted", posted
links, platforms). Only refreshes what a render produces.
"""
import datetime
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def stage(q, name, run_url):
    run_id = run_url.rstrip("/").rsplit("/", 1)[-1]
    p = q.get("progress") or {}
    if str(p.get("run_id")) != run_id:
        p = {"run_id": run_id, "run_url": run_url, "history": []}
    p["stage"] = name
    p["at"] = now()
    p["history"] = (p.get("history") or []) + [{"stage": name, "at": p["at"]}]
    q["progress"] = p


def main():
    mode = sys.argv[1]
    story = load(sys.argv[2])
    sid = story["id"]
    qpath = os.path.join(ROOT, "queue", f"{sid}.json")
    q = load(qpath)

    if mode == "started":
        run_url = sys.argv[3]
        q["id"] = sid
        q.setdefault("title", story.get("title", sid))
        if q.get("status") not in ("approved", "posted"):
            q["status"] = "rendering"
        stage(q, "started", run_url)
        save(qpath, q)
        return

    if mode == "needclips":
        # the autopilot wrote the script; these videos must be saved into the repo before rendering
        need_path, run_url = sys.argv[3], sys.argv[4]
        q["id"] = sid
        q.setdefault("title", story.get("title", sid))
        q["title"] = story.get("title", q.get("title", sid))
        q["status"] = "needs_clips"
        q["clips_needed"] = load(need_path) if os.path.exists(need_path) else []
        stage(q, "needs_clips", run_url)
        save(qpath, q)
        return

    if mode == "checked":
        out_dir, run_url = sys.argv[3], sys.argv[4]
        checks = load(os.path.join(out_dir, f"{sid}_checks.json"))
        q["id"] = sid
        q["checks"] = {"pass": True, "errors": [], "warnings": checks.get("warnings", []),
                       "research": checks.get("research"), "at": now(), "run_url": run_url,
                       "length": checks.get("length")}
        stage(q, "checked", run_url)
        save(qpath, q)
        return

    if mode == "blocked":
        # a gate stopped the render: facts, visuals, clip lane or layout. Reasons go to admin.
        out_dir, run_url = sys.argv[3], sys.argv[4]
        checks = load(os.path.join(out_dir, f"{sid}_checks.json"))
        if q.get("status") not in ("posted",):
            q["status"] = "blocked"
        q["id"] = sid
        q["checks"] = {"pass": False, "errors": checks.get("errors", []), "warnings": checks.get("warnings", []),
                       "research": checks.get("research"), "at": now(), "run_url": run_url}
        q["last_render"] = {"ok": False, "blocked": True, "run_url": run_url, "at": now()}
        stage(q, "blocked", run_url)
        save(qpath, q)
        return

    if mode == "error":
        run_url = sys.argv[3]
        if q.get("status") not in ("posted",):
            q["status"] = "error"
        q["id"] = sid
        q["last_render"] = {"ok": False, "run_url": run_url, "at": now()}
        stage(q, "error", run_url)
        save(qpath, q)
        return

    out_dir, tag, run_url = sys.argv[3], sys.argv[4], sys.argv[5]
    meta = load(os.path.join(out_dir, f"{sid}.json"))
    keep_status = q.get("status") in ("approved", "posted")
    for k in ("title", "description", "hashtags", "sources", "file", "aspect", "duration_sec",
              "contains_ai_voice", "pinned_comment", "share_line", "viral_check", "clip_previews", "asset_credits",
              "checks", "found_clips", "clip_log"):
        if k in meta:
            q[k] = meta[k]
    q["id"] = sid
    q.setdefault("platforms", ["youtube_shorts", "facebook_reels", "instagram_reels", "tiktok"])
    if not keep_status:
        q["status"] = "rendered"
    q["video"] = {
        "release_tag": tag,
        "asset": f"{sid}.mp4",
        "clips_asset": f"{sid}_clips.jpg" if meta.get("clip_previews") else "",
        "run_url": run_url,
        "rendered_at": now(),
    }
    q["last_render"] = {"ok": True, "run_url": run_url, "at": now()}
    # keep the clip list and pasted links: they're needed to swap a clip and render again
    stage(q, "landed", run_url)
    save(qpath, q)


if __name__ == "__main__":
    main()
