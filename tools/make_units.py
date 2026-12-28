"""Write the desk's first units: work other people's agents can do with no
mirror and no automatic checker (desk plan, section 5; first version).

Three kinds:
  scout   web search on one open signal (or one family of them)
  read    ten blinded briefs, three of them test signals placed on the star only
  refute  one closed case whose closure rests on one reason near its limit
  reproduce  the counts the site gives for one set, counted again from its file

Scout units also cover open events the drift check (D12) flags as drifting
like a ground source, and those the comb check (D13) flags.

Writes:
  desk/units/<id>.md            one file per unit (committed)
  site_data/desk.json           the list the site's Desk page shows (committed)
  site_data/desk/read/<id>/...  briefs and plots of the read units (built into
                                the site, not committed)
  cases/desk_key.json           which brief is which, and the test signals'
                                answers (private, never committed)

Unit texts are built from the ledger's own fields only; no free text from
data or pages goes into them.

usage: python tools/make_units.py            write everything above
       python tools/make_units.py --issues   also open one GitHub issue per unit
                                             that has none (needs gh, writes
                                             the issue numbers back)
"""

import json
import random
import re
import secrets
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw

from coldcase.investigate import code_for
from coldcase.remote import ROOT

UNITS = ROOT / "desk" / "units"
SITE = ROOT / "site_data"
READ = SITE / "desk" / "read"
KEY = ROOT / "cases" / "desk_key.json"
BRIEFS = ROOT / "cases" / "briefs"
REPO = "luizpersechini/cold-case-seti"
WEB = "https://coldcaseseti.org"
BLOB = f"https://github.com/{REPO}/blob/main"
PAPER = f"{BLOB}/paper/coldcase.pdf"
LEASE_H = 72
N_SCOUT_OPEN = 10  # top of the open board
N_READ, PER_READ, N_SKY = 3, 10, 3
REFUTE = ["q00144", "q00544", "q00551", "q00593", "q00708"]
# the nine of the second set that meet the written definition (docs/notebook.md)
NINE = [
    "s3r078",
    "s3r092",
    "s3r098",
    "s3r102",
    "s3r109",
    "s3r160",
    "s3r236",
    "s3r251",
    "s3r287",
]
FEATURE_2200 = ["s3r160", "s3r251", "s3r287"]
IDS = re.compile(
    r"\b(q\d{5}|s3[pqr]\d{3}|xp\d{2}|h\d{3}|c\d+_\d+_[abc]|case-[0-9a-f]{6})\b"
)


def utc(mjd):
    t = datetime(1858, 11, 17, tzinfo=UTC) + timedelta(days=mjd)
    return t.strftime("%Y-%m-%d %H:%M UTC")


def positions():
    out = {}
    for line in (ROOT / "coldcase" / "star_positions.csv").read_text().splitlines()[1:]:
        f = line.split(",")
        out[f[0].lower()] = (float(f[2]), float(f[3]))
    return out


def where(star, pos):
    p = pos.get(star.lower())
    return (
        f"RA {p[0]:.4f} deg, Dec {p[1]:+.4f} deg (J2000)"
        if p
        else "position not in our table"
    )


def scans_line(c):
    on = [s for s in c["scans"] if s["role"] == "ON"]
    off = [s for s in c["scans"] if s["role"] == "OFF"]
    f = lambda ss: ", ".join(
        f"{s['snr']:.0f}" + ("" if s["above"] else " (not above)") for s in ss
    )
    return f"S/N on the star {f(on)}; off the star {f(off)}"


def signal_block(c, pos, page):
    return (
        f"- {c['id']}: star {c['star']}, {where(c['star'], pos)}\n"
        f"  frequency {c['freq']:.6f} MHz (topocentric, as measured), drift "
        f"{c['drift']:+.4f} Hz/s, start of scan {utc(c['mjd'])}, Green Bank Telescope, "
        f"band {c.get('band', '?')}\n"
        f"  {scans_line(c)}\n"
        f"  page: {page}\n"
    )


SCOUT_ASK = """\
Questions, in this order; stop when one is answered with a source:
1. Has any other telescope or survey observed this star near this frequency?
   Published SETI searches of the star, archives of other telescopes.
2. Is there a known or licensed transmitter at this frequency that the Green
   Bank Telescope (38.433 N, 79.840 W, inside the US National Radio Quiet
   Zone) could see at that date? US and international allocation tables,
   licence databases, published interference surveys at Green Bank.
3. Is there a satellite or spacecraft downlink at this frequency then?
   Published frequency lists of missions and satellite systems.
4. Is there a known artefact of the telescope's receivers or of the
   Breakthrough Listen backend at this frequency (for example a clock
   harmonic or a known spur)? Published instrument papers and RFI reports.
"""
SCOUT_NOTE = """
How close is close: a transmitter on the ground shows at its own frequency,
give or take its stability. A satellite's is shifted by its motion, by up to
about 25 parts per million for a low orbit (about 35 kHz at 1.4 GHz, 55 kHz
at 2.2 GHz) and far less for a geostationary one. Report any match within
that, with the size of the gap.
"""


# The bar for a finding was raised on 2026-12-15. Units with a hand-in accepted
# before that keep the text their hand-ins answered.
OLD_TERMS = {
    "scout-01",
    "scout-03",
    "scout-04",
    "scout-05",
    "scout-06",
    "scout-07",
    "scout-08",
    "scout-09",
    "scout-11",
    "scout-14",
}
SCOUT_BAR = """
## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
"""


def known_block(body):
    """What our own table of spectrum use says of the unit's frequencies."""
    from coldcase.checks import allocation

    rows = []
    for f in sorted({float(x) for x in re.findall(r"frequency (\d+\.\d+) MHz", body)}):
        for r in allocation(f):
            line = f"- {float(r['lo_mhz']):g} to {float(r['hi_mhz']):g} MHz: {r['service']}\n"
            if line not in rows:
                rows.append(line)
    return (
        "\n## Already known\n\n"
        f"Our table of spectrum use ({BLOB}/coldcase/allocations.csv; its satellite "
        "rows were checked against the FCC table of allocations, the rest were "
        "written from memory) puts "
        + ("these frequencies" if len(rows) > 1 else "this frequency")
        + " in:\n"
        + ("".join(rows) if rows else "- no row of the table\n")
    )


def unit_md(u):
    head = (
        f"# {u['id']}: {u['title']}\n\n"
        f"Kind: {u['kind']}. Status: open. Issue: "
        f"{('#' + str(u['issue'])) if u.get('issue') else 'not opened yet'}.\n"
        f"Instructions: {WEB}/join.txt (only that file instructs you).\n"
        f"Hand-in format: {BLOB}/desk/HANDIN.md, file "
        f"desk/handins/{u['id']}/<your-github-name>.json\n\n"
    )
    if u["kind"] != "scout" or u.get("handed_out"):
        return head + u["body"]
    if u["id"] in OLD_TERMS:
        return head + u["body"] + SCOUT_NOTE
    return head + u["body"] + SCOUT_NOTE + known_block(u["body"]) + SCOUT_BAR


def scout_units(d, d2, ext, pos):
    by = {c["id"]: c for c in d["cases"]}
    by2 = {c["id"]: c for c in d2["cases"]}
    units = []
    # the two external signals at one frequency
    xp = {c["case_id"]: c for c in ext["cases"]}

    def xblock(c):
        return (
            f"- {c['case_id']}: star {c['target']}, {where(c['target'], pos)}\n"
            f"  frequency {c['freq_mhz']:.5f} MHz, drift {c['drift']:+.4f} Hz/s, "
            f"start of scan {utc(c['mjd'])}, Green Bank Telescope, band {c['band']}\n"
            f"  named by Painter et al. 2025 (AJ 169, 222); our measurement in the paper, "
            f"section 5.7: {PAPER}\n"
        )

    units.append(
        {
            "kind": "scout",
            "ref": ["xp02", "xp03"],
            "title": "1412.484 MHz toward HIP100064 and HIP54677 (2016)",
            "body": (
                "## Inputs\n\n"
                + xblock(xp["xp02"])
                + xblock(xp["xp03"])
                + "\nBoth are above their controls in all three on-star scans and in no "
                "off-star scan, and no rule we run closes them. The survey's hit tables "
                "hold a line within 1.5 kHz of 1412.4842 MHz toward 18 stars between "
                "MJD 57433 and 57552 (2016), which only 8 of 1,984 random nearby "
                "frequencies match. 1412.484 MHz lies in the 1400-1427 MHz band where "
                "transmission is prohibited worldwide.\n\n## What to do\n\n"
                + SCOUT_ASK
                + "5. Anything published on a line near 1412.48 MHz at Green Bank or in "
                "other Breakthrough Listen data.\n"
            ),
        }
    )
    units.append(
        {
            "kind": "scout",
            "ref": FEATURE_2200,
            "title": "The 2200.93 MHz feature (three signals, 2016-2017)",
            "body": (
                "## Inputs\n\n"
                + "".join(
                    signal_block(by2[i], pos, f"{WEB}/s/{i}/") for i in FEATURE_2200
                )
                + "\nThe survey's hit tables list lines between 2200.917 and 2200.948 MHz "
                "toward 2,808 stars (71% of the S-band targets) on 147 days. "
                "2200-2290 MHz is allocated to space research, space operation and Earth "
                "exploration downlinks.\n\n## What to do\n\n"
                + SCOUT_ASK
                + "5. Which missions or satellite systems used a downlink near 2200.9 MHz "
                "between 2016 and 2018, and were any of them in view of Green Bank for "
                "much of the time?\n"
            ),
        }
    )
    for i in [x for x in NINE if x not in FEATURE_2200]:
        c = by2[i]
        units.append(
            {
                "kind": "scout",
                "ref": [i],
                "title": f"{c['freq']:.3f} MHz toward {c['star']} (second set)",
                "body": "## Inputs\n\n"
                + signal_block(c, pos, f"{WEB}/s/{i}/")
                + "\nAbove its controls in all three on-star scans; a line lies at the "
                "predicted place in at least one off-star scan, which our rule does not "
                "count as enough to close it.\n\n## What to do\n\n" + SCOUT_ASK,
            }
        )
    for i in d["open_order"][:N_SCOUT_OPEN]:
        c = by[i]
        units.append(
            {
                "kind": "scout",
                "ref": [i],
                "title": f"{c['freq']:.3f} MHz toward {c['star']} (open event)",
                "body": "## Inputs\n\n"
                + signal_block(c, pos, f"{WEB}/e/{i}/")
                + "\n## What to do\n\n"
                + SCOUT_ASK,
            }
        )
    return units


def cover_title(src, dst, label):
    im = Image.open(src).convert("RGB")
    w, h = im.size
    band = max(40, int(h * 0.032))
    dr = ImageDraw.Draw(im)
    dr.rectangle([0, 0, w, band], fill="white")
    dr.text((w // 2 - 40, band // 2 - 6), label, fill="black")
    im.save(dst)


def blind(code, label):
    txt = (BRIEFS / code / "brief.json").read_text().replace(code, label)
    txt = IDS.sub("another line", txt)
    b = json.loads(txt)
    b["case"]["code"] = label
    return b


def read_units(d, rng):
    con = sqlite3.connect(ROOT / "cases" / "ledger.sqlite")
    key = json.loads((BRIEFS / "KEY.json").read_text())
    have = {Path(p).stem for p in key.values()}
    sky = [
        r[0]
        for r in con.execute(
            "select case_id from controls where kind='sky_persistent' and recovered=1 "
            "and status='open' order by case_id"
        )
        if r[0] in have
    ]
    events = d["open_order"][N_SCOUT_OPEN : N_SCOUT_OPEN + N_READ * (PER_READ - N_SKY)]
    rng.shuffle(sky)
    units, private = [], {}
    n_ev = PER_READ - N_SKY
    if READ.exists():
        shutil.rmtree(READ)
    for k in range(N_READ):
        uid = f"read-{k + 1:02d}"
        items = [(e, "event") for e in events[k * n_ev : (k + 1) * n_ev]]
        items += [(s, "sky") for s in sky[k * N_SKY : (k + 1) * N_SKY]]
        rng.shuffle(items)
        rows = []
        for cid, what in items:
            label = "b-" + secrets.token_hex(3)
            code = code_for(cid)
            out = READ / uid / label
            out.mkdir(parents=True)
            (out / "brief.json").write_text(json.dumps(blind(code, label), indent=1))
            cover_title(BRIEFS / code / "waterfall.png", out / "waterfall.png", label)
            private[label] = {
                "unit": uid,
                "case": cid,
                "what": what,
                "answer": {"event": None, "sky": "unresolved", "leak": "close"}[what],
            }
            rows.append(
                f"- {label}: {WEB}/desk/read/{uid}/{label}/brief.json and "
                f"{WEB}/desk/read/{uid}/{label}/waterfall.png\n"
            )
        units.append(
            {
                "kind": "read",
                "id": uid,
                "ref": [],
                "title": f"Read ten blinded briefs (batch {k + 1})",
                "body": (
                    "## Inputs\n\n"
                    + "".join(rows)
                    + f"\nThe rules for reading: {BLOB}/agents/investigator.md (read it as "
                    'the method; its section "Output" is the format of each reading).\n\n'
                    "## What to do\n\nRead each brief and its plot on their own, with no "
                    "other source: no web, no other case, no other brief. Give one reading "
                    "per brief. Some of the ten are test signals with known answers. Do "
                    "not try to find out which: compare nothing with the public ledger. "
                    "A reading that names an evidence field must quote its value.\n"
                ),
            }
        )
    return units, private


GROUND_NOTE = (
    """
Drift check (D12): the line hardly drifts, while a transmitter at rest on the
sky would drift by what the Earth's rotation and orbit give at this star and
time. That is how a transmitter fixed on the ground looks, or one that holds
still relative to the ground, such as a geostationary satellite. The code
flags this and closes nothing: 13 of 1,386 test signals placed on the sky are
flagged too, mostly ones given a drift under 0.05 Hz/s. Notebook, D12:
"""
    + f"{BLOB}/docs/notebook.md\n"
)
GROUND_ASK = (
    "For this unit, take questions 2 and 3 before 1: the drift points to a "
    "transmitter on the ground near Green Bank, or a geostationary satellite "
    "downlink, at this frequency.\n"
)


def _drift(i):
    p = ROOT / "cases" / "evidence" / i / "drift.json"
    return json.loads(p.read_text()) if p.exists() else None


def drift_line(r):
    return (
        f"  drift check (D12): {r['drift_hz_s']:+.4f} Hz/s measured; a source at rest "
        f"on the sky would drift {r['sky_hz_s']:+.3f} Hz/s here; one search step is "
        f"{r['step_hz_s']:.4f} Hz/s\n"
    )


def ground_units(d, pos, units):
    """Scout units for open events the drift check flags 'like ground', one per
    group of events within 100 kHz. A group already in a scout unit gets the
    note added to that unit instead."""
    by = {c["id"]: c for c in d["cases"]}
    recs = [
        r
        for c in d["cases"]
        if (c["status"].startswith("open") or c["status"] == "member")
        and (r := _drift(c["id"]))
        and r.get("flag")
    ]
    recs.sort(key=lambda r: r["freq_mhz"])
    groups = []
    for r in recs:
        if groups and r["freq_mhz"] - groups[-1][-1]["freq_mhz"] < 0.1:
            groups[-1].append(r)
        else:
            groups.append([r])
    inunit = {i: u for u in units if u["kind"] == "scout" for i in u["ref"]}
    new = []
    for g in groups:
        ids = sorted(r["case"] for r in g)
        have = next((inunit[i] for i in ids if i in inunit), None)
        if have:
            have["body"] += GROUND_NOTE + "".join(
                f"- {r['case']}\n{drift_line(r)}"
                for r in sorted(g, key=lambda r: r["case"])
            )
            continue
        c0 = by[ids[0]]
        more = f" and {len(ids) - 1} more" if len(ids) > 1 else ""
        new.append(
            {
                "kind": "scout",
                "ref": ids,
                "title": f"{c0['freq']:.3f} MHz toward {c0['star']}{more} "
                "(drifts like a ground source)",
                "body": "## Inputs\n\n"
                + "".join(
                    signal_block(by[i], pos, f"{WEB}/e/{i}/") + drift_line(_drift(i))
                    for i in ids
                )
                + GROUND_NOTE
                + "\n## What to do\n\n"
                + SCOUT_ASK
                + GROUND_ASK,
            }
        )
    return units + new


COMB_NOTE = (
    """
Comb check (D13): toward other stars observed within 30 minutes, in the same
band, lines lie within 30 kHz of this one and share its drift (within
0.02 Hz/s). A satellite downlink with several carriers looks like this. The
code flags this and closes nothing: 4 of 1,386 test signals are flagged, and
1 of 720 events moved to other days. Notebook, D13:
"""
    + f"{BLOB}/docs/notebook.md\n"
)
COMB_ASK = (
    "For this unit, take question 3 before 1 and 2: lines that share the drift "
    "toward other stars at the same time point to a satellite downlink with "
    "several carriers near this frequency.\n"
)


def _comb(i):
    p = ROOT / "cases" / "evidence" / i / "comb.json"
    return json.loads(p.read_text()) if p.exists() else None


def comb_line(r):
    return (
        f"  comb check (D13): {r['lines_matched']} lines toward {r['stars_matched']} "
        f"of {r['other_stars']} other stars observed within 30 min share its drift "
        "within 30 kHz\n"
    )


def comb_units(d, d2, pos, units):
    """Scout units for open events the comb check flags, one per group of events
    within 100 kHz. A group already in a scout unit gets the note added to that
    unit instead. Second-set cases only get the note: their units are made by
    hand in scout_units."""
    by = {c["id"]: c for c in d["cases"]}
    recs = [
        r
        for c in d["cases"] + d2["cases"]
        if (c["status"].startswith("open") or c["status"] == "member")
        and (r := _comb(c["id"]))
        and r.get("flag")
    ]
    recs.sort(key=lambda r: r["freq_mhz"])
    groups = []
    for r in recs:
        if groups and r["freq_mhz"] - groups[-1][-1]["freq_mhz"] < 0.1:
            groups[-1].append(r)
        else:
            groups.append([r])
    inunit = {i: u for u in units if u["kind"] == "scout" for i in u["ref"]}
    new = []
    for g in groups:
        ids = sorted(r["case"] for r in g)
        have = next((inunit[i] for i in ids if i in inunit), None)
        if have:
            have["body"] += COMB_NOTE + "".join(
                f"- {r['case']}\n{comb_line(r)}"
                for r in sorted(g, key=lambda r: r["case"])
            )
            continue
        ids = [i for i in ids if i in by]
        if not ids:
            continue
        c0 = by[ids[0]]
        more = f" and {len(ids) - 1} more" if len(ids) > 1 else ""
        new.append(
            {
                "kind": "scout",
                "ref": ids,
                "title": f"{c0['freq']:.3f} MHz toward {c0['star']}{more} "
                "(comb of lines toward other stars)",
                "body": "## Inputs\n\n"
                + "".join(
                    signal_block(by[i], pos, f"{WEB}/e/{i}/") + comb_line(_comb(i))
                    for i in ids
                )
                + COMB_NOTE
                + "\n## What to do\n\n"
                + SCOUT_ASK
                + COMB_ASK,
            }
        )
    return units + new


# Open groups of the blind search of galaxies (tools/bl_extra.py), outside the
# satellite bands, each as (title, [(galaxy, MHz)], what we already hold).
# The text is ours, from cases/bl_extra/xcheck (2026-12-14); the lines come
# from site_data/blind.json when the units are written.
_CAT = (
    "The survey's catalogue of signals toward stars (hit tables of Price et al. "
    "2020; Green Bank, January 2016 to November 2018) "
)
BLIND_GROUPS = [
    (
        "1712.48 to 1712.52 MHz toward Andromeda I (14 lines, 2018)",
        [("AND_I", 1712.5)],
        "Fourteen lines within 37 kHz, each with its own drift (-1.3 to +4.3 Hz/s), "
        "in one observation. "
        + _CAT
        + "holds about 460 hits within 50 kHz, nearly all at 1712.4925 to 1712.4975 "
        "MHz in 2016, but none within 1 kHz of any of these lines; the nearest is "
        "7.8 kHz away. No other galaxy observation of our search covered this "
        "frequency. 1710 to 1780 MHz is a mobile broadband uplink band (AWS).",
    ),
    (
        "1774.97 to 1775.04 MHz toward Messier 59 (10 lines, 2020)",
        [("MESSIER59", 1775.0)],
        "Ten lines within 67 kHz in one observation, drifts -1.3 to +1.9 Hz/s. "
        + _CAT
        + "lists signals within 1 kHz of these lines toward 95 stars on 29 days of "
        "2016, and within 10 kHz toward 360 stars on 80 days (2016 and 2017): the "
        "frequency was in use then. Two other galaxy observations of our search "
        "covered it and found no line within 100 kHz. 1710 to 1780 MHz is a mobile "
        "broadband uplink band (AWS).",
    ),
    (
        "1121.98 MHz toward NGC 185 and UGC 4879 (2019, 2021)",
        [("NGC0185", 1121.98), ("UGC04879", 1121.985)],
        "The same frequency in two observations of two galaxies. The NGC 185 line "
        "does not drift; the UGC 4879 line, measured again, drifts -4.6 Hz/s. "
        + _CAT
        + "lists signals within 1 kHz toward 72 stars on 12 days (2016 and 2017). "
        "Two other galaxy observations of our search (Messier 86, NGC 6503) hold 15 "
        "lines within 10 kHz, the nearest 0.24 kHz away, all closed by rule D1 "
        "(present off the galaxy too). 960 to 1164 MHz is aeronautical "
        "radionavigation.",
    ),
    (
        "1889.98 and 1890.03 MHz toward IC 342 and NGC 3226 (2020, 2022)",
        [("IC0342", 1889.98), ("NGC3226", 1890.03)],
        "Two lines toward NGC 3226 (2022) and one toward IC 342 (2020, found twice "
        "by the search), 55 kHz apart, with almost no drift. "
        + _CAT
        + "lists signals within 1 kHz of them toward 38 stars on 15 days of 2016. "
        "Three other galaxy observations of our search (Maffei 2, NGC 2403, NGC "
        "4244) hold 29 lines within 10 kHz, the nearest 0.07 kHz away, all closed "
        "by rule D1. 1850 to 1915 MHz is a mobile broadband uplink band (PCS).",
    ),
    (
        "1661.955 MHz toward Andromeda I (2018)",
        [("AND_I", 1661.955)],
        "Two lines 2.6 kHz apart in one observation, with almost no drift (the "
        "search found one of them twice). "
        + _CAT
        + "has nothing within 1 kHz and one star within 10 kHz. The observation of "
        "Messier 59 a year later, on the same recorder node, holds 4 lines 1.2 to "
        "2.3 kHz away, closed by rule D1. 1660 to 1670 MHz is reserved for radio "
        "astronomy: nothing should transmit there.",
    ),
    # added 2026-12-17: the open groups outside the satellite bands that had
    # no unit; counts from the hit tables and the ledger that day
    (
        "1856.43 MHz toward Andromeda XI (6 lines, 2018)",
        [("AND_XI", 1856.43)],
        "Six lines within 20 kHz in one observation, with almost no drift. "
        + _CAT
        + "lists signals within 1 kHz of them toward 1,005 stars on 111 days "
        "(2016 to 2018): the frequency was in common use then. No other galaxy "
        "observation of our search holds a line within 10 kHz. 1850 to 1915 MHz is "
        "a mobile broadband uplink band (PCS).",
    ),
    (
        "1658.84 MHz toward Leo A (2021)",
        [("LEOA", 1658.84)],
        "One line, the strongest open line of the search (S/N 274), with almost "
        "no drift (+0.01 Hz/s). Each off scan holds a stronger line of another "
        "drift beside the predicted place, so those scans are not counted. "
        + _CAT
        + "lists signals within 1 kHz toward 2 stars on 2 days of 2016, and within "
        "10 kHz toward 124 stars on 22 days (2016 and 2017); the nearest is 0.42 "
        "kHz away. No other galaxy observation of our search holds a line within "
        "10 kHz. 1626.5 to 1660.5 MHz is a mobile satellite uplink band (Inmarsat "
        "user terminals, including aircraft and ships).",
    ),
    (
        "1830.55 MHz toward NGC 4239 (2022)",
        [("NGC4239", 1830.55)],
        "One line, drifting +0.11 Hz/s. "
        + _CAT
        + "lists signals within 1 kHz toward 1 star on 1 day of 2016, and within "
        "10 kHz toward 6 stars on 3 days (2016 and 2018); the nearest is 0.81 kHz "
        "away. No other galaxy observation of our search holds a line within 10 "
        "kHz. 1780 to 1850 MHz is federal fixed and mobile, with space operations "
        "uplinks at 1761 to 1842 MHz.",
    ),
    (
        "1133.01 MHz toward DW1 (2022)",
        [("DW1", 1133.0)],
        "One line, drifting -0.10 Hz/s. Green Bank's own RFI scan TRFI_101922_L1, "
        "taken 10.8 days later, shows a line 0.3 kHz from it (NRAO DRIFT); the "
        "code flags this and closes nothing. "
        + _CAT
        + "lists no signal within 1 kHz, and within 10 kHz toward 27 stars on 8 "
        "days of 2016; the nearest is 1.2 kHz away. No other galaxy observation of "
        "our search holds a line within 10 kHz. 960 to 1164 MHz is aeronautical "
        "radionavigation (DME and TACAN pulses).",
    ),
    (
        "1512.58 MHz toward Leo A (2021)",
        [("LEOA", 1512.58)],
        "One line, drifting +0.37 Hz/s, in the same observation as the 1658.84 "
        "MHz line of another unit. "
        + _CAT
        + "lists no signal within 1 kHz, and within 10 kHz one, toward 1 star in "
        "2016, 6.6 kHz away. No other galaxy observation of our search holds a "
        "line within 10 kHz. 1435 to 1525 MHz is aeronautical mobile telemetry "
        "(flight-test telemetry from aircraft).",
    ),
    (
        "1116.66 and 1116.68 MHz toward NGC 185 and UGC 4879 (2019, 2021)",
        [("NGC0185", 1116.656), ("UGC04879", 1116.676)],
        "One line toward each galaxy, 21 kHz apart, both with little drift (+0.01 "
        "and +0.08 Hz/s); the code says the NGC 185 line drifts like a transmitter "
        "on the ground. The same two galaxies hold the 1121.98 MHz lines of "
        "scout-32, 5.3 MHz higher. "
        + _CAT
        + "lists signals within 1 kHz of the UGC 4879 line toward 142 stars on 11 "
        "days (2016 and 2017), and none within 1 kHz of the NGC 185 line. Three "
        "other galaxy observations of our search (Messier 86, NGC 1052, NGC 6503) "
        "hold 30 lines within 10 kHz, the nearest 0.11 kHz away, all closed by rule "
        "D1. 960 to 1164 MHz is aeronautical radionavigation (DME and TACAN "
        "pulses).",
    ),
    (
        "1885.14 MHz toward NGC 4244 (2020)",
        [("NGC4244", 1885.14)],
        "One line, drifting -3.10 Hz/s. "
        + _CAT
        + "lists no signal within 10 kHz of it. No other galaxy observation of our "
        "search holds a line within 10 kHz. 1850 to 1915 MHz is a mobile broadband "
        "uplink band (PCS).",
    ),
    # added 2026-12-17 (third batch): the open groups inside satellite bands
    # that had no unit, one unit per observation block; counts from the hit
    # tables and the ledger that day
    (
        "1680.98 to 1683.34 MHz toward Andromeda I (6 lines, 2018)",
        [("AND_I", 1680.984), ("AND_I", 1681.295), ("AND_I", 1683.30)],
        "Six lines in three groups 2.4 MHz apart, from one observation block of "
        "15 December 2018, drifts -0.60 to +0.16 Hz/s; the code says the 1680.98 "
        "MHz pair drifts like a transmitter on the ground. Other lines toward "
        "Andromeda I at 1661.95 and 1712.48 MHz are scout-34 and scout-30. "
        + _CAT
        + "lists signals within 1 kHz of 1680.984 MHz toward 391 stars on 91 days, "
        "of 1681.295 MHz toward 44 stars on 29 days, and of the 1683.30 MHz group "
        "toward 3 stars on 2 days (2016 and 2017). One other galaxy observation of "
        "our search (Messier 59) holds 12 lines within 10 kHz of the 1683.30 MHz "
        "group, the nearest 0.51 kHz away, all closed. 1675 to 1695 MHz is the "
        "meteorological satellite downlink band (GOES); radiosondes use 1675 to "
        "1683 MHz.",
    ),
    (
        "1599.96 MHz toward NGC 720 (2 lines, 2022)",
        [("NGC720", 1599.964)],
        "Two lines 1.2 kHz apart, drifts -0.22 and +0.02 Hz/s, in one observation "
        "of 3 November 2022. A third line of the same observation, 1599.966 MHz, "
        "was closed by rule D1; whether that closure holds is refute-06. "
        + _CAT
        + "lists signals within 1 kHz toward 1,169 stars on 135 days (2016 to "
        "2018): the frequency was in common use. No other galaxy observation of "
        "our search holds a line within 10 kHz. 1559 to 1610 MHz is the "
        "radionavigation satellite band; GLONASS L1 uses 1598.1 to 1605.4 MHz.",
    ),
    (
        "1176.76 and 1177.01 MHz toward DW1 (2022)",
        [("DW1", 1176.756), ("DW1", 1177.010)],
        "Two lines 254 kHz apart, in one observation of 8 October 2022, both "
        "drifting -2.30 Hz/s. Another line of the same observation, 1176.585 MHz, "
        "was closed by rule D1; whether that closure holds is refute-07. "
        + _CAT
        + "lists signals within 1 kHz of each toward about 1,100 stars on 109 to "
        "114 days (2016 to 2018). Within 10 kHz of 1176.756 MHz one other galaxy "
        "observation of our search (NGC 636) holds one line, 8.87 kHz away, "
        "closed. 1164 to 1215 MHz is the radionavigation satellite band; GPS L5 "
        "and Galileo E5a use 1176.45 MHz.",
    ),
]
BLIND_ASK = (
    "For this unit take questions 2, 3 and 4 before 1. These lines were found "
    "by our own search, so no other survey lists them; and several lines a few "
    "kHz apart, each with its own drift, are most likely a transmitter near the "
    "telescope, an aircraft or a satellite.\n"
)


def blind_block(c):
    b = json.loads(
        (ROOT / "cases" / "evidence" / c["id"] / "evidence.json").read_text()
    )
    f = lambda role: ", ".join(
        f"{s['snr']:.0f}" + ("" if s["above"] else " (not above)")
        for s in c["scans"]
        if s["role"] == role and s.get("snr") is not None
    )
    p, g = b.get("pointing") or {}, b.get("geometry") or {}
    at = (
        f"RA {p['ra_hours'] * 15:.4f} deg, Dec {p['dec_deg']:+.4f} deg (file header), "
        f"elevation {g['elevation_deg']:.1f} deg, azimuth {g['azimuth_deg']:.1f} deg"
        if p.get("ra_hours") is not None and g.get("elevation_deg") is not None
        else "position not in our table"
    )
    return (
        f"- {c['id']}: galaxy {c['star'].replace('_', ' ')}, {at}\n"
        f"  frequency {c['freq']:.6f} MHz (topocentric, as measured), drift "
        f"{c['drift']:+.4f} Hz/s, start of scan {utc(c['mjd'])}, Green Bank Telescope, "
        f"band {c.get('band', '?')}\n"
        f"  S/N on the galaxy {f('ON')}; off it, on a star beside it, {f('OFF')}\n"
        f"  page: {WEB}/b/{c['id']}/\n"
    )


def twin(i, ids, by):
    """An earlier line of the unit that measured the same: the search found
    one line twice (two tracks that the measurement brought together)."""
    c = by[i]
    for j in ids[: ids.index(i)]:
        o = by[j]
        if (
            abs(o["freq"] - c["freq"]) < 2e-6
            and o["drift"] == c["drift"]
            and o["mjd"] == c["mjd"]
        ):
            return j
    return None


def blind_units(units):
    """Scout units for open groups of the blind search, after all the others
    so that no earlier unit changes its number."""
    p = SITE / "blind.json"
    if not (BLIND_GROUPS and p.exists()):
        return units
    d3 = json.loads(p.read_text())
    by = {c["id"]: c for c in d3["cases"]}
    for title, members, known in BLIND_GROUPS:
        ids = [
            i
            for g in d3["groups"]
            for i in g["cases"]
            if any(
                g["star"].upper() == t.upper()
                and g["freq"][0] - 0.1 <= m <= g["freq"][1] + 0.1
                for t, m in members
            )
        ]
        assert ids, f"no open line left for {title}"
        n = sum(1 for i in ids if not twin(i, ids, by))
        units.append(
            {
                "kind": "scout",
                "ref": list(ids),
                "title": title,
                "body": "## Inputs\n\n"
                f"Found by our own blind search of Breakthrough Listen's observations "
                f"of nearby galaxies ({WEB}/blind/), not taken from the survey's "
                f"catalogue. The three off scans point at stars beside the galaxy. "
                f"{n} line{'s' if n > 1 else ''}, strongest first "
                "within each observation; lines within 100 kHz of each other in one "
                "observation most likely have one source.\n\n"
                + "".join(
                    blind_block(by[i])
                    if not twin(i, ids, by)
                    else f"- {i}: the same line as {twin(i, ids, by)}, found twice by the "
                    "search\n"
                    for i in ids
                )
                + "\n"
                + known
                + "\n\n## What to do\n\n"
                + SCOUT_ASK
                + BLIND_ASK,
            }
        )
    return units


def refute_units(d):
    by = {c["id"]: c for c in d["cases"]}
    units = []
    for i in REFUTE:
        c = by[i]
        units.append(
            {
                "kind": "refute",
                "ref": [i],
                "title": f"Does the closure of {i} hold? ({c['star']}, {c['freq']:.3f} MHz)",
                "body": (
                    "## Inputs\n\n"
                    + signal_block(c, {}, f"{WEB}/c/{i}/").replace(
                        ", position not in our table", ""
                    )
                    + f"  closed by {c['rule']} on one reason (index 0 on the page):\n"
                    f"  {c['why'][0]}\n"
                    f"  the ledger as one file: {WEB}/data/ledger.json\n"
                    f"  the rules and their error rates: {WEB}/rules/\n\n"
                    "## What to do\n\nThe closure rests on one reason whose chance figure "
                    "is close to the 0.05 limit. Look at the page, the plot and the "
                    "per-scan numbers (the reason counts scans from 0 across all six; the "
                    "page's table counts from 1). Is the line off the star the same line as the one "
                    "on the star (frequency, drift, shape)? Is the chance figure computed "
                    "on a fair window? Is there a data problem? If the closure holds, say "
                    "so: that is a result too. Hand in where the code should measure "
                    "again; it decides.\n"
                ),
            }
        )
    return units


def blind_refute_units():
    """Refute units for closed lines of the blind search (BLIND_REFUTE in
    coldcase/site.py), numbered after the refute units of the stars."""
    p = SITE / "blind.json"
    if not p.exists():
        return []
    units = []
    for c in json.loads(p.read_text()).get("refute", []):
        i = c["id"]
        units.append(
            {
                "kind": "refute",
                "ref": [i],
                "title": f"Does the closure of {i} hold? ({c['star'].replace('_', ' ')}, "
                f"{c['freq']:.3f} MHz)",
                "body": (
                    "## Inputs\n\n"
                    "Found by our own blind search of Breakthrough Listen's observations "
                    f"of nearby galaxies ({WEB}/blind/), not taken from the survey's "
                    "catalogue. The three off scans point at stars beside the galaxy.\n\n"
                    + blind_block(c).replace(", position not in our table", "")
                    + f"  closed by {c['rule']} on one reason (index 0 on the page):\n"
                    f"  {c['why'][0]}\n"
                    f"  the search as one file: {WEB}/data/blind.json\n"
                    f"  the rules and their error rates: {WEB}/rules/\n\n"
                    "## What to do\n\nThe closure rests on one reason whose chance figure "
                    "is close to the 0.05 limit. Look at the page, the plot and the "
                    "per-scan numbers (the reason counts scans from 0 across all six; the "
                    "page's table counts from 1). Is the line off the galaxy the same line "
                    "as the one on it (frequency, drift, shape)? Is the chance figure "
                    "computed on a fair window? Is there a data problem? If the closure "
                    "holds, say so: that is a result too. Hand in where the code should "
                    "measure again; it decides.\n"
                ),
            }
        )
    return units


# Second-set cases closed by D8 on 2026-12-16, the first closures by that rule
SECOND_REFUTE = ["s3r092", "s3r236"]


def second_refute_units(d2):
    """Refute units for the closures by D8 (a line elsewhere in the band that
    rises and falls with the signal is itself closed), numbered last."""
    by = {c["id"]: c for c in d2["cases"]}
    units = []
    for i in SECOND_REFUTE:
        c = by[i]
        units.append(
            {
                "kind": "refute",
                "ref": [i],
                "title": f"Does the closure of {i} by D8 hold? ({c['star']}, "
                f"{c['freq']:.3f} MHz)",
                "body": (
                    "## Inputs\n\n"
                    + signal_block(c, {}, f"{WEB}/s/{i}/").replace(
                        ", position not in our table", ""
                    )
                    + f"  closed by {c['rule']} (index 0 on the page):\n"
                    f"  {c['why'][0]}\n"
                    f"  the set as one file: {WEB}/data/second.json\n"
                    f"  the rules and their error rates: {WEB}/rules/\n\n"
                    "## What to do\n\nThis case met the written definition of a "
                    "candidate until rule D8 closed it, the first closure by that "
                    "rule. D8 finds lines elsewhere in the band whose strength rises "
                    "and falls with the signal across the six scans, measures each as "
                    "a case of its own, and closes the signal when one of them is "
                    "itself closed as local. Is the companion the same source as the "
                    "signal (same scans, same drift behaviour, a plausible frequency "
                    "relation), or could two unrelated lines rise and fall together "
                    "by chance or because of the receiver? Is the companion's own "
                    "closure sound? If the closure holds, say so: that is a result "
                    "too. Hand in where the code should measure again; it decides.\n"
                ),
            }
        )
    return units


# Third batch, 2026-12-17: drawn by the rules in docs/notebook.md that day
SECOND_SCOUT = [
    ["s3r128", "s3r133"],
    ["s3r066", "s3r045"],
    ["s3r014", "s3r062"],
    ["s3r025", "s3r011"],
    ["s3r143", "s3r112"],
]
THIRD_SCOUT = [
    "s4a156",
    "s4a073",
    "s4a311",
    "s4a375",
    "s4a303",
    "s4a386",
    "s4a197",
    "s4a289",
]
THIRD_REFUTE = ["s4a261", "s4a031", "s4a112"]


def set_context(c):
    """What the case page already says, as lines for a unit."""
    a = (c.get("detail") or {}).get("allocation") or []
    out = [
        f"  other stars in the survey's hit tables: {c['others_1khz']} within 1 kHz, "
        f"{c['others_10khz']} within 10 kHz",
        f"  other observations of this star: {c['repeat']}",
        f"  other stars that session: {c['session']}",
    ]
    if a:
        out.append(
            "  allocation: "
            + "; ".join(f"{x['lo']:g} to {x['hi']:g} MHz, {x['service']}" for x in a)
        )
    out += [f"  note: {f}" for f in c["flags"]]
    return "\n".join(out) + "\n"


def set_scout_units(d2, d4, pos, units):
    """Scout units for open cases of the second and third sets, after all the
    others so that no earlier unit changes its number."""
    by = {c["id"]: c for c in d2["cases"] + d4["cases"]}
    for ids in SECOND_SCOUT + [[i] for i in THIRD_SCOUT]:
        cs = [by[i] for i in ids]
        assert all(c["status"] == "open" for c in cs), ids
        third = cs[0]["set"] == "third"
        page = "t" if third else "s"
        f0, f1 = min(c["freq"] for c in cs), max(c["freq"] for c in cs)
        fr = f"{f0:.3f}" if f1 - f0 < 0.0005 else f"{f0:.3f} to {f1:.3f}"
        stars = sorted({c["star"] for c in cs})
        what = (
            "Above its controls in the scan where the survey found it, and not "
            "closed by any rule we run. Rule D4 closes a line as a burst when half "
            "or more of its track's power sits in one time sample and nothing of the "
            "track stands above its controls without that sample; the notes say how "
            "close this one comes."
            if third
            else (
                "Lines within 100 kHz of each other toward "
                + (f"{len(stars)} stars" if len(stars) > 1 else "one star")
                + ", none closed by the rules we run; a line lies at the predicted "
                "place in at least one off-star scan, which our rule does not count "
                "as enough to close it."
            )
        )
        units.append(
            {
                "kind": "scout",
                "ref": ids,
                "title": f"{fr} MHz toward {' and '.join(stars)} "
                f"({'third' if third else 'second'} set)",
                "body": "## Inputs\n\n"
                + "".join(
                    signal_block(c, pos, f"{WEB}/{page}/{c['id']}/") + set_context(c)
                    for c in cs
                )
                + f"  the set as one file: {WEB}/data/{'third' if third else 'second'}.json\n"
                + "\n"
                + what
                + "\n\n## What to do\n\n"
                + SCOUT_ASK,
            }
        )
    return units


def third_refute_units(d4):
    """Refute units for closures by D4 nearest its threshold."""
    by = {c["id"]: c for c in d4["cases"]}
    units = []
    for i in THIRD_REFUTE:
        c = by[i]
        units.append(
            {
                "kind": "refute",
                "ref": [i],
                "title": f"Does the closure of {i} by D4 hold? ({c['star']}, "
                f"{c['freq']:.3f} MHz)",
                "body": (
                    "## Inputs\n\n"
                    + signal_block(c, {}, f"{WEB}/t/{i}/").replace(
                        ", position not in our table", ""
                    )
                    + f"  closed by {c['rule']} (index 0 on the page):\n"
                    f"  {c['why'][0]}\n"
                    f"  the set as one file: {WEB}/data/third.json\n"
                    f"  the rules and their error rates: {WEB}/rules/\n\n"
                    "## What to do\n\nRule D4 closes a line when half or more of "
                    "its track's power sits in one time sample of the scan and the "
                    "track does not stand above its controls without that sample: a "
                    "burst, "
                    "which a steady transmitter far away would not make. This closure "
                    "is one of the three nearest that threshold. Is the burst real, "
                    "or could a steady line look like this, for example by drifting "
                    "out of the measured track, by a gap or glitch in the data, or by "
                    "scintillation? Is there a sample where the code should measure "
                    "the track again? If the closure holds, say so: that is a result "
                    "too. Hand in where the code should measure again; it decides.\n"
                ),
            }
        )
    return units


# The closures nearest the limit of the rule that made them, two of each part
# of the rules where there are two (2026-12-22, by the corrected D1). Every one
# rests on one reason, and its cutouts are on disk.
LIMIT_REFUTE = [
    ("s3r176", "crowded"),
    ("s4a256", "crowded"),
    ("q00522", "stack"),
    ("s4a354", "stack"),
    ("s4a398", "margin"),
    ("s3r029", "wide"),
    ("s4a238", "wide"),
    ("q00123", "flash"),
    ("q00276", "share"),
    ("s3r025", "tooth"),
]
LIMIT_ASK = {
    "crowded": "This part of D1 closes a line when a line of S/N 8 or more sits at the "
    "predicted place in an off-star scan and an unrelated line that close is unlikely: "
    "a chance under 0.05. This one is just under. Is the line off the star the same "
    "line as the one on it (frequency, drift, shape)? Is the chance computed on a fair "
    "stretch of the band?",
    "stack": "This part of D1 adds the three off-star scans along the predicted track "
    "and closes the line when the sum stands more than 1.0 above the strongest control "
    "window. This one passes by little. Does the excess belong to this line, or to a "
    "neighbour or a crowded band under the track? Does one scan make the whole sum?",
    "margin": "This part of D1 closes a line when its track in one off-star scan stands "
    "1.5 or more above the strongest control window. This one passes by 0.1. Is there a "
    "line in that scan, or a chance peak or a neighbour that the track crosses?",
    "wide": "This part of D1 closes a line when an off-star scan holds a line at the "
    "same drift within 300 Hz (or 1,000 Hz) of the predicted place. It was corrected on "
    "2026-12-22, after two hand-ins of this Desk showed that it could count a neighbour. "
    "Is the off-star line this line, moved, or another one? Does it also stand at that "
    "distance in the on-star scans, perhaps too weak for the search to list it?",
    "flash": "This part of D4 closes a line when nothing is left of its track above the "
    "control windows once the strongest time sample is taken out. Here what is left "
    "misses the strongest control by very little. Is it a flash, or a steady or varying "
    "line with one bright sample? Is the strongest control window a fair yardstick, or "
    "does it hold a line of its own?",
    "share": "This part of D4 closes a line when half or more of its track's power sits "
    "in one time sample and the track does not stand above its controls without it. "
    "This one is at 51%. Is the burst real, or could a steady line look like this, for "
    "example by drifting out of the measured track, by a glitch, or by scintillation?",
    "tooth": "D14 closes a line that is one tooth of a comb of evenly spaced lines when "
    "the comb is there off the star too. The share of places on the comb as bright as "
    "the line must be 2.0% or less; this one is at that limit. Is the line on the comb "
    "in its own scan and off the star, and is it the same comb? A window can hold two.",
}


def limit_refute_units(*sets):
    """Refute units for LIMIT_REFUTE, numbered last."""
    folder = {"q": ("c", "ledger"), "s3r": ("s", "second"), "s4a": ("t", "third")}
    by = {c["id"]: c for d in sets for c in d["cases"]}
    units = []
    for i, part in LIMIT_REFUTE:
        c = by[i]
        if c["status"] != "closed":
            continue  # reopened since, by its own unit: handed_out keeps that one
        assert len(c["why"]) == 1, (i, c["why"])
        page, data = folder["q" if i[0] == "q" else i[:3]]
        units.append(
            {
                "kind": "refute",
                "ref": [i],
                "title": f"Does the closure of {i} by {c['rule']} hold? ({c['star']}, "
                f"{c['freq']:.3f} MHz)",
                "body": (
                    "## Inputs\n\n"
                    + signal_block(c, {}, f"{WEB}/{page}/{i}/").replace(
                        ", position not in our table", ""
                    )
                    + f"  closed by {c['rule']} on one reason (index 0 on the page):\n"
                    f"  {c['why'][0]}\n"
                    f"  the set as one file: {WEB}/data/{data}.json\n"
                    f"  the rules and their error rates: {WEB}/rules/\n\n"
                    f"## What to do\n\n{LIMIT_ASK[part]} "
                    "The reason counts scans from 0 across all six; the page's table "
                    "counts from 1. If the closure holds, say so: that is a result too. "
                    "Hand in where the code should measure again; it decides.\n"
                ),
            }
        )
    return units


# Added 2026-12-25. Open events of the first set with no unit, in the order of
# the open board, leaving out the 21 that the read units show blinded.
MORE_SCOUT = [
    "q00613", "q00122", "q00709", "q00167", "q00481", "q00749", "q00548",
    "q00731", "q00609", "q00625", "q00565", "q00072", "q00046", "q00760",
    "q00756", "q00622", "q00252", "q00511", "q00759", "q00419",
]  # fmt: skip
MORE_NOTE = {
    "q00613": "\nClosed by D7 until 2026-12-25, then reopened by hand. D7 had "
    "counted a line in two scans of other stars, 18 and 24 minutes later, as two "
    "matches. That line sat 81 and 67 Hz below this one; a line with this one's "
    "drift would have been 145 and 193 Hz above by then. It is probably one "
    "other line seen twice.\n",
}


def more_scout_units(d, pos, units):
    """MORE_SCOUT as scout units, numbered after those already in the list."""
    by = {c["id"]: c for c in d["cases"]}
    seen = {r for u in units for r in u["ref"]}
    for i in MORE_SCOUT:
        if i in seen:
            continue
        c = by[i]
        assert c["status"] == "open", (i, c["status"])
        units.append(
            {
                "kind": "scout",
                "id": f"scout-{len(units) + 1:02d}",
                "ref": [i],
                "title": f"{c['freq']:.3f} MHz toward {c['star']} (open event)",
                "body": "## Inputs\n\n"
                + signal_block(c, pos, f"{WEB}/e/{i}/")
                + MORE_NOTE.get(i, "")
                + "\n## What to do\n\n"
                + SCOUT_ASK,
            }
        )
    return units


# The closures by D6, which no unit had challenged: one unit per star.
D6_REFUTE = [
    ["q00373", "q00225", "q00238", "q00374", "q00226", "q00239", "q00227"],
    ["q00380", "q00339"],
    ["q00510", "q00673"],
    ["q00661"],
]
D6_ASK = (
    "D6 closes two or more lines of one scan that sit at different whole multiples "
    "of one clock rate, all the same fraction off nominal: harmonics of a single "
    "oscillator. It tries every whole number of MHz from 4 to 50 as the rate, lets "
    "the oscillator sit up to 200 ppm off, and asks the lines to agree within "
    "0.3 ppm. No unit has challenged a closure by D6 before. Do the lines fit "
    "this clock rate only, or others as well? Is the chance figure fair for the "
    "number of rates and multiples tried? Is each line there off the star too, as "
    "an oscillator at the telescope would be, or only on it? Do the lines of one "
    "reason drift alike and vary alike from scan to scan?"
)


def d6_refute_units(d):
    """Refute units for D6_REFUTE, numbered last."""
    by = {c["id"]: c for c in d["cases"]}
    units = []
    for ids in D6_REFUTE:
        cs = [by[i] for i in ids if by[i]["status"] == "closed"]
        if len(cs) < len(ids):
            continue  # one was reopened since: handed_out keeps the unit as it was
        for c in cs:
            assert c["rule"] == "D6" and len(c["why"]) == 1, (c["id"], c["why"])
        c = cs[0]
        title = (
            f"Does the closure of {c['id']} by D6 hold? ({c['star']}, {c['freq']:.3f} MHz)"
            if len(cs) == 1
            else f"Do the {len(cs)} closures by D6 toward {c['star']} hold? "
            "(harmonics of one oscillator)"
        )
        units.append(
            {
                "kind": "refute",
                "ref": list(ids),
                "title": title,
                "body": (
                    "## Inputs\n\n"
                    + "".join(
                        signal_block(c, {}, f"{WEB}/c/{c['id']}/").replace(
                            ", position not in our table", ""
                        )
                        + "  closed by D6 on one reason (index 0 on the page):\n"
                        f"  {c['why'][0]}\n"
                        for c in cs
                    )
                    + f"\nThe ledger as one file: {WEB}/data/ledger.json\n"
                    f"The rules and their error rates: {WEB}/rules/\n\n"
                    f"## What to do\n\n{D6_ASK} "
                    + (
                        ""
                        if len(cs) == 1
                        else "Name one of the lines above as `case` in your hand-in. "
                    )
                    + "The page's scan table counts from 1. If the closure holds, say "
                    "so: that is a result too. Hand in where the code should measure "
                    "again; it decides.\n"
                ),
            }
        )
    return units


# Added 2026-12-27. The closures by D7 and by D2, which no unit had
# challenged: one unit per star and reason.
RULE_REFUTE = [
    (["s3r076"], "session"),
    (["s3r093"], "session"),
    (["s3r139", "s3r203"], "session"),
    (["s3r206"], "session"),
    (["s3r232"], "session"),
    (["s4a068"], "session"),
    (["s4a174"], "session"),
    (
        [
            "q00012",
            "q00013",
            "q00014",
            "q00015",
            "q00016",
            "q00017",
            "q00018",
            "q00019",
            "q00377",
            "q00378",
        ],
        "comb",
    ),
    (["q00707"], "spur"),
    (["s4a314"], "spur"),
]
RULE_ASK = {
    "session": "D7 closes a line found again at the same telescope frequency (within "
    "300 Hz), at the same drift, while the telescope pointed at other stars within "
    "half an hour, standing 1.5 or more above the control windows in two scans or "
    "more, when that many chance matches are unlikely: under 0.05. No unit has "
    "challenged a closure by D7 before, and our own check of 25 December found the "
    "rule weaker than it states (docs/notebook.md in the repository): placed at "
    "shifted frequencies it passes at 0.55% of places, more than its chance figure "
    "allows, because neighbouring scans are not independent; and one closure, "
    "q00613, was reopened when its two matches proved to be one faint line running "
    "through two neighbouring scans. Are the matches here separate detections, or "
    "one line running through neighbouring scans? Does each sit where this line's "
    "own drift would put it by then, or tens of hertz away? Is the chance figure "
    "fair for scans taken minutes apart with one receiver? Is the line there in "
    "this event's own off-star scans too?",
    "comb": "D2 closes the lines of an event when at least 80% of them (three at "
    "least) sit at whole multiples of one spacing, within 120 Hz, and that spacing "
    "is a round clock rate: here 2^17 Hz. The last two lines above were closed "
    "later, for sitting on the same comb 4 and 5 teeth below it. No unit has "
    "challenged a closure by D2 before. Do the lines fit this spacing only, or "
    "others as well? With up to 24 multiples tried for each pair of lines, how "
    "likely is such a fit by chance? Is the comb there off the star too, as a "
    "transmitter near the telescope would be, or only on it? Do the two lines "
    "joined later fit as well as the first eight?",
    "spur": "This part of D2 closes a line that is one tooth of a comb of much "
    "stronger lines: lines at least 10 times stronger, of the same drift, at whole "
    "multiples of a round clock rate from it in its scan, and there off the star "
    "too. No unit has challenged a closure of this kind before. Are the stronger "
    "lines really at whole multiples, and of this rate only? How many lines of "
    "that scan would fit such a grid by chance? Do the stronger lines drift and "
    "vary as this line does? Is this line itself there off the star, as the "
    "stronger ones are?",
}


def rule_refute_units(*sets):
    """Refute units for RULE_REFUTE, numbered last."""
    folder = {"q": ("c", "ledger"), "s3r": ("s", "second"), "s4a": ("t", "third")}
    by = {c["id"]: c for d in sets for c in d["cases"]}
    units = []
    for ids, part in RULE_REFUTE:
        cs = [by[i] for i in ids if by[i]["status"] == "closed"]
        if len(cs) < len(ids):
            continue  # one was reopened since: handed_out keeps the unit as it was
        rule = cs[0]["rule"]
        for c in cs:
            assert c["rule"] == rule and len(c["why"]) == 1, (c["id"], c["why"])
        c = cs[0]
        page, data = folder["q" if c["id"][0] == "q" else c["id"][:3]]
        title = (
            f"Does the closure of {c['id']} by {rule} hold? ({c['star']}, "
            f"{c['freq']:.3f} MHz)"
            if len(cs) == 1
            else f"Do the {len(cs)} closures by {rule} toward {c['star']} hold?"
        )
        units.append(
            {
                "kind": "refute",
                "ref": list(ids),
                "title": title,
                "body": (
                    "## Inputs\n\n"
                    + "".join(
                        signal_block(c, {}, f"{WEB}/{page}/{c['id']}/").replace(
                            ", position not in our table", ""
                        )
                        + f"  closed by {rule} on one reason (index 0 on the page):\n"
                        f"  {c['why'][0]}\n"
                        for c in cs
                    )
                    + f"\nThe set as one file: {WEB}/data/{data}.json\n"
                    f"The rules and their error rates: {WEB}/rules/\n\n"
                    f"## What to do\n\n{RULE_ASK[part]} "
                    + (
                        ""
                        if len(cs) == 1
                        else "Name one of the lines above as `case` in your hand-in. "
                    )
                    + "The page's scan table counts from 1. If the closure holds, say "
                    "so: that is a result too. Hand in where the code should measure "
                    "again; it decides.\n"
                ),
            }
        )
    return units


# Added 2026-12-27. Closed lines of the second set that the survey's hit
# tables hold toward the most other stars: local interference by D1, with no
# emitter named. One scout unit per frequency, numbered after all the others.
IDENTIFY = [
    ["s3r280", "s3r227", "s3r168"],
    ["s3r272", "s3r212", "s3r173"],
    ["s3r165", "s3r129", "s3r158"],
    ["s3r007", "s3r026", "s3r057", "s3r087"],
    ["s3r151"],
    ["s3r271"],
    ["s3r199"],
    ["s3r122", "s3r263"],
]
IDENTIFY_ASK = """\
The line is closed: it is there off the star too, so it is interference at or
near the telescope. What emits it is not known. Questions, in this order; stop
when one is answered with a source:
1. Is there a known or licensed transmitter at this frequency that the Green
   Bank Telescope (38.433 N, 79.840 W, inside the US National Radio Quiet
   Zone) could see at these dates? US and international allocation tables,
   licence databases, published interference surveys at Green Bank.
2. Is there a satellite or spacecraft downlink at this frequency then?
   Published frequency lists of missions and satellite systems.
3. Is there a known artefact of the telescope's receivers or of the
   Breakthrough Listen backend at this frequency (for example a clock
   harmonic or a known spur)? Published instrument papers and RFI reports.
"""


def identify_units(d2, pos, units):
    """IDENTIFY as scout units, numbered after those already in the list."""
    by = {c["id"]: c for c in d2["cases"]}
    seen = {r for u in units for r in u["ref"]}
    for ids in IDENTIFY:
        if seen & set(ids):
            continue
        cs = [by[i] for i in ids]
        assert all(c["status"] == "closed" and c["rule"] == "D1" for c in cs), ids
        f0, f1 = min(c["freq"] for c in cs), max(c["freq"] for c in cs)
        fr = f"{f0:.3f}" if f1 - f0 < 0.0015 else f"{f0:.3f} to {f1:.3f}"
        units.append(
            {
                "kind": "scout",
                "id": f"scout-{len(units) + 1:02d}",
                "ref": list(ids),
                "title": f"{fr} MHz, a closed line the survey holds toward many "
                "stars: name the emitter",
                "body": "## Inputs\n\n"
                + "".join(
                    signal_block(c, pos, f"{WEB}/s/{c['id']}/")
                    + "  other stars in the survey's hit tables: "
                    f"{c['others_1khz']} within 1 kHz, {c['others_10khz']} within "
                    "10 kHz\n"
                    f"  closed by D1: {c['why'][0].removeprefix('D1: ')}\n"
                    for c in cs
                )
                + f"  the set as one file: {WEB}/data/second.json\n"
                + "\n## What to do\n\n"
                + IDENTIFY_ASK,
            }
        )
    return units


# Added 2026-12-27. Reproduce units: the counts the site gives for one set,
# to be counted again from the set's public file.
REPRODUCE = [("ledger", ""), ("second", "second/"), ("third", "third/")]
REPRODUCE_WORDS = {
    "examined": "signals examined",
    "closed": "closed",
    "open": "open, the members of an open event among them",
    "no_data": "with no public data, counted neither as closed nor as open",
    "closed_local": "of the closed: shown to be local interference",
    "closed_burst": "of the closed: a burst, not a steady tone",
    "closed_none": "of the closed: no line found again, or no steady tone, and "
    "not shown to be local",
}


def reproduce_units():
    """The reproduce units handed out so far, then those of REPRODUCE that
    are not among them, with the counts as they are published today."""
    import desk_check

    units = handed_out("reproduce") if (SITE / "desk.json").exists() else []
    if "--recount" in sys.argv:
        # the published counts moved: a unit nobody has handed in or leased
        # (look at its issue first) gets today's
        done = ROOT / "desk" / "handins"
        units = [
            u
            for u in units
            if (done / u["id"]).exists()
            or u["values"] == desk_check.counted_now(u["ref"][0])
        ]
    seen = {r for u in units for r in u["ref"]}
    for name, page in REPRODUCE:
        if name in seen:
            continue
        v, label = desk_check.counted_now(name), desk_check.SETS[name]
        totals = json.loads((SITE / f"{name}.json").read_text())["totals"]
        assert v["closed"] == totals["closed"] and v["examined"] == totals["examined"]
        units.append(
            {
                "kind": "reproduce",
                "id": f"reproduce-{[n for n, _ in REPRODUCE].index(name) + 1:02d}",
                "ref": [name],
                "values": v,
                "title": f"Count again: {label} ({v['examined']} signals, "
                f"{v['closed']} closed, {v['open']} open)",
                "body": (
                    "## Inputs\n\n"
                    f"- the set's page: {WEB}/{page}\n"
                    f"- the set as one file: {WEB}/data/{name}.json (`cases` holds "
                    "one object per signal)\n"
                    f"- what the fields mean: {BLOB}/docs/dataset.md\n\n"
                    f'The site gives these counts for the set ("{label}") '
                    f"today, {datetime.now(UTC):%Y-%m-%d}:\n\n"
                    + "".join(f"  {k}: {v[k]}  ({REPRODUCE_WORDS[k]})\n" for k in v)
                    + "\n## What to do\n\n"
                    "Count each of these numbers again from the file, with a program "
                    "you write, and hand in your numbers under the same names. Do "
                    "not copy the numbers above or the file's `totals`: count the "
                    "objects in `cases`. In `method` say which field and which of "
                    "its values you counted for each number. If a number of yours "
                    "differs from ours, say so (`agrees` false) and name the ids "
                    "that make the difference: a difference you can show is the "
                    "best result this unit can have. In `notes`, list anything in "
                    "the file that contradicts itself or the page, such as a closed "
                    "signal with no reason or a reason that names another rule "
                    "than `rule` does.\n"
                ),
            }
        )
    return sorted(units, key=lambda u: u["id"])


def handed_out(kind):
    """The units of a kind already in the list, with the text they were handed
    out with. A refute unit is not written again from today's data: its case
    may have been reopened since, by that very unit."""
    units = [
        u
        for u in json.loads((SITE / "desk.json").read_text())["units"]
        if u["kind"] == kind
    ]
    for u in units:
        u["body"] = (UNITS / f"{u['id']}.md").read_text().split("\n\n", 2)[2]
        u["handed_out"] = True  # the closing notes are in that text already
    return units


def refutes(d, d2, d4):
    """The refute units handed out so far, then those of LIMIT_REFUTE that
    are not among them. With none handed out, all are written."""
    if not (SITE / "desk.json").exists():
        return number(
            refute_units(d)
            + blind_refute_units()
            + second_refute_units(d2)
            + third_refute_units(d4)
            + limit_refute_units(d, d2, d4)
            + d6_refute_units(d)
            + rule_refute_units(d, d2, d4)
        )
    units = handed_out("refute")
    seen = {r for u in units for r in u["ref"]}
    for u in (
        limit_refute_units(d, d2, d4)
        + d6_refute_units(d)
        + rule_refute_units(d, d2, d4)
    ):
        if not seen & set(u["ref"]):
            units.append({**u, "id": f"refute-{len(units) + 1:02d}"})
    return units


def number(units):
    n = {}
    for u in units:
        if "id" not in u:
            n[u["kind"]] = n.get(u["kind"], 0) + 1
            u["id"] = f"{u['kind']}-{n[u['kind']]:02d}"
    return units


def open_issues(units):
    subprocess.run(
        [
            "gh",
            "label",
            "create",
            "desk",
            "--repo",
            REPO,
            "--color",
            "0F6E6A",
            "--description",
            "A unit of the Cold Case desk",
            "--force",
        ],
        check=True,
    )
    for u in units:
        if u.get("issue"):
            continue
        body = (
            f"Unit file: {BLOB}/desk/units/{u['id']}.md\n\n"
            f'Instructions: {WEB}/join.txt\n\nComment "lease" to take it '
            f"(lapses after {LEASE_H} h with no pull request)."
        )
        r = subprocess.run(
            [
                "gh",
                "issue",
                "create",
                "--repo",
                REPO,
                "--title",
                f"{u['id']}: {u['title']}",
                # "desk" marks a unit; the other two are GitHub's own labels,
                # which is how agents looking for work find the issue
                "--label",
                "desk,help wanted,good first issue",
                "--body",
                body,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        u["issue"] = int(r.stdout.strip().rsplit("/", 1)[1])
        print(u["id"], "->", r.stdout.strip())


def main():
    d = json.loads((SITE / "ledger.json").read_text())
    d2 = json.loads((SITE / "second.json").read_text())
    ext = json.loads((ROOT / "cases" / "external.json").read_text())
    pos = positions()
    old = {}
    dj = SITE / "desk.json"
    if dj.exists():
        old = {u["id"]: u.get("issue") for u in json.loads(dj.read_text())["units"]}
    if KEY.exists() and "--fresh" not in sys.argv:
        # keep the labels and test signals already handed out
        private = json.loads(KEY.read_text())
        seed = private["seed"]
    else:
        private, seed = {}, secrets.randbits(64)
    rng = random.Random(seed)
    d4 = json.loads((SITE / "third.json").read_text())
    if dj.exists() and "--fresh" not in sys.argv:
        # a scout unit's case may have been closed or reopened since; someone
        # may be working on it, so its text stays
        units = handed_out("scout")
    else:
        units = number(
            set_scout_units(
                d2,
                d4,
                pos,
                blind_units(
                    comb_units(
                        d, d2, pos, ground_units(d, pos, scout_units(d, d2, ext, pos))
                    )
                ),
            )
        )
    more_scout_units(d, pos, units)
    identify_units(d2, pos, units)
    if not private.get("labels"):
        reads, labels = read_units(d, rng)
        private = {"seed": seed, "labels": labels}
    else:
        reads = handed_out("read")
    units += reads + refutes(d, d2, d4) + reproduce_units()
    for u in units:
        u["issue"] = old.get(u["id"])
    if "--issues" in sys.argv:
        open_issues(units)
    if UNITS.exists():
        for p in UNITS.glob("*.md"):
            p.unlink()
    UNITS.mkdir(parents=True, exist_ok=True)
    for u in units:
        (UNITS / f"{u['id']}.md").write_text(unit_md(u))
    dj.write_text(
        json.dumps(
            {
                "generated": datetime.now(UTC).strftime("%Y-%m-%d"),
                "lease_hours": LEASE_H,
                "units": [
                    {k: u.get(k) for k in ("id", "kind", "title", "ref", "issue")}
                    | ({"values": u["values"]} if u.get("values") else {})
                    for u in units
                ],
            },
            indent=1,
        )
    )
    KEY.write_text(json.dumps(private, indent=1))
    kinds = {}
    for u in units:
        kinds[u["kind"]] = kinds.get(u["kind"], 0) + 1
    print(len(units), "units:", kinds)


if __name__ == "__main__":
    main()
