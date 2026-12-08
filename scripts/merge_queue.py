#!/usr/bin/env python3
"""Git merge driver for queue/*.json (episode cards).

The admin (status, pasted clip links) and the render workflow (progress, checks, results) write the same
card file at nearly the same time. A line-based merge leaves conflict markers and breaks the JSON, which
made a render forget every pasted clip link. This merges field by field instead:
a field changed on one side only takes that side; changed on both sides, the incoming change wins, except
fields the admin owns (status, posted, clip links), where the admin's value wins.

    git config merge.queuejson.driver "python3 scripts/merge_queue.py %O %A %B"
"""
import json
import sys

ADMIN_KEYS = {"status", "posted", "platforms", "file_url", "approved_at", "posted_at"}


def load(p):
    try:
        with open(p) as f:
            return json.load(f)
    except Exception:
        return None


def merge(base, ours, theirs, key=None):
    if ours == theirs:
        return ours
    if ours == base:
        return theirs
    if theirs == base:
        return ours
    if isinstance(ours, dict) and isinstance(theirs, dict):
        b = base if isinstance(base, dict) else {}
        out = {}
        for k in list(ours) + [k for k in theirs if k not in ours]:
            if k in ours and k in theirs:
                out[k] = merge(b.get(k), ours[k], theirs[k], k)
            elif k in ours:
                if k in b and b[k] == ours[k]:
                    continue          # deleted on their side
                out[k] = ours[k]
            else:
                if k in b and b[k] == theirs[k]:
                    continue          # deleted on our side
                out[k] = theirs[k]
        return out
    if isinstance(ours, list) and isinstance(theirs, list) and all(
            isinstance(x, dict) and "save_as" in x for x in ours + theirs):
        b = {x["save_as"]: x for x in (base or []) if isinstance(x, dict) and "save_as" in x}
        t = {x["save_as"]: x for x in theirs}
        out = [merge(b.get(x["save_as"]), x, t[x["save_as"]]) if x["save_as"] in t else x for x in ours]
        out += [x for x in theirs if x["save_as"] not in {y["save_as"] for y in ours}]
        return out
    # both changed the same value
    if key in ADMIN_KEYS:
        return ours if ours not in (None, "") else theirs
    return theirs


def main():
    o, a, b = sys.argv[1:4]
    base, ours, theirs = load(o), load(a), load(b)
    if ours is None or theirs is None:
        sys.exit(1)       # not JSON: let git report a real conflict
    out = merge(base if base is not None else {}, ours, theirs)
    with open(a, "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
