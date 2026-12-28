"""Could the wandering-line check (coldcase/wander.py, D17) close a case?

Its limits were set on 28 December 2026 after a count over the published
cases, so real cases cannot judge it. Planted signals do, once, with the bars
below written before any of them was looked at:

  still    the test signals of coldcase/controls.py planted toward the star
           only, at S/N STRONG or more. Every closure is wrong. Those whose
           measurement took a stronger real line of the band for the planted
           one are counted apart: a closure there speaks of that line
  wander   new lines planted in all six scans of the same recordings. Their
           shapes are those of the SHAPES real closed cases whose page missed
           the line, turned either way in frequency, with the departures from
           a straight line stretched 1 to STRETCH times. A closure is right
  sky      the same new lines, planted toward the star only: every closure is
           wrong. (Not in the plan of 28 December; added before the run)

The shapes come from lines this walk could follow, so `wander` says how well
it does on lines like those, not on every line that wanders.

If a bar fails, D17 closes nothing. Reads the cache; writes nothing.

First run, 28 December 2026: `still` and `sky` passed, `wander` failed (224 of
400). 130 of its lines were never found by a straight search, so they could not
have been cases, and in one the search took the receiver's spike for the line.

The second test (`again`), planned the same day after seeing the first and
before any of its lines was made. The rule, the shapes, the strengths and the
two shares asked for are the same. New: other random draws (SEED2), DRAWN lines
planted at the places of test signals that the first test did not use; only the
lines a straight search finds are counted; and a line is counted apart when
what the search found is in the untouched recording too (at least half as
strong, within SAME_HZ), since a closure then speaks of that. It needs COUNTED
lines. It is run once; if it fails, D17 is dropped.

usage: python tools/d17_rule.py [again] [PART/PARTS]
       python tools/d17_rule.py [again] sum FILE...      add up the parts
"""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from coldcase import dedoppler as dd  # noqa: E402
from coldcase import investigate, wander  # noqa: E402

STRONG, NEW, STRETCH, TOOK_HZ = 25.0, 400, 2.0, 150.0
WRONG_MAX, SKY_MAX, FOUND_MIN = 2, 0.005, 0.70
SEED2, DRAWN, COUNTED, SAME_HZ = 1717, 700, 300, 20.0
SHAPES = """q00183 q00339 q00379 q00415 q00455 q00551 q00699 s4a193 s4a374 q00380
q00432 q00716 q00728 q00768 s3r263 s3r267 q00413 q00489 q00673 s4a007 s4a087
s4a223 s4a312 s4a336 q00510 q00658 s4a052""".split()
EVID = ROOT / "cases" / "evidence"


def bundle(cid):
    path = EVID / cid / "evidence.json"
    return json.loads(path.read_text()) if path.exists() else None


def still():
    """The planted signals of the first test, as (id, bundle)."""
    for p in sorted((ROOT / "cases" / "controls").glob("*.json")):
        case = json.loads(p.read_text())
        i = case.get("inject")
        if i and i["off_fraction"] == 0 and i["snr"] >= STRONG:
            yield p.stem, case


def took_other(case, b, cuts):
    """Did the measurement take another line for the planted one?"""
    i, seed = case["inject"], b["seed"]
    t0 = min(c["tstart"] for c in cuts if "error" not in c)
    k = next(j for j, s in enumerate(b["scans"]) if s["pos"] == seed["seed_pos"])
    dt = (cuts[k]["tstart"] - t0) * 86400.0
    f = i["f0_mhz"] + (i["drift"] * dt + 0.5 * i.get("curve", 0.0) * dt * dt) * 1e-6
    return abs(f - seed["freq_mhz"]) * 1e6 > TOOK_HZ


def score_still(cid, case):
    b = bundle(cid)
    if b is None or not b["seed"].get("recovered"):
        return {"set": "still", "id": cid, "why": "not recovered"}
    got = investigate._cached_cuts(case, b)
    if got is None:
        return {"set": "still", "id": cid, "why": "not in the cache"}
    r = wander.follow(got[0], got[1], b["seed"])
    return {
        "set": "still",
        "id": cid,
        "other": took_other(case, b, got[1]),
        "why": r.get("why"),
        "closes": r["closes"],
        "text": wander.closure(r),
    }


def shape(cid):
    """(drift, times, departures from the straight line) of a real case."""
    path = np.array([p[:2] for p in wander.measure(bundle(cid))["path"]])
    t, f = path[:, 0], path[:, 1]
    d, f0 = np.polyfit(t, f, 1)
    return float(d), t - t[0], f - (d * t + f0)


def plant(scans, cuts, f_mhz, line, snr, off):
    """Add a line to cutouts in memory; line(t) is its frequency in Hz from
    f_mhz, t seconds after the first scan's start. The same strength and
    smearing as investigate.apply_injection."""
    t0 = min(c["tstart"] for c in cuts if "error" not in c)
    for s, cu in zip(scans, cuts):
        if "error" in cu or (s["role"] == "OFF" and not off):
            continue
        data = cu["data"]
        nt, nf = data.shape
        med = np.median(data)
        power = snr * 1.4826 * np.median(np.abs(data - med)) / np.sqrt(nt)
        t = (cu["tstart"] - t0) * 86400.0 + np.arange(nt + 1) * cu["tsamp"]
        k = (f_mhz + line(t) * 1e-6 - cu["fch1"]) / cu["foff"]
        for i in range(nt):
            ka, kb = sorted((k[i], k[i + 1]))
            lo, hi = int(np.floor(ka)), int(np.floor(kb))
            if lo < 0 or hi >= nf:
                continue
            w = np.diff(np.clip(np.arange(lo, hi + 2), ka, kb))
            w = w / w.sum() if w.sum() > 0 else np.ones(hi - lo + 1) / (hi - lo + 1)
            data[i, lo : hi + 1] += power * w


def find_seed(scans, cuts, f_mhz, line):
    """The planted line as the survey would list it: the strongest straight
    line found near it in an on-star scan."""
    t0 = min(c["tstart"] for c in cuts if "error" not in c)
    best = None
    for s, cu in zip(scans, cuts):
        if "error" in cu or s["role"] != "ON":
            continue
        t = (cu["tstart"] - t0) * 86400.0
        place = f_mhz + float(line(np.array([t]))[0]) * 1e-6
        hits = dd.search(
            cu["data"], cu["foff"] * 1e6, cu["tsamp"], max_drift=4.0, snr_min=10, top=60
        )
        for h in hits:
            f = cu["fch1"] + h["chan"] * cu["foff"]
            if abs(f - place) * 1e6 <= TOOK_HZ and (not best or h["snr"] > best["snr"]):
                best = {
                    "seed_pos": s["pos"],
                    "freq_mhz": f,
                    "drift": h["drift"],
                    "snr": h["snr"],
                }
    return best


def already_there(cuts, scans, seed):
    """Is what the search found in the untouched recording as well?"""
    cu = next(c for s, c in zip(scans, cuts) if s["pos"] == seed["seed_pos"])
    hits = dd.search(
        cu["data"], cu["foff"] * 1e6, cu["tsamp"], max_drift=4.0, snr_min=8, top=200
    )
    return any(
        abs(cu["fch1"] + h["chan"] * cu["foff"] - seed["freq_mhz"]) * 1e6 <= SAME_HZ
        and h["snr"] >= seed["snr"] / 2
        for h in hits
    )


def score_new(n, cid, case, shapes, draw=17):
    """One new line in the recordings of test signal cid, without its own."""
    rng = np.random.default_rng([draw, n])
    d, t, dev = shapes[n % len(shapes)]
    sign, k = rng.choice([-1.0, 1.0]), rng.uniform(1.0, STRETCH)
    snr = float(np.exp(rng.uniform(np.log(STRONG * 1.5), np.log(200.0))))
    b = bundle(cid)
    bare = {x: v for x, v in case.items() if x != "inject"}

    def line(x):
        return sign * (d * x + k * np.interp(x, t, dev))

    out = []
    for name, off in (("wander", True), ("sky", False)):
        got = investigate._cached_cuts(bare, b) if b else None
        if got is None:
            out.append({"set": name, "id": f"{cid}#{n}", "why": "not in the cache"})
            continue
        scans, cuts, _ = got
        for c in cuts:
            if "error" not in c:
                c["data"] = np.array(c["data"], dtype=np.float32)
        plant(scans, cuts, case["inject"]["f0_mhz"], line, snr, off)
        seed = find_seed(scans, cuts, case["inject"]["f0_mhz"], line)
        row = {"set": name, "id": f"{cid}#{n}", "snr": round(snr, 1)}
        if seed is None:
            row["why"] = "no straight piece found"
        else:
            r = wander.follow(scans, cuts, seed)
            row.update(why=r.get("why"), closes=r["closes"], text=wander.closure(r))
            if draw == SEED2:
                clean = investigate._cached_cuts(bare, b)
                row["other"] = already_there(clean[1], clean[0], seed)
        out.append(row)
    return out


def score(part, parts):
    old = list(still())
    rows = [score_still(c, k) for c, k in old[part::parts]]
    shapes = [shape(c) for c in SHAPES]
    hosts = np.random.default_rng(17).choice(len(old), NEW, replace=False)
    for n in range(part, NEW, parts):
        rows += score_new(n, *old[hosts[n]], shapes)
    return rows


def places():
    """Test signals the first test did not use, as places for new lines."""
    used = {c for c, _ in still()}
    for p in sorted((ROOT / "cases" / "controls").glob("*.json")):
        case = json.loads(p.read_text())
        if case.get("inject") and p.stem not in used:
            yield p.stem, case


def score_again(part, parts):
    hosts = list(places())
    pick = np.random.default_rng(SEED2).choice(len(hosts), DRAWN, replace=False)
    shapes = [shape(c) for c in SHAPES]
    rows = []
    for n in range(part, DRAWN, parts):
        rows += score_new(n, *hosts[pick[n]], shapes, draw=SEED2)
    return rows


def report_again(rows):
    ok = []
    for name, bar in (("wander", FOUND_MIN), ("sky", SKY_MAX)):
        made = [r for r in rows if r["set"] == name]
        found = [r for r in made if "closes" in r]
        own = [r for r in found if not r["other"]]
        shut = [r for r in own if r["closes"]]
        ok.append(len(own) >= COUNTED)
        good = len(shut) >= bar * len(own) if name == "wander" else len(shut) <= bar * len(own)
        ok.append(good)
        other = [r for r in found if r["other"]]
        print(
            f"{name}: {len(made)} planted, {len(found)} found by a straight search, "
            f"{len(other)} of them another line ({sum(r['closes'] for r in other)} closed)"
        )
        print(f"  {len(shut)} of {len(own)} closed, {len(shut) / max(len(own), 1):.1%}")
        word = "at least" if name == "wander" else "at most"
        print(f"  bar: {word} {bar:.1%}: {'PASS' if good else 'FAIL'}")
        why = {}
        for r in made:
            if not r.get("closes"):
                w = r.get("why") or "followed, does not close"
                why[w] = why.get(w, 0) + 1
        print(f"  not closed: {why}")
        if name == "sky":
            for r in shut + [r for r in other if r["closes"]]:
                print("  closed:", r["id"], "other line" if r["other"] else "", r["text"])
    print("D17 may close cases" if all(ok) else "D17 closes nothing")


def report(rows):
    def count(name, keep=lambda r: True):
        r = [x for x in rows if x["set"] == name and keep(x)]
        return len(r), [x for x in r if x.get("closes")], [x for x in r if "closes" in x]

    n, wrong, _ = count("still", lambda r: not r.get("other"))
    tried = [r for r in rows if r["set"] == "still" and "closes" in r and not r["other"]]
    walked = sum(1 for r in tried if not r["why"])
    no, other, _ = count("still", lambda r: r.get("other"))
    print(f"still: {n + no} planted; {no} took another line ({len(other)} of them closed)")
    print(f"  {walked} of the other {n} could be followed; {len(wrong)} wrongly closed")
    ok = [len(wrong) <= WRONG_MAX]
    print(f"  bar: at most {WRONG_MAX}: {'PASS' if ok[-1] else 'FAIL'}")
    n, found, _ = count("wander")
    ok.append(len(found) >= FOUND_MIN * n)
    print(f"wander: {len(found)} of {n} closed, {len(found) / n:.0%}")
    print(f"  bar: at least {FOUND_MIN:.0%}: {'PASS' if ok[-1] else 'FAIL'}")
    n, sky, _ = count("sky")
    ok.append(len(sky) <= SKY_MAX * n)
    print(f"sky: {len(sky)} of {n} wrongly closed")
    print(f"  bar: at most {SKY_MAX:.1%}: {'PASS' if ok[-1] else 'FAIL'}")
    for name in ("still", "wander", "sky"):
        why = {}
        for r in rows:
            if r["set"] == name and not r.get("closes"):
                w = r.get("why") or "followed, does not close"
                why[w] = why.get(w, 0) + 1
        print(f"  {name}, not closed: {why}")
    for r in wrong + sky + other:
        print("  closed:", r["set"], r["id"], r["text"])
    print("D17 may close cases" if all(ok) else "D17 closes nothing")


if __name__ == "__main__":
    a = sys.argv[1:]
    again = a[:1] == ["again"]
    a = a[1:] if again else a
    say, run = (report_again, score_again) if again else (report, score)
    if a[:1] == ["sum"]:
        say([r for f in a[1:] for r in json.loads(Path(f).read_text())])
    else:
        part, parts = map(int, (a[0] if a else "0/1").split("/"))
        rows = run(part, parts)
        if parts == 1:
            say(rows)
        else:
            print(json.dumps(rows))
