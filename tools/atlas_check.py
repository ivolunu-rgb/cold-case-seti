"""Four checks of the interference atlas (coldcase/atlas.py), with their pass
rules written before the first run (2026-12-24).

1. known: the two transmitters the plan named show as busy and the protected
   band as quiet. Measure: the share of scans with a hit, averaged over the
   1 kHz bins of a range. Pass: GPS L1 and Iridium above the L-band average
   (notch left out), 1400 to 1427 MHz below it. Other ranges are shown only.
2. halves: observing days taken alternately into two halves; each bin's share
   in one half against the other. Pass: rank correlation 0.5 or more in both
   bands over the bins with a hit in either half, and the mean share in the
   second half rising across five classes of the first.
3. groups: where planted signals, lines closed as interference and open lines
   fall, each case's own target left out. No pass rule: it is a description.
4. lookup: 1,000 lookups in under a second each, and an atlas line for every
   open line of the blind search that has no Green Bank interference check.

Nothing here writes to the ledger or to a case's evidence.

usage: python tools/atlas_check.py [known|halves|groups|lookup]
"""

import json
import random
import sqlite3
import sys
import time
from pathlib import Path

import duckdb
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coldcase import atlas, db  # noqa: E402

OUT = ROOT / "report" / "atlas"
RANGES = (  # name, low MHz, high MHz, part of the pass rule
    ("GPS L1", 1574.42, 1576.42, True),
    ("Iridium", 1616.0, 1626.5, True),
    ("protected 1400-1427", 1400.0, 1427.0, True),
    ("GPS L5", 1175.45, 1177.45, False),
    ("GLONASS L1", 1598.0, 1606.0, False),
    ("Inmarsat downlink", 1525.0, 1559.0, False),
)
CLASSES = (0.0, 0.01, 0.05, 0.25)  # lower edges, after the empty class
RHO_MIN = 0.5


def led():
    return sqlite3.connect(f"file:{atlas.LEDGER}?mode=ro", uri=True)


def both():
    con = duckdb.connect()
    con.execute("set threads = 4")
    con.execute(f"attach '{atlas.PATH}' as a (read_only)")
    con.execute(f"attach '{db.DB_PATH}' as src (read_only)")
    return con


def mean_share(con, band, lo, hi, skip=None):
    """Share of scans with a hit, averaged over every 1 kHz bin of a range
    (bins with no hit count as zero)."""
    n = con.execute(
        "select scans from a.survey_bands where band = ?", [band]
    ).fetchone()[0]
    q = "select coalesce(sum(scans), 0) from a.survey_all where band = ? and khz >= ? and khz < ?"
    p = [band, int(lo * 1000), int(hi * 1000)]
    bins = (hi - lo) * 1000
    tot = con.execute(q, p).fetchone()[0]
    if skip:
        tot -= con.execute(
            q, [band, int(skip[0] * 1000), int(skip[1] * 1000)]
        ).fetchone()[0]
        bins -= (skip[1] - skip[0]) * 1000
    return tot / n / bins


def known(say):
    con = both()
    base = mean_share(con, "L", *atlas.BANDS["L"], skip=atlas.NOTCH["L"])
    say(
        f"1. known transmitters (L band; average over all of it: {100 * base:.2f}% of scans per 1 kHz)"
    )
    ok = True
    for name, lo, hi, counts in RANGES:
        m = mean_share(con, "L", lo, hi)
        want = "below" if name.startswith("protected") else "above"
        good = m < base if want == "below" else m > base
        say(
            f"   {name:22s} {lo:8.2f}-{hi:8.2f} MHz  {100 * m:6.2f}%  "
            f"({m / base:5.1f} x the average)"
            + (
                f"  wanted {want}: {'yes' if good else 'NO'}"
                if counts
                else "  shown only"
            )
        )
        ok &= good or not counts
    say(f"   pass: {'yes' if ok else 'NO'}")
    return ok


def ranks(v):
    """Ranks with ties given their average, for a rank correlation."""
    _, inv, cnt = np.unique(v, return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - (cnt - 1) / 2)[inv]


def halves(say):
    con = both()
    con.execute(
        """create temp table half as
        select band, day, (dense_rank() over (partition by band order by day)) % 2 as h
        from (select distinct band, day from a.scan_u)"""
    )
    say("2. halves (alternate observing days)")
    ok = True
    for band in atlas.BANDS:
        n = dict(
            con.execute(
                "select h, count(*) from a.scan_u s join half using (band, day) "
                "where band = ? group by 1",
                [band],
            ).fetchall()
        )
        lo, hi = atlas.BANDS[band]
        a, b = (
            con.execute(
                f"""select count(distinct case when x.h = 0 then h.file_id end),
                       count(distinct case when x.h = 1 then h.file_id end)
            from src.hits_u h join a.scan_u s using (file_id)
            join half x on x.band = s.band and x.day = s.day
            where s.band = ? and h.freq >= {lo} and h.freq < {hi}
            group by cast(floor(h.freq * 1000) as int)""",
                [band],
            )
            .fetchnumpy()
            .values()
        )
        a, b = np.asarray(a) / n[0], np.asarray(b) / n[1]
        rho = float(np.corrcoef(ranks(a), ranks(b))[0, 1])
        empty = (hi - lo) * 1000 - len(a)
        say(
            f"   {band} band: {len(a):,} bins with a hit in either half "
            f"({n[0]:,} and {n[1]:,} scans); rank correlation {rho:.2f}"
        )
        last, rising = -1.0, True
        edges = (*CLASSES, 1.01)
        rows = [
            (
                "no hit",
                float(np.mean(b[a == 0])) if (a == 0).any() else 0.0,
                int((a == 0).sum()),
            )
        ]
        for k in range(len(CLASSES)):
            m = (a > edges[k]) & (a <= edges[k + 1]) if k else (a > 0) & (a <= edges[1])
            if m.any():
                rows.append(
                    (
                        f"{100 * edges[k]:.0f}-{100 * min(edges[k + 1], 1):.0f}%",
                        float(np.mean(b[m])),
                        int(m.sum()),
                    )
                )
        for name, mean_b, count in rows:
            say(
                f"      first half {name:>8s}: {count:9,} bins, second half mean {100 * mean_b:6.2f}%"
            )
            rising &= mean_b > last
            last = mean_b
        say(f"      ({empty:,.0f} bins had no hit in either half)")
        ok &= rho >= RHO_MIN and rising
    say(f"   pass: {'yes' if ok else 'NO'}")
    return ok


def case_groups():
    """(group, id, target, freq) for every case the comparison uses."""
    con = led()
    rows = []
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    for cid, tgt, f, v in q(
        "select b.case_id, b.target, b.freq_mhz, b.status || ' ' || b.verdict "
        "from bl_extra b where b.recovered = 1"
    ):
        name = {
            "closed rfi_probable": "closed as interference",
            "open unresolved": "open",
        }.get(v)
        if name:
            rows.append((f"blind search: {name}", cid, tgt, f))
    for cid, tgt, f in q(
        "select k.case_id, c.target, c.freq_mhz from bl_extra_controls k "
        "join cases c on c.id = k.case_id where k.kind like 'sky%' and k.found = 1"
    ):
        rows.append(("blind search: planted", cid, tgt, f))
    for cid, tgt, f in q(
        "select k.case_id, c.target, k.freq_mhz from controls k "
        "join cases c on c.id = k.case_id where k.kind like 'sky%' and k.recovered = 1"
    ):
        rows.append(("first set: planted", cid, tgt, f))
    verdict = dict(
        q(
            "select case_id, verdict from verdicts where agent = 'code' "
            "group by case_id having rowid = max(rowid)"
        )
    )
    for cid, tgt, f, st in q("select case_id, target, freq_mhz, status from queue"):
        v = verdict.get(cid, "")
        if st == "closed" and v.startswith("rfi"):
            rows.append(("first set: closed as interference", cid, tgt, f))
        elif st in ("open", "open_member"):
            rows.append(("first set: open", cid, tgt, f))
    for table, label in (("s3_pilot", "second set"), ("followup", "flagged events")):
        for cid, tgt, f, st, v in q(
            f"select case_id, target, freq_mhz, status, verdict from {table}"
        ):
            if st == "closed" and (v or "").startswith("rfi"):
                rows.append((f"{label}: closed as interference", cid, tgt, f))
            elif st == "open":
                rows.append((f"{label}: open", cid, tgt, f))
    return [r for r in rows if r[3] is not None]


def shares(rows):
    """For each case, the share of other targets' scans with a hit in the
    case's 1 kHz bin, over the bands that cover it."""
    con = both()
    con.execute(
        "create temp table c (grp text, id text, target text, khz int, l bool, s bool)"
    )
    con.executemany(
        "insert into c values (?, ?, ?, ?, ?, ?)",
        [
            (
                g,
                i,
                str(t).upper().removesuffix("_OFF"),
                int(f * 1000 // 1),
                atlas.BANDS["L"][0] <= f < atlas.BANDS["L"][1],
                atlas.BANDS["S"][0] <= f < atlas.BANDS["S"][1],
            )
            for g, i, t, f in rows
        ],
    )
    con.execute(
        """create temp table hb as
        select distinct cast(floor(h.freq * 1000) as int) as khz, h.file_id
        from src.hits_u h
        where cast(floor(h.freq * 1000) as int) in (select khz from c)"""
    )
    return con.execute(
        """with w as (
             select c.id, count(distinct s.file_id) as n
             from c join hb using (khz) join a.scan_u s using (file_id)
             where s.target <> c.target and ((s.band = 'L' and c.l) or (s.band = 'S' and c.s))
             group by 1),
           o as (
             select c.id, count(*) as n from c join a.scan_u s
               on s.target <> c.target and ((s.band = 'L' and c.l) or (s.band = 'S' and c.s))
             group by 1)
        select c.grp, c.id, coalesce(w.n, 0) * 1.0 / o.n
        from c join o using (id) left join w using (id)"""
    ).fetchall()


def auc(x, y):
    """Chance that a value drawn from x is above one drawn from y (ties half)."""
    x, y = np.asarray(x), np.asarray(y)
    if not len(x) or not len(y):
        return float("nan")
    ys = np.sort(y)
    below = np.searchsorted(ys, x, "left")
    upto = np.searchsorted(ys, x, "right")
    return float(np.mean((below + upto) / 2) / len(y))


def groups(say):
    by = {}
    for g, _, v in shares(case_groups()):
        by.setdefault(g, []).append(v)
    say(
        "3. groups (share of other targets' scans with a hit in the case's 1 kHz, 2016 to 2018)"
    )
    say(f"   {'':46s} {'n':>6s} {'median':>8s} {'mean':>7s} {'1%+':>6s} {'10%+':>6s}")
    for g in sorted(by):
        v = np.asarray(by[g])
        say(
            f"   {g:46s} {len(v):6,} {100 * np.median(v):7.2f}% {100 * v.mean():6.2f}% "
            f"{100 * (v >= 0.01).mean():5.0f}% {100 * (v >= 0.10).mean():5.0f}%"
        )
    for label in ("blind search", "first set"):
        p = by.get(f"{label}: planted", [])
        for other in ("closed as interference", "open"):
            a = auc(by.get(f"{label}: {other}", []), p)
            say(
                f"   {label}: a line {other} sits on a busier bin than a planted one {100 * a:.0f}% of the time"
            )
    return True


def unchecked():
    """Open lines of the blind search with no Green Bank interference check."""
    con = led()
    rows = con.execute(
        "select case_id, cadence, target, freq_mhz from bl_extra "
        "where status = 'open' and recovered = 1 order by freq_mhz"
    ).fetchall()
    return [
        r
        for r in rows
        if not (ROOT / "cases" / "evidence" / r[0] / "drift_rfi.json").exists()
    ]


def lookup(say):
    con = atlas.connect()
    rng = random.Random(20261224)
    worst, t0 = 0.0, time.time()
    for _ in range(1000):
        t = time.time()
        atlas.lookup(con, rng.uniform(1100.0, 2800.0), 57400 + rng.random() * 1000)
        worst = max(worst, time.time() - t)
    say(f"4. lookup: 1,000 in {time.time() - t0:.2f} s, slowest {1000 * worst:.0f} ms")
    rows = unchecked()
    OUT.mkdir(parents=True, exist_ok=True)
    text, busy = [], 0
    for cid, cad, tgt, f in rows:
        x = atlas.lookup(con, f, float(cad.rsplit("/", 1)[1]))
        others = con.execute(
            "select count(distinct target) from blind_lines where khz = ? and target <> ?",
            [x["bin_khz"][0], tgt.upper()],
        ).fetchone()[0]
        share = x["survey"]["L"]["share_of_scans"] if "L" in x["survey"] else 0.0
        busy += share >= 0.01
        text.append(
            f"{cid}  {tgt}\n{atlas.render(x)}\n  other galaxies with a line in this 1 kHz: {others}\n"
        )
    (OUT / "blind_unchecked.txt").write_text("\n".join(text))
    say(
        f"   {len(rows)} open blind lines have no Green Bank check; each has an atlas "
        f"line in report/atlas/blind_unchecked.txt ({busy} of them in a 1 kHz with a "
        "hit in 1% or more of the survey's scans)"
    )
    ok = worst < 1.0 and len(text) == len(rows)
    say(f"   pass: {'yes' if ok else 'NO'}")
    return ok


def main():
    which = sys.argv[1:] or ["known", "halves", "groups", "lookup"]
    lines = []

    def say(s):
        print(s, flush=True)
        lines.append(s)

    meta = dict(atlas.connect().execute("select k, v from meta").fetchall())
    say(
        f"atlas built {meta['built']}: {int(meta['survey_hits']):,} hits, {int(meta['survey_scans']):,} scans, {int(meta['blind_lines']):,} blind lines"
    )
    res = {
        w: {"known": known, "halves": halves, "groups": groups, "lookup": lookup}[w](
            say
        )
        for w in which
    }
    OUT.mkdir(parents=True, exist_ok=True)
    if len(which) == 4:
        (OUT / "check.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps(res))


if __name__ == "__main__":
    main()
