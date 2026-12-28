"""The usual suspects: the lines the survey's hit tables list in most scans.

A line that is there wherever the telescope points is local. This counts, for
each receiver band, how many scans list a hit within HALF_HZ of a frequency,
and keeps the places where that is at least SHARE of the band's scans. In a
crowded band any place is hit often, so each line also gets the share at
places beside it (`beside`); it is kept only when it stands clear of that.

The tables keep only the strongest hit where several stand close together, so
a share is a lower limit, and two lines a few hundred hertz apart can count as
one. A common line closes no case by itself: the rules do not read this file.

Names come from suspects_names.csv, each with the page it was read on.

usage: python -m coldcase.suspects          measure, print the list
       python -m coldcase.suspects --write  and write site_data/suspects.json
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np

from . import db
from .remote import ROOT

OUT = ROOT / "site_data" / "suspects.json"
NAMES = Path(__file__).with_name("suspects_names.csv")
HALF_HZ = 300.0
STEP_HZ = 100.0  # places tried
APART_HZ = 1000.0  # two suspects are at least this far apart
SHARE = 0.75
CLEAR = 0.25  # least distance from the share at the places beside it
BESIDE_KHZ = (3.0, 30.0)  # where those places are, on both sides
N_BESIDE = 40
TOGETHER = 0.9  # correlation, scan by scan, of two lines of one family
MONTH_MIN = 10  # a month with fewer scans is not shown
S_FROM = 1700.0  # MHz: the S-band receiver records nothing lower
DAY0 = "timestamp '1858-11-17'"


def sort_scans(con):
    """Band of each scan from the frequencies it holds. The `band` column of
    `scans` goes by the middle of the hits, and calls 203 S-band scans L."""
    con.execute(
        "create or replace temp table sb as select file_id, any_value(mjd) mjd, "
        f"case when min(freq) >= {S_FROM} then 'S' else 'L' end band "
        "from hits_u join scans using (file_id) group by file_id"
    )


def counts(con, band):
    """Scans of a band, and for every place (index, STEP_HZ apart) the number
    of them with a hit within HALF_HZ."""
    n = con.execute(
        "select count(distinct file_id) from hits_u join sb using (file_id) "
        "where band = ?",
        [band],
    ).fetchone()[0]
    reach = int(HALF_HZ / STEP_HZ)
    rows = con.execute(
        "with b as (select distinct file_id, cast(round(freq * 1e6 / ?) as bigint) k "
        "from hits_u join sb using (file_id) where band = ?), "
        "w as (select distinct file_id, k + d k from b, range(-?, ? + 1) r(d)) "
        "select k, count(*) c from w group by k having c >= ? order by k",
        [STEP_HZ, band, reach, reach, 0.02 * n],
    ).fetchnumpy()
    return n, rows["k"].astype(np.int64), rows["c"].astype(np.int64)


def peaks(k, c, need):
    """The busiest places first, none within APART_HZ of one already taken.
    On a flat top the middle of the run is taken."""
    left = {int(a): int(b) for a, b in zip(k, c) if b >= need}
    out, gap = [], int(APART_HZ / STEP_HZ)
    while left:
        top = max(left.values())
        a = min(x for x, y in left.items() if y == top)
        b = a
        while left.get(b + 1) == top:
            b += 1
        mid = (a + b) // 2
        out.append((mid, top))
        left = {x: y for x, y in left.items() if abs(x - mid) >= gap}
    return out


def beside(k, c, at, n, rng):
    """Median share at places BESIDE_KHZ away: what crowding alone gives."""
    lo, hi = (x * 1e3 / STEP_HZ for x in BESIDE_KHZ)
    d = rng.uniform(lo, hi, N_BESIDE) * rng.choice([-1, 1], N_BESIDE)
    look = dict(zip(k.tolist(), c.tolist()))
    # places under 2% of the scans are not stored: counted as 0
    return float(np.median([look.get(int(at + x), 0) for x in d])) / n


def centre(con, band, freq):
    """Middle of the hits near a place. The places are rounded to STEP_HZ, so
    a window laid on one can cut a line in half: move it onto the line."""
    for _ in range(3):
        freq = con.execute(
            "select median(freq) from hits_u join sb using (file_id) "
            "where band = ? and freq between ? and ?",
            [band, freq - HALF_HZ * 1e-6, freq + HALF_HZ * 1e-6],
        ).fetchone()[0]
    return freq


def names():
    with NAMES.open() as f:
        return [
            r | {"freq": float(r["freq_mhz"]), "tol": float(r["tol_hz"])}
            for r in csv.DictReader(f)
        ]


def name_of(freq, table):
    """The nearest named frequency whose tolerance reaches this one."""
    near = [r for r in table if abs(freq - r["freq"]) * 1e6 <= r["tol"]]
    return min(near, key=lambda r: abs(freq - r["freq"])) if near else None


def families(m):
    """Groups of rows (lines by scans) that are listed in the same scans:
    linked when their correlation is above TOGETHER."""
    x = m - m.mean(1, keepdims=True)
    s = np.sqrt((x**2).sum(1, keepdims=True))
    x = np.divide(x, s, out=np.zeros_like(x), where=s > 0)
    link = x @ x.T > TOGETHER
    group = list(range(len(m)))
    for i, j in zip(*np.where(np.triu(link, 1))):
        a, b = group[i], group[j]
        group = [min(a, b) if g in (a, b) else g for g in group]
    return group


def measure():
    con = db.connect(read_only=True)
    con.execute("set threads = 3")
    sort_scans(con)
    table, rng, lines, bands = names(), np.random.default_rng(20261228), [], {}
    for band in ("L", "S"):
        n, k, c = counts(con, band)
        scans = con.execute(
            f"select file_id, strftime({DAY0} + to_seconds(cast(mjd * 86400 as bigint)), "
            "'%Y-%m') m from sb where band = ? order by mjd",
            [band],
        ).fetchall()
        index = {f: i for i, (f, _) in enumerate(scans)}
        month = np.array([m for _, m in scans])
        months = sorted(set(month))
        bands[band] = {
            "scans": n,
            "months": {m: int((month == m).sum()) for m in months},
        }
        rows, m, taken = [], [], []
        for at, _ in peaks(k, c, 0.9 * SHARE * n):
            mid = centre(con, band, at * STEP_HZ / 1e6)
            got = con.execute(
                "select distinct file_id from hits_u join sb using (file_id) "
                "where band = ? and freq between ? and ?",
                [band, mid - HALF_HZ * 1e-6, mid + HALF_HZ * 1e-6],
            ).fetchall()
            side = beside(k, c, round(mid * 1e6 / STEP_HZ), n, rng)
            if len(got) < SHARE * n or len(got) / n - side < CLEAR:
                continue
            if any(abs(mid - x) * 1e6 < APART_HZ for x in taken):
                continue
            taken.append(mid)
            on = np.zeros(n)
            on[[index[x[0]] for x in got]] = 1
            who = name_of(mid, table)
            rows.append(
                {
                    "band": band,
                    "freq": round(mid, 6),
                    "scans": len(got),
                    "share": round(len(got) / n, 4),
                    "beside": round(side, 3),
                    "round_mhz": abs(mid / 10 - round(mid / 10)) * 1e7 <= HALF_HZ,
                    "months": {
                        x: round(float(on[month == x].mean()), 2)
                        for x in months
                        if (month == x).sum() >= MONTH_MIN
                    },
                    "name": who["name"] if who else None,
                    "source": who["url"] if who else None,
                    "note": who["note"] if who else None,
                }
            )
            m.append(on)
        for r, g in zip(rows, families(np.array(m)) if m else []):
            r["family"] = f"{band}{g}"
        lines += rows
    size = {}
    for r in lines:
        size[r["family"]] = size.get(r["family"], 0) + 1
    for r in lines:
        if size[r["family"]] == 1:
            r["family"] = None
    lines.sort(key=lambda r: r["freq"])
    return {"share_least": SHARE, "half_hz": HALF_HZ, "bands": bands, "lines": lines}


def main():
    res = measure()
    for r in sorted(res["lines"], key=lambda r: -r["share"]):
        print(
            f"{r['band']} {r['freq']:.6f} {r['share']:.1%} beside {r['beside']:.0%} "
            f"{'10MHz' if r['round_mhz'] else '     '} {r['family'] or '-':5} {r['name'] or ''}"
        )
    print(len(res["lines"]), "lines", {b: v["scans"] for b, v in res["bands"].items()})
    if "--write" in sys.argv:
        OUT.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
