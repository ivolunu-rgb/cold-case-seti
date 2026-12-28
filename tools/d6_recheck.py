"""Read only. D6's families, measured again: every line followed sample by
sample (coldcase/wander.py), then compared at the same instants."""

import json, sys
from itertools import combinations
from pathlib import Path
import numpy as np

sys.path.insert(0, ".")
from coldcase import companions, harmonics, investigate, remote, wander

st = json.load(open("cases/harmonics.json"))
out = []


def line(x):
    cid = x["id"].split()[0]
    b = json.loads(Path(f"cases/evidence/{cid}/evidence.json").read_text())
    if "companion" in x["id"]:
        scans, cuts = [], []
        for s in b["scans"]:
            if remote._cache_path(
                s["url"], x["freq_mhz"], companions.HALF_KHZ
            ).exists():
                scans.append({k: s.get(k) for k in ("pos", "role", "source", "url")})
                cuts.append(
                    dict(
                        remote.read_cutout(s["url"], x["freq_mhz"], companions.HALF_KHZ)
                    )
                )
        b["seed"] = dict(b["seed"], freq_mhz=x["freq_mhz"], drift=x["drift"])
        if b["seed"]["seed_pos"] not in [s["pos"] for s in scans]:
            return None
    else:
        got = investigate._cached_cuts(b["case"], b)
        if got is None:
            return None
        scans, cuts = got[:2]
    r = wander.follow(scans, cuts, b["seed"])
    if "path" not in r:
        return None
    k = next(i for i, s in enumerate(scans) if s["pos"] == b["seed"]["seed_pos"])
    t0 = cuts[k]["tstart"]
    starts = [(c["tstart"], s["pos"]) for c, s in zip(cuts, scans) if "error" not in c]
    res = {}
    for t, f, z in r["path"]:
        m = t0 + t / 86400.0
        pos = max((x for x in starts if x[0] <= m + 1e-9), default=(0, None))[1]
        res[round(m * 86400)] = (b["seed"]["freq_mhz"] + f * 1e-6, pos)
    return res


cache = {}
for fam in st["families"]:
    ids = [(x["id"], x["n"]) for x in fam["lines"]]
    for x in fam["lines"]:
        if x["id"] not in cache:
            cache[x["id"]] = line(x)
    print(
        fam["target"],
        "scan",
        fam["pos"] + 1,
        "printed",
        fam["ppm"],
        "spread",
        fam["spread_ppm"],
    )
    for (a, na), (b, nb) in combinations(ids, 2):
        A, B = cache[a], cache[b]
        if not A or not B:
            print("  ", a, b, "not followable")
            continue
        rows = []
        for t in A:
            u = min(B, key=lambda x: abs(x - t))
            if abs(u - t) <= 2 and A[t][1] == B[u][1]:
                rows.append(
                    (
                        A[t][1],
                        (A[t][0] / (na * 24) - 1) * 1e6,
                        (B[u][0] / (nb * 24) - 1) * 1e6,
                    )
                )
        if not rows:
            print("  ", a, b, "no common samples")
            continue
        rows = np.array(rows, float)
        d = rows[:, 1] - rows[:, 2]
        same = rows[:, 0] == fam["pos"]
        slope = (
            np.polyfit(rows[:, 1], rows[:, 2], 1)[0]
            if np.ptp(rows[:, 1]) > 0.05
            else None
        )
        fa, fb = [
            next(x["freq_mhz"] for x in fam["lines"] if x["id"] == c) for c in (a, b)
        ]
        ch = harmonics.pair_chance(fa, fb) * fam["pairs_compared"]
        rec = dict(
            pair=[a, b],
            n=[na, nb],
            scan=fam["pos"] + 1,
            samples=len(rows),
            scans=int(len(set(rows[:, 0]))),
            same_scan_samples=int(same.sum()),
            same_scan_diff_ppm=round(float(np.median(np.abs(d[same]))), 4)
            if same.any()
            else None,
            same_scan_ppm=round(float(np.median(rows[same, 1])), 3)
            if same.any()
            else None,
            all_max_ppm=round(float(np.abs(d).max()), 4),
            all_median_ppm=round(float(np.median(np.abs(d))), 4),
            moved_ppm=round(float(np.ptp(rows[:, 1])), 3),
            slope=None if slope is None else round(float(slope), 4),
            chance=round(ch, 4),
            agree=harmonics.AGREE,
        )
        out.append(rec)
        print("  ", rec)
json.dump(out, open("cases/d6_recheck.json", "w"), indent=1)
