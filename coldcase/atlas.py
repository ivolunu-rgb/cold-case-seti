"""The interference atlas: how often a line was catalogued at each frequency
at Green Bank, month by month.

A transmitter on the ground or in orbit keeps its place in the spectrum
whatever the dish points at, so a survey's own hits are a record of it. The
atlas counts, for every 1 kHz of the two receiver bands and every calendar
month, the scans, days and targets with at least one catalogued hit there,
beside the scans, days and targets observed that month. A licence database
says who may transmit at a frequency; this says whether something was seen
there.

Two layers, both from data already on disk (nothing is downloaded):

- survey: the hit tables of the 1327-star search (Zenodo 7600403; table
  hits_u of data/derived/work/hits.duckdb, every scan once). A hit is
  turboSETI's own: S/N 10 or more, drift up to 4 Hz/s. L band counts from
  1100 to 1900 MHz and S band from 1800 to 2800 MHz; a scan labelled L whose
  hits reach above 1950 MHz is an S-band scan.
- blind: the lines of our own search of the galaxies (ledger table bl_extra,
  those where a line was found), beside the blocks that were searched. A
  planted test signal is not a line. A block whose scans were too crowded to
  give cases has no lines for that reason, so its crowded scans are counted.

It describes; it decides nothing. No verdict reads it.

Limits. A hit toward the star a case came from is in the count like any
other, so a case's own bin is never empty: leave the case's own target out
before comparing cases (tools/atlas_check.py does). A share is of scans with
a hit, not of time: a line that comes and goes within a scan counts once.
The receivers' notch filters (1200 to 1340 MHz, 2300 to 2360 MHz) are in the
table as observed, and say little. The survey layer ends in 2018 and the
blind layer covers a sample of 2.93 MHz blocks, so a date outside them gets
the all-time figures only.

usage: python -m coldcase.atlas build
       python -m coldcase.atlas lookup FREQ_MHZ [--date YYYY-MM-DD|MJD] [--json]
"""

import json
import sqlite3
import sys
import time
from datetime import date, timedelta

import duckdb

from . import db
from .remote import DATA, ROOT

PATH = DATA / "derived" / "atlas.duckdb"
LEDGER = ROOT / "cases" / "ledger.sqlite"
BANDS = {"L": (1100.0, 1900.0), "S": (1800.0, 2800.0)}
NOTCH = {"L": (1200.0, 1340.0), "S": (2300.0, 2360.0)}
S_ABOVE_MHZ = 1950.0  # an L-band scan has no hit up here
BLOCK_MHZ = 187.5 / 64  # one coarse channel of the blind search
MJD_ZERO = date(1858, 11, 17)

IN_BAND = " or ".join(
    f"(s.band = '{b}' and h.freq >= {lo} and h.freq < {hi})"
    for b, (lo, hi) in BANDS.items()
)


def month_of(mjd):
    """Calendar month of a Modified Julian Date, as the integer YYYYMM."""
    d = MJD_ZERO + timedelta(days=int(mjd // 1))
    return d.year * 100 + d.month


def mjd_of(text):
    """An MJD from '2017-02-21' or from a number."""
    try:
        return float(text)
    except ValueError:
        return float((date.fromisoformat(text) - MJD_ZERO).days)


def month_name(m):
    return date(m // 100, m % 100, 1).strftime("%B %Y")


def survey(con, src="src"):
    """The survey layer, from `src`.hits_u and `src`.scans."""
    con.execute(
        f"""create or replace table scan_u as
        with u as (select min(file_id) as file_id from {src}.scans
                   where mjd is not null and source is not null
                   group by source, round(mjd, 5), band),
             r as (select file_id, max(freq) as hi from {src}.hits_u group by 1)
        select s.file_id,
               case when s.band = 'S' or coalesce(r.hi, 0) > {S_ABOVE_MHZ}
                    then 'S' else 'L' end as band,
               regexp_replace(upper(trim(s.source)), '_OFF$', '') as target,
               cast(floor(s.mjd) as int) as day,
               cast(strftime(date '1858-11-17' + cast(floor(s.mjd) as int),
                             '%Y%m') as int) as month
        from {src}.scans s join u using (file_id) left join r using (file_id)"""
    )
    con.execute(
        """create or replace table survey_months as
        select band, month, count(*) as scans, count(distinct day) as days,
               count(distinct target) as targets
        from scan_u group by 1, 2 order by 1, 2"""
    )
    con.execute(
        """create or replace table survey_bands as
        select band, count(*) as scans, count(distinct day) as days,
               count(distinct target) as targets, count(distinct month) as months,
               min(day) as first_day, max(day) as last_day
        from scan_u group by 1 order by 1"""
    )
    for name, by, extra in (
        ("survey_cells", "s.band, khz, s.month", ""),
        ("survey_all", "s.band, khz", ", count(distinct s.month) as months"),
    ):
        con.execute(
            f"""create or replace table {name} as
            select {by.replace("khz", "cast(floor(h.freq * 1000) as int) as khz")},
                   count(distinct h.file_id) as scans, count(distinct s.day) as days,
                   count(distinct s.target) as targets, count(*) as hits,
                   max(h.snr) as snr_max{extra}
            from {src}.hits_u h join scan_u s using (file_id)
            where {IN_BAND}
            group by {by.replace("khz", "cast(floor(h.freq * 1000) as int)")}
            order by 2, 1"""
        )


def blind(con, led):
    """The blind layer, from the ledger's bl_extra tables."""
    con.execute(
        "create or replace table blind_lines "
        "(khz int, month int, target text, cadence text, verdict text)"
    )
    con.execute(
        "create or replace table blind_blocks (lo_khz int, hi_khz int, "
        "month int, target text, cadence text, crowded int)"
    )
    lines = led.execute(
        "select freq_mhz, cadence, target, verdict from bl_extra "
        "where recovered = 1 and freq_mhz is not null"
    ).fetchall()
    blocks = led.execute(
        "select block_mhz, cadence, target, crowded from bl_extra_blocks "
        "where error is null"
    ).fetchall()

    def when(cadence):
        return month_of(float(cadence.rsplit("/", 1)[1]))

    if lines:
        con.executemany(
            "insert into blind_lines values (?, ?, ?, ?, ?)",
            [(int(f * 1000 // 1), when(c), t.upper(), c, v) for f, c, t, v in lines],
        )
    if blocks:
        con.executemany(
            "insert into blind_blocks values (?, ?, ?, ?, ?, ?)",
            [
                (
                    int((f - BLOCK_MHZ / 2) * 1000 // 1),
                    int((f + BLOCK_MHZ / 2) * 1000 // 1),
                    when(c),
                    t.upper(),
                    c,
                    sum(bool(x) for x in json.loads(k or "[]")),
                )
                for f, c, t, k in blocks
            ],
        )


def build(hits_path=db.DB_PATH, out_path=PATH, ledger_path=LEDGER, say=print):
    """Write the atlas to a new file and move it into place when it is whole."""
    t0 = time.time()
    tmp = out_path.with_name(out_path.name + ".building")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    con.execute("set threads = 4")  # a search may be running beside it
    con.execute("set memory_limit = '6GB'")
    con.execute(f"attach '{hits_path}' as src (read_only)")
    survey(con)
    led = sqlite3.connect(f"file:{ledger_path}?mode=ro", uri=True)
    blind(con, led)
    led.close()
    one = lambda q: con.execute(q).fetchone()[0]  # noqa: E731
    meta = {
        "built": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "bin_khz": 1,
        "survey_hits": one(
            f"select count(*) from src.hits_u h join scan_u s using (file_id) "
            f"where {IN_BAND}"
        ),
        "survey_hits_out_of_band": one(
            f"select count(*) from src.hits_u h join scan_u s using (file_id) "
            f"where not ({IN_BAND})"
        ),
        "survey_scans": one("select count(*) from scan_u"),
        "survey_cells": one("select count(*) from survey_cells"),
        "survey_bins": one("select count(*) from survey_all"),
        "blind_lines": one("select count(*) from blind_lines"),
        "blind_blocks": one("select count(*) from blind_blocks"),
    }
    con.execute("create or replace table meta (k text, v text)")
    con.executemany(
        "insert into meta values (?, ?)", [(k, str(v)) for k, v in meta.items()]
    )
    con.execute("detach src")
    con.close()
    tmp.replace(out_path)
    meta["seconds"] = round(time.time() - t0, 1)
    say(json.dumps(meta, indent=1))
    return meta


def connect(path=PATH):
    return duckdb.connect(str(path), read_only=True)


def _row(cur, names):
    r = cur.fetchone()
    return dict(zip(names, r)) if r else None


COUNTS = ("scans", "days", "targets")


def lookup(con, freq_mhz, mjd=None):
    """What the atlas holds for the 1 kHz that contains `freq_mhz`; with a
    date, that month's line too."""
    khz = int(freq_mhz * 1000 // 1)
    month = month_of(mjd) if mjd is not None else None
    out = {
        "freq_mhz": freq_mhz,
        "bin_khz": [khz, khz + 1],
        "month": month,
        "survey": {},
        "blind": None,
    }
    for band, (lo, hi) in BANDS.items():
        if not lo <= freq_mhz < hi:
            continue
        seen = _row(
            con.execute(
                "select scans, days, targets, months from survey_bands where band = ?",
                [band],
            ),
            (*COUNTS, "months"),
        )
        if not seen:
            continue
        got = _row(
            con.execute(
                "select scans, days, targets, months, hits, snr_max "
                "from survey_all where band = ? and khz = ?",
                [band, khz],
            ),
            (*COUNTS, "months", "hits", "snr_max"),
        ) or dict.fromkeys((*COUNTS, "months", "hits"), 0)
        near = dict(
            con.execute(
                "select khz - ?, scans from survey_all where band = ? "
                "and khz in (?, ?)",
                [khz, band, khz - 1, khz + 1],
            ).fetchall()
        )
        nlo, nhi = NOTCH[band]
        rec = {
            "with_a_hit": {k: got[k] for k in COUNTS},
            "observed": {k: seen[k] for k in COUNTS},
            "share_of_scans": got["scans"] / seen["scans"],
            "months_with_a_hit": got["months"],
            "months_observed": seen["months"],
            "hits": got["hits"],
            "strongest_snr": got.get("snr_max"),
            "share_next_bins": {
                "below": near.get(-1, 0) / seen["scans"],
                "above": near.get(1, 0) / seen["scans"],
            },
            "in_notch": nlo <= freq_mhz < nhi,
        }
        if month is not None:
            obs = _row(
                con.execute(
                    "select scans, days, targets from survey_months "
                    "where band = ? and month = ?",
                    [band, month],
                ),
                COUNTS,
            )
            if obs:
                hit = _row(
                    con.execute(
                        "select scans, days, targets from survey_cells "
                        "where band = ? and khz = ? and month = ?",
                        [band, khz, month],
                    ),
                    COUNTS,
                ) or dict.fromkeys(COUNTS, 0)
                rec["that_month"] = {"with_a_hit": hit, "observed": obs}
            else:
                rec["that_month"] = None
        out["survey"][band] = rec
    blocks = con.execute(
        "select count(*), count(distinct target), "
        "coalesce(sum(case when crowded > 0 then 1 else 0 end), 0) "
        "from blind_blocks where lo_khz <= ? and hi_khz > ?",
        [khz, khz],
    ).fetchone()
    if blocks[0]:
        lines = con.execute(
            "select count(*), count(distinct target), count(distinct cadence), "
            "min(month), max(month) from blind_lines where khz = ?",
            [khz],
        ).fetchone()
        out["blind"] = {
            "blocks_searched": blocks[0],
            "galaxies_searched": blocks[1],
            "blocks_with_a_crowded_scan": blocks[2],
            "lines": lines[0],
            "galaxies_with_a_line": lines[1],
            "observations_with_a_line": lines[2],
            "first_month": lines[3],
            "last_month": lines[4],
        }
    return out


def _of(a, b):
    return f"{a:,} of {b:,}"


def render(x):
    """The lookup in plain sentences."""
    lo, hi = x["bin_khz"]
    say = [f"{x['freq_mhz']:.6f} MHz, in the 1 kHz from {lo / 1000:.3f} MHz:"]
    if not x["survey"]:
        say.append("  outside the survey's two bands (1100 to 2800 MHz).")
    for band, r in x["survey"].items():
        w, o = r["with_a_hit"], r["observed"]
        say.append(
            f"  {band} band, 2016 to 2018: a hit in {_of(w['scans'], o['scans'])} "
            f"scans ({100 * r['share_of_scans']:.1f}%), on {_of(w['days'], o['days'])} "
            f"days, toward {_of(w['targets'], o['targets'])} targets, in "
            f"{_of(r['months_with_a_hit'], r['months_observed'])} months."
        )
        n = r["share_next_bins"]
        say.append(
            f"    next 1 kHz below {100 * n['below']:.1f}%, above "
            f"{100 * n['above']:.1f}%"
            + (
                f"; strongest hit S/N {r['strongest_snr']:.0f}."
                if r["strongest_snr"]
                else "."
            )
        )
        if r["in_notch"]:
            say.append("    inside the receiver's notch filter: read with care.")
        if "that_month" in r:
            m = r["that_month"]
            say.append(
                f"    {month_name(x['month'])}: "
                + (
                    f"a hit in {_of(m['with_a_hit']['scans'], m['observed']['scans'])} "
                    f"scans, on {_of(m['with_a_hit']['days'], m['observed']['days'])} days."
                    if m
                    else "the survey has no scan in this band that month."
                )
            )
    b = x["blind"]
    if b:
        say.append(
            f"  our search of the galaxies: {b['lines']} line(s) toward "
            f"{b['galaxies_with_a_line']} galaxies, in {b['blocks_searched']} "
            f"searched blocks that cover it ({b['galaxies_searched']} galaxies; "
            f"{b['blocks_with_a_crowded_scan']} with a scan too crowded to search)."
        )
    else:
        say.append("  our search of the galaxies has not covered this frequency.")
    return "\n".join(say)


def main():
    a = sys.argv[1:]
    if a[:1] == ["build"]:
        build()
    elif a[:1] == ["lookup"] and len(a) >= 2:
        mjd = mjd_of(a[a.index("--date") + 1]) if "--date" in a else None
        x = lookup(connect(), float(a[1]), mjd)
        print(json.dumps(x, indent=1) if "--json" in a else render(x))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
