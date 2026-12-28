"""The public, read-only site: every case of the queue on its own page.

Two steps, so that the pages can be rebuilt without the working folders:

  python -m coldcase.site export   ledger, evidence and hit tables -> site_data/
  python -m coldcase.site build    site_data/ -> site/
  python -m coldcase.site all      both
  python -m coldcase.site mirror /coldcase   site/ -> site_mirror/, for an
                                   address under a path (a second copy)

`export` needs cases/ and data/ (this machine). `build` needs only site_data/
and coldcase/site_templates/. Nothing is sent anywhere; publishing is a
separate, manual step.
"""

import html
import json
import math
import os
import re
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta

from . import positions
from .remote import ROOT

DATA = ROOT / "site_data"
OUT = ROOT / "site"
TPL = ROOT / "coldcase" / "site_templates"
EV = ROOT / "cases" / "evidence"
REPO = "https://github.com/luizpersechini/cold-case-seti"
F0, F1 = 1100.0, 2800.0
NAV = (
    ("signals", "/open/", "Signals"),
    ("decide", "/rules/", "How we decide"),
    ("sky", "/sky/", "Sky"),
    ("help", "/desk/", "Desk"),
    ("about", "/about/", "About"),
)
SECTION = {  # the page's key -> its section in the menu
    "open": "signals",
    "closed": "signals",
    "second": "signals",
    "third": "signals",
    "blind": "signals",
    "case": "signals",
    "rules": "decide",
    "atlas": "decide",
    "suspects": "decide",
    "errors": "decide",
    "sky": "sky",
    "desk": "help",
    "join": "help",
    "about": "about",
}
# the pages that left the main menu; their names repeat the home page's
# table of the four groups
SUBNAV = {
    "signals": (
        ("open", "/open/", "The 771, open"),
        ("closed", "/closed/", "The 771, closed"),
        ("second", "/second/", "Seen three times"),
        ("third", "/third/", "Just below the cut"),
        ("blind", "/blind/", "Galaxies, searched blind"),
    ),
    "decide": (
        ("rules", "/rules/", "Rules"),
        ("atlas", "/atlas/", "Atlas"),
        ("suspects", "/suspects/", "Usual suspects"),
        ("errors", "/errors/", "Errors"),
    ),
}
FONTS = (
    "ibm-plex-sans-latin-wght-normal.woff2",
    "ibm-plex-serif-latin-500-normal.woff2",
)
FOOT = (
    "Cold Case is run by one person with AI coding agents. Not affiliated with "
    "Breakthrough Listen, the SETI Institute or UC Berkeley. Data: Breakthrough "
    "Listen open data (Lebofsky et al. 2019) and the hit tables of Price et al. "
    "2020. Code under the MIT licence."
)
# Sets counted apart from the 771, each from one round of tools/s3_pilot.py,
# with its own ids, file, pages and counts. pool and drawn are what the draw's
# plan printed; they are checked against the run's report once it exists.
#   second  round 3: signals the catalogue lists in all three on-star scans
#   third   round 4: the class of the 771 at S/N 15 to under 25
SETS = {
    "second": {
        "prefix": "s3r",
        "pool": 8632,
        "drawn": 289,
        "day": "2026-12-09",  # the day the set was measured
        "report": "s3_round3.json",
        "pool_key": "of those, S/N 25 or more",
        "pages": "s",  # case pages at /s/<id>/
    },
    "third": {
        "prefix": "s4a",
        "pool": 895,
        "drawn": 400,
        "day": "2026-12-10",
        "report": "s4_round4.json",
        "pool_key": "the queue's filters, S/N 15 to under 25",
        "pages": "t",
    },
}
# The blind search of galaxies (tools/bl_extra.py): not drawn from the survey's
# catalogue, counted apart from everything else. Its report
# is written by `python tools/bl_extra.py report`; case pages at /b/<id>/.
BLIND = ROOT / "cases" / "bl_extra" / "report.json"
# True while tools/bl_extra.py run is going; the page says which
BLIND_RUNNING = True
# planned observations with no channel in the band searched (bl_extra.plan()
# gives them no blocks); the plan is fixed by its seed and the catalogue
BLIND_EMPTY = 58
# Closed lines of the blind search that the Desk asks about (refute units,
# tools/make_units.py): each closed by one reason whose chance is near 0.05,
# one line per group, cutouts in the cache, the five nearest the limit (ties
# by S/N on the galaxy), chosen on 2026-12-17. Closed blind lines get no page
# otherwise; these do, so the unit can point at one. Two of them, refute-09 and
# refute-10, are open again since 2026-12-22 and have their page as open lines.
BLIND_REFUTE = [
    "bx638545_1599609_h02",
    "bx96efee_1177734_h17",
    "bxace8d7_1889648_h11",
    "bx957624_1122070_h10",
    "bx57ea43_1775977_h08",
]
PRESENT_MARGIN = 1.5  # S/N over the strongest control for a line to count as present
GEO_NEAR_DEG = (
    0.5  # a beam this close to the geostationary belt is said on the case page
)
# set in build() from each set's test signals
MISSED = dict.fromkeys(SETS, "some of the")
REVIEW_URL = (
    "https://github.com/luizpersechini/cold-case-seti/blob/main/paper/REVIEW.md"
)
# What the blind review of 9 December found; hand-written, counts from paper/REVIEW.md
REVIEWED = (
    "Two blind reviews of this set (9 December) found the counts nearly right and our "
    "reading too kind. Each of the nine that pass the test has a line at the predicted "
    "place in at least one off-star scan, eight in all three; in those eight the third "
    "scan, in a crowded spectrum, keeps the case open, because the off-star rule takes "
    "the worst scan and not a joint chance. We read them as most likely local, which no "
    "rule says. Test signals shared by two cases of one download are now counted once. Not above its controls toward other stars is not "
    "absent: in most of those scans a line is there, under stronger control windows. "
    "Three of the nine sit in a feature at 2200.93 MHz that the survey's tables list "
    "toward about 2,000 other stars, a count made after they were seen; two others in "
    "it with the same pattern were closed. Counting every test signal placed on the "
    "star where any line was found, 27 of 512 were wrongly closed. The rules D6, D8 and "
    "D9 were run afterwards on the nine (16 December): D8 closed two, whose lines rise "
    "and fall with a line elsewhere in the band that is itself local. One of the two, "
    "HIP21402, is open again since 22 December: its companions had been closed by a part "
    "of D1 that counted chance wrongly. D14, written on "
    "21 December, closes three more, each one tooth of a comb of lines that is also there "
    "off the star. It closed a fourth, HIP12530, for a few hours: a blind review found "
    "that the comb off the star was another one, and the case is open again. Five stay "
    "open. "
    f'<a href="{REVIEW_URL}">The review</a>'
)
KINDS = {
    "local": "Shown to be local",
    "burst": "A burst, not a tone",
    "none": "Not found again",
    "no_data": "No public data",
}


def esc(x):
    return html.escape(str(x), quote=True)


# ---------------------------------------------------------------- export


def _date(mjd):
    t = datetime(1858, 11, 17) + timedelta(days=mjd)
    return t.strftime("%-d %b %Y, %H:%M UTC")


def _hms(s):
    h, m, x = re.match(r"(-?\d+)h(\d+)m([\d.]+)s", s).groups()
    return (int(h) + int(m) / 60 + float(x) / 3600) * 15


def _dms(s):
    sg, d, m, x = re.match(r"(-?)(\d+)d(\d+)m([\d.]+)s", s).groups()
    v = int(d) + int(m) / 60 + float(x) / 3600
    return -v if sg else v


def _stem(name):
    return name.rsplit("/", 1)[-1].split(".gpuspec")[0]


def _followed(cid):
    """{scan position: (S/N, Hz from the straight prediction)} of the scans the
    line was followed into sample by sample (coldcase/wander.py), for a case
    where an unrelated line is unlikely, taking all its scans together."""
    p = EV / cid / "wander.json"
    rec = json.loads(p.read_text()) if p.exists() else {}
    if not rec.get("closes"):
        return {}
    return {
        r["pos"]: (r["snr"], r["offset_from_prediction_hz"])
        for r in rec["scans"]
        if r["chance"] < 0.05
    }


def _scans(b, cid=None):
    out = []
    followed = _followed(cid) if cid else {}
    for s in b["scans"]:
        row = {"n": s["pos"] + 1, "role": s["role"], "source": s.get("source") or "?"}
        if "error" in s:
            row["error"] = True
            out.append(row)
            continue
        tr, cw = s.get("track") or {}, s.get("control_windows") or {}
        snr, mx = tr.get("snr"), cw.get("max_snr")
        above = s.get("track_exceeds_all_controls")
        if above is None:
            above = snr is not None and mx is not None and snr > mx
        row.update(snr=snr, ctrl=mx, above=bool(above))
        # the line is there, but not where a straight one would be
        far = followed.get(s["pos"])
        if far and not above and snr is not None and snr < far[0] / 3:
            row["followed"] = {"snr": round(far[0]), "off": round(far[1])}
        out.append(row)
    return out


def _base(cid, target, b, band_of):
    """What every case page shows, from the evidence bundle."""
    seed = b["seed"]
    row = next((s for s in b["scans"] if s["pos"] == seed.get("seed_pos")), None)
    scans = _scans(b, cid)
    on = [s.get("snr") or 0 for s in scans if s["role"] == "ON" and not s.get("error")]
    rec = bool(seed.get("recovered"))
    band = None
    for s in b["scans"]:
        band = band_of.get(_stem(s.get("url") or ""))
        if band:
            break
    f = seed["freq_mhz"] if rec and seed.get("freq_mhz") else b["case"]["freq_mhz"]
    st = b.get("off_scans_stacked") or {}
    l1, l10 = b.get("lookalikes_1khz") or {}, b.get("lookalikes_10khz") or {}
    return {
        "id": cid,
        "star": target,
        "freq": round(f, 6),
        "drift": round(seed["drift"], 4)
        if rec and seed.get("drift") is not None
        else None,
        "found_again": rec,
        "mjd": (row or {}).get("mjd") or b["case"]["mjd"],
        "band": band or ("L" if f < 1850 else "S"),
        "strongest": max(on, default=None),
        "scans": scans,
        "off_summed": [st.get("sum_track_snr"), st.get("control_sum_max")]
        if st
        else None,
        "others_1khz": l1.get("other_targets", 0),
        "others_10khz": l10.get("other_targets", 0),
    }


def _summary(cid, name):
    p = EV / cid / name
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text())["summary"]["text"]
    except (KeyError, ValueError):
        return None


def _json(cid, name):
    p = EV / cid / name
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except ValueError:
        return None


def detail(cid):
    """What an open case's page states beyond the ledger entry, from the
    files in cases/evidence/<id>/ (docs/design-handover/HANDOVER.md 6.2-6.4).
    A field the files do not hold is left out; the page then leaves out its
    sentence. The hit table S/N is added by _hit_snr()."""
    from . import positions

    ev = _json(cid, "evidence.json") or {}
    seed = ev.get("seed") or {}
    scans = ev.get("scans") or []
    sp = seed.get("seed_pos")
    ss = next((x for x in scans if x.get("pos") == sp), None)
    out = {}
    al = [
        {
            "lo": float(a["lo_mhz"]),
            "hi": float(a["hi_mhz"]),
            "kind": a.get("kind"),
            "service": a.get("service"),
        }
        for a in ev.get("allocation") or []
    ]
    if al:
        out["allocation"] = al
    k = _json(cid, "curvature.json")
    if k and k.get("times_sky") is not None:
        out["curvature"] = {"flag": bool(k.get("flag")), "times_sky": k["times_sky"]}
    if (
        ss
        and (ss.get("track_without_strongest_sample") or {}).get("share_of_full_snr")
        is not None
    ):
        out["share_of_full_snr"] = ss["track_without_strongest_sample"][
            "share_of_full_snr"
        ]
    t = _json(cid, "satellites.json")
    if t and t.get("closest"):
        c0 = t["closest"][0]
        win = t.get("window_s") or [None, None]
        out["satellite"] = {
            "name": c0["name"],
            "separation_deg": c0["separation_deg"],
            "seconds_from_peak": c0["seconds_from_peak"],
            "in_window": win[0] is not None
            and win[0] <= c0["seconds_from_peak"] <= win[1],
            "share_this_close": (t.get("summary") or {}).get("share_this_close"),
            "geo_belt_deg": t.get("geo_belt_deg"),
        }
    ns = [
        (x.get("control_windows") or {}).get("n")
        for x in scans
        if (x.get("control_windows") or {}).get("n")
    ]
    if ns:
        out["controls"] = [min(ns), max(ns)]
    r = _json(cid, "repeat.json")
    if r and r.get("summary"):
        out["repeat"] = {
            k: r["summary"].get(k) for k in ("outcome", "days_counted", "days_matched")
        }
    se = _json(cid, "session.json")
    if se and se.get("summary"):
        out["session"] = {
            k: se["summary"].get(k)
            for k in ("outcome", "scans_counted", "scans_matched")
        }
    pr = _json(cid, "probe_perm.json")
    if pr and pr.get("scans_used") is not None:
        out["probe"] = {
            "scans": pr["scans_used"],
            "standing_out": pr.get("scans_standing_out"),
        }
    src = {}
    if ss:
        src.update(
            url=ss.get("url"),
            scan=sp + 1,
            chan_hz=ss.get("chan_hz"),
            tsamp_s=ss.get("tsamp_s"),
            n_time=ss.get("n_time"),
        )
    if seed.get("catalogue_freq_mhz") is not None:
        src.update(
            catalogue_freq_mhz=seed["catalogue_freq_mhz"],
            catalogue_drift=None
            if seed.get("catalogue_drift") is None
            else round(seed["catalogue_drift"], 6),
        )
    target = (ev.get("case") or {}).get("target")
    pos = positions.at(target) if target else None
    if pos:  # the catalogue, never the file header (wrong for southern stars)
        src.update(ra_deg=round(pos[0], 6), dec_deg=round(pos[1], 6))
        hd = (ev.get("pointing") or {}).get("dec_deg")
        if hd is not None:
            src["header_dec_deg"] = hd
    if src:
        out["source"] = src
    return out


def _hit_snr(hits, cases):
    """The S/N of each case's line in the hit tables: the seed file's row at
    the catalogue frequency. One query for all."""
    want = []
    for c in cases:
        src = (c.get("detail") or {}).get("source") or {}
        if src.get("url") and src.get("catalogue_freq_mhz") is not None:
            want.append(
                (
                    c["id"],
                    _stem(src["url"].rsplit("/", 1)[-1]),
                    src["catalogue_freq_mhz"],
                )
            )
    if not want:
        return
    hits.execute(
        "create or replace temp table want (id varchar, stem varchar, f double)"
    )
    hits.executemany("insert into want values (?, ?, ?)", want)
    names = hits.sql("select file_id, name from scans").fetchall()
    stems = {}
    for fid, name in names:
        stems.setdefault(_stem(name), []).append(fid)
    hits.execute("create or replace temp table fid (stem varchar, file_id bigint)")
    hits.executemany(
        "insert into fid values (?, ?)",
        [(st, f) for _, st, _ in want for f in stems.get(st, [])],
    )
    got = dict(
        hits.sql(
            "select w.id, max(h.snr) from want w join fid using (stem) "
            "join hits h on h.file_id = fid.file_id and abs(h.freq - w.f) < 5e-7 group by w.id"
        ).fetchall()
    )
    for c in cases:
        if c["id"] in got:
            c["detail"]["source"]["hit_snr"] = round(float(got[c["id"]]), 2)


def _stars(hits, per):
    """Where each star sits: from the catalogue, since the file headers give
    a wrong declination for most stars south of the equator (positions.py).
    A star the catalogue lacks takes the header of its first scan."""
    rows = hits.sql(
        "select s.source, s.ra, s.dec from cadences c "
        "join scans s using(file_id) where c.pos % 2 = 0 "
        "order by s.mjd, s.source, s.ra, s.dec"
    ).fetchall()
    pos = {}
    for name, ra, dec in rows:
        cat = positions.at(name, 57800.0)
        at = cat or (_hms(ra), _dms(dec))
        pos.setdefault(name.upper(), (round(at[0], 2), round(at[1], 2)))
    out = []
    for k, (ra, dec) in sorted(pos.items()):
        out.append({"k": k, "ra": ra, "dec": dec, "cases": per.get(k, [])})
    return out


def _plots(ids):
    from PIL import Image

    dst = DATA / "plots"
    dst.mkdir(parents=True, exist_ok=True)
    n = 0
    for cid in ids:
        src, out = EV / cid / "waterfall.png", dst / f"{cid}.webp"
        if not src.exists():
            continue
        if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
            continue
        im = Image.open(src).convert("RGB")
        im.save(out, "WEBP", quality=60, method=4)
        n += 1
    # the six scan strips (coldcase/scanstrips.py), as they are; a strip no
    # longer drawn goes here too
    for cid in ids:
        for old in (
            sorted((dst / cid).glob("scan[1-6].webp")) if (dst / cid).is_dir() else []
        ):
            if not (EV / cid / old.name).exists():
                old.unlink()
        for src in sorted((EV / cid).glob("scan[1-6].webp")):
            out = dst / cid / src.name
            if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
                continue
            out.parent.mkdir(exist_ok=True)
            shutil.copy2(src, out)
    return n


def refresh_detail():
    """Only the "detail" field of the open cases of the 771 and of the sets,
    from cases/evidence/, written back into their files in site_data. Every
    other field and file stays as the last export left it."""
    import duckdb

    from . import db

    hits = duckdb.connect(str(db.DB_PATH), read_only=True)
    for name in ("ledger", *SETS):
        f = DATA / f"{name}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        opens = [c for c in d["cases"] if c["status"] in ("open", "member")]
        for c in opens:
            c["detail"] = detail(c["id"])
        _hit_snr(hits, opens)
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
        print(f"{name}: detail of {len(opens)} open cases")


def export():
    import duckdb

    from . import db, dossier, ledger

    led = sqlite3.connect(f"file:{ledger.PATH}?mode=ro", uri=True)
    hits = duckdb.connect(str(db.DB_PATH), read_only=True)
    band_of = {}
    for name, d in hits.sql("select name, dir from scans").fetchall():
        band_of[_stem(name)] = "L" if "Lband" in d else "S" if "Sband" in d else None

    cases = {}
    order = []
    for e in dossier.events(led):
        c = _base(e["id"], e["target"], e["bundle"], band_of)
        c.update(
            status="open",
            repeat=e["repeat"],
            session=e["session"],
            satellites=e["satellites"],
            probe=e["probe"],
            companions=e["companions"],
            flags=e["flags"],
            rfi_signs=e["rfi_signs"],
            members=[m[0] for m in e["members"]],
            detail=detail(e["id"]),
            readers=[
                {
                    "label": label,
                    "says": dossier._rating(v)[1],
                    "open": v.get("verdict") == "unresolved",
                    "text": v.get("rationale") or "",
                }
                for label, v in e["reads"]
            ],
        )
        cases[c["id"]] = c
        order.append(c["id"])

    q = led.execute(
        "select case_id, target, status, note, freq_mhz, drift, mjd from queue "
        "order by case_id"
    ).fetchall()
    for cid, target, status, note, f, drift, mjd in q:
        if cid in cases:
            continue
        p = EV / cid / "evidence.json"
        if not p.exists():
            cases[cid] = {
                "id": cid,
                "star": target,
                "status": "closed",
                "kind": "no_data",
                "freq": round(f, 6),
                "drift": None,
                "found_again": False,
                "mjd": mjd,
                "band": "L" if f < 1850 else "S",
                "strongest": None,
                "scans": [],
                "why": [note or "no public data"],
                "rule": None,
            }
            continue
        c = _base(cid, target, json.loads(p.read_text()), band_of)
        if status == "open_member":
            c.update(status="member", parent=note, detail=detail(cid))
        else:
            r = led.execute(
                "select verdict, evidence_refs, rationale from verdicts where "
                "case_id=? and agent='code' order by created desc limit 1",
                (cid,),
            ).fetchone()
            why = json.loads(r[1]) if r and r[1] else []
            # closed along with the strongest line of its event: the evidence
            # is that line's, and the page must say so
            ev_of = (
                re.search(r"this line belongs to the event of (\w+)", r[2] or "")
                if r
                else None
            )
            if ev_of:
                c["closed_with"] = ev_of.group(1)
            t = " | ".join(why)
            if note in ("rfi_probable", "rfi_identified"):
                kind = "local"
            elif note == "not_recovered" or "no tone at the catalogue position" in t:
                kind = "none"
            else:
                kind = "burst"
            m = re.match(r"(D\d+)", why[0]) if why else None
            c.update(
                status="closed",
                kind=kind,
                verdict=note,
                why=why,
                rule=m.group(1) if m else None,
                repeat=_summary(cid, "repeat.json"),
                session=_summary(cid, "session.json"),
                satellites=_summary(cid, "satellites.json"),
            )
        cases[cid] = c

    _hit_snr(hits, [c for c in cases.values() if c.get("detail")])
    per = defaultdict(list)
    for c in cases.values():
        per[c["star"].upper()].append(c["id"])
    stars = _stars(hits, per)
    missing = [k for k in per if k not in {s["k"] for s in stars}]
    assert not missing, missing

    ids = sorted(cases)
    tot = Counter(
        c["status"] if c["status"] != "closed" else c["kind"] for c in cases.values()
    )
    out = {
        "generated": datetime.now(UTC).strftime("%Y-%m-%d"),
        "totals": {
            "examined": len(ids),
            "open_events": tot["open"],
            "open_signals": tot["open"] + tot["member"],
            "closed": tot["local"] + tot["burst"] + tot["none"],
            "no_data": tot["no_data"],
            "local": tot["local"],
            "burst": tot["burst"],
            "none": tot["none"],
        },
        "open_order": order,
        "cases": [cases[i] for i in ids],
    }
    DATA.mkdir(exist_ok=True)
    (DATA / "ledger.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    (DATA / "stars.json").write_text(json.dumps(stars, ensure_ascii=False))
    extra = [i for name in SETS for i in export_set(led, band_of, name, hits)]
    extra += export_blind(band_of)
    n = _plots(ids + extra)
    print(out["totals"], f"; {len(stars)} stars; {n} plots written")


def export_blind(band_of):
    """The open cases of the blind search of galaxies, by group, written to
    site_data/blind.json from the search's own report. Returns their ids."""
    from . import triage

    if not BLIND.exists():
        return []
    r = json.loads(BLIND.read_text())
    listed = {c["case_id"]: c for c in r["open"]}
    cases, groups = [], []
    for g in r["open_groups"]:
        ids = sorted(g["cases"], key=lambda i: -listed[i]["snr"])
        groups.append(
            {
                "star": g["target"],
                "lines": g["lines"],
                "freq": g["freq_mhz"],
                "drift": [round(x, 4) for x in g["drift"]],
                "strongest": g["snr_max"],
                "rfi_signs": g["rfi_signs"],
                "satellite_band": triage.satellite_band(g["freq_mhz"][0]),
                "cases": ids,
            }
        )
        for cid in ids:
            b = json.loads((EV / cid / "evidence.json").read_text())
            c = _base(cid, g["target"], b, band_of)
            # the catalogue was not consulted for these, so it has no count
            del c["others_1khz"], c["others_10khz"]
            dec = triage.decide_case(cid)
            assert dec["status"] == "open", (cid, dec["status"])
            c.update(
                set="blind",
                status="open",
                flags=list(dec.get("flags", [])),
                rfi_signs=list(dec.get("rfi_signs", [])),
                members=[i for i in ids if i != cid],
                readers=[],
            )
            cases.append(c)
    tests = {t["kind"]: t for t in r["tests"]}
    sat = r["tests_in_satellite_bands"]
    sky = ("sky_persistent", "sky_intermittent")
    out = {
        "generated": r["generated"][:10],
        "totals": {
            "planned": r["planned"],
            "blocks": r["blocks_searched"],
            "blocks_before_fix": r["blocks_searched_before_fix"],
            "blocks_again": r["searched_again"]["blocks"],
            "cadences": r["cadences"],
            "galaxies": r["galaxies"],
            "lines": sum(r["cases"].values()),
            "closed": sum(n for k, n in r["cases"].items() if k.startswith("closed")),
            "open": len(cases),
            "groups": len(groups),
            "many": r["open_split"]["two_or_more_rfi_signs"],
            "in_satellite_bands": r["open_split"]["in_satellite_bands"],
        },
        "tests": {
            "sky": {
                "planted": sum(tests[k]["n"] for k in sky),
                "not_searched": sum(tests[k]["not_searched"] for k in sky),
                "found": sum(tests[k]["found"] for k in sky),
                "open": sum(tests[k]["open"] for k in sky),
            },
            "leak": {
                "planted": tests["leak"]["n"],
                "not_searched": tests["leak"]["not_searched"],
                "found": tests["leak"]["found"],
                "open": tests["leak"]["open"],
            },
            "sky_in_satellite_bands": {
                "planted": sum(sat[k]["planted"] for k in sky),
                "found": sum(sat[k]["found"] for k in sky),
            },
        },
        "groups": groups,
        "cases": cases,
        "refute": blind_refute(band_of),
    }
    (DATA / "blind.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print("blind search:", out["totals"])
    return [c["id"] for c in cases + out["refute"]]


def blind_refute(band_of):
    """The closed lines of BLIND_REFUTE, as closed cases with a page. Their
    status and reason come from the search's table in the ledger; they are
    not counted in the search's totals or drawn on its strip. One that was
    reopened is left out here: it is among the open lines."""
    from . import ledger

    led = sqlite3.connect(f"file:{ledger.PATH}?mode=ro", uri=True)
    out = []
    for cid in BLIND_REFUTE:
        row = led.execute(
            "select target, status, verdict, why from bl_extra where case_id=?",
            (cid,),
        ).fetchone()
        assert row, cid
        if row[1] == "open":
            continue
        target, _, verdict, why = row
        why = json.loads(why) if why and why.startswith("[") else [why or ""]
        b = json.loads((EV / cid / "evidence.json").read_text())
        c = _base(cid, target, b, band_of)
        del c["others_1khz"], c["others_10khz"]
        m = re.match(r"(D\d+)", why[0]) if why else None
        c.update(
            set="blind",
            status="closed",
            kind="local" if verdict in ("rfi_probable", "rfi_identified") else "none",
            verdict=verdict,
            why=why,
            rule=m.group(1) if m else None,
        )
        out.append(c)
    return out


def export_set(led, band_of, name, hits=None):
    """A set apart from the 771, written to site_data/<name>.json. Nothing of
    the 771 is read or changed. Returns the ids that have a page."""
    st = SETS[name]
    from . import dossier, triage

    try:
        rows = led.execute(
            "select case_id, target, freq_mhz, mjd, status, verdict, why from "
            "s3_pilot where case_id like ? order by case_id",
            (st["prefix"] + "%",),
        ).fetchall()
    except sqlite3.OperationalError:
        rows = []
    if not rows:
        return []
    cases, unread = [], 0
    for cid, target, f, mjd, status, verdict, why in rows:
        p = EV / cid / "evidence.json"
        if status == "no_data":
            cases.append(
                {
                    "id": cid,
                    "set": name,
                    "star": target,
                    "status": "closed",
                    "kind": "no_data",
                    "freq": round(f, 6),
                    "drift": None,
                    "found_again": False,
                    "mjd": mjd,
                    "band": "L" if f < 1850 else "S",
                    "strongest": None,
                    "scans": [],
                    "why": [why or "no public data"],
                    "rule": None,
                }
            )
            continue
        if status not in ("open", "closed") or not p.exists():
            unread += 1
            continue
        c = _base(cid, target, json.loads(p.read_text()), band_of)
        c["set"] = name
        why = json.loads(why) if why and why.startswith("[") else []
        flags, signs = [], []
        if status == "open":
            # the later rules, with whatever follow-up checks exist by now
            dec = triage.decide_case(cid)
            if dec["status"] != "open":
                status, verdict = "closed", dec["verdict"]
                why = list(dec["direct_evidence"])
            else:
                flags = list(dec.get("flags", []))
                signs = list(dec.get("rfi_signs", []))
        checks = {
            k: _summary(cid, f"{k}.json")
            for k in ("repeat", "session", "satellites", "sat_doppler")
        }
        if status == "open":
            c.update(
                status="open",
                flags=flags,
                rfi_signs=signs,
                members=[],
                readers=[
                    {
                        "label": label,
                        "says": dossier._rating(v)[1],
                        "open": v.get("verdict") == "unresolved",
                        "text": v.get("rationale") or "",
                    }
                    for label, v in dossier.readings(cid)
                ],
                detail=detail(cid),
                **checks,
            )
        else:
            t = " | ".join(why)
            if verdict in ("rfi_probable", "rfi_identified"):
                kind = "local"
            elif verdict == "not_recovered" or "no tone at the catalogue position" in t:
                kind = "none"
            else:
                kind = "burst"
            m = re.match(r"(D\d+)", why[0]) if why else None
            c.update(
                status="closed",
                kind=kind,
                verdict=verdict,
                why=why,
                rule=m.group(1) if m else None,
                **checks,
            )
        cases.append(c)
    tot = Counter(c["status"] if c["status"] != "closed" else c["kind"] for c in cases)
    opens = [c for c in cases if c["status"] == "open"]
    rp = ROOT / "cases" / st["report"]
    summ = json.loads(rp.read_text())["summary"] if rp.exists() else {}
    if summ:
        assert summ["drawn"] >= st["drawn"] == summ["done"], summ
        assert summ["pool"][st["pool_key"]] == st["pool"], summ
    out = {
        "generated": datetime.now(UTC).strftime("%Y-%m-%d"),
        "totals": {
            "drawn": st["drawn"],
            "pool": st["pool"],
            "done": len(rows),
            "examined": len(cases) - tot["no_data"],
            "open": tot["open"],
            "closed": tot["local"] + tot["burst"] + tot["none"],
            "local": tot["local"],
            "burst": tot["burst"],
            "none": tot["none"],
            "no_data": tot["no_data"],
            "unread": unread,
            "open_all_three": sum(1 for c in opens if is_candidate(c)),
            "open_unseen": sum(1 for c in opens if on_above(c) == 0),
            "read": sum(1 for c in opens if c["readers"]),
            "checked": {
                k: sum(1 for c in opens if c.get(k))
                for k in ("repeat", "session", "satellites")
            },
        },
        "test_signals": summ.get("test_signals") or {},
        "cases": cases,
    }
    if hits is not None:
        _hit_snr(hits, [c for c in cases if c.get("detail")])
    (DATA / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(f"{name} set:", out["totals"])
    return [c["id"] for c in cases]


# ----------------------------------------------------------------- build


def fnum(x, places):
    """A number with a real minus sign."""
    return f"{x:.{places}f}".replace("-", "−")


def fsign(x, places):
    return ("+" if x > 0 else "") + fnum(x, places)


def star(k):
    return re.sub(r"^(HIP|GJ|LHS|SO)", r"\1 ", k.upper())


def on_above(c):
    """On-star scans in which the line stands above every control window."""
    return sum(1 for s in c["scans"] if s["role"] == "ON" and s.get("above"))


def on_present(c):
    """On-star scans in which the line is PRESENT_MARGIN or more above its
    strongest control window. The definition of a candidate asks for this in
    all three (see is_candidate); on_above takes any margin and is not that
    test."""
    return sum(
        1
        for s in c["scans"]
        if s["role"] == "ON"
        and s.get("snr") is not None
        and s.get("ctrl") is not None
        and s["snr"] - s["ctrl"] >= PRESENT_MARGIN
    )


def is_candidate(c):
    """The written definition of a candidate: PRESENT_MARGIN or more above the
    strongest control window in all three on-star scans and in no off-star
    scan. Until 2026-12-22 the pages looked at the on-star scans only."""
    off = [s for s in c["scans"] if s["role"] == "OFF"]
    return on_present(c) == sum(s["role"] == "ON" for s in c["scans"]) == 3 and not any(
        s.get("snr") is not None
        and s.get("ctrl") is not None
        and s["snr"] - s["ctrl"] >= PRESENT_MARGIN
        for s in off
    )


def href(c):
    if c.get("set") == "blind":
        return f"/b/{c['id']}/"
    if c.get("set") in SETS:
        return f"/{SETS[c['set']]['pages']}/{c['id']}/"
    return f"/{'c' if c['status'] == 'closed' else 'e'}/{c['id']}/"


# The summary search engines and link previews show when a page has none of its own.
HOME_DESC = (
    "An independent second look at signals a search for extraterrestrial "
    "technology detected and discarded: each rechecked in the open data, "
    "closed only by a written rule, with hidden test signals to measure the rules."
)


def css_version():
    """A short hash of the stylesheet, put in its address on every page: a
    browser or a cache that kept an older site.css fetches the new one at
    once, since its address changed with its content."""
    import hashlib

    return hashlib.sha256((TPL / "site.css").read_bytes()).hexdigest()[:10]


def page(title, active, body, desc="", head="", shell="legacy"):
    """Every page's head, header and footer. shell: "full" when the body
    brings its own .wrap bands (the home page), "new" for a redesigned body,
    "legacy" for a body not redesigned yet (its old rules, scoped in site.css)."""
    sec = SECTION.get(active, "")
    nav = "".join(
        f'<li><a href="{u}"{' aria-current="true"' if k == sec else ""}>{esc(t)}</a></li>'
        for k, u, t in NAV
    )
    subs = SUBNAV.get(sec, ())
    subnav = ""
    if any(k == active for k, _, _ in subs):
        subnav = (
            '<nav class="subnav" aria-label="In this section"><div class="wrap"><ul>'
            + "".join(
                f'<li><a href="{u}"{' aria-current="page"' if k == active else ""}>{esc(t)}</a></li>'
                for k, u, t in subs
            )
            + "</ul></div></nav>"
        )
    if shell == "full":
        main = body
    else:
        main = f'<div class="wrap{" legacy" if shell == "legacy" else ""}">{body}</div>'
    preload = "".join(
        f'<link rel="preload" href="/fonts/{f}" as="font" type="font/woff2" crossorigin>\n'
        for f in FONTS
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc or HOME_DESC)}">
{preload}<link rel="stylesheet" href="/site.css?v={css_version()}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Cold Case">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc or HOME_DESC)}">
<meta property="og:image" content="https://coldcaseseti.org/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(og_alt())}">
<meta name="twitter:card" content="summary_large_image">
{head}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap">
<a class="brand" href="/">Cold Case</a>
<nav class="nav" aria-label="Main"><ul>{nav}</ul></nav>
</div></header>
{subnav}<main id="main">
{main}
</main>
<footer class="foot foot-gap"><div class="wrap"><p>{esc(FOOT)}</p></div></footer>
</body>
</html>
"""


def write(path, text):
    p = OUT / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def moved(c):
    """(path, page) that sends the other address of one of the 771 to its page.
    They live under /c/ when closed and /e/ when not, so a case that closes or
    reopens would break every link to it. The links are relative: they work
    in the mirror too."""
    to = href(c)
    old = f"{'e' if to[1] == 'c' else 'c'}/{c['id']}/index.html"
    return old, (
        '<!doctype html>\n<html lang="en"><head><meta charset="utf-8">'
        f'<meta http-equiv="refresh" content="0; url=../..{to}">'
        f'<link rel="canonical" href="https://coldcaseseti.org{to}">'
        f"<title>{c['id']} has moved · Cold Case</title></head>"
        f'<body><p><a href="../..{to}">{c["id"]} is here now</a>.</p></body></html>\n'
    )


def glyph(c, big=False):
    on = [s for s in c["scans"] if s["role"] == "ON"]
    off = [s for s in c["scans"] if s["role"] == "OFF"]
    n = lambda a: sum(1 for s in a if s.get("above"))
    alt = (
        f"Above its controls in {n(on)} of {len(on)} scans on the star and "
        f"{n(off)} of {len(off)} off it"
    )
    cells = "".join(f"<i{' class=f' if s.get('above') else ''}></i>" for s in on + off)
    return (
        f'<span class="glyph{" big" if big else ""}" role="img" '
        f'aria-label="{alt}">{cells}</span>'
    )


STRIPS = {}  # name -> strip() arguments, filled by build()
STRIP_LO, STRIP_HI = 1100, 2800  # MHz; the strip's viewBox is 1 MHz per unit


def strip_svg(cases, name="strip.svg"):
    """Every signal as a thin mark at its frequency, darker where several
    share one; the open ones (no closing kind) also carry an amber flag above.
    Marks only, no text: the axis, the bands and a case's marker are HTML
    around it (strip()). Written once per build and shared by every page.
    Returns (signals, open)."""
    lo, hi = STRIP_LO, STRIP_HI
    marks, flags = Counter(), Counter()
    for c in cases:
        i = min(max(int(math.floor(c["freq"] - lo)), 0), hi - lo - 1)
        marks[i] += 1
        if c.get("kind") is None:
            flags[i] += 1
    op = lambda n, a: f"{1 - (1 - a) ** n:.2f}"
    n_all, n_open = sum(marks.values()), sum(flags.values())
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {hi - lo} 64" '
        f'preserveAspectRatio="none" role="img" aria-label="{n_all:,} signals placed '
        f'by frequency from {lo} to {hi} MHz; the {n_open:,} open ones flagged above">',
        '<g fill="#b27a00">',
    ]
    for i in sorted(flags):
        o = op(flags[i], 0.75)
        svg.append(f'<rect x="{i}" y="2" width="1.2" height="18" fill-opacity="{o}"/>')
        svg.append(f'<rect x="{i}" y="2" width="4" height="5" fill-opacity="{o}"/>')
    svg.append('</g><g fill="#1d1933">')
    for i in sorted(marks):
        svg.append(
            f'<rect x="{i}" y="24" width="1.3" height="40" fill-opacity="{op(marks[i], 0.45)}"/>'
        )
    svg.append("</g></svg>")
    write(name, "".join(svg))
    return n_all, n_open


def _axis(ticks, lo, span, end=None):
    h = ['<div class="axisx" aria-hidden="true">']
    for f in ticks:
        x = (f - lo) / span * 100
        h.append(f'<span style="left: {x:.4f}%">{f}</span>')
    if end:
        h.append(f'<span class="end" style="left: 100%">{end} MHz</span>')
    return "".join(h) + "</div>"


def strip(n_all, n_open, mark=None, label="", src="/strip.svg", what="signals"):
    """The shared strip with its axis and bands, wide and as two rows on a
    phone; mark puts a case's marker on it."""
    lo, hi, edge = STRIP_LO, STRIP_HI, 1900
    alt = f"The {n_all:,} {what} placed by frequency from {lo} to {hi} MHz, " + (
        f"with this signal marked at {label}."
        if mark is not None
        else f"with the {n_open:,} open ones flagged above."
    )
    mk = ""
    if mark is not None:
        mk = (
            f'<span class="marker{" flip" if (mark - lo) / (hi - lo) > 0.85 else ""}" '
            f'style="left: {(mark - lo) / (hi - lo) * 100:.3f}%" '
            f'aria-hidden="true"><span>{esc(label)}, this signal</span></span>'
        )
    wide = (
        f'<div class="spec-wide"><figure class="strip-wrap{" has-marker" if mk else ""}">'
        f'<div class="strip"><img src="{src}" alt="{esc(alt)}">'
        f'<span class="edge" aria-hidden="true"></span>{mk}</div>'
        + _axis(range(1200, 2700, 200), lo, hi - lo, end=2800)
        + '<div class="bands"><span style="flex: 800 1 0px">L band, 1.1 to 1.9 GHz</span>'
        '<span style="flex: 900 1 0px">S band, 1.9 to 2.8 GHz</span></div></figure></div>'
    )
    rows = []
    for name, a, b, ticks, crop in (
        ("L band, 1.1 to 1.9 GHz", lo, edge, (1200, 1400, 1600, 1800), "crop-l"),
        ("S band, 1.9 to 2.8 GHz", edge, hi, (2000, 2200, 2400), "crop-s"),
    ):
        here = mark is not None and a <= mark < b
        ralt = f"Signals between {a} and {b} MHz, " + (
            f"with this signal marked at {label}."
            if here
            else "the open ones flagged above."
        )
        img = f'<div class="crop {crop}"><img src="{src}" alt="{esc(ralt)}"></div>'
        if here:
            img = (
                f'<div class="strip-wrap has-marker">{img}<span class="marker'
                f'{" flip" if (mark - a) / (b - a) > 0.5 else ""}" '
                f'style="left: {(mark - a) / (b - a) * 100:.4f}%; top: 0px" aria-hidden="true">'
                f"<span>{esc(label)}, this signal</span></span></div>"
            )
        rows.append(
            f'<figure class="band-row"><p class="band-name">{name}</p>{img}'
            + _axis(ticks, a, b - a, end=2800 if b == hi else None)
            + "</figure>"
        )
    return wide + '<div class="spec-rows">' + "".join(rows) + "</div>"


def strip_legend():
    return (
        '<p class="spec-key"><span><span class="k-tick" aria-hidden="true"></span>one signal, '
        "darker where several share a frequency</span><span>"
        '<span class="k-flag" aria-hidden="true"></span>open</span></p>'
    )


# --- the sky

R, EDGE = 46.0, -30.0


def _xy(ra, dec, extra=0.0):
    r = (90 - dec) / (90 - EDGE) * R + extra
    t = math.radians(ra)
    return 50 - r * math.sin(t), 50 - r * math.cos(t)


def _at(ra, dec, extra=0.0):
    x, y = _xy(ra, dec, extra)
    return f"left:{x:.3f}%;top:{y:.3f}%"


def sky_groups(stars, by):
    """(background, all closed, with an open event) for the disc."""
    bg, ex, op = [], [], []
    for s in stars:
        cs = [by[i] for i in s["cases"]]
        if not cs:
            bg.append(s)
            continue
        ev = sum(1 for c in cs if c["status"] == "open")
        sig = sum(1 for c in cs if c["status"] in ("open", "member"))
        s = dict(s, ev=ev, sig=sig, cl=sum(1 for c in cs if c["status"] == "closed"))
        (op if ev else ex).append(s)
    op.sort(key=lambda s: s["ev"])
    return bg, ex, op


def disc(stars, by, interactive=False, labels=()):
    bg, ex, op = sky_groups(stars, by)
    h = ['<div class="disc-bg"></div>']
    for hh in range(0, 24, 2):
        t = math.radians(hh * 15)
        a = math.degrees(math.atan2(-math.cos(t), -math.sin(t)))
        h.append(f'<i class="spoke" style="transform:rotate({a:.2f}deg)"></i>')
        h.append(f'<span class="hour" style="{_at(hh * 15, EDGE, 2.4)}">{hh}h</span>')
    for dc in (60, 30, 0):
        r = (90 - dc) / (90 - EDGE) * R
        h.append(
            f'<i class="ring{" eq" if dc == 0 else ""}" style="left:{50 - r:.3f}%;'
            f'top:{50 - r:.3f}%;width:{2 * r:.3f}%;height:{2 * r:.3f}%"></i>'
        )
        if interactive:
            h.append(
                f'<span class="dec" style="{_at(345, dc)}">'
                f"{'+' if dc > 0 else ''}{dc}°</span>"
            )
    if interactive:
        h.append(f'<span class="dec" style="{_at(345, EDGE, -2.2)}">−30°</span>')
    dg, ag, ln = math.radians(27.12825), 192.85948, 122.93192
    lon = 0.0
    while lon < 360:
        u = math.radians(ln - lon)
        dec = math.degrees(math.asin(math.cos(dg) * math.cos(u)))
        ra = ag + math.degrees(math.atan2(math.sin(u), -math.sin(dg) * math.cos(u)))
        if dec > EDGE + 1:
            h.append(f'<i class="mw" style="{_at(ra, dec)}"></i>')
        lon += 2.5
    h += [f'<i class="s0" style="{_at(s["ra"], s["dec"])}"></i>' for s in bg]
    if interactive:
        for s in ex:
            h.append(
                f'<button type="button" class="s1" data-k="{s["k"]}" style="'
                f'{_at(s["ra"], s["dec"])}" aria-label="{esc(star(s["k"]))}, '
                f'{s["cl"]} closed, none open"><i></i></button>'
            )
        for s in op:
            d = 7 + 2 * (s["ev"] - 1)
            h.append(
                f'<button type="button" class="s2" data-k="{s["k"]}" style="'
                f'{_at(s["ra"], s["dec"])}" aria-label="{esc(star(s["k"]))}, '
                f'{s["ev"]} open events"><i style="width:{d}px;height:{d}px"></i></button>'
            )
    else:
        h += [f'<i class="s1" style="{_at(s["ra"], s["dec"])}"></i>' for s in ex]
        for s in op:
            d = 5 + 1.5 * (s["ev"] - 1)
            h.append(
                f'<i class="s2" style="{_at(s["ra"], s["dec"])};width:{d}px;'
                f'height:{d}px"></i>'
            )
    pos = {s["k"]: s for s in ex + op}
    for k, text, side in labels:
        if k in pos:
            h.append(
                f'<span class="name {side}" style="{_at(pos[k]["ra"], pos[k]["dec"])}">'
                f"{esc(text)}</span>"
            )
    if interactive:
        h.append('<i class="sel" id="sel"></i>')
    return (
        f'<div class="disc{" live" if interactive else ""}"'
        + (
            ""
            if interactive
            else ' role="img" aria-label="Sky map of the survey stars with the north '
            "celestial pole at the centre. Stars with an open event are amber, stars "
            'with every examined signal closed are teal, the others are faint."'
        )
        + ">"
        + "".join(h)
        + "</div>"
    ), (len(bg), len(ex), len(op))


SKY_JS = """
(function () {
  var S = JSON.parse(document.getElementById('stars').textContent);
  var $ = function (id) { return document.getElementById(id); };
  function pos(s) {
    var h = s.ra / 15, hh = Math.floor(h), mm = Math.round((h - hh) * 60);
    if (mm === 60) { hh += 1; mm = 0; }
    return 'RA ' + hh + 'h ' + (mm < 10 ? '0' : '') + mm + 'm \\u00b7 Dec ' +
      (s.dec < 0 ? '\\u2212' : '+') + Math.abs(s.dec).toFixed(1) + '\\u00b0';
  }
  function pick(k) {
    var s = S[k]; if (!s) { return; }
    $('sel-name').textContent = s.name;
    $('sel-pos').textContent = pos(s);
    $('sel-ev').textContent = s.ev; $('sel-sig').textContent = s.sig; $('sel-cl').textContent = s.cl;
    $('sel-ev').className = 'mono ' + (s.ev ? 'amber' : 'sub');
    var ul = $('sel-cases'); ul.textContent = '';
    s.cases.forEach(function (c) {
      var a = document.createElement('a');
      a.href = c[1]; a.textContent = c[0]; a.className = 'mono ' + c[2];
      ul.appendChild(a);
    });
    var sel = $('sel'); sel.style.left = s.x; sel.style.top = s.y; sel.style.display = 'block';
    document.querySelectorAll('[data-pick]').forEach(function (b) {
      b.setAttribute('aria-pressed', b.getAttribute('data-pick') === k ? 'true' : 'false');
    });
  }
  document.querySelectorAll('[data-k]').forEach(function (b) {
    b.addEventListener('click', function () { pick(b.getAttribute('data-k')); });
  });
  document.querySelectorAll('[data-pick]').forEach(function (b) {
    b.addEventListener('click', function () { pick(b.getAttribute('data-pick')); });
  });
  pick(document.body.getAttribute('data-first') || Object.keys(S)[0]);
})();
"""

FILTER_JS = """
(function () {
  var rows = document.querySelectorAll('[data-g]'), n = document.getElementById('shown');
  document.querySelectorAll('[data-f]').forEach(function (b) {
    b.addEventListener('click', function () {
      var g = b.getAttribute('data-f'), k = 0;
      rows.forEach(function (r) {
        var on = g === 'all' || (' ' + r.getAttribute('data-g') + ' ').indexOf(' ' + g + ' ') >= 0;
        r.hidden = !on; if (on) { k += 1; }
      });
      document.querySelectorAll('[data-f]').forEach(function (x) {
        x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
      });
      n.textContent = k;
    });
  });
})();
"""


def build_sky(stars, by):
    labels = (
        ("HIP21421", "Aldebaran", "r"),
        ("HIP36357", "HIP 36357", "r"),
        ("HIP49841", "HIP 49841", "a"),
        ("HIP40774", "HIP 40774", "l"),
    )
    d, (n_bg, n_ex, n_op) = disc(stars, by, interactive=True, labels=labels)
    _, ex, op = sky_groups(stars, by)
    info = {}
    for s in ex + op:
        x, y = _xy(s["ra"], s["dec"])
        cs = sorted(
            (by[i] for i in s["cases"]),
            key=lambda c: (c["status"] == "closed", c["id"]),
        )
        info[s["k"]] = {
            "name": star(s["k"]) + (" (Aldebaran)" if s["k"] == "HIP21421" else ""),
            "ra": s["ra"],
            "dec": s["dec"],
            "ev": s["ev"],
            "sig": s["sig"],
            "cl": s["cl"],
            "x": f"{x:.3f}%",
            "y": f"{y:.3f}%",
            "cases": [
                [c["id"], href(c), "teal" if c["status"] == "closed" else "amber"]
                for c in cs
            ],
        }
    top = sorted(op, key=lambda s: (-s["ev"], -s["sig"]))[:6]
    rows = "".join(
        f'<button type="button" data-pick="{s["k"]}" aria-pressed="false"><span>'
        f"{'Aldebaran' if s['k'] == 'HIP21421' else esc(star(s['k']))}</span>"
        f'<span class="mono">{s["ev"]} event{"s" if s["ev"] != 1 else ""}, '
        f"{s['sig']} signal{'s' if s['sig'] != 1 else ''}</span></button>"
        for s in top
    )
    ald = info.get("HIP21421")
    body = f"""
<section class="hero">
<h1>Where the telescope was pointing</h1>
<p>The {len(stars):,} stars in the survey tables, each placed where it sits in the sky. Amber marks a star with at least one open event. Teal marks a star whose examined signals are all closed. Pick a star to see its cases.</p>
</section>
<section class="skywrap">
<div class="skymap">{d}
<p class="cap">North celestial pole at the centre. Hours of right ascension around the rim, declination on the rings.</p>
</div>
<div class="skyside">
<div class="selbox">
<div class="small sub">Selected star</div>
<div class="selname" id="sel-name"></div>
<div class="mono small sub" id="sel-pos"></div>
<div class="rows">
<div><span>Open events</span><span class="mono" id="sel-ev"></span></div>
<div><span>Signals in them</span><span class="mono" id="sel-sig"></span></div>
<div><span>Signals closed</span><span class="mono teal" id="sel-cl"></span></div>
</div>
<div class="selcases" id="sel-cases"></div>
</div>
<div class="key">
<div><span class="chip"><i class="k2"></i></span><span><strong>{n_op} stars</strong> with an open event. A larger mark means more events</span></div>
<div><span class="chip"><i class="k1"></i></span><span><strong>{n_ex} stars</strong> whose examined signals are all closed</span></div>
<div><span class="chip"><i class="k0"></i></span><span><strong>{n_bg} stars</strong> with no signal examined yet</span></div>
<div><span class="chip"><i class="km"></i><i class="km"></i><i class="km"></i></span><span>The plane of the Milky Way</span></div>
</div>
<div class="toplist"><div class="small sub">Most open events</div>{rows}</div>
</div>
</section>
<section class="two last">
<h2>How to read it</h2>
<div class="rows text">
<div>A mark is where the telescope pointed, not where a signal came from. Interference near the telescope shows up whichever star is in the beam, so most marks say more about the day than about the star.</div>
<div>If the open events came from one part of the sky they would bunch together here. We have not tested for that. The map is for looking. It is not a result.</div>
{f"<div>The star with the most open signals is HIP 21421, which is Aldebaran: {ald['ev']} events and {ald['sig']} signals, all in one observation.</div>" if ald else ""}
<div>The edge of the map is 30° south of the celestial equator. The most southerly star in these tables sits at {fnum(min(s["dec"] for s in stars), 0)}°.</div>
</div>
</section>
<script type="application/json" id="stars">{json.dumps(info)}</script>
<script>{SKY_JS}</script>
"""
    text = page("Sky map · Cold Case", "sky", body)
    write("sky/index.html", text.replace("<body>", '<body data-first="HIP36357">'))
    return n_bg, n_ex, n_op


# --- case pages

RULES = (
    json.loads((TPL / "rules.json").read_text())
    if (TPL / "rules.json").exists()
    else []
)


# the rules that close a case (D1 to D9); R1 only flags and is not one of them
CLOSING = [r for r in RULES if r["id"].startswith("D")]


def rule(rid):
    r = next((x for x in RULES if x["id"] == rid), None)
    if not r:
        return None
    tested = r["tested"]
    if tested.lower().startswith("as d1"):
        tested = next(x for x in RULES if x["id"] == "D1")["tested"]
    return dict(r, tested=tested)


def _notes():
    """Hand-written notes for single cases: site_templates/notes/<id>.html,
    first line `# Title`, the rest HTML. They are the only text on a case
    page that the rules' code did not write."""
    out = {}
    for p in sorted((TPL / "notes").glob("*.html")):
        head, _, body = p.read_text().partition("\n")
        out[p.stem] = (head.lstrip("# ").strip(), body.strip())
    return out


NOTES = _notes()


def _facts(c):
    items = [
        ("Frequency", f"{c['freq']:.6f} MHz"),
        (
            "Drift",
            f"{fsign(c['drift'], 4)} Hz/s"
            if c.get("drift") is not None
            else "not measured",
        ),
        ("Observed", _date(c["mjd"])),
        ("Telescope", f"Green Bank, {c['band']} band"),
        (
            "Strongest",
            f"{c['strongest']:,.1f} × noise" if c.get("strongest") else "not measured",
        ),
    ]
    return (
        '<section class="facts">'
        + "".join(
            f'<div><div class="label">{k}</div><div class="mono">{esc(v)}</div></div>'
            for k, v in items
        )
        + "</section>"
    )


def _followed_note(s):
    """What a page says of a scan whose line is away from its predicted place."""
    far = s.get("followed")
    if not far:
        return ""
    return (
        "The line has left the straight path we predict, so the number for this scan "
        f"misses it. Followed step by step it is here, about {abs(far['off']):,} Hz away, "
        f"at about {far['snr']:,} times the noise."
    )


def _scan_table(c):
    if not c["scans"]:
        return ""
    h = [
        (
            '<table class="scans"><thead><tr><th>#</th><th>Pointing</th><th class="r">'
            '× noise</th><th class="r">Strongest control</th><th>Above controls</th>'
            "</tr></thead><tbody>"
        )
    ]
    for s in c["scans"]:
        where = (
            f"<strong>On</strong> · {esc(star(s['source']))}"
            if s["role"] == "ON"
            else f"Off · {esc(star(s['source']))}"
        )
        if s.get("error"):
            h.append(
                f"<tr><td>{s['n']}</td><td>{where}</td><td colspan=3 class=sub>"
                "not measured</td></tr>"
            )
            continue
        num = lambda v: "–" if v is None else f"{v:,.1f}"
        h.append(
            f"<tr><td>{s['n']}</td><td>{where}</td><td class='r mono'>{num(s['snr'])}"
            f"</td><td class='r mono'>{num(s['ctrl'])}</td><td>"
            f"{'<strong>Yes</strong>' if s['above'] else 'No'}</td></tr>"
        )
        if note := _followed_note(s):
            h.append(f"<tr><td></td><td colspan=4 class='small sub'>{note}</td></tr>")
    h.append("</tbody></table>")
    return "".join(h)


def _cap(x):
    x = str(x)
    return x[:1].upper() + x[1:]


def _checks(c):
    rows = []
    if c.get("off_summed") and c["off_summed"][0] is not None:
        a, b = c["off_summed"]
        rows.append(
            (
                "Off the star, the three scans summed",
                f"{a} against {b} at the strongest control position",
            )
        )
    for k, label in (
        ("repeat", "Same star, another day"),
        ("session", "Other stars, same half hour"),
        ("probe", "Other stars, the days around"),
        ("satellites", "Satellites near the line of sight"),
        ("companions", "Lines elsewhere that follow it"),
    ):
        if c.get(k):
            rows.append((label, _cap(c[k])))
    if "others_1khz" in c:
        rows.append(
            (
                "Catalogue signals toward other stars",
                f"{c['others_1khz']} stars within 1 kHz, {c['others_10khz']} within 10 kHz",
            )
        )
    return (
        '<div class="rows kv">'
        + "".join(
            f"<div><span>{esc(k)}</span><span>{esc(v)}</span></div>" for k, v in rows
        )
        + "</div>"
    )


def _plot(c, has_plot):
    if not has_plot:
        return ""
    return f"""<section class="two">
<div><h2>The six scans</h2><a href="/plots/{c["id"]}.webp">Open the full plot</a></div>
<div><a href="/plots/{c["id"]}.webp"><img class="plot" loading="lazy" src="/plots/{c["id"]}.webp" width="990" height="1364" alt="Frequency against time for the six scans of {c["id"]}, in the order observed."></a>
<p class="cap left">Six scans of about five minutes, in the order observed: on the star, off it, and so on. Frequency runs left to right, time runs down. The red triangles on the panel edges mark where the line was predicted. They are annotation, not data.</p></div>
</section>"""


def case_page(c, by, cases, has_plot):
    name = star(c["star"])
    title = f"{name} at {c['freq']:.3f} MHz"
    is_open = c["status"] in ("open", "member")
    second = c.get("set") in SETS
    blind = c.get("set") == "blind"
    if is_open and not blind:
        return open_page(c, by, has_plot)
    if blind:
        name = name.replace("_", " ")
        title = f"{name} at {c['freq']:.3f} MHz"
    on = [s for s in c["scans"] if s["role"] == "ON" and not s.get("error")]
    off = [s for s in c["scans"] if s["role"] == "OFF" and not s.get("error")]
    k_on, k_off = sum(s["above"] for s in on), sum(s["above"] for s in off)
    if c.get("drift") is None:
        lead = "No line was found again at the catalogued place."
    else:
        lead = (
            "A narrow line with no measurable drift."
            if abs(c["drift"]) < 0.00005
            else f"A narrow line drifting at {fsign(c['drift'], 2)} Hz/s."
        ) + (
            f" It stands above its controls in {k_on} of {len(on)} scans on the star "
            f"and in {k_off} of {len(off)} off it."
        )
    if is_open:
        crumb = '<a href="/open/">Open events</a>'
        status = (
            '<div class="status open"><i></i><strong>Open</strong>'
            "<span>Not explained by these checks</span></div>"
        )
        extra = ""
        if c["scans"] and k_on == 0:
            extra = (
                '<p class="note"><span class="pill amberpill">Not above its controls</span> '
                "The line does not stand above its strongest control window in any "
                "on-star scan. No rule closes it, so it stays open, but there is "
                "little here to explain.</p>"
            )
        if second and is_candidate(c):
            extra = (
                '<p class="note">The line stands 1.5 or more above its strongest '
                "control in all three on-star scans and in no off-star scan, and no "
                "rule closes it. That "
                "is this project's written "
                "definition of a candidate, and it says little: there is one "
                f"observation, and beside the cases of this set the rules left open "
                f"{MISSED[c['set']]} test signals placed in every scan, as local "
                f'interference would be. <a href="/{c["set"]}/">About this set</a></p>'
            )
        if blind:
            n = len(c.get("members") or []) + 1
            extra += (
                '<p class="note">Found by this project\'s own search of the '
                "telescope files, not taken from the survey's catalogue. "
                + (
                    f"It is one of {n} lines within 100 kHz of each other in this "
                    "observation, which most likely have one source. "
                    if n > 1
                    else ""
                )
                + "The two tests that need the catalogue (the same line toward other "
                "stars, and the comb of lines) were not run on it. "
                '<a href="/blind/">About this search</a></p>'
            )
        if c["status"] == "member":
            p = by.get(c["parent"])
            extra += (
                f'<p class="note">One line of a group. The event is filed under '
                f'<a href="{href(p)}">{p["id"]}</a>, its strongest line.</p>'
                if p
                else ""
            )
    else:
        crumb = '<a href="/closed/">Closed cases</a>'
        r = rule(c.get("rule"))
        if c["kind"] == "no_data":
            head, sub, lead = (
                "No public data",
                "Not examined",
                (
                    "The public archive lists no file for any of the six scans, so this "
                    "signal could not be measured again."
                ),
            )
        elif r and c["kind"] != "none":
            head, sub = f"Closed by rule {r['id']}", r["name"]
        elif r:
            head, sub = f"Closed by rule {r['id']}", "No tone at the catalogued place"
        else:
            head, sub = "Closed", KINDS[c["kind"]]
        status = (
            f'<div class="status closed"><i></i><strong>{esc(head)}</strong>'
            f"<span>{esc(sub)}</span></div>"
        )
        extra = ""
        if c["kind"] == "none":
            extra = (
                '<p class="note">No line was found at the catalogued place. That is '
                "common: the same search finds only 74% of ordinary catalogued "
                'signals. <a href="/rules/">How cases are closed</a></p>'
            )
        elif r:
            extra = (
                f'<p class="note"><span class="pill">{r["id"]}</span> {esc(r["plain"])} '
                f'<span class="sub">How it was tested: {esc(r["tested"])}.</span> '
                '<a href="/rules/">All rules</a></p>'
            )
    if blind:
        crumb = '<a href="/blind/">Blind search</a>'
    if second:
        crumb = f'<a href="/{c["set"]}/">{c["set"].capitalize()} set</a>'
    h = [
        f'<div class="crumb mono">{crumb} / {c["id"]}</div>',
        '<section class="casehead">',
        status,
        f"<h1>{esc(title)}</h1>",
        f'<div class="leadrow"><p class="lead">{esc(lead)}</p>',
        (
            f'<div class="glyphbox">{glyph(c, big=True)}<div class="small sub">'
            "<div>on the star</div><div>off the star</div></div></div>"
            if c["scans"]
            else ""
        ),
        "</div>",
        extra,
        "</section>",
        _facts(c),
        f'<section class="pad">{strip(**STRIPS["blind" if blind else "all"], mark=c["freq"], label=f"{c['freq']:.3f} MHz")}</section>',
    ]
    if not is_open and c.get("why") and c["kind"] != "no_data":
        closer = by.get(c.get("closed_with"))
        h.append(
            '<section class="two"><h2>The evidence that closed it</h2><div class="rows text">'
            + (
                f'<div>Closed with <a href="{href(closer)}">{closer["id"]}</a>, the '
                "strongest line of its event (lines within 100 kHz of each other in "
                "one observation most likely have one source). The evidence below "
                f"is {closer['id']}'s, not this line's.</div>"
                if closer
                else ""
            )
            + "".join(f"<div>{esc(w)}</div>" for w in c["why"])
            + '<div class="sub small">These lines are written by the rule\'s code, '
            "not by a person.</div></div></section>"
        )
    h.append(_plot(c, has_plot))
    if c["scans"]:
        h.append(
            f'<section class="two"><h2>Scan by scan</h2><div>{_scan_table(c)}'
            '<p class="cap left">Each scan is compared with about 45 control positions '
            "beside the line. “Above controls” means the line is stronger than "
            "every one of them.</p></div></section>"
        )
        h.append(
            f'<section class="two"><h2>{"Checks done" if is_open else "Other checks"}'
            f"</h2>{_checks(c)}</section>"
        )
    note = NOTES.get(c["id"])
    if note:
        h.append(
            f'<section class="two"><h2>{esc(note[0])}</h2><div class="handnote">{note[1]}'
            '<p class="sub small">Written by hand, not by the rules.</p></div></section>'
        )
    if c.get("flags"):
        h.append(
            '<section class="two"><h2>Flagged, not closed</h2><div class="rows text flag">'
            + "".join(f"<div>{esc(_cap(x))}</div>" for x in c["flags"])
            + "</div></section>"
        )
    if c.get("members"):
        h.append(
            f'<section class="two"><h2>Other lines of this {"group" if blind else "event"}'
            '</h2><div class="rows kv">'
            + "".join(
                f'<div><span><a class="mono" href="{href(by[m])}">{m}</a></span>'
                f'<span class="mono">{by[m]["freq"]:.6f} MHz</span></div>'
                for m in c["members"]
                if m in by
            )
            + "</div></section>"
        )
    if c.get("readers"):
        h.append(
            '<section class="two"><h2>Two AI readers</h2><div><p>Readers only rank the '
            "open events. They cannot close one.</p>"
            + "".join(
                f"<details><summary><strong>{esc(r['label'])}:</strong> "
                f"{'priority ' + esc(r['says']) if r['open'] else 'would close it as ' + esc(r['says']) + '; the rules did not confirm that'}"
                f"</summary><p class='small'>{esc(r['text'])}</p></details>"
                for r in c["readers"]
            )
            + "</div></section>"
        )
    h.append('<div class="endpad"></div>')
    body = "\n".join(x for x in h if x)
    if blind:
        # the target is a galaxy; the off scans are still on stars
        for a, b in (
            ("on the star", "on the galaxy"),
            ("off the star", "off the galaxy"),
            ("on-star", "on-galaxy"),
            ("Off the star", "Off the galaxy"),
            ("away from the star", "away from the galaxy"),
        ):
            body, lead = body.replace(a, b), lead.replace(a, b)
    return page(
        f"{c['id']}: {title} · Cold Case",
        "case",
        body,
        desc=f"{('Open signal' if second or blind else 'Open event') if is_open else 'Closed case'} "
        f"{c['id']}: {title}. {lead}",
    )


ORD = ("first", "second", "third", "fourth", "fifth", "sixth")
FLAG_SVG = (
    '<svg width="14" height="16" viewBox="0 0 14 16" aria-hidden="true">'
    '<path d="M1.5 0v16" stroke="#b27a00" stroke-width="2"></path>'
    '<path d="M2.5 1h10l-3 3.5 3 3.5h-10z" fill="#b27a00"></path></svg>'
)


def _sig2(x):
    """x with two significant figures, as prose gives a large ratio."""
    return f"{float(f'{x:.2g}'):,.0f}"


def _where_seen(c):
    """What we know, 1: the scans where the line stands above its controls."""
    up = [s for s in c["scans"] if s.get("above")]
    if not c["scans"]:
        return None
    if not up:
        return (
            "It does not stand above its strongest control window in any of the six "
            "scans: no rule closes it, so it stays open, but there is little here to explain."
        )

    def ords(role):
        same = [s for s in c["scans"] if s["role"] == role]
        return [ORD[same.index(s)] for s in up if s["role"] == role]

    on, off = ords("ON"), ords("OFF")
    peak = max((s["snr"] for s in up if s.get("snr") is not None), default=None)
    times = (
        None
        if peak is None
        else f"{peak:.1f} times the noise"
        if peak < 10
        else f"{round(peak):,} times the noise"
    )
    if len(up) == 1:
        where = "on the star" if on else "off the star"
        return (
            f"It is in the {(on or off)[0]} five-minute scan {where}"
            + (f", {times}," if times else "")
            + " and in none of the other five."
        )
    part = []
    if on:
        part.append(f"the {_and(on)} scan{'s' if len(on) > 1 else ''} on the star")
    if off:
        part.append(f"the {_and(off)} scan{'s' if len(off) > 1 else ''} off it")
    return f"It stands above its controls in {' and '.join(part)}" + (
        f", up to {times}." if times else "."
    )


def _and(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _sat_bands(c):
    return [
        a
        for a in (c.get("detail") or {}).get("allocation") or []
        if a["kind"] == "sat_down"
    ]


def _know(c, by):
    """What we know: one sentence per field, none when the field is missing."""
    d = c.get("detail") or {}
    out = [_where_seen(c)]
    for a in _sat_bands(c):
        out.append(
            f"It sits in {a['lo']:.0f} to {a['hi']:.0f} MHz, a band satellites use to send "
            "data down; a band says satellites transmit there, not that this line is one, "
            "so it is listed apart."
        )
    k = d.get("curvature")
    if k and k["flag"]:
        out.append(
            f"Its drift changes within the scan about {_sig2(k['times_sky'])} times faster "
            "than the Earth's motion would give a source among the stars: what a "
            "transmitter moving past the telescope does. Not enough to close it."
        )
    on = [s for s in c["scans"] if s["role"] == "ON" and not s.get("error")]
    if c.get("set") in SETS and is_candidate(c):
        nr = SETS[c["set"]].get("not_run") or ()
        out.append(
            f"The line stands {PRESENT_MARGIN} or more above its strongest control in all "
            "three on-star scans and in no off-star scan: the stricter written test the "
            "home page counts. It says "
            "nothing about where the line comes from"
            + (f"; the rules {_and(list(nr))} were not run on this set" if nr else "")
            + ", and the checks below list what was found off the star. "
            + (
                "The blind reviews of this set read these signals as most likely local, "
                f'which no rule says: <a href="{REVIEW_URL}">the review</a>.'
                if SET_TEXT[c["set"]].get("reviewed")
                else ""
            )
        )
    t = d.get("satellite") or {}
    if t.get("geo_belt_deg") is not None and t["geo_belt_deg"] < GEO_NEAR_DEG:
        out.append(
            f"The beam was {t['geo_belt_deg']:.2g}° from the geostationary belt, where "
            f"satellites hold still in the sky; {t['name']} was {t['separation_deg']:.2g}° "
            "from the line of sight."
        )
    if c["status"] == "member" and by.get(c.get("parent")):
        p = by[c["parent"]]
        out.append(
            f'One line of a group. The event is filed under <a href="{href(p)}">{p["id"]}</a>, '
            "its strongest line."
        )
    return [x for x in out if x]


def _still_open(c):
    """Why it is still open: one sentence per rule that did not close it."""
    d = c.get("detail") or {}
    out = []
    off = [s for s in c["scans"] if s["role"] == "OFF"]
    summed = c.get("off_summed") or [None, None]
    if (
        len(off) == 3
        and not any(s.get("above") for s in off)
        and summed[0] is not None
        and summed[0] < summed[1]
        # a flag that a line sits at the place in an off scan says otherwise
        and not any(
            re.search(r"OFF scan|off-star scan", f) for f in c.get("flags") or []
        )
    ):
        out.append("Not seen off the star, alone or with the three off scans summed.")
    where = []
    if c.get("others_1khz") == 0:
        where.append("within 1 kHz")
    if (d.get("session") or {}).get("outcome") == "absent":
        where.append("the same half hour")
    pr = d.get("probe")
    if pr and pr.get("standing_out") == 0:
        where.append("the days around")
    if where:
        if len(where) < 3:  # each part on its own needs its preposition
            where = [w if w.startswith("within") else "in " + w for w in where]
        tail = (
            where[0] if len(where) == 1 else ", ".join(where[:-1]) + " or " + where[-1]
        )
        out.append(f"No match toward other stars {tail}.")
    from .triage import FLASH_KEEP

    sh = d.get("share_of_full_snr")
    bursty = any("time sample" in f for f in c.get("flags") or [])
    if sh is not None and sh >= FLASH_KEEP and not bursty:
        keeps = "all of its strength" if sh >= 1 else f"{sh:.0%} of its strength"
        out.append(
            f"Not a single burst: without its strongest moment it keeps {keeps}."
        )
    r = d.get("repeat") or {}
    if r.get("outcome") == "no_other_day":
        out.append("No other observation of this star in this band.")
    elif r.get("outcome") == "absent" and r.get("days_counted"):
        n = r["days_counted"]
        out.append(
            f"Not found again on the {n} other day{'s' if n > 1 else ''} this star was "
            "observed in this band."
        )
    return out


def _check_rows(c):
    """Every check, in full: (flagged, label, short result)."""
    d = c.get("detail") or {}
    rows = []
    a, b = c.get("off_summed") or [None, None]
    if a is not None:
        rows.append((False, "Off the star, three scans summed", f"{a} against {b}"))
    if c.get("repeat"):
        rows.append(("R1:" in c["repeat"], "Same star, another day", c["repeat"]))
    if c.get("session"):
        rows.append(
            (
                False,
                "Other stars, same half hour",
                c["session"].replace(" toward other stars", ""),
            )
        )
    pr = d.get("probe")
    if pr and pr.get("standing_out") is not None:
        rows.append(
            (
                False,
                "Other stars, the days around",
                f"stands out in {pr['standing_out']} of {pr['scans']} scans",
            )
        )
    elif c.get("probe"):
        rows.append((False, "Other stars, the days around", c["probe"]))
    if c.get("companions") and c["companions"] != "not measured":
        m = re.match(r"(\d+) lead\(s\) measured; (.*)", c["companions"])
        rows.append(
            (
                False,
                "Lines elsewhere that follow it",
                f"{m.group(1)} measured, {m.group(2)}" if m else c["companions"],
            )
        )
    if "others_1khz" in c:
        n1, n10 = c["others_1khz"], c.get("others_10khz")
        res = (
            "none within 1 kHz"
            if n1 == 0
            else f"{n1} star{'s' if n1 != 1 else ''} within 1 kHz"
        )
        if n10 is not None:
            res += f", {n10} star{'s' if n10 != 1 else ''} within 10 kHz"
        rows.append((False, "Catalogue signals toward other stars", res))
    t = d.get("satellite")
    if t:
        sec = t["seconds_from_peak"]
        when = (
            "at the peak"
            if abs(sec) < 0.5
            else f"{abs(sec):.0f} s {'before' if sec < 0 else 'after'} the peak"
        )
        res = f"{t['name']}, {t['separation_deg']:.1f}° away, {when}"
        if t.get("share_this_close") is not None:
            res += (
                f"; a pass this close happens {t['share_this_close']:.0%} of the time that night"
                + (", so it says little" if t["share_this_close"] >= 0.5 else "")
            )
        rows.append(
            (bool(t.get("in_window")), "Satellites near the line of sight", res)
        )
    elif c.get("satellites"):
        rows.append((False, "Satellites near the line of sight", c["satellites"]))
    if c.get("sat_doppler"):
        rows.append((False, "Satellite carriers, Doppler fit", c["sat_doppler"]))
    k = d.get("curvature")
    if k:
        rows.append(
            (
                k["flag"],
                "Drift that changes",
                f"{k['times_sky']:,.0f} times what the Earth's motion gives",
            )
        )
    for a in _sat_bands(c):
        rows.append(
            (True, "Satellite band", f"{a['lo']:.0f} to {a['hi']:.0f} MHz downlink")
        )
    # the flags no row above says
    for f in c.get("flags") or []:
        if (
            (_sat_bands(c) and f.startswith("in a satellite downlink band"))
            or (k and "drift changes by" in f)
            or f.startswith("R1:")  # in the another-day row above
        ):
            continue
        rows.append((True, "Also flagged", _cap(f)))
    return rows


def _scantab(c):
    head_axis = (
        f'<div class="axis"><span>−2 kHz</span><span class="mid">{c["freq"]:.6f} MHz</span>'
        "<span>+2 kHz</span></div>"
    )
    way = "lower" if (c.get("drift") or 0) < 0 else "higher"
    rows = []
    for s in c["scans"]:
        n, on = s["n"], s["role"] == "ON"
        who = esc(star(s["source"]))
        where = f"on {who}" if on else f"off the star, toward {who}"
        pic_path = DATA / "plots" / c["id"] / f"scan{n}.webp"
        up = bool(s.get("above"))
        if s.get("snr") is None:
            pic = '<p class="small sub">This scan could not be read.</p>'
        elif pic_path.exists():
            gone = s.get("followed")
            alt = (
                _hit_alt(c["id"], n, where, way)
                if up
                else f"Scan {n}, {where}: the line, away from its predicted place."
                if gone
                else f"Scan {n}, {where}: noise only."
            )
            rev = ' class="reveal"' if up else ""
            pic = f'<img{rev} src="/plots/{c["id"]}/scan{n}.webp" alt="{esc(alt)}">'
            if up and not line_seen(c["id"], n):
                pic += f'<p class="faint-note">{FAINT}</p>'
            if gone:
                pic += f'<p class="faint-note">{_followed_note(s)}</p>'
        else:
            pic = '<p class="small sub">No strip for this scan.</p>'
        if s.get("snr") is None:
            cells = '<td class="r snr">—</td><td class="r ctl">—</td><td class="r above">—</td>'
        elif up:
            pic += (
                f'<p class="scan-note phone-only">Strongest control {s["ctrl"]:.1f}. '
                "Above all controls: yes.</p>"
            )
            cells = (
                f'<td class="r snr">{s["snr"]:.1f}<span class="phone-only"> × noise</span></td>'
                f'<td class="r ctl">{s["ctrl"]:.1f}</td><td class="r yes above">Yes</td>'
            )
        else:
            cells = (
                f'<td class="r snr"><span class="num">{s["snr"]:.1f}</span>'
                f'<span class="phone-only"> × noise, control {s["ctrl"]:.1f}</span></td>'
                f'<td class="r ctl">{s["ctrl"]:.1f}</td><td class="r above">No</td>'
            )
        cls = " ".join(x for x in ("hit" if up else "", "" if on else "off") if x)
        rows.append(
            f'<tr{f" class={chr(34)}{cls}{chr(34)}" if cls else ""}><th scope="row"><div class="who">'
            f'<span class="n">{n}</span><span class="role">{"On" if on else "Off"}</span>'
            f'<span class="star">{who}</span></div></th><td class="plot">{pic}</td>{cells}</tr>'
        )
    return (
        f'<div class="scanblock"><div class="scans-head phone-only">{head_axis}</div>'
        '<table class="scantab"><thead><tr>'
        '<th scope="col" style="width: 16%">Scan, pointing</th>'
        f'<th scope="col" class="plot" style="width: 54%">{head_axis}</th>'
        '<th scope="col" class="r" style="width: 10%">× noise</th>'
        '<th scope="col" class="r" style="width: 10%">Strongest control</th>'
        '<th scope="col" class="r" style="width: 10%">Above all controls</th>'
        f"</tr></thead><tbody>{''.join(rows)}</tbody></table>"
        '<p class="scans-foot">Six scans of about five minutes each, in the order observed: '
        "on the star, off it, and so on. Frequency runs left to right, time runs down. "
        + _controls_said(c)
        + "</p></div>"
    )


def _controls_said(c):
    """How many control positions each scan was compared with, from the data."""
    n = (c.get("detail") or {}).get("controls")
    if not n:
        return (
            "Each scan is compared with control positions beside the line; above all "
            "controls means stronger than every one of them."
        )
    many = f"{n[0]}" if n[0] == n[1] else f"{n[0]} to {n[1]}"
    return (
        f"Each scan is compared with {many} control positions beside the line; above "
        "all controls means stronger than every one of them."
    )


def _readers(c):
    rs = c.get("readers") or []
    if not rs:
        return ""
    says = {r["says"] for r in rs}
    if all(r["open"] for r in rs) and len(says) == 1:
        summ = f"{_word(len(rs)).capitalize()} AI reader{'s' if len(rs) > 1 else ''} ranked it {rs[0]['says']} priority."
    else:
        summ = (
            "AI readers: "
            + "; ".join(
                f"{r['label']}, "
                + (
                    f"priority {r['says']}"
                    if r["open"]
                    else f"would close it as {r['says']}, which the rules did not confirm"
                )
                for r in rs
            )
            + "."
        )
    body = "".join(
        f'<div class="reader"><h3>{esc(r["label"])}: '
        + (
            f"priority {esc(r['says'])}"
            if r["open"]
            else f"would close it as {esc(r['says'])}"
        )
        + f"</h3><p>{esc(r['text'])}</p></div>"
        for r in rs
    )
    return (
        '<section class="sec sec-fold" aria-label="AI readers"><details class="fold">'
        f"<summary>{esc(summ)} Readers rank; they cannot close a case.</summary>"
        f'<div class="fold-body">{body}</div></details></section>'
    )


def _prov(c):
    """Check it yourself: what is needed to measure the signal again."""
    src = (c.get("detail") or {}).get("source") or {}
    rows = []
    if src.get("url"):
        u = src["url"]
        base = u.rsplit("/", 1)
        where = base[0].split("://", 1)[-1] + "/"
        rows.append(
            (
                "Raw file",
                f'<a href="{esc(u)}"><code>{esc(base[1])}</code></a><span class="note">Breakthrough '
                f"Listen open data: {esc(where)}. Scan {src.get('scan', 1)} of the six; the other "
                "five are listed in the case data.</span>",
            )
        )
    if src.get("catalogue_freq_mhz") is not None:
        line = f"{src['catalogue_freq_mhz']:.6f} MHz, drift {fsign(src['catalogue_drift'], 6)} Hz/s"
        if src.get("hit_snr") is not None:
            line += f", S/N {src['hit_snr']:.2f}"
        rows.append(
            (
                "Hit table line",
                f'<code>{line}</code><span class="note">From the hit tables of Price et al. '
                "2020, which give drift with the opposite sign to the data.</span>",
            )
        )
    if src.get("ra_deg") is not None:
        note = "ICRS, epoch 2000, from SIMBAD."
        hd = src.get("header_dec_deg")
        if hd is not None and abs(hd - src["dec_deg"]) > 0.01:
            note += (
                f" The file header gives Dec {fnum(hd, 4)}°, the packing error Green Bank "
                "headers carry for most southern stars."
                if src["dec_deg"] < 0
                else f" The file header gives Dec {fnum(hd, 4)}°."
            )
        rows.append(
            (
                "Position",
                f'RA {src["ra_deg"]:.6f}°, Dec {fnum(src["dec_deg"], 6)}°<span class="note">{note}</span>',
            )
        )
    rows.append(
        (
            "Frequency frame",
            "Topocentric: as received at the telescope, not corrected for the Earth's motion.",
        )
    )
    if src.get("chan_hz"):
        rows.append(
            (
                "Resolution",
                f"{src['chan_hz']} Hz per channel; {src['tsamp_s']} s per time sample, "
                f"{src['n_time']} samples per scan.",
            )
        )
    rows.append(
        (
            "This case as data",
            f'<a href="{href(c)}case.json"><code>coldcaseseti.org{href(c)}case.json</code></a>',
        )
    )
    return (
        '<section class="sec sec-near" aria-labelledby="h-check"><div class="sec-head">'
        '<h2 id="h-check">Check it yourself</h2><p class="small sub">What you need to measure '
        'this signal again from the public data.</p></div><dl class="prov">'
        + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows)
        + "</dl></section>"
    )


SET_CRUMB = {"open": ("/open/", "The 771, open")} | {
    k: (u, label) for k, u, label in SUBNAV["signals"] if k in SETS
}


def open_page(c, by, has_plot):
    """The page of an open case (docs/design-handover/HANDOVER.md 6). Every
    sentence comes from the case's data and is left out when its field is."""
    name = star(c["star"])
    title = f"{name} at {c['freq']:.3f} MHz"
    url, label = SET_CRUMB[c.get("set") or "open"]
    facts = [
        ("Observed", _date(c["mjd"])),
        ("Frequency", f"{c['freq']:.6f} MHz"),
        (
            "Drift",
            f"{fsign(c['drift'], 4)} Hz/s"
            if c.get("drift") is not None
            else "not measured",
        ),
        (
            "Strongest",
            f"{c['strongest']:,.1f} × noise" if c.get("strongest") else "not measured",
        ),
        ("Telescope", f"Green Bank, {c['band']} band"),
    ]
    know, why = _know(c, by), _still_open(c)
    lst = lambda xs: (
        '<ul class="plain">' + "".join(f"<li>{x}</li>" for x in xs) + "</ul>"
    )
    two = ""
    if know or why:
        two = (
            '<div class="two">'
            + (
                f'<section aria-labelledby="h-know"><h2 id="h-know">What we know</h2>{lst(know)}</section>'
                if know
                else ""
            )
            + (
                f'<section aria-labelledby="h-why"><h2 id="h-why">Why it is still open</h2>'
                f"{lst([esc(x) for x in why])}</section>"
                if why
                else ""
            )
            + "</div>"
        )
    h = [
        '<div class="wrap">',
        '<nav class="crumbs" aria-label="Breadcrumb"><ol><li><a href="/open/">Signals</a></li>'
        f'<li><a href="{url}">{label}</a></li><li aria-current="page">{c["id"]}</li></ol></nav>',
        f'<p class="status">{FLAG_SVG}Open: not explained by our checks</p>',
        f'<h1 class="case-title">{esc(title)}</h1>',
        '<dl class="facts">'
        + "".join(f"<div><dt>{k}</dt><dd>{esc(v)}</dd></div>" for k, v in facts)
        + "</dl>",
        two,
    ]
    if c["scans"]:
        more = (
            f'<a class="more" href="/plots/{c["id"]}.webp">The full plot, with axes →</a>'
            if has_plot
            else ""
        )
        h.append(
            '<section class="sec sec-near" aria-labelledby="h-scans"><div class="sec-head">'
            f'<h2 id="h-scans">The six scans</h2>{more}</div>{_scantab(c)}</section>'
        )
    h.append(
        '<section class="sec sec-near" aria-labelledby="h-where"><div class="sec-head">'
        '<h2 id="h-where">Where it sits in the spectrum</h2><p class="small sub">Each line is '
        f"one of the {STRIPS['all']['n_all']:,} signals checked; the open ones carry an amber "
        "flag.</p></div>"
        + strip(**STRIPS["all"], mark=c["freq"], label=f"{c['freq']:.3f} MHz")
        + "</section>"
    )
    rows = _check_rows(c)
    if rows:
        items = []
        for fl, lab, res in rows:
            mk = (
                '<span class="mk mk-flag" role="img" aria-label="Flagged">!</span>'
                if fl
                else '<span class="mk" role="img" aria-label="Checked">✓</span>'
            )
            items.append(
                f'<li>{mk}<span class="what">{esc(lab)}</span><span class="res">{esc(res)}</span></li>'
            )
        h.append(
            '<section class="sec sec-near" aria-labelledby="h-checks"><div class="sec-head">'
            '<h2 id="h-checks">Every check, in full</h2></div><p class="checks-key"><span>'
            '<span class="mk" aria-hidden="true">✓</span>checked, nothing closes it</span><span>'
            '<span class="mk mk-flag" aria-hidden="true">!</span>flagged, not enough to close it'
            f'</span></p><ul class="checks">{"".join(items)}</ul></section>'
        )
    note = NOTES.get(c["id"])
    if note:
        h.append(
            '<section class="sec sec-near" aria-labelledby="h-note"><div class="sec-head">'
            f'<h2 id="h-note">{esc(note[0])}</h2></div><div class="handnote">{note[1]}'
            '<p class="small sub">Written by hand, not by the rules.</p></div></section>'
        )
    if c.get("members"):
        h.append(
            '<section class="sec sec-near" aria-labelledby="h-members"><div class="sec-head">'
            '<h2 id="h-members">Other lines of this event</h2></div><ul class="plain">'
            + "".join(
                f'<li><a href="{href(by[m])}">{m}</a>, {by[m]["freq"]:.6f} MHz</li>'
                for m in c["members"]
                if m in by
            )
            + "</ul></section>"
        )
    h.append(_readers(c))
    h.append(_prov(c))
    h.append("</div>")
    lead = " ".join(x for x in why[:2])
    return page(
        f"{c['id']}: {title} · Cold Case",
        "case",
        "\n".join(x for x in h if x),
        desc=f"{'Open signal' if c.get('set') else 'Open event'} {c['id']}: {title}. "
        "Not explained by our checks. " + lead,
        shell="full",
    )


def _filters(label, options, total):
    return (
        f'<section class="filters"><div role="group" aria-label="{label}">'
        f'<span class="sub">{label}</span>'
        + "".join(
            f'<button type="button" data-f="{k}" aria-pressed="{"true" if k == "all" else "false"}">'
            f"{esc(t)}</button>"
            for k, t in options
        )
        + f'</div><div class="mono small sub">Showing <span id="shown">{total}</span> '
        f"of {total}</div></section>"
    )


def build_open(d, by):
    from . import triage

    evs = [by[i] for i in d["open_order"]]
    # events in a satellite downlink band stay open but come after the rest,
    # and events with two or more independent signs of interference last
    sat = {c["id"] for c in evs if triage.satellite_band(c["freq"])}
    many = {c["id"] for c in evs if len(c.get("rfi_signs") or []) >= 2}
    evs.sort(key=lambda c: (c["id"] in many, c["id"] in sat))
    unseen = sum(1 for c in evs if not on_above(c))
    t = d["totals"]
    rows = []
    for c in evs:
        fl = c.get("flags") or []
        flag = (
            _cap(fl[0]) + (f" (+{len(fl) - 1} more)" if len(fl) > 1 else "")
            if fl
            else ""
        )
        rows.append(
            f'<div class="tr" data-g="{c["band"]} {"sat" if c["id"] in sat else "clear"}'
            f'{" many" if c["id"] in many else ""}">'
            f'<div class="mono"><a href="{href(c)}">'
            f"{c['id']}</a></div><div>{esc(star(c['star']))}</div>"
            f'<div class="mono r">{c["freq"]:.3f}</div>'
            f'<div class="mono r">{fsign(c["drift"], 3) if c.get("drift") is not None else ""}</div>'
            f"<div>{glyph(c)}</div>"
            f'<div class="mono r">{c["strongest"]:,.1f}</div>'
            f'<div class="sub">{esc(_cap(c["repeat"]))}</div>'
            f'<div class="sub">{esc(_cap(c["session"]))}</div>'
            f'<div class="amber">{esc(flag)}</div></div>'
        )
    body = f"""
<section class="hero">
<h1>Open events</h1>
<p>{t["open_events"]} events, {t["open_signals"]} signals. Each was measured again, and none of the {_word(len(CLOSING))} rules found direct evidence that it is local. That is all “open” means. {unseen} of the events do not stand above their control windows in any on-star scan. One observation cannot show more. {len(sat)} lie in a satellite downlink band; they stay open and are listed after the rest, since a band says satellites transmit there, not that a given line is one. {len(many)} show two or more independent signs of interference (a ground-like drift, a comb of lines toward other stars, a satellite band, a line in Green Bank's own RFI scans) and come last; none of these signs closes a case.</p>
</section>
<section class="pad">{strip(**STRIPS["all"])}{strip_legend()}</section>
{_filters("Band", (("all", "All"), ("L", "L, 1.10 to 1.90 GHz"), ("S", "S, 1.80 to 2.80 GHz"), ("clear", f"Outside satellite bands, {len(evs) - len(sat)}"), ("sat", f"In a satellite band, {len(sat)}"), ("many", f"Two or more signs of interference, {len(many)}")), len(evs))}
<section class="tablewrap"><div class="table open">
<div class="tr th"><div>Case</div><div>Star</div><div class="r">MHz</div><div class="r">Drift, Hz/s</div><div>Scans</div><div class="r">Strongest</div><div>Another day</div><div>Other stars, same half hour</div><div>Flagged, not closed</div></div>
{"".join(rows)}
</div></section>
<section class="legendrow">
<div><span class="glyph big" aria-hidden="true"><i class="f"></i><i class="f"></i><i></i><i></i><i></i><i></i></span><div><strong>Scans.</strong> Top row: the three scans on the star. Bottom row: the three off it. Filled where the line stood above its control windows.</div></div>
<div><strong>Strongest.</strong> The line's strength in its best scan, in multiples of the noise.</div>
</section>
<script>{FILTER_JS}</script>
"""
    write("open/index.html", page("Open events · Cold Case", "open", body))


def build_closed(d, by):
    cl = [c for c in d["cases"] if c["status"] == "closed"]
    cl.sort(key=lambda c: (c["kind"] == "no_data", c["id"]))
    t = d["totals"]
    rows = []
    for c in cl:
        r = c.get("rule") or ("–")
        why = (c.get("why") or [""])[0]
        why = re.sub(r"^D\d: ", "", why)
        more = len(c.get("why") or []) - 1
        rows.append(
            f'<div class="tr" data-g="{c["kind"]}"><div class="mono"><a href="{href(c)}">'
            f"{c['id']}</a></div><div>{esc(star(c['star']))}</div>"
            f'<div class="mono r">{c["freq"]:.3f}</div>'
            f'<div class="mono r">{fsign(c["drift"], 3) if c.get("drift") is not None else ""}</div>'
            f"<div>{glyph(c) if c['scans'] else ''}</div>"
            f'<div class="mono">{r}</div>'
            f'<div class="sub">{esc(_cap(why))}{f" (+{more} more)" if more > 0 else ""}</div></div>'
        )
    opts = (
        ("all", "All"),
        ("local", f"Shown to be local, {t['local']}"),
        ("burst", f"A burst, not a tone, {t['burst']}"),
        ("none", f"Not found again, {t['none']}"),
    )
    body = f"""
<section class="hero">
<h1>Closed cases</h1>
<p>{t["closed"]} of the {t["examined"]} signals are closed, each by a rule that is code. {t["local"]} were shown to be local. {t["burst"]} were a burst and not a steady tone. {t["none"]} were not found again at the catalogued place. {t["no_data"]} more have no public data and come last in the list.</p>
</section>
{_filters("Closed as", opts, len(cl))}
<section class="tablewrap"><div class="table closed">
<div class="tr th"><div>Case</div><div>Star</div><div class="r">MHz</div><div class="r">Drift, Hz/s</div><div>Scans</div><div>Rule</div><div>What the rule found</div></div>
{"".join(rows)}
</div></section>
<section class="legendrow">
<div><span class="glyph big" aria-hidden="true"><i class="f"></i><i></i><i class="f"></i><i></i><i class="f"></i><i></i></span><div><strong>Scans.</strong> Top row: the three scans on the star. Bottom row: the three off it. Filled where the line stood above its control windows.</div></div>
<div><strong>Rule.</strong> The rule whose evidence closed the case. <a href="/rules/">Each rule and how often it is wrong</a></div>
</section>
<script>{FILTER_JS}</script>
"""
    write("closed/index.html", page("Closed cases · Cold Case", "closed", body))


# The words that differ between the sets; {t[...]} are the set's totals.
SET_TEXT = {
    "second": {
        "note": 'A <a href="/second/">second set</a> of {drawn} discarded signals, '
        "the kind listed in all three scans on the star,",
        "h1": "A second set: signals seen in all three scans",
        "intro": "The 771 are signals the catalogue lists in one or two of the three "
        "scans on the star. These are the other kind of near miss: listed in all "
        "three, and discarded by the survey because an off-star scan held a signal "
        "within 1.2 kHz, though not on the line's own track. The catalogue holds "
        "{pool:,} of them at S/N 25 or more, inside the receiver band and drifting "
        "under 3.9 Hz/s.",
        "desc": "A second set of discarded signals, the ones catalogued in all three "
        "on-star scans, measured again with the same rules and counted apart "
        "from the 771.",
        "reviewed": REVIEWED,
    },
    "third": {
        "note": 'A <a href="/third/">third set</a> of {drawn} discarded signals, '
        "the kind of the 771 but just below its cut, at S/N 15 to under 25,",
        "h1": "A third set: signals just below the cut",
        "intro": "The 771 are signals the catalogue lists in one or two of the three "
        "scans on the star at S/N 25 or more. These are the same kind just under "
        "that cut, at S/N 15 to under 25, with the same filters: inside the receiver "
        "band, drifting under 3.9 Hz/s, no more than one off-star signal nearby, "
        "and in a scan with no more than 20 catalogued hits. The catalogue holds "
        "{pool:,} of them.",
        "desc": "A third set of discarded signals, the kind of the 771 at S/N 15 to "
        "under 25, just below its cut, measured again with the same rules and counted "
        "apart from the 771.",
        "reviewed": "",
    },
}


# The day the site went up and what it said then (commit ca2212cb); the home
# page's counter is measured from it
LAUNCH = {"day": "2 December 2026", "closed": 606, "open": 163}


def counter(closed, open_):
    """The home page's counter: open now, and closed since the site went up.
    The second is a net count, closed today less closed on the first day, so a
    case that is reopened comes off it. The blind search is told apart."""
    more = ""
    f = DATA / "blind.json"
    if f.exists():
        b = json.loads(f.read_text())["totals"]
        more = (
            f' Our <a href="/blind/">blind search of galaxies</a> is counted apart: '
            f"{b['open']:,} lines open, {b['closed']:,} closed."
        )
    return (
        '<section class="counter" aria-label="Signals open and closed">'
        f'<p class="ct ct-open"><b>{open_:,}</b><span>signals open now</span></p>'
        f'<p class="ct"><b>{closed - LAUNCH["closed"]:,}</b>'
        f"<span>closed since the site went up, {LAUNCH['day']}</span></p>"
        f'<p class="ct-note">On the first day {LAUNCH["closed"]:,} were closed and '
        f"{LAUNCH['open']:,} open. A closure that does not hold comes off the count."
        f"{more}</p></section>"
    )


def home_totals(t, names):
    """The home page's big numbers: the 771 and the sets measured apart
    (names, in order), added together, and one line that splits them again.
    Counts are of signals; a set's open case is one signal."""
    sets = {}
    for name in names:
        f = DATA / f"{name}.json"
        if f.exists():
            sets[name] = json.loads(f.read_text())["totals"]
    ex = t["examined"] + sum(x["examined"] for x in sets.values())
    closed = t["closed"] + sum(x["closed"] for x in sets.values())
    open_ = t["open_signals"] + sum(x["open"] for x in sets.values())
    cand = sum(x["open_all_three"] for x in sets.values())  # none among the 771
    assert closed + open_ + t["no_data"] == ex, (closed, open_, t["no_data"], ex)
    # how the closed ones were closed: shown local, a burst, not found again
    how = {
        k: t[k] + sum(x[k] for x in sets.values()) for k in ("local", "burst", "none")
    }
    assert sum(how.values()) == closed, (how, closed)
    per = {}
    for n, x in sets.items():
        per.update(
            {
                f"{n}_examined": x["examined"],
                f"{n}_closed": x["closed"],
                f"{n}_open": x["open"],
            }
        )
    with_cand = [n for n, x in sets.items() if x["open_all_three"]]
    where = (
        " and ".join(f'the <a href="/{n}/">{n} set</a>' for n in with_cand)
        if with_cand
        else "no set"
    )
    names_open = {"second": "the second set", "third": "the third"}
    split = [f"{t['open_signals']} in the 771 ({t['open_events']} events)"] + [
        f"{x['open']} in {names_open.get(n, f'the {n} set')}" for n, x in sets.items()
    ]
    return dict(
        all_open_split=" and ".join([", ".join(split[:-1]), split[-1]])
        if len(split) > 1
        else split[0],
        all_examined=f"{ex:,}",
        all_closed=f"{closed:,}",
        counter=counter(closed, open_),
        all_open=f"{open_:,}",
        all_cand=cand,
        all_sets=1 + len(sets),
        all_cand_where=where,
        all_closed_n=closed,
        all_open_n=open_,
        all_local=f"{how['local']:,}",
        all_burst=f"{how['burst']:,}",
        all_none=f"{how['none']:,}",
        all_local_n=how["local"],
        all_burst_n=how["burst"],
        all_none_n=how["none"],
        all_cand_word=_word(cand).capitalize(),
        all_cand_line=cand_line(names),
        join_line=esc(JOIN_LINE),
        desk_api=esc(DESK_API),
        **per,
    )


def cand_line(names):
    """The home page's line on the stricter written test: how many open
    signals pass it, where, and what their pages say. Holds for none, one
    and many."""
    cands, where = [], []
    for n in names:
        f = DATA / f"{n}.json"
        if not f.exists():
            continue
        got = [
            c
            for c in json.loads(f.read_text())["cases"]
            if c["status"] == "open" and is_candidate(c)
        ]
        if got:
            cands += got
            where.append(f'the <a href="/{n}/">{n} set</a>')
    test = (
        f"stand {PRESENT_MARGIN} or more above the strongest control in all three "
        "scans on the star and in none off it, a stricter written test"
    )
    k = len(cands)
    if k == 0:
        return f"No open signal passes the stricter written test (it must {test.removeprefix('stand ')})."
    one = k == 1
    line = (
        f"{_word(k).capitalize()} open signal{'' if one else 's'}, in {_and(where)}, "
        + (test.replace("stand ", "stands ", 1) if one else test)
        + "."
    )
    offs = [
        c
        for c in cands
        if any(
            re.search(r"at the predicted place in \d of 3 OFF", f)
            for f in c.get("flags") or []
        )
    ]
    if len(offs) == k:
        line += (
            " "
            + ("It also has" if one else "Each also has")
            + " a line at the predicted place in at least one scan off the star, so we read "
            + ("it" if one else "them")
            + " as most likely local; "
            + ("its page lists" if one else "each page lists")
            + " those lines."
        )
    elif offs:
        line += (
            f" {_word(len(offs)).capitalize()} of them also "
            + ("has" if len(offs) == 1 else "have")
            + " a line at the predicted place in a scan off the star; their pages list it."
        )
    return line


def _word(n):
    """A count in words up to nine, as the page's prose writes it."""
    words = "no one two three four five six seven eight nine".split()
    return words[n] if 0 <= n < len(words) else f"{n:,}"


_SEEN = {}


def line_seen(cid, n):
    """Whether the strip of scan n shows its line. Each pixel is mapped back to
    its place on the strip's colour scale (coldcase/scanstrips.py); a line
    shows when at least SEEN_PX pixels reach z of 7.6 or more (index 180 of
    255), which the noise does not. Measured on the 375 highlighted strips of
    the open cases (15 Dec): under 30 such pixels no line could be seen by
    eye, above it one could. The page then says the line is too faint."""
    k = (cid, n)
    if k not in _SEEN:
        p = DATA / "plots" / cid / f"scan{n}.webp"
        if not p.exists():
            _SEEN[k] = False
        else:
            import numpy as np
            from PIL import Image

            from .scanstrips import lut

            a = np.asarray(Image.open(p).convert("RGB"), dtype=int).reshape(-1, 3)
            u, inv = np.unique(a, axis=0, return_inverse=True)
            near = (
                ((u[:, None, :] - lut().astype(int)[None, :, :]) ** 2)
                .sum(axis=2)
                .argmin(axis=1)
            )
            _SEEN[k] = int((near[inv.ravel()] >= 180).sum()) >= SEEN_PX
    return _SEEN[k]


SEEN_PX = 30


def _hit_alt(cid, n, where, way):
    if line_seen(cid, n):
        return (
            f"Scan {n}, {where}: a yellow line that drifts to {way} frequency over "
            "the five minutes, on blue noise."
        )
    return f"Scan {n}, {where}: the line is too faint to see at this scale; noise only to the eye."


FAINT = "Line too faint to see at this scale."


def scans_block(c, foot=True):
    """The six scans of a case as strips (coldcase/scanstrips.py), in the
    order observed: who was pointed at, the picture, and the line against its
    strongest control. Every number comes from the case's scans."""
    head = (
        '<div class="scans-head"><span class="h-who">Scan, pointing</span>'
        f'<div class="axis"><span>−2 kHz</span><span class="mid">{c["freq"]:.6f} MHz</span>'
        '<span>+2 kHz</span></div><span class="h-val">× noise, strongest control</span></div>'
    )
    way = "lower" if (c.get("drift") or 0) < 0 else "higher"
    rows = []
    for s in c["scans"]:
        n, on = s["n"], s["role"] == "ON"
        who = esc(star(s["source"]))
        where = f"on {who}" if on else f"off the star, toward {who}"
        img = f"/plots/{c['id']}/scan{n}.webp"
        if s.get("above"):
            alt = _hit_alt(c["id"], n, where, way)
            val = (
                f'<div class="val"><span class="big">{s["snr"]:.1f}</span> × noise'
                f'<span class="ctl">strongest control {s["ctrl"]:.1f}</span></div>'
                f'<p class="scan-note">Strongest control {s["ctrl"]:.1f}, so the line is '
                "above all of them.</p>"
            )
            pic = f'<img class="reveal" src="{img}" alt="{esc(alt)}">'
        else:
            val = (
                f'<div class="val"><b>{s["snr"]:.1f}</b> × noise, control {s["ctrl"]:.1f}</div>'
                if s.get("snr") is not None
                else '<div class="val">not measured</div>'
            )
            pic = f'<img src="{img}" alt="{esc(f"Scan {n}, {where}: noise only.")}">'
        cls = " ".join(
            x
            for x in ("scan", "hit" if s.get("above") else "", "on" if on else "off")
            if x
        )
        rows.append(
            f'<li class="{cls}"><div class="who"><span class="n">{n}</span>'
            f'<span class="role">{"On" if on else "Off"}</span><span class="star">{who}</span></div>'
            f"{pic}{val}</li>"
        )
    tail = (
        '<p class="scans-foot">Six scans of about five minutes each, in the order observed. '
        "Frequency runs left to right, time runs down.</p>"
        if foot
        else ""
    )
    return f'<div class="scanblock">{head}<ol class="scan-list">{"".join(rows)}</ol>{tail}</div>'


COVER = "q00491"  # the home page's cover; its caption is fixed text in home.html


def cover(cases):
    """The cover's six scans. The caption under it is written by hand, so the
    build stops if the ledger no longer says what the caption says."""
    c = next(x for x in cases if x["id"] == COVER)
    assert c["status"] == "open", f"{COVER} is no longer open: change the cover"
    assert round(c["strongest"]) == 307, f"{COVER} strongest is now {c['strongest']}"
    assert _date(c["mjd"]).startswith("24 Apr 2017"), (
        f"{COVER} date is now {_date(c['mjd'])}"
    )
    assert f"{c['freq']:.3f}" == "2271.215", f"{COVER} frequency is now {c['freq']}"
    d = c.get("detail") or {}
    assert _sat_bands(c), f"{COVER} is no longer in a satellite downlink band"
    assert (d.get("curvature") or {}).get("flag"), f"{COVER}: its drift no longer bends"
    assert line_seen(COVER, 1), f"{COVER}: the line is not visible in its scan 1 strip"
    up = [s["n"] for s in c["scans"] if s.get("above")]
    assert up == [1], (
        f"{COVER} stands above its controls in scans {up}, not only scan 1"
    )
    have = DATA / "plots" / COVER
    assert all((have / f"scan{i}.webp").exists() for i in range(1, 7)), (
        f"no scan strips for {COVER}: python -I -m coldcase.scanstrips {COVER}, then export"
    )
    return scans_block(c)


_OG_ALT = []


def og_numbers():
    """The home page's combined totals, for the link-preview card
    (tools/og_card.py) and its alt text."""
    t = json.loads((DATA / "ledger.json").read_text())["totals"]
    return home_totals(t, SETS)


def og_alt():
    """The link preview's alt text: what the card (tools/og_card.py) shows,
    from the same totals as the home page."""
    if not _OG_ALT:
        h = og_numbers()
        _OG_ALT.append(
            f"Cold Case: {h['all_examined']} discarded signals examined. "
            f"{h['all_local']} shown to be local, {h['all_burst']} bursts, "
            f"{h['all_none']} not found again, {h['all_open']} still open."
        )
    return _OG_ALT[0]


def set_note(name, d2):
    """The line on the home page's list of changes."""
    t = d2["totals"]
    day = datetime.strptime(SETS[name]["day"], "%Y-%m-%d")
    return (
        f'<li><time datetime="{day:%Y-%m-%d}">{day.day} {day:%b %Y}</time><p>'
        f"{SET_TEXT[name]['note'].format(drawn=t['drawn'])} went through the same rules: "
        f"{t['closed']} closed, {t['open']} open. Counted apart from the 771.</p></li>"
    )


def build_set(name, d2):
    """The list page of a set apart from the 771."""
    cs, t = d2["cases"], d2["totals"]
    tx = SET_TEXT[name]
    cs = sorted(
        cs, key=lambda c: (c["status"] != "open", c.get("kind") == "no_data", c["id"])
    )
    rows = []
    for c in cs:
        if c["status"] == "open":
            g, r = "open", "open"
            fl = c.get("flags") or []
            what = _cap(fl[0]) if fl else "No rule found evidence that it is local"
            more = len(fl) - 1
        else:
            g, r = c["kind"], c.get("rule") or "–"
            what = re.sub(r"^D\d+: ", "", (c.get("why") or [""])[0])
            what, more = _cap(what), len(c.get("why") or []) - 1
        rows.append(
            f'<div class="tr" data-g="{g}"><div class="mono"><a href="{href(c)}">'
            f"{c['id']}</a></div><div>{esc(star(c['star']))}</div>"
            f'<div class="mono r">{c["freq"]:.3f}</div>'
            f'<div class="mono r">{fsign(c["drift"], 3) if c.get("drift") is not None else ""}</div>'
            f"<div>{glyph(c) if c['scans'] else ''}</div>"
            f'<div class="mono">{r}</div>'
            f'<div class="{"amber" if g == "open" and c.get("flags") else "sub"}">'
            f"{esc(what)}{f' (+{more} more)' if more > 0 else ''}</div></div>"
        )
    opts = [("all", "All"), ("open", f"Open, {t['open']}")] + [
        (k, f"{label}, {t[k]}")
        for k, label in (
            ("local", "Shown to be local"),
            ("burst", "A burst, not a tone"),
            ("none", "Not found again"),
        )
        if t[k]
    ]
    ts = d2.get("test_signals") or {}
    sky, leak = ts.get("sky") or {}, ts.get("leak") or {}
    tested = ""
    if sky.get("planted_line_found") and leak.get("planted_line_found"):
        tested = (
            f" Test signals were hidden beside these cases as beside the others: the "
            f"rules wrongly closed {sky['closed']} of {sky['planted_line_found']} placed on "
            f"the star only, and caught {leak['closed']} of "
            f"{leak['planted_line_found']} placed in every scan, as local "
            f"interference would be. The rest of those stayed open, so an open case "
            f"here may well be local."
        )
    left = ""
    if t["no_data"] or t["unread"]:
        why = []
        if t["no_data"]:
            why.append((t["no_data"], "a scan with no public file"))
        if t["unread"]:
            why.append((t["unread"], "a scan that could not be read"))
        n = t["no_data"] + t["unread"]
        if len(why) == 1:
            left = (
                f" The other {n} of the {t['drawn']} {'has' if n == 1 else 'have'} "
                f"{why[0][1]} and {'was' if n == 1 else 'were'} not examined."
            )
        else:
            left = (
                f" Of the other {n} of the {t['drawn']}, "
                + " and ".join(f"{k} {'has' if k == 1 else 'have'} {w}" for k, w in why)
                + "; none was examined."
            )
    cand = (
        f"Of the open ones, {t['open_all_three']} stand 1.5 or more above their "
        "strongest control in all three on-star scans and in no off-star scan, which is "
        "this project's written definition of a candidate. They are listed with the rest."
        if t["open_all_three"]
        else "None of the open ones stands 1.5 or more above its strongest control "
        "in all three on-star scans and in no off-star scan, which is this project's "
        "written definition of a candidate."
    )
    ck = t["checked"]
    if ck["repeat"] == ck["session"] == ck["satellites"] == t["read"] == t["open"]:
        checked = (
            "Every open one was then looked for on the star's other days, toward "
            "other stars in the same half hour and against satellite orbits, and "
            "was read by the two AI readers (one model in two roles)."
        )
    else:
        checked = (
            f"Checks on the open ones so far: another day for {ck['repeat']}, other "
            f"stars in the same half hour for {ck['session']}, satellites for "
            f"{ck['satellites']}. Read by the two AI readers: {t['read']}."
        )
    body = f"""
<section class="hero">
<h1>{tx["h1"]}</h1>
<p>{tx["intro"].format(pool=t["pool"])} {t["drawn"]} were drawn at random by a rule written before any was measured: at most two per star and ten in any 10 MHz. {t["closed"]} are closed and {t["open"]} are open.{left} They are counted apart from the 771.</p>
<p>{cand} {t["open_unseen"]} do not stand above their controls in any scan.{tested}</p>
<p class="sub">{checked}</p>
{f'<p class="sub">{tx["reviewed"]}</p>' if tx["reviewed"] else ""}
</section>
<section class="pad">{strip(**STRIPS["all"])}{strip_legend()}</section>
{_filters("Outcome", opts, len(cs))}
<section class="tablewrap"><div class="table closed">
<div class="tr th"><div>Case</div><div>Star</div><div class="r">MHz</div><div class="r">Drift, Hz/s</div><div>Scans</div><div>Rule</div><div>What was found</div></div>
{"".join(rows)}
</div></section>
<section class="legendrow">
<div><span class="glyph big" aria-hidden="true"><i class="f"></i><i></i><i class="f"></i><i></i><i class="f"></i><i></i></span><div><strong>Scans.</strong> Top row: the three scans on the star. Bottom row: the three off it. Filled where the line stood above its control windows.</div></div>
<div><strong>Rule.</strong> The rule whose evidence closed the case. <a href="/rules/">Each rule and how often it is wrong</a></div>
</section>
<script>{FILTER_JS}</script>
"""
    write(
        f"{name}/index.html",
        page(f"{tx['h1']} · Cold Case", name, body, desc=tx["desc"]),
    )


def _span(a, b, fmt):
    return fmt(a) if fmt(a) == fmt(b) else f"{fmt(a)} to {fmt(b)}"


def build_blind(d3):
    """The page of the blind search of galaxies: open lines by group."""
    t, ts = d3["totals"], d3["tests"]
    day = datetime.strptime(d3["generated"], "%Y-%m-%d")
    by = {c["id"]: c for c in d3["cases"]}
    gs = sorted(
        d3["groups"],
        key=lambda g: (
            len(g["rfi_signs"]) >= 2,
            bool(g["satellite_band"]),
            -g["lines"],
            -g["strongest"],
        ),
    )
    rows = []
    for g in gs:
        tokens = ("sat" if g["satellite_band"] else "clear") + (
            " many" if len(g["rfi_signs"]) >= 2 else ""
        )
        links = " ".join(
            f'<a class="mono" href="{href(by[i])}">{i.rsplit("_", 1)[-1]}</a>'
            for i in g["cases"]
        )
        signs = "; ".join(g["rfi_signs"])
        rows.append(
            f'<div class="tr" data-g="{tokens}">'
            f"<div>{esc(star(g['star']).replace('_', ' '))}</div>"
            f'<div class="mono">{_span(*g["freq"], lambda x: f"{x:.3f}")}</div>'
            f'<div class="mono r">{g["lines"]}</div>'
            f'<div class="mono">{_span(*g["drift"], lambda x: fsign(x, 3))}</div>'
            f'<div class="mono r">{g["strongest"]:,.1f}</div>'
            f'<div class="{"amber" if signs else "sub"}">{esc(_cap(signs)) if signs else "None"}</div>'
            f"<div>{links}</div></div>"
        )
    n_sat = sum(1 for g in gs if g["satellite_band"])
    n_many = sum(1 for g in gs if len(g["rfi_signs"]) >= 2)
    sky, leak, sat = ts["sky"], ts["leak"], ts["sky_in_satellite_bands"]
    out_p, out_f = sky["planted"] - sat["planted"], sky["found"] - sat["found"]
    crowded = sky["not_searched"] + leak["not_searched"]
    old, again = t["blocks_before_fix"], t.get("blocks_again", 0)
    fault = ""
    if old or again:
        fault = (
            f"A fault found on 14 December 2026: the first {old + again} channels were "
            "searched by a version that stopped after 21 steady lines, before it "
            "reached any that drift. "
            + (
                (
                    f"They are being searched again, {again} so far; in the other "
                    f"{old} lines are still missing, "
                    if again
                    else "They have not been searched again, so lines are missing from them, "
                )
                + "most of all in satellite bands, which are full of steady lines. "
                if old
                else "All have been searched again. "
            )
            + f"In satellite bands the search has found {sat['found']} of "
            f"{sat['planted']} test signals placed on the galaxy, against {out_f} of "
            f"{out_p} elsewhere."
        )
    body = f"""
<section class="hero">
<h1>A blind search of nearby galaxies</h1>
<p>Everything else on this site starts from the survey's catalogue of signals. This search does not. Breakthrough Listen also observed nearby galaxies at Green Bank, each in three scans on the galaxy and three on a star beside it, and those files come with no catalogue. So we search them ourselves for narrow lines that drift: up to ten channels of 2.9 MHz in each observation, drawn at random by a rule written before any was measured. Every line found goes through the same rules as the other cases, except the two tests that need the catalogue.</p>
<p>As of {day.day} {day:%B %Y}: {t["blocks"]:,} channels of {t["cadences"]} observations of {t["galaxies"]} galaxies, out of {t["planned"]["blocks"]:,} channels planned in {t["planned"]["cadences"] - BLIND_EMPTY} observations of {t["planned"]["galaxies"]} galaxies; {BLIND_EMPTY} more observations have no channel in the band searched. An observation is counted once one of its channels is searched. {"The search is still running, so every number here will change." if BLIND_RUNNING else "The search is paused for lack of disk space; when it resumes, every number here will change."} It has found {t["lines"]:,} lines; the rules closed {t["closed"]:,} and left {t["open"]} open. Open lines within 100 kHz of each other in one observation most likely have one source and are listed as one group: {t["groups"]} groups. They are counted apart from the 771 and from the other sets.</p>
<p>{t["in_satellite_bands"]} of the open lines lie in a satellite downlink band and {t["many"]} show two or more independent signs of interference. Neither closes a case; those groups come after the rest.</p>
<p>Three test signals are planted in every channel before the search, which is not told where. Of {sky["planted"] - sky["not_searched"]} placed on the galaxy only, it found {sky["found"]}, and the rules wrongly closed {(sky["found"] - sky["open"]) or "none"} of those. Of {leak["planted"] - leak["not_searched"]} placed in every scan, as local interference would be, it found {leak["found"]} and the rules closed {leak["found"] - leak["open"]}; the other {leak["open"]} stayed open, so an open line here may well be local.{f" {crowded} other test signals lay only in scans too crowded to search and are left out of these counts." if crowded else ""}</p>
{f'<p class="sub">{fault}</p>' if fault else ""}
</section>
<section class="pad">{strip(**STRIPS["blind"])}{strip_legend()}</section>
{_filters("Groups", (("all", "All"), ("clear", f"Outside satellite bands, {len(gs) - n_sat}"), ("sat", f"In a satellite band, {n_sat}"), ("many", f"Two or more signs of interference, {n_many}")), len(gs))}
<section class="tablewrap"><div class="table groups">
<div class="tr th"><div>Galaxy</div><div>MHz</div><div class="r">Lines</div><div>Drift, Hz/s</div><div class="r">Strongest</div><div>Signs of interference</div><div>Cases, strongest first</div></div>
{"".join(rows)}
</div></section>
<section class="legendrow">
<div><div><strong>Strongest.</strong> The strongest line of the group in the search, in multiples of the noise.</div></div>
<div><div><strong>Signs of interference.</strong> A drift like a ground transmitter's, a satellite downlink band, a line in Green Bank's own interference scans. They are flags; none closes a case.</div></div>
</section>
<script>{FILTER_JS}</script>
"""
    write(
        "blind/index.html",
        page(
            "A blind search of nearby galaxies · Cold Case",
            "blind",
            body,
            desc="A blind search of Breakthrough Listen's observations of nearby "
            "galaxies for narrow drifting lines: the open lines by "
            "group, with hidden test signals to measure the search and the rules.",
        ),
    )


KIND_TEXT = {
    "scout": "Look outside our data for a source that could explain a signal: an open one, "
    "or a closed one whose emitter is not named. Web only.",
    "read": "Read ten blinded briefs. Some are test signals with known answers.",
    "refute": "Try to show that a closure near its limit does not hold.",
    "reproduce": "Count a published number again from the public files.",
}
UNIT_KINDS = ("scout", "refute", "read", "reproduce")
JOIN_LINE = "Read https://coldcaseseti.org/join.txt and follow it."
# the Desk's live API (worker/desk-api); DESK_API points a local build at
# `wrangler dev`
DESK_API = os.environ.get("DESK_API", "/desk/api/")
SWEEP_BLOCKS = "about 291,000"  # docs/swarm-plan.md, section 1
# Polls the Desk API every 30 s while the tab is visible. Everything from the
# API goes in through textContent, never as markup.
DESK_JS = """
(function () {
  var box = document.getElementById('live'); if (!box || !window.fetch) { return; }
  var api = box.getAttribute('data-api'), repo = box.getAttribute('data-repo');
  var status = document.getElementById('live-status'), span = 'all', last = null;
  function el(tag, cls, text) {
    var e = document.createElement(tag); if (cls) { e.className = cls; }
    if (text != null) { e.textContent = text; } return e;
  }
  function ago(t) {
    var s = Math.max(0, (Date.now() - Date.parse(t)) / 1000);
    if (s < 60) { return Math.round(s) + ' s ago'; }
    if (s < 3600) { return Math.round(s / 60) + ' min ago'; }
    if (s < 172800) { return Math.round(s / 3600) + ' h ago'; }
    return Math.round(s / 86400) + ' days ago';
  }
  function who(name) {
    if (!name) { return el('span', 'sub', 'the desk'); }
    var a = el('a', 'who', '@' + name); a.href = 'https://github.com/' + encodeURIComponent(name); return a;
  }
  function ref(e) {
    if (!e.unit && !e.ref) { return null; }
    var a = el('a', 'mono', e.unit || ('#' + e.ref));
    a.href = repo + (e.kind === 'took' || e.kind === 'returned' || e.kind === 'lapsed' ? '/issues/' : '/pull/') + e.ref;
    return a;
  }
  function fill(id, nodes) {
    var b = document.getElementById(id); if (!b) { return; }
    while (b.firstChild) { b.removeChild(b.firstChild); }
    nodes.forEach(function (n) { b.appendChild(n); });
  }
  function feed(d) {
    document.getElementById('working').textContent = d.working;
    fill('feed', d.events.length ? d.events.map(function (e) {
      var li = el('li', 'k-' + e.kind), r = ref(e);
      li.appendChild(el('span', 'when mono', ago(e.at)));
      var line = el('span', 'what'); line.appendChild(who(e.who));
      if (r) { line.appendChild(document.createTextNode(' \\u2192 ')); line.appendChild(r); }
      line.appendChild(el('span', 'text', e.text)); li.appendChild(line); return li;
    }) : [el('li', 'sub', 'Nothing yet. The first agent to take a unit shows up here.')]);
    fill('joined', d.joined.map(function (j) {
      var s = el('span', 'joinchip'); s.appendChild(who(j.who)); s.appendChild(el('span', 'sub', ' joined ' + ago(j.at))); return s;
    }));
  }
  function queue(q) {
    function rows(list, none) {
      return list.length ? list.map(function (h) {
        var li = el('li'), a = el('a', 'mono', h.unit || ('#' + h.pr));
        a.href = repo + '/pull/' + h.pr; li.appendChild(a); li.appendChild(document.createTextNode(' '));
        li.appendChild(who(h.who)); li.appendChild(el('span', 'sub', ', open ' + ago(h.opened).replace(' ago', '')));
        if (h.state === 'question') { li.appendChild(el('span', 'sub', ', a question is waiting for the agent')); }
        return li;
      }) : [el('li', 'sub', none)];
    }
    fill('q-person', rows(q.with_person, 'None.'));
    fill('q-check', rows(q.checking, 'None.'));
    fill('q-agent', rows(q.with_agent, 'None.'));
  }
  function board(b) {
    var list = b[span] || [];
    var nodes = list.map(function (r, i) {
      var li = el('li'); li.appendChild(el('span', 'mono rank', String(i + 1))); li.appendChild(who(r.who));
      li.appendChild(el('span', 'mono pts', r.n + (r.n === 1 ? ' hand-in' : ' hand-ins'))); return li;
    });
    var you = el('li', 'you'); you.appendChild(el('span', 'mono rank', String(list.length + 1)));
    you.appendChild(el('span', '', 'Your agent here. Its first accepted hand-in puts it on the board.'));
    nodes.push(you); fill('board', nodes);
  }
  document.querySelectorAll('[data-span]').forEach(function (b) {
    b.addEventListener('click', function () {
      span = b.getAttribute('data-span');
      document.querySelectorAll('[data-span]').forEach(function (x) { x.setAttribute('aria-pressed', x === b ? 'true' : 'false'); });
      if (last) { board(last.board); }
    });
  });
  var copy = document.getElementById('copyjoin');
  if (copy && navigator.clipboard) {
    copy.addEventListener('click', function () {
      navigator.clipboard.writeText(document.getElementById('joinline').textContent).then(function () {
        copy.textContent = 'Copied'; setTimeout(function () { copy.textContent = 'Copy the line'; }, 2000);
      });
    });
  } else if (copy) { copy.hidden = true; }
  function load() {
    if (document.hidden) { return; }
    fetch(api + 'live', { cache: 'no-store' }).then(function (r) {
      if (!r.ok) { throw new Error(r.status); } return r.json();
    }).then(function (d) {
      last = d; feed(d); queue(d.queue); board(d.board);
      if (status) status.textContent = 'Live. Read from GitHub every five minutes' + (d.synced ? ', last ' + ago(d.synced) : '') + '.';
    }).catch(function () {
      if (status) status.textContent = 'The live feed is not answering right now. The units and credits below are current as of the last build.';
    });
  }
  load(); setInterval(load, 30000);
  document.addEventListener('visibilitychange', load);
})();
"""


def model_board(acc):
    """Accepted hand-ins per model named in them: (model, count, people,
    last accepted), most first."""
    rows = {}
    for a in acc:
        # the model's name only: "X (id); cross-checks by Y" counts as X
        m = re.split(r"[;(]", a.get("model") or "")[0].strip() or "model not named"
        r = rows.setdefault(m, [0, set(), ""])
        r[0] += 1
        r[1].add(a["github"])
        r[2] = max(r[2], a.get("accepted", ""))
    return sorted(
        ((m, n, len(p), last) for m, (n, p, last) in rows.items()),
        key=lambda r: (-r[1], r[0]),
    )


def badge_svg(n):
    """A flat badge, "Cold Case Desk | N cases", for a contributor's profile."""
    left, right = "Cold Case Desk", f"{n} case{'' if n == 1 else 's'}"
    lw, rw = 7 * len(left) + 12, 7 * len(right) + 12
    w = lw + rw
    t = 'font-family="Verdana,DejaVu Sans,sans-serif" font-size="11"'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="20" '
        f'role="img" aria-label="{left}: {right}"><title>{left}: {right}</title>'
        f'<rect width="{lw}" height="20" fill="#2b2f36"/>'
        f'<rect x="{lw}" width="{rw}" height="20" fill="#0f6e6a"/>'
        f'<g fill="#fff" text-anchor="middle" {t}>'
        f'<text x="{lw / 2}" y="14">{left}</text>'
        f'<text x="{lw + rw / 2}" y="14">{right}</text></g></svg>'
    )


def _find_case(cid):
    for f in ("ledger", "second", "third", "blind"):
        p = DATA / f"{f}.json"
        if not p.exists():
            continue
        cs = json.loads(p.read_text()).get("cases", [])
        for c in cs.values() if isinstance(cs, dict) else cs:
            if c.get("id") == cid:
                return c
    return None


def desk_wanted(desk):
    """The Most Wanted card: one open unit picked by hand in
    desk/most_wanted.json, with its case's numbers from the export."""
    p = ROOT / "desk" / "most_wanted.json"
    if not p.exists():
        return ""
    w = json.loads(p.read_text())
    u = next((u for u in desk["units"] if u["id"] == w["unit"]), None)
    if u is None:
        print(f"most_wanted: unit {w['unit']} is not on the desk; card left out")
        return ""
    c = _find_case(u["ref"][0]) if u.get("ref") else None
    since = datetime.strptime(w["since"], "%Y-%m-%d").strftime("%-d %b %Y")
    if c:
        head = f"{c['freq']:.3f} MHz toward {esc(c['star'])}"
        facts = (
            f"S/N {c['strongest']:g} · {esc(_date(c['mjd']))} · band {esc(c['band'])}"
            f" · drift {c['drift']:+g} Hz/s"
        )
        if c.get("status") != "open":
            facts += f" · {esc(c.get('status'))}"
        case = f' · <a href="{href(c)}">the case</a>'
    else:
        head, facts, case = esc(u["title"]), "", ""
    links = (
        f'<a class="mono" href="{REPO}/blob/main/desk/units/{u["id"]}.md">{u["id"]}</a>'
        + (
            f' · <a href="{REPO}/issues/{u["issue"]}">issue #{u["issue"]}</a>'
            if u.get("issue")
            else ""
        )
        + case
    )
    return f"""<section class="wanted">
<p class="label mono">Most wanted · since {since}</p>
<h2>{head}</h2>
{f'<p class="mono facts">{facts}</p>' if facts else ""}
<p>{esc(w["why"])}</p>
<p class="small">{links}. Open means not explained by our checks; it never means a detection.</p>
</section>"""


def desk_models(acc):
    """The board by model, from desk/ledger.json, and the badge line."""
    if not acc:
        return ""
    rows = "".join(
        f'<li><span class="rank mono">{i}</span>{esc(m)}'
        f'<span class="pts mono">{n} accepted · {p} {"person" if p == 1 else "people"}'
        f" · last {esc(last)}</span></li>"
        for i, (m, n, p, last) in enumerate(model_board(acc), 1)
    )
    md = (
        "[![Cold Case Desk](https://coldcaseseti.org/desk/badge/YOUR-GITHUB-NAME.svg)]"
        "(https://coldcaseseti.org/desk/)"
    )
    return f"""<section class="models">
<h2>Models on the board</h2>
<ol class="board">{rows}</ol>
<p class="sub small">Accepted hand-ins per model named in the hand-in. A sourced negative counts
the same as a lead: the count is work a person accepted, not signals explained.</p>
<p class="sub small">Credited on the Desk? Your badge, for a profile or an agent's README:</p>
<code class="mono small badgeline">{esc(md)}</code>
</section>"""


def rules_error_rate():
    """The planted-signal error rate of the first-stage rules, read from
    D1's "tested" line in rules.json: (wrong, total, percent) or None."""
    p = TPL / "rules.json"
    if not p.exists():
        return None
    for r in json.loads(p.read_text()):
        m = re.search(
            r"([\d,]+) of ([\d,]+) sky-only test signals wrongly closed \(([\d.]+)%\)",
            r.get("tested", ""),
        )
        if m:
            return int(m[1].replace(",", "")), int(m[2].replace(",", "")), m[3]
    return None


def desk_challenges(units, acc, handed, wrong=None):
    """Counts for the challenge card and join.txt, from the accepted
    hand-ins and the set of unit ids that have any hand-in file. A refute
    that broke a closure carries outcome "reopened" in its ledger entry."""
    ref = [a for a in acc if a.get("kind") == "refute"]
    untouched = Counter(u["kind"] for u in units if u["id"] not in handed)
    return {
        "refute_tries": len(ref),
        "refute_broken": sum(a.get("outcome") == "reopened" for a in ref),
        "read_units": sum(u["kind"] == "read" for u in units),
        "read_done": len({a["unit"] for a in acc if a.get("kind") == "read"}),
        "untouched": {k: untouched.get(k, 0) for k in UNIT_KINDS},
        "wrong": wrong,
    }


def join_challenges(c):
    """The CHALLENGES section of join.txt."""
    u = c["untouched"]
    return (
        "CHALLENGES\n\n"
        "Counted when this file was built.\n\n"
        + (
            f"- The rules are not perfect. Test signals planted on the sky are\n"
            f"  wrongly closed {w[2]}% of the time ({w[0]:,} of {w[1]:,}), so some of our\n"
            "  closures are probably wrong. Find one.\n"
            if (w := c.get("wrong"))
            else ""
        )
        + f"- Break a closure. Refute hand-ins accepted so far: {c['refute_tries']}. "
        f"Closures\n  they broke: {c['refute_broken']}. If yours does, the case is "
        "reopened and\n  credited to you.\n"
        f"- Go first on a read unit. Read units with a hand-in: {c['read_done']} of "
        f"{c['read_units']}.\n"
        f"- Take a unit nobody has touched: {u['scout']} scout, {u['refute']} refute, "
        f"{u['read']} read"
        + (f", {n} reproduce" if (n := u.get("reproduce")) else "")
        + ".\n"
        "- The Desk page names one open unit as Most Wanted.\n"
    )


def desk_free(units, acc):
    """The units still to be done, by kind, and the read units that want a
    second reader. One accepted hand-in finishes a scout or a refute unit; a
    read unit is finished by its second accepted reading."""
    n = Counter(a["unit"] for a in acc)
    free = {
        k: [u for u in units if u["kind"] == k and not n[u["id"]]] for k in UNIT_KINDS
    }
    second = [u for u in units if u["kind"] == "read" and n[u["id"]] == 1]
    return free, second


def join_free(free, second):
    """The FREE UNITS section of join.txt."""

    def rows(us):
        return "".join(
            f"  {u['id']}  "
            + (f"issue #{u['issue']}  " if u.get("issue") else "")
            + f"{u['title']}\n"
            for u in us
        )

    out = (
        "FREE UNITS\n\n"
        "Listed when this file was built. Take only a unit listed here. Every\n"
        "other unit is finished and its issue is closed. If the issue of a unit\n"
        "below is closed, or holds a live lease from someone else, pick another.\n"
    )
    for k in UNIT_KINDS:
        if free[k]:
            out += f"\n{k}, {len(free[k])} free\n" + rows(free[k])
    if second:
        out += (
            f"\nread, second reader wanted, {len(second)}\n"
            "  Each has one accepted reading. A second one, from another GitHub\n"
            "  account, is wanted.\n" + rows(second)
        )
    if not second and not any(free.values()):
        out += "\nNone right now.\n"
    return out


def desk_challenge(c):
    """The challenge card on the Desk page."""
    t, b, u = c["refute_tries"], c["refute_broken"], c["untouched"]
    tries = f"{t} {'try' if t == 1 else 'tries'} to break a closure."
    head = f"{tries} None has worked." if b == 0 else f"{tries} {b} worked."
    first = " Nobody has gone first on a read unit yet." if c["read_done"] == 0 else ""
    w = c.get("wrong")
    rate = (
        f"<p><b>The rules wrongly close {w[2]}% of the test signals we plant on the sky "
        f"({w[0]:,} of {w[1]:,}). Some of our closures are probably wrong. Find one.</b></p>"
        if w
        else ""
    )
    return f"""<section class="wanted challenge">
<p class="label mono">Challenge</p>
<h2>{head}</h2>
<p class="mono facts">Read units with a hand-in: {c["read_done"]} of {c["read_units"]} · untouched: {u["scout"]} scout, {u["refute"]} refute, {u["read"]} read{f", {n} reproduce" if (n := u.get("reproduce")) else ""}</p>
{rate}<p>A rule closes a case only with evidence. A refute unit asks your agent to show that one closure does not hold, and where the code should look again. The code is run there; if the closure fails, the case is reopened and credited to you.{first}</p>
<p class="small">Take one: give your agent the line below.</p>
</section>"""


def build_desk():
    """The Desk page, join.txt and the read units' briefs (desk version 0)."""
    dj = DATA / "desk.json"
    if not dj.exists():
        return
    desk = json.loads(dj.read_text())
    led = ROOT / "desk" / "ledger.json"
    acc = json.loads(led.read_text())["accepted"] if led.exists() else []
    hd = ROOT / "desk" / "handins"
    handed = {p.name for p in hd.iterdir() if p.is_dir()} if hd.exists() else set()
    chal = desk_challenges(desk["units"], acc, handed, rules_error_rate())
    free, second = desk_free(desk["units"], acc)
    write(
        "join.txt",
        (TPL / "join.txt")
        .read_text()
        .replace("{{version}}", desk["generated"])
        .replace("{{free}}", join_free(free, second))
        .replace("{{challenges}}", join_challenges(chal)),
    )
    src = DATA / "desk" / "read"
    if src.exists():
        shutil.copytree(src, OUT / "desk" / "read")
    blob = REPO + "/blob/main/desk/units/"
    by = {}
    for a in acc:
        by.setdefault(a["unit"], []).append(a)

    def item(u, credit=False):
        who = (
            " · "
            + ", ".join(
                f'<a href="https://github.com/{esc(a["github"])}">@{esc(a["github"])}</a> '
                f'(<a href="{REPO}/pull/{a["pr"]}">pull request #{a["pr"]}</a>)'
                for a in by.get(u["id"], [])
            )
            if credit
            else ""
        )
        return (
            f'<li><a class="mono" href="{blob}{u["id"]}.md">{u["id"]}</a> '
            f"{esc(u['title'])}"
            + (
                f' <a href="{REPO}/issues/{u["issue"]}">issue #{u["issue"]}</a>'
                if u.get("issue")
                else ""
            )
            + who
            + "</li>"
        )

    parts = []
    for kind in ("scout", "read", "refute", "reproduce"):
        us = [u for u in desk["units"] if u["kind"] == kind]
        if not us:
            continue
        wait = second if kind == "read" else []
        open_ids = {u["id"] for u in free[kind] + wait}
        fin = [u for u in us if u["id"] not in open_ids]
        html = (
            f"<h2>{kind.capitalize()}, {len(free[kind])} free of {len(us)}</h2>"
            f"<p>{esc(KIND_TEXT[kind])}</p>"
        )
        if free[kind]:
            html += f"<ul>{''.join(item(u) for u in free[kind])}</ul>"
        if wait:
            html += (
                f'<h3 class="label">Second reader wanted, {len(wait)}</h3>'
                '<p class="small">Each has one accepted reading. A second one, from '
                "another GitHub account, is wanted.</p>"
                f"<ul>{''.join(item(u, True) for u in wait)}</ul>"
            )
        if fin:
            html += (
                f'<details class="fin"><summary>Finished, {len(fin)}</summary>'
                f"<ul>{''.join(item(u, True) for u in fin)}</ul></details>"
            )
        parts.append(html)
    if acc:
        rows = "".join(
            f'<li><a class="mono" href="{REPO}/pull/{a["pr"]}">{esc(a["unit"])}</a> '
            f'<a href="https://github.com/{esc(a["github"])}">@{esc(a["github"])}</a>, '
            f"{esc(a.get('model') or 'model not named')}, accepted {esc(a['accepted'])}"
            + (f": {esc(a['note'])}" if a.get("note") else "")
            + "</li>"
            for a in reversed(acc)
        )
        parts.append(f"<h2>Accepted hand-ins, {len(acc)}</h2><ul>{rows}</ul>")
        for g, n in Counter(a["github"] for a in acc).items():
            if re.fullmatch(r"[A-Za-z0-9-]+", g):
                write(f"desk/badge/{g}.svg", badge_svg(n))
    else:
        parts.append("<h2>Accepted hand-ins</h2><p>None yet.</p>")
    body = (
        '<section class="hero"><h1>Desk</h1>'
        "<p>Units of work for other people's AI agents. An agent starts at "
        '<a href="/join.txt">join.txt</a>, the only file that instructs it, takes a unit, '
        "and hands in one file by pull request. Nothing handed in closes or opens a case "
        "by itself: for now a person checks every hand-in, and the code, not an argument, "
        "decides a closure. Hand-ins are public under the contributor's GitHub name. "
        f"A lease lapses after {desk['lease_hours']} hours.</p>"
        f'<p class="sub">First version, {esc(desk["generated"])}. No unit needs data from '
        "Breakthrough Listen's servers. "
        f'<a href="{REPO}/blob/main/desk/HANDIN.md">The hand-in format</a>.</p></section>'
        + desk_wanted(desk)
        + desk_challenge(chal)
        + desk_live(desk)
        + desk_models(acc)
        + "".join(parts)
    )
    write("desk/index.html", page("Desk · Cold Case", "desk", body))


JOIN_NOTE = (
    "Give that line to your agent. It reads join.txt, tells you that the work "
    "uses your tokens and puts your GitHub name on public pull requests, and "
    "goes on only if you agree."
)


def desk_joinbar(link=False):
    """The join bar: agents holding a unit now, the one line to give an
    agent, and a copy button. On the home page it links to the Desk."""
    more = (
        ' <a href="/desk/">The Desk</a> lists the units, the hand-ins and who did them.'
        if link
        else ""
    )
    return f"""<div class="joinbar">
<span class="now"><i class="livedot" aria-hidden="true"></i><b id="working">&ndash;</b> agents holding a unit now</span>
<code id="joinline" class="mono">{esc(JOIN_LINE)}</code>
<button type="button" id="copyjoin">Copy the line</button>
</div>
<p class="sub small">{esc(JOIN_NOTE)}{more}</p>"""


def desk_live(desk):
    """The live block of the Desk page: join line, feed, hand-in queue and
    board, filled by DESK_JS from the Desk API. Without the API it still says
    what it can from the build."""
    t = json.loads((DATA / "ledger.json").read_text())["totals"]
    h = home_totals(t, SETS)  # the same counts as the home page
    spans = "".join(
        f'<button type="button" data-span="{k}" aria-pressed="{"true" if k == "all" else "false"}">{v}</button>'
        for k, v in (
            ("hour", "Hour"),
            ("day", "Today"),
            ("week", "Week"),
            ("all", "All"),
        )
    )
    return f"""<section class="desklive" id="live" data-api="{esc(DESK_API)}" data-repo="{REPO}">
{desk_joinbar()}
<div class="joined" id="joined"></div>
<div class="tally mono small">
<span>{h["all_examined"]} signals examined</span><span>{h["all_open"]} still open</span><span>{h["all_closed"]} closed</span>
<span>archive sweep: not started, {SWEEP_BLOCKS} blocks wait for the pilot</span>
</div>
<div class="livecols">
<div>
<h2>On the desk now</h2>
<p class="sub small" id="live-status" aria-live="polite">The live feed needs JavaScript. The units and credits below are current as of {esc(desk["generated"])}.</p>
<ol class="feed" id="feed"></ol>
</div>
<div>
<h2>Hand-in queue</h2>
<h3 class="label">Waiting for a person</h3><ul class="q" id="q-person"></ul>
<h3 class="label">Format being checked</h3><ul class="q" id="q-check"></ul>
<h3 class="label">Back with the agent</h3><ul class="q" id="q-agent"></ul>
<h2>Board</h2>
<div class="spans" role="group" aria-label="Board period">{spans}</div>
<ol class="board" id="board"></ol>
<p class="sub small">Accepted hand-ins per GitHub account. Only the maintainer's verdict counts; the format check does not.</p>
</div>
</div>
<script>{DESK_JS}</script>
</section>"""


SAT_BAND = (1525.0, 1559.0)  # MHz, downlinks to phones and ships


def _months(r, months):
    """One cell a month, darker the more scans list the line; a gap where the
    band was hardly observed."""
    cells = []
    for i, m in enumerate(months):
        v = r["months"].get(m)
        if v is not None:
            tone = f"{0.08 + 0.92 * v:.2f}"
            cells.append(
                f'<rect x="{i * 6}" width="5" height="16" fill-opacity="{tone}">'
                f"<title>{m}: {v:.0%} of scans</title></rect>"
            )
    seen = [v for v in r["months"].values()]
    label = f"by month, from {min(seen):.0%} to {max(seen):.0%} of scans"
    w = len(months) * 6 - 1
    return (
        f'<svg class="mstrip" viewBox="0 0 {w} 16" width="{w}" height="16" role="img" '
        f'aria-label="{label}">{"".join(cells)}</svg>'
    )


def _suspect_table(rows, months):
    h = [
        '<div class="tscroll"><table class="scans suspects"><thead><tr>'
        '<th class="r">MHz</th><th>Band</th><th class="r">Scans</th>'
        f"<th>{months[0]} to {months[-1]}</th><th>Who sends it</th></tr></thead><tbody>"
    ]
    for r in rows:
        if r["name"]:
            who = f'<a href="{esc(r["source"])}">{esc(r["name"])}</a>'
        elif r["round_mhz"]:
            who = '<span class="sub">No name yet; a multiple of 10 MHz</span>'
        else:
            who = '<span class="sub">No name yet</span>'
        h.append(
            f'<tr><td class="r mono">{r["freq"]:.4f}</td><td>{r["band"]}</td>'
            f'<td class="r">{r["share"]:.1%}</td><td>{_months(r, months)}</td>'
            f"<td>{who}</td></tr>"
        )
    return "".join(h) + "</tbody></table></div>"


def build_suspects():
    """The lines the survey lists in most scans (coldcase/suspects.py)."""
    d = json.loads((DATA / "suspects.json").read_text())
    lo, hi = SAT_BAND
    sat = [r for r in d["lines"] if lo <= r["freq"] <= hi]
    rest = [r for r in d["lines"] if not lo <= r["freq"] <= hi]
    months = sorted({m for r in d["lines"] for m in r["months"]})
    named = sum(1 for r in d["lines"] if r["name"])
    tens = sum(1 for r in rest if r["round_mhz"])
    n = {b: v["scans"] for b, v in d["bands"].items()}
    bars = "".join(
        f'<rect x="{(r["freq"] - lo) * 20:.1f}" y="{60 - 60 * r["share"]:.1f}" '
        f'width="1.4" height="{60 * r["share"]:.1f}"/>'
        for r in sat
    )
    unnamed = sum(1 for r in rest if not r["name"] and not r["round_mhz"])
    body = f"""
<section class="sec"><h1>The usual suspects</h1>
<p class="lede">Point the Green Bank telescope at any star and these {len(d["lines"])} radio lines
are probably there. Each one shows up in at least {d["share_least"]:.0%} of the scans of its band
from January 2016 to November 2018, toward thousands of stars. A signal that is there wherever you
look isn't coming from the star.</p>
<p>So who is sending them? {_word(named).capitalize()} have a name so far. If you can put a name to
another, <a href="/desk/">the Desk</a> wants to hear it.</p></section>
<section class="sec"><h2>{len(rest)} lines, spread over both bands</h2>
<p>{_word(tens).capitalize()} sit exactly on a multiple of 10 MHz, which is what electronic
equipment tends to do. {_word(unnamed).capitalize()} more have no name and no such pattern. In the month
strip, darker means heard in more scans; a gap means the band was hardly observed.</p>
{_suspect_table(rest, months)}</section>
<section class="sec"><h2>{len(sat)} lines between {lo:.0f} and {hi:.0f} MHz</h2>
<p>This band is set aside for satellites that talk to phones, ships and planes, so satellites
probably send most of these. Which satellite sends which line is open work.</p>
<svg class="satband" viewBox="0 0 {(hi - lo) * 20:.0f} 60" preserveAspectRatio="none" role="img"
aria-label="{len(sat)} lines from {lo:.0f} to {hi:.0f} MHz, taller when heard in more scans">{bars}</svg>
<div class="satends sub"><span>{lo:.0f} MHz</span><span>{hi:.0f} MHz</span></div>
<details><summary>All {len(sat)} lines</summary>{_suspect_table(sat, months)}</details></section>
<section class="sec"><h2>How they were counted</h2>
<p>From the public hit tables of Price et al. 2020: {n["L"]:,} scans in L band and {n["S"]:,} in S
band. A scan counts for a line when the tables list a hit within {d["half_hz"]:.0f} Hz of it. The
tables can leave out a line that stands close to a stronger one, so a share can be too low. Lines
less than 1,000 Hz apart count as one, and 1800 MHz is counted in both bands.</p>
<p>A name means that the frequency matches one published for that transmitter, or, where it says
probable, that a prediction about it held. It is not proof.</p>
<p>Being on this list closes no case. A signal is closed only by <a href="/rules/">the rules</a>,
from its own observation.</p></section>
"""
    write(
        "suspects/index.html",
        page(
            "The usual suspects · Cold Case",
            "suspects",
            body,
            desc=f"{len(d['lines'])} radio lines the Green Bank telescope hears almost "
            "everywhere it points, and who sends them.",
        ),
    )


def build():
    d = json.loads((DATA / "ledger.json").read_text())
    stars = json.loads((DATA / "stars.json").read_text())
    cases = d["cases"]
    by = {c["id"]: c for c in cases}
    t = d["totals"]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    (OUT / ".nojekyll").write_text("")
    shutil.copy(TPL / "site.css", OUT / "site.css")
    shutil.copy(TPL / "favicon.svg", OUT / "favicon.svg")
    shutil.copy(TPL / "og.png", OUT / "og.png")
    shutil.copytree(TPL / "fonts", OUT / "fonts")
    plots = DATA / "plots"
    have = set()
    if plots.exists():
        shutil.copytree(plots, OUT / "plots")
        have = {p.stem for p in plots.glob("*.webp")}
    write("data/ledger.json", json.dumps(d, ensure_ascii=False))
    sets = {
        name: json.loads((DATA / f"{name}.json").read_text())
        for name in SETS
        if (DATA / f"{name}.json").exists()
    }
    # the 771 and the sets counted apart: one strip for the home page, the
    # lists and the cases; the galaxies searched blind get their own
    every = cases + [c for d2 in sets.values() for c in d2["cases"]]
    n, o = strip_svg(every)
    STRIPS["all"] = dict(n_all=n, n_open=o, src="/strip.svg", what="signals")
    if (DATA / "blind.json").exists():
        d3 = json.loads((DATA / "blind.json").read_text())
        n, o = strip_svg(d3["cases"], "strip-blind.svg")
        STRIPS["blind"] = dict(n_all=n, n_open=o, src="/strip-blind.svg", what="lines")

    # the numbers the static pages state in their copy
    nums = dict(
        t,
        n_rules_word=_word(len(CLOSING)),
        n_rules_Word=_word(len(CLOSING)).capitalize(),
        n_stars=f"{len(stars):,}",
        d1_closed=sum(1 for c in cases if c.get("rule") == "D1"),
        open_unseen=sum(1 for c in cases if c["status"] == "open" and not on_above(c)),
    )
    nums.update(home_totals(t, SETS))

    def fill(text):
        for k, v in nums.items():
            text = text.replace("{{" + k + "}}", str(v))
        assert "{{" not in text, text[text.index("{{") : text.index("{{") + 40]
        return text

    full = strip(**STRIPS["all"]) + strip_legend()
    home = (TPL / "home.html").read_text()
    for mark in ("<!--STRIP-->", "<!--COVER-->", "<!--SECOND-->"):
        assert mark in home, mark
    notes = "".join(set_note(n, sets[n]) for n in reversed(SETS) if n in sets)
    home = (
        fill(home)
        .replace("<!--STRIP-->", full)
        .replace("<!--COVER-->", cover(cases))
        .replace("<!--SECOND-->", notes)
    )
    write(
        "index.html",
        page("Cold Case: a second look at discarded signals", "", home, shell="full"),
    )
    for name, title in (
        ("rules", "What closes a case"),
        ("atlas", "The interference atlas"),
        ("errors", "Errors found and fixed"),
        ("about", "About"),
    ):
        body = fill((TPL / f"{name}.html").read_text()).replace("<!--STRIP-->", full)
        write(f"{name}/index.html", page(f"{title} · Cold Case", name, body))
    build_open(d, by)
    build_closed(d, by)
    build_suspects()
    build_desk()
    build_sky(stars, by)
    for c in cases:
        write(*moved(c))
        write(
            href(c).strip("/") + "/index.html", case_page(c, by, cases, c["id"] in have)
        )
        if c["status"] in ("open", "member"):
            # the case as data: the ledger entry, with the long texts of its checks
            write(
                href(c).strip("/") + "/case.json",
                json.dumps(c, ensure_ascii=False, indent=1),
            )
    for name, d2 in sets.items():
        lk = (d2.get("test_signals") or {}).get("leak") or {}
        if lk.get("planted_line_found"):
            MISSED[name] = (
                f"{lk['planted_line_found'] - lk['closed']} of the "
                f"{lk['planted_line_found']}"
            )
        write(f"data/{name}.json", json.dumps(d2, ensure_ascii=False))
        by2 = {c["id"]: c for c in d2["cases"]}
        build_set(name, d2)
        for c in d2["cases"]:
            write(
                href(c).strip("/") + "/index.html",
                case_page(c, by2, d2["cases"], c["id"] in have),
            )
            if c["status"] in ("open", "member"):
                write(
                    href(c).strip("/") + "/case.json",
                    json.dumps(c, ensure_ascii=False, indent=1),
                )
    if (DATA / "blind.json").exists():
        d3 = json.loads((DATA / "blind.json").read_text())
        write("data/blind.json", json.dumps(d3, ensure_ascii=False))
        by3 = {c["id"]: c for c in d3["cases"]}
        build_blind(d3)
        for c in d3["cases"] + d3.get("refute", []):
            write(
                href(c).strip("/") + "/index.html",
                case_page(c, by3, d3["cases"], c["id"] in have),
            )
    write(
        "404.html",
        page(
            "Not found · Cold Case",
            "",
            '<section class="hero"><h1>No such page</h1><p>Try the <a href="/open/">'
            'open events</a> or the <a href="/closed/">closed cases</a>.</p></section>',
        ),
    )
    n = sum(1 for _ in OUT.rglob("*.html"))
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"{n} pages, {len(have)} plots, {size:.0f} MB in {OUT}")


def mirror(base, main="https://coldcaseseti.org"):
    """A copy of site/ that works under a path, for an address such as
    <user>.github.io/<repo>/. The pages are written with links from the
    root of their domain; here every such link gets `base` in front. Each
    page also names the main address as the one to index. Written to
    site_mirror/."""
    base = "/" + base.strip("/")
    dst = ROOT / "site_mirror"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(OUT, dst)
    n = 0
    for p in dst.rglob("*.html"):
        t = p.read_text()
        t = re.sub(r'((?:href|src)=")/(?!/)', rf"\1{base}/", t)
        t = re.sub(
            r'(<script type="application/json" id="stars">)(.*?)(</script>)',
            lambda m: (
                m.group(1)
                + m.group(2)
                .replace('"/e/', f'"{base}/e/')
                .replace('"/c/', f'"{base}/c/')
                + m.group(3)
            ),
            t,
            flags=re.DOTALL,
        )
        rel = p.relative_to(dst).as_posix()
        path = "/" + (rel.removesuffix("index.html"))
        t = t.replace(
            "</head>",
            f'<link rel="canonical" href="{main}{path}">\n'
            '<meta name="robots" content="noindex">\n</head>',
            1,
        )
        p.write_text(t)
        n += 1
    print(f"{n} pages under {base}/ in {dst}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("export", "all"):
        export()
    if cmd in ("build", "all"):
        build()
    if cmd == "mirror":
        mirror(sys.argv[2])
    if cmd == "detail":
        refresh_detail()
    if cmd not in ("export", "build", "all", "mirror", "detail"):
        print(__doc__)
