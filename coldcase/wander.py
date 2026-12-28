"""Wandering-line check (D17): does the case's own line, followed from one
time sample to the next, run on into a scan off the star?

The other parts of D1 look where a straight line through the seed scan should
be. The drift of many transmitters changes by itself, from 0.5 to 2 Hz/s and
back within half an hour, and their line leaves that place: the page of q00380
showed S/N 3.1 in an off-star scan that holds the line at S/N 80 (found by
@ivolunu-rgb, hand-ins refute-26 to 29). Here nothing is assumed about the
shape. From the seed scan the line is followed both ways, sample by sample, to
the strongest channel within WINDOW_HZ of where its last few samples head, and
across the 40 s or so between scans in the same way, with a wider window.

An unrelated line can be met too. The same walk is made into each scan from
STARTS random places; the share of them that find a line as good is the chance
of that step, and chances add up along the way. The rule closes when the
smallest chance among the off-star scans reached, times their number, is under
CHANCE_MAX. In a crowded band most random places find a line, so the rule says
nothing there; nor does it for a line too weak to be seen in single samples.

The limits were set on 28 December 2026 after a count over the published
cases, so those cases cannot judge them: tools/d17_rule.py scored them once on
planted signals, the same day. One of three bars failed; a second test, on new
lines that a survey's search finds, passed both of its own (docs/notebook.md).
`apply` closes cases by name, after a person has read the list, and refuses
while IN_USE is False. wander.json also feeds a note on the case pages.

usage: python -m coldcase.wander list            what D17 would close; writes nothing
       python -m coldcase.wander measure         wander.json for every published case
       python -m coldcase.wander apply CASE_ID...
"""

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import dedoppler as dd
from .remote import ROOT

NAME = "wander.json"
IN_USE = True  # since 28 December 2026, after the second test
SAMPLE_SNR = 5.0  # a sample counts when its channel stands this high
NEED = 0.6  # share of a scan's samples that must count
KEEP = 0.25  # least strength in the next scan, times that in the last
WIDTHS = (1, 4, 12)  # channels: a fast line is smeared inside one sample
WINDOW_HZ, WINDOW_MAX_HZ = 100.0, 260.0
MAX_DRIFT = 4.0  # Hz/s
MAX_GAP_S = 500.0
STARTS = 120
CHANCE_MAX = 0.05


def snr_map(cut):
    """S/N of every channel in every time sample, at the best of WIDTHS."""
    flat = dd.flatten(cut["data"]).astype(np.float64)
    out = None
    for w in WIDTHS:
        s = flat
        if w > 1:
            box = np.ones(w) / w
            s = np.array([np.convolve(r, box, "same") for r in flat])
        med = np.median(s, axis=1, keepdims=True)
        mad = 1.4826 * np.median(np.abs(s - med), axis=1, keepdims=True)
        z = (s - med) / np.where(mad > 0, mad, 1.0)
        out = z if out is None else np.maximum(out, z)
    return out


def _slope(points):
    t = np.array([p[0] for p in points])
    f = np.array([p[1] for p in points])
    return float(np.polyfit(t - t[0], f, 1)[0])


def walk(scan, f, v, t, sign):
    """Follow a line through one scan, forward (sign 1) or backward in time,
    from frequency f (Hz) and drift v (Hz/s) at time t (s). Returns the samples
    found, (time, frequency, S/N), and the drift at the end."""
    z, times, first, step = scan
    n = z.shape[1]
    hist, got = [(t, f)], []
    for i in range(len(times))[::sign]:
        dt = times[i] - hist[-1][0]
        half = min(WINDOW_HZ + 1.5 * max(0.0, abs(dt) - 20.0), WINDOW_MAX_HZ)
        k = (hist[-1][1] + v * dt - first) / step
        h = half / abs(step)
        a, b = max(0, int(k - h)), min(n, int(k + h) + 1)
        if b - a < 5:
            break  # left the cutout
        x = np.arange(a, b)
        j = a + int(np.argmax(z[i, a:b] * (1 - 0.5 * np.abs(x - k) / h)))
        if z[i, j] < SAMPLE_SNR:
            continue
        fj = float(first + j * step)
        hist.append((float(times[i]), fj))
        got.append((float(times[i]), fj, float(z[i, j])))
        if len(hist) >= 3:
            v = float(np.clip(_slope(hist[-5:]), -MAX_DRIFT, MAX_DRIFT))
    return got, v


def _median_snr(got):
    return float(np.median([g[2] for g in got]))


def follow(scans, cuts, seed):
    """Follow the seed's line out of its scan both ways. Returns {"scans":
    [one row for each scan it reaches], "path": all samples found, "chance":
    of D17, "closes"} or {"why": ...} when it cannot be followed at all.
    Frequencies in Hz from the seed's, times in s from the seed scan's start."""
    f0, d0 = seed["freq_mhz"], seed["drift"]
    k = next(i for i, s in enumerate(scans) if s["pos"] == seed["seed_pos"])
    data = {}
    for i, cu in enumerate(cuts):
        if "error" in cu:
            continue
        t0 = (cu["tstart"] - cuts[k]["tstart"]) * 86400.0
        times = t0 + (np.arange(cu["data"].shape[0]) + 0.5) * cu["tsamp"]
        data[i] = (snr_map(cu), times, (cu["fch1"] - f0) * 1e6, cu["foff"] * 1e6)
    order = sorted(data, key=lambda i: data[i][1][0])
    own, v_end = walk(data[k], 0.0, d0, 0.0, 1)
    if len(own) < max(5, NEED * len(data[k][1])):
        return {"why": "too weak to follow", "closes": False}
    v_start = _slope(own[:5])
    rng = np.random.default_rng(int(f0 * 1e6) % 2**32)
    rows, path = [], list(own)
    at = order.index(k)
    for sign, idx, (t, f, _), v in (
        (1, order[at + 1 :], own[-1], v_end),
        (-1, order[:at][::-1], own[0], v_start),
    ):
        chance, last = 0.0, _median_snr(own)
        for i in idx:
            z, times, first, step = data[i]

            def line(got):
                return len(got) >= NEED * len(times) and _median_snr(got) >= KEEP * last

            if abs((times[0] if sign > 0 else times[-1]) - t) > MAX_GAP_S:
                break
            got, v2 = walk(data[i], f, v, t, sign)
            if not line(got):
                break
            lo, hi = sorted((first, first + z.shape[1] * step))
            starts = rng.uniform(lo + 300, hi - 300, 4 * STARTS)
            starts = starts[np.abs(starts - f) > 700][:STARTS]
            found = sum(line(walk(data[i], x, v, t, sign)[0]) for x in starts)
            p = max(found, 1) / len(starts) if len(starts) else 1.0
            chance = 1 - (1 - chance) * (1 - p)
            off = np.array([g[1] - d0 * g[0] for g in got])
            rows.append(
                {
                    "pos": scans[i]["pos"],
                    "role": scans[i]["role"],
                    "samples": len(got),
                    "of": len(times),
                    # of the whole scan, from its samples: comparable with a
                    # track's S/N, which adds a scan's samples up
                    "snr": round(_median_snr(got) * np.sqrt(len(got)), 1),
                    "drift": round(_slope(got), 3),
                    "offset_from_prediction_hz": round(float(np.median(off)), 1),
                    "chance": round(chance, 4),
                }
            )
            path += got
            t, f, _ = got[-1]
            v, last = v2, _median_snr(got)
    rows.sort(key=lambda r: r["pos"])
    offs = [r["chance"] for r in rows if r["role"] == "OFF"]
    total = round(min(1.0, min(offs) * len(offs)), 4) if offs else None
    return {
        "scans": rows,
        "path": sorted(path),
        "off_scans_reached": len(offs),
        "chance": total,
        "closes": total is not None and total < CHANCE_MAX,
    }


def closure(rec):
    """Text of rule D17 for a stored record that closes, or None."""
    if not rec or not rec.get("closes"):
        return None
    offs = [r for r in rec["scans"] if r["role"] == "OFF"]
    best = min(offs, key=lambda r: r["chance"])
    n = len(offs)
    return (
        f"D17: followed from one time sample to the next, the line runs on into "
        f"{n} off-star scan{'s' if n > 1 else ''} (scan {best['pos'] + 1} of the six: "
        f"S/N about {best['snr']:.0f}, {best['offset_from_prediction_hz']:+.0f} Hz from the "
        f"straight prediction); chance of an unrelated line {rec['chance']:.3f}"
    )


def measure(bundle):
    """follow() on a stored bundle, from the cache. None when a cutout is no
    longer there or the seed was not recovered."""
    from . import investigate

    if not bundle["seed"].get("recovered"):
        return None
    got = investigate._cached_cuts(bundle["case"], bundle)
    return None if got is None else follow(got[0], got[1], bundle["seed"])


def _work(cid):
    path = ROOT / "cases" / "evidence" / cid / "evidence.json"
    rec = measure(json.loads(path.read_text())) if path.exists() else None
    if rec:
        rec.pop("path", None)
    return cid, rec


def published(only_open=False):
    """{case id: set} of the published cases, with the status the site shows."""
    out = {}
    for name in ("ledger", "second", "third"):
        cases = json.loads((ROOT / "site_data" / f"{name}.json").read_text())["cases"]
        for c in cases:
            if c["status"] != "closed" or not only_open:
                out[c["id"]] = name
    return out


def run(ids, workers=4):
    with ProcessPoolExecutor(workers) as ex:
        return dict(ex.map(_work, sorted(ids), chunksize=8))


def apply(ids, say=print):
    """Close the named open cases that the rule closes now."""
    from . import ledger, runner

    if not IN_USE:
        raise SystemExit("D17 is not in use: its test did not pass every bar")
    tables = published(only_open=True)
    for cid in ids:
        rec = _work(cid)[1] if cid in tables else None
        text = closure(rec)
        if not text:
            say(f"{cid}: not closed by D17 (or not open)")
            continue
        path = ROOT / "cases" / "evidence" / cid / NAME
        path.write_text(json.dumps(rec, indent=1))
        led = ledger.connect()
        if tables[cid] == "ledger":
            ledger.add_verdict(
                led,
                {
                    "case_id": cid,
                    "role": "triage",
                    "agent": "code",
                    "verdict": "rfi_probable",
                    "confidence": 1.0,
                    "rationale": text,
                    "evidence_refs": [text],
                },
            )
            runner.set_status(runner.queue_db(), cid, "closed", "rfi_probable")
            runner.log(f"{cid} closed: rfi_probable (wandering line)")
        else:
            led.execute(
                "update s3_pilot set status='closed', verdict='rfi_probable', why=?, "
                "updated=? where case_id=?",
                (
                    json.dumps([text]),
                    time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()),
                    cid,
                ),
            )
            led.commit()
        say(f"{cid}: closed, {text}")


def main():
    a = sys.argv[1:]
    if a == ["list"]:
        got = run(published(only_open=True))
        for cid, rec in got.items():
            if closure(rec):
                print(f"{cid}: {closure(rec)}")
        able = sum(bool(r and "why" not in r) for r in got.values())
        n = sum(bool(closure(r)) for r in got.values())
        print(f"{n} of {len(got)} open cases; {able} have a line strong enough to follow")
    elif a == ["measure"]:
        n = 0
        for cid, rec in run(published()).items():
            if rec and "why" not in rec:
                path = ROOT / "cases" / "evidence" / cid / NAME
                path.write_text(json.dumps(rec, indent=1))
                n += 1
        print(f"{n} cases measured")
    elif a[:1] == ["apply"] and a[1:]:
        apply(a[1:])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
