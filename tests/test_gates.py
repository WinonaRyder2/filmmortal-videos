"""Gate tests: each case breaks one rule and must be blocked.
Run: python3 tests/test_gates.py"""
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import engine  # noqa: E402
import research as rs  # noqa: E402

FIX = os.path.join(HERE, "tests", "fixtures", "900-engine-test.json")
BASE = json.load(open(FIX))
RES = rs.load_research(FIX, BASE)


def static(story, research=RES):
    return engine.static_checks(story, research)


def beat(**kw):
    b = {"visual": "photo", "photo": "still", "say": "Test line."}
    b.update(kw)
    return b


CASES = []


def case(name, expect):
    def deco(fn):
        CASES.append((name, expect, fn))
        return fn
    return deco


@case("disputed fee said out loud", "fee marked disputed")
def _(s):
    s["beats"].append(beat(say="Brava paid three million dollars."))


@case("do-not-say phrase", "do-not-say")
def _(s):
    s["beats"].append(beat(say="Everyone says Brava paid for it."))


@case("do-not-say regex", "do-not-say")
def _(s):
    s["beats"].append(beat(say="Zeta quietly paid more."))


@case("number not in research", "not in the research file")
def _(s):
    s["beats"].append(beat(say="Sales rose eighty percent."))


@case("number in the description", "not in the research file")
def _(s):
    s["description"] += " It made $90M."


@case("unresearched year", "not in the research file")
def _(s):
    s["beats"].append(beat(say="Back in 1987 it all started."))


@case("fee graphic for a disputed fee", "fee graphic for Brava Motors is blocked")
def _(s):
    s["beats"].append(beat(visual="money", figure="brava-fee", backdrop={"photo": "still"}))


@case("fee graphic with no documented fee", "fee graphic for Acme Cola is blocked")
def _(s):
    s["beats"].append(beat(visual="money", figure="acme-fee", backdrop={"photo": "still"}))


@case("money card without a researched figure", "needs \"figure\"")
def _(s):
    s["beats"].append({"visual": "money", "big": "$40M", "say": "Forty million dollars.", "backdrop": {"photo": "still"}})


@case("beat with no real visual", "has no real visual")
def _(s):
    s["beats"].append({"visual": "stamp", "big": ["NO"], "stamp": "NO", "say": "No."})


@case("shot reused", "Each shot is used once")
def _(s):
    s["beats"].append({"visual": "clip", "clip": "session", "start": 5.0, "dur": 5.0})


@case("shot too long", "must be 4-8s")
def _(s):
    s["beats"].append({"visual": "clip", "clip": "song", "start": 18.0, "dur": 10.0})


@case("third-party clip without commentary around it", "commentary around every third-party clip")
def _(s):
    s["clips"]["yt"] = {"src": "clips/900/yt.mp4", "youtube": "https://www.youtube.com/watch?v=abcdefghijk",
                        "search": "test", "credit": "x"}
    s["beats"].append({"visual": "clip", "clip": "yt", "start": 0, "dur": 5})


@case("number from the could-not-verify list", "could-not-verify list")
def _(s):
    s["beats"][2]["say"] = "Zeta moved 10,000 watches."


@case("research file without a could-not-verify list", "could_not_verify")
def _(s):
    s["_research_drop"] = "could_not_verify"


@case("no brand handle for the hashtag line", "no brand handle")
def _(s):
    s.pop("brand_handle")
    s["hashtags"] = ["#fyp"]


@case("clip with nothing to find it with", "nothing to find it with")
def _(s):
    s["clips"]["lost"] = {"src": "clips/900/lost.mp4", "credit": "x", "official": True}
    s["beats"].insert(2, {"visual": "clip", "clip": "lost", "start": 0, "dur": 5})


@case("photo without credit", "no credit line")
def _(s):
    s["photos"]["still"].pop("credit")


@case("missing research file", "no research file")
def _(s):
    s["_no_research"] = True


@case("unknown figure tag", "has tag")
def _(s):
    s["_bad_tag"] = True


def run():
    failed = 0
    for name, expect, fn in CASES:
        s = copy.deepcopy(BASE)
        fn(s)
        r = copy.deepcopy(RES)
        if s.pop("_no_research", False):
            r = None
        drop = s.pop("_research_drop", None)
        if drop:
            r.pop(drop, None)
        if s.pop("_bad_tag", False):
            r["figures"][0]["tag"] = "FEE"
        errors, _ = static(s, r)
        ok = any(expect.lower() in e.lower() for e in errors)
        failed += not ok
        print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"\n     got: {errors}"))
    # a disputed fee may be said only with a hedge ("reportedly")
    s = copy.deepcopy(BASE)
    s["beats"].append(beat(say="Brava reportedly paid three million dollars."))
    errs, _ = static(s)
    ok = not any("fee marked disputed" in e for e in errs)
    failed += not ok
    print(("PASS " if ok else "FAIL ") + "disputed fee with 'reportedly' is allowed" + ("" if ok else f"\n     got: {errs}"))
    errors, warnings = static(copy.deepcopy(BASE))
    clean = not errors
    failed += not clean
    print(("PASS " if clean else "FAIL ") + "clean fixture passes" + ("" if clean else f"\n     got: {errors}"))
    print(f"\n{len(CASES) + 2 - failed}/{len(CASES) + 2} passed")
    return failed


if __name__ == "__main__":
    sys.exit(1 if run() else 0)
