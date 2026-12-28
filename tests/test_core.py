"""Small tests on synthetic data for the parts that went wrong before: which
way a drift points, where the seed search looks, and the rules' arithmetic.
No network, no stored cases.

    uv run pytest -q
"""

import numpy as np
import pytest

from coldcase import checks, companions, investigate, triage
from coldcase import dedoppler as dd

FOFF_MHZ = 2.7939677238464355e-6  # the high-resolution product: 2.79 Hz
TSAMP = 18.253611008
NT, NF = 16, 4096
F_LOW = 1500.0  # MHz of channel 0
MJD0 = 58000.0
SCAN_S = 300.0


def cutout(t_index, rng):
    """Noise for one five-minute scan; scan t_index starts t_index scans in."""
    return {
        "data": rng.normal(100.0, 1.0, (NT, NF)).astype(np.float32),
        "fch1": F_LOW,
        "foff": FOFF_MHZ,
        "tsamp": TSAMP,
        "tstart": MJD0 + t_index * SCAN_S / 86400.0,
        "source_name": "STAR" if t_index % 2 == 0 else "OTHER",
    }


def cadence(seed=1):
    rng = np.random.default_rng(seed)
    scans = [{"pos": i, "role": "ON" if i % 2 == 0 else "OFF"} for i in range(6)]
    return scans, [cutout(i, rng) for i in range(6)]


def inject(scans, cuts, f0, drift, snr, present_on=(1, 1, 1)):
    investigate.apply_injection(
        {
            "inject": {
                "f0_mhz": f0,
                "drift": drift,
                "snr": snr,
                "present_on": list(present_on),
                "scint": [1.0, 1.0, 1.0],
            }
        },
        scans,
        cuts,
    )


def chan_mhz(k):
    return F_LOW + k * FOFF_MHZ


def test_catalogue_sign_is_opposite_to_the_data():
    assert checks.CATALOGUE_DRIFT_SIGN == -1.0


def test_search_reports_the_drift_with_the_data_sign():
    scans, cuts = cadence()
    f0 = chan_mhz(2000)
    inject(scans, cuts, f0, +0.5, 60)
    c = cuts[0]
    hits = dd.search(
        c["data"], c["foff"] * 1e6, c["tsamp"], max_drift=1.0, snr_min=10, top=3
    )
    assert hits, "the injected tone was not found"
    h = hits[0]
    assert h["drift"] > 0
    assert abs(h["drift"] - 0.5) < 0.05
    assert abs(investigate._freq(c, h["chan"]) - f0) * 1e6 < 10


def test_seed_search_takes_the_tone_at_the_catalogue_position():
    """The hit table lists the drift with the other sign; a stronger line of
    the same drift 600 Hz away is another line, not the candidate."""
    scans, cuts = cadence(2)
    f0 = chan_mhz(2000)
    inject(scans, cuts, f0, 0.3, 40)
    inject(scans, cuts, f0 + 600e-6, 0.3, 200)
    case = {"freq_mhz": f0, "drift": -0.3, "mjd": MJD0, "freq_exact": True}
    _, info = investigate.pick_seed(case, scans, cuts, 5.0)
    assert info["recovered"]
    assert abs(info["offset_from_catalogue_hz"]) < 15
    assert info["drift"] > 0


def test_seed_search_keeps_the_strongest_on_scan():
    """A tone absent from the catalogue's scan but present in the later ON
    scans is found there, where it is strong, not as a weak hit in the
    first scan."""
    scans, cuts = cadence(3)
    f0 = chan_mhz(2000)
    inject(scans, cuts, f0, 0.2, 60, present_on=(0, 1, 1))
    inject(scans, cuts, f0 + 20e-6, 0.2, 14, present_on=(1, 0, 0))
    case = {"freq_mhz": f0, "drift": -0.2, "mjd": MJD0, "freq_exact": True}
    _, info = investigate.pick_seed(case, scans, cuts, 5.0)
    assert info["recovered"]
    assert info["seed_pos"] in (2, 4)
    assert info["snr"] > 30


def test_seed_search_finds_nothing_in_noise():
    scans, cuts = cadence(4)
    case = {"freq_mhz": chan_mhz(2000), "drift": -0.3, "mjd": MJD0, "freq_exact": True}
    _, info = investigate.pick_seed(case, scans, cuts, 5.0)
    assert not info["recovered"]


def test_flash_rule():
    burst = {
        "track_without_strongest_sample": {
            "share_of_full_snr": 0.3,
            "full_snr": 20.0,
            "full_control_max_snr": 10.0,
            "snr": 6.0,
            "control_max_snr": 8.0,
        }
    }
    steady = {
        "track_without_strongest_sample": {
            "share_of_full_snr": 0.9,
            "full_snr": 20.0,
            "full_control_max_snr": 10.0,
            "snr": 18.0,
            "control_max_snr": 8.0,
        }
    }
    assert triage.flash(burst)[0].startswith("D4")
    assert triage.flash(steady) == (None, None)


@pytest.mark.parametrize(
    "there, want, corr, expected",
    [
        (set(), {0}, 0.9, "no distinct line"),
        ({0, 1}, {0}, 0.9, "a line, in other scans than the event"),
        ({0}, {0}, 0.2, "a line in the same scans, not following the event"),
        ({0}, {0}, None, "a line in the same scans, not following the event"),
        ({2}, {2, 4}, 0.8, "companion"),
    ],
)
def test_companion_outcome(there, want, corr, expected):
    assert companions.outcome(there, want, corr) == expected


def _bundle(f0=1600.0):
    return {
        "seed": {"freq_mhz": f0, "seed_pos": 0},
        "scans": [{"pos": 0, "chan_hz": 2.79}],
    }


def _lead(f, r=0.95):
    return {"freq_mhz": f, "outcome": "companion", "correlation_with_event": r}


def test_d8_closes_on_a_local_member():
    comp = {
        "leads": [_lead(1600.011)],
        "members": [
            {
                "freq_mhz": 1600.011,
                "status": "closed",
                "direct_evidence": [
                    "D4: 58% of the track's power is in one time sample"
                ],
            }
        ],
    }
    text, flag = triage.companion_rule(_bundle(), comp)
    assert text and text.startswith("D8")


def test_d8_flags_sidebands_and_closes_nothing_on_them():
    f0 = 1600.0
    sym = {"leads": [_lead(f0 - 0.011), _lead(f0 + 0.011 + 3e-6)]}
    asym = {"leads": [_lead(f0 - 0.011198), _lead(f0 + 0.010599)]}
    text, flag = triage.companion_rule(_bundle(f0), sym)
    assert text is None and "sidebands" in flag  # modulation is not locality
    text, flag = triage.companion_rule(_bundle(f0), asym)
    assert text is None and flag and "sidebands" not in flag


def test_d8_is_silent_without_companions():
    comp = {"leads": [{"freq_mhz": 1600.02, "outcome": "no distinct line"}]}
    assert triage.companion_rule(_bundle(), comp) == (None, None)


def _inject_one(scan, cut, f0, drift, snr):
    """A tone in one scan only, starting at f0 at that scan's start."""
    investigate.apply_injection(
        {
            "inject": {
                "f0_mhz": f0,
                "drift": drift,
                "snr": snr,
                "present_on": [1],
                "scint": [1.0],
            }
        },
        [{"pos": scan["pos"], "role": "ON"}],
        [cut],
    )


def test_follow_line_reaches_an_off_scan_when_the_drift_changes():
    scans, cuts = cadence(5)
    f0 = chan_mhz(2000)
    _inject_one(scans[0], cuts[0], f0, 0.5, 60)
    # in the next scan the same emitter carries on, drifting faster now (a
    # tone smeared over several channels per sample needs more power to show)
    _inject_one(scans[1], cuts[1], f0 + (0.5 * SCAN_S + 30) * 1e-6, 0.8, 150)
    info = {"recovered": True, "freq_mhz": f0, "drift": 0.5, "snr": 60}
    fl = investigate.follow_line(scans, cuts, 0, info)
    assert [x["pos"] for x in fl["chain"]][:2] == [0, 1]
    assert fl["chance"] is not None and fl["chance"] < triage.CHANCE_MAX


def test_follow_line_stops_in_noise():
    scans, cuts = cadence(6)
    f0 = chan_mhz(2000)
    _inject_one(scans[0], cuts[0], f0, 0.5, 60)
    info = {"recovered": True, "freq_mhz": f0, "drift": 0.5, "snr": 60}
    fl = investigate.follow_line(scans, cuts, 0, info)
    assert fl["off_scans_reached"] == 0 and fl["chance"] is None


def test_d6_finds_an_event_and_its_companions_on_one_clock():
    from coldcase import harmonics

    clk = 24.0 * (1 - 108e-6)
    lines = [
        {
            "id": i,
            "target": "T",
            "f": n * clk,
            "drift": -0.07,
            "scan": "s",
            "mjd": 1.0,
            "pos": 0,
        }
        for i, n in (("event", 59), ("c1", 58), ("c2", 62))
    ]
    fams = harmonics.find_families(lines)
    assert len(fams) == 1 and fams[0]["passes"]
    assert fams[0]["clock_mhz"] == 24 and abs(fams[0]["ppm"] + 108) < 0.01
    assert sorted(x["n"] for x in fams[0]["lines"]) == [58, 59, 62]


def test_d6_ignores_lines_off_the_grid():
    from coldcase import harmonics

    clk = 24.0 * (1 - 108e-6)
    lines = [
        {
            "id": "event",
            "target": "T",
            "f": 59 * clk,
            "drift": 0,
            "scan": "s",
            "mjd": 1.0,
            "pos": 0,
        },
        {
            "id": "c1",
            "target": "T",
            "f": 58 * clk + 0.0137,
            "drift": 0,
            "scan": "s",
            "mjd": 1.0,
            "pos": 0,
        },
    ]
    assert not any(f["passes"] for f in harmonics.find_families(lines))


def test_a_steady_fast_tone_is_not_a_burst():
    """A tone drifting 4 Hz/s crosses about 26 channels in one sample; its
    power must come out spread over the samples, not in one of them."""
    for seed in range(5):
        scans, cuts = cadence(10 + seed)
        f0 = chan_mhz(1000)
        inject(scans, cuts, f0, 4.0, 40 * 27)
        c = cuts[0]
        tp = dd.time_profile(c["data"], c["foff"] * 1e6, c["tsamp"], 1000, 4.0)
        assert tp["largest_single_sample_share"] < triage.BURST_SHARE, tp


def _flash(cut, k, sample=5, amp=300.0):
    """A one-sample flash a few channels wide."""
    cut["data"][sample, k - 1 : k + 2] += amp


def test_seed_search_passes_over_a_flash_for_a_steady_tone():
    """A stronger flash in the seed's window is not taken for the event when a
    steady tone of at least half its S/N is there too."""
    scans, cuts = cadence(20)
    k0 = 2000
    f0 = chan_mhz(k0)
    inject(scans, cuts, f0 + 25e-6, 0.3, 90)
    _flash(cuts[0], k0)
    case = {"freq_mhz": f0, "drift": -0.3, "mjd": MJD0, "freq_exact": True}
    i, info = investigate.pick_seed(case, scans, cuts, 5.0)
    assert info["recovered"]
    assert "flash_passed_over" in info, info
    assert info["flash_passed_over"]["snr"] > info["snr"]
    assert abs(info["offset_from_catalogue_hz"] - 25) < 15
    tp = dd.time_profile(
        cuts[i]["data"],
        FOFF_MHZ * 1e6,
        TSAMP,
        round((info["freq_mhz"] - F_LOW) / FOFF_MHZ),
        info["drift"],
    )
    assert tp["largest_single_sample_share"] <= investigate.FLASH_SHARE


def test_seed_search_keeps_a_flash_alone():
    scans, cuts = cadence(21)
    k0 = 2000
    _flash(cuts[0], k0)
    case = {"freq_mhz": chan_mhz(k0), "drift": -0.3, "mjd": MJD0, "freq_exact": True}
    _, info = investigate.pick_seed(case, scans, cuts, 5.0)
    assert info["recovered"]
    assert "flash_passed_over" not in info


def test_followup_events():
    import pytest

    from coldcase import followup

    if not (followup.TABLES / "lband2019" / "lband2019_events.csv").exists():
        pytest.skip("survey event tables not downloaded")
    ev = followup.events()
    assert len(ev) == 34
    assert sum(e["band"] == "L" for e in ev) == 32
    assert all(57000 < e["mjd"] < 58500 for e in ev)
    # the two-hit event is entered at its stronger hit
    two = [e for e in ev if e["n_hits"] == 2][0]
    assert two["freq_mhz"] == 2257.476725


def test_probe_finds_the_line_in_one_scan_of_another_star(monkeypatch):
    from coldcase import probe

    monkeypatch.setattr(probe, "WINDOW_HZ", 50.0)
    rng = np.random.default_rng(7)
    nf, k0, step = 16384, 8192, 1100
    f0 = chan_mhz(k0)
    nulls = [chan_mhz(k0 + s * m * step) for m in range(1, 6) for s in (-1, 1)]
    rows = []
    for i in range(6):
        cut = cutout(i, rng)
        cut["data"] = rng.normal(100.0, 1.0, (NT, nf)).astype(np.float32)
        if i == 2:
            _inject_one({"pos": i}, cut, f0, -0.12, 60.0)
        got = probe.measure(cut, [f0] + nulls, -0.12, 0.08)
        rows.append({"source": f"S{i}", "event": got[0], "nulls": got[1:]})
    s = probe.summarise(rows)
    assert s["scans_measured"] == 6 and s["null_trials"] == 60
    assert s["scans_matched"] == 1 and s["stars_matched"] == ["S2"]
    assert rows[2]["event"]["margin"] >= triage.OFF_MARGIN
    assert s["chance_of_this_many"] < 0.5


def test_probe_count_near_keeps_window_time_and_drift():
    from coldcase import probe

    f, t = 2000.0, 58000.0
    hits = [
        (f + 500e-6, -0.12, t + 0.5, "A", ("A", 1)),  # in window, drift fits
        (f - 1500e-6, 0.30, t + 2.0, "B", ("B", 2)),  # in window, other drift
        (f + 3000e-6, -0.12, t, "C", ("C", 3)),  # outside 2 kHz
        (f, -0.12, t + 9.0, "D", ("D", 4)),  # outside 7 days
    ]
    near, scans, same = probe.count_near(hits, f, -0.12, t, 7.0)
    assert scans == {("A", 1), ("B", 2)} and same == {("A", 1)}


def test_probe_perm_ranks_a_line_that_persists_and_not_a_crowded_band():
    from coldcase import probe_perm

    rng = np.random.default_rng(3)
    fo, nf, k_e = 2.8, 40000, 20000.0

    def scans(n, line, crowd):
        out = []
        for _ in range(n):
            best = rng.normal(3.0, 1.0, nf)
            if crowd:  # strong lines everywhere, one window in ten
                for k in rng.choice(nf, nf // 360, replace=False):
                    best[k] = rng.uniform(50, 500)
            if line:
                best[int(k_e) + rng.integers(-5, 6)] = 40.0
            out.append((best, k_e, fo))
        return out

    clean = probe_perm.one_width(scans(12, True, False), 50.0)
    assert clean["P"] <= 1 / clean["windows"] * 1.01  # nothing else does as well
    assert clean["scans_standing_out"] == 12
    empty = probe_perm.one_width(scans(12, False, False), 50.0)
    assert empty["P"] > 0.02
    crowded = probe_perm.one_width(scans(12, False, True), 50.0)
    assert crowded["P"] > 0.02


def _session(margins):
    return {
        "scans": [
            {
                "source": f"S{i}",
                "minutes_from_event": -6.0 * (i + 1),
                "offset_hz": 10.0,
                "separation_deg": 5.0,
                "margin_over_control_max": m,
                "controls": {"n": 46, "max_snr": 5.0, "second_snr": 4.8},
            }
            for i, m in enumerate(margins)
        ]
    }


def test_d7_needs_two_matching_scans():
    one, st = triage.session_rule(_bundle(), _session([9.0, -1.0, -0.5, -0.8]))
    assert one is None and st["scans_matched"] == 1  # one scan is only a flag
    assert st["chance_of_this_many"] < triage.CHANCE_MAX
    two, _ = triage.session_rule(_bundle(), _session([9.0, 4.0, -0.5, -0.8]))
    assert two.startswith("D7")


def _burst_bundle(without):
    row = {
        "pos": 0,
        "role": "ON",
        "track": {"snr": 60.0},
        "control_windows": {"max_snr": 5.0},
        "track_time_profile": {"largest_single_sample_share": 0.55},
        "track_without_strongest_sample": without,
    }
    return {"seed": {"recovered": True, "seed_pos": 0, "freq_mhz": 1600.0, "drift": 0.1}, "scans": [row]}


def test_d4_share_alone_does_not_close_a_line_that_survives():
    survives = {"snr": 40.0, "control_max_snr": 5.0, "full_snr": 60.0,
                "full_control_max_snr": 5.0, "share_of_full_snr": 0.67}
    dec = triage.decide(_burst_bundle(survives))
    assert dec["status"] == "open" and any("still stands" in f for f in dec["flags"])
    gone = {"snr": 4.0, "control_max_snr": 5.0, "full_snr": 60.0,
            "full_control_max_snr": 5.0, "share_of_full_snr": 0.07}
    dec = triage.decide(_burst_bundle(gone))
    assert dec["status"] == "closed" and dec["verdict"] == "not_a_tone"


def test_curvature_measures_a_bend_and_not_a_straight_line():
    from coldcase import curvature

    rng = np.random.default_rng(5)
    f0 = F_LOW + 1500 * FOFF_MHZ
    for bend in (0.0, 4e-3):
        cu = cutout(0, rng)
        for i in range(NT):
            t = (i + 0.5) * TSAMP
            f = f0 + (-0.8 * t + 0.5 * bend * (t - 150.0) ** 2) * 1e-6
            k = int(round((f - F_LOW) / FOFF_MHZ))
            cu["data"][i, k] += 30.0
        r = curvature.fit(curvature.follow_scan(cu, f0 + 0.5 * bend * 150.0**2 * 1e-6, -0.8))
        assert r["n_samples"] == NT
        assert abs(r["bend_hz_s2"] - bend) < 5 * r["bend_err"] + 2e-4
    assert curvature.rule({"flag": False}) is None
    assert "not enough to close" in curvature.rule(
        {"flag": True, "bend_hz_s2": 5e-4, "bend_err": 7e-5, "times_sky": 500, "sky_hz_s2": -1e-6}
    )


def test_d9_factor_does_not_move_when_events_are_added(tmp_path, monkeypatch):
    """D9's factor is fixed in advance: probing another event must not change
    the verdict or text on one already probed, and a 33rd event is refused."""
    from coldcase import probe_perm, remote

    monkeypatch.setattr(remote, "ROOT", tmp_path)
    ev = tmp_path / "cases" / "evidence"
    out = {
        "case_id": "f000",
        "scans_used": 30,
        "P_corrected": 0.001,
        "best_half_hz": 50.0,
        "widths": [
            {
                "half_hz": 50.0,
                "P": 0.001 / 3,
                "windows": 7150,
                "scans_standing_out": 5,
                "scans": [{"p_scan": 0.001, "hours_from_event": 3.0}] * 5,
            }
        ],
    }
    before = probe_perm.closure(out)
    assert before is not None  # 0.001 x 32 < 0.05
    for i in range(20):
        (ev / f"x{i:02d}").mkdir(parents=True)
        (ev / f"x{i:02d}" / probe_perm.NAME).write_text("{}")
    assert probe_perm.closure(out) == before
    for i in range(20, probe_perm.D9_K):
        (ev / f"x{i:02d}").mkdir(parents=True)
        (ev / f"x{i:02d}" / probe_perm.NAME).write_text("{}")
    with pytest.raises(SystemExit):
        probe_perm.run("new_event")


def test_d10_recurrence_reading():
    """A frequency listed toward many stars on several days, in a band where
    drawn frequencies rarely are, meets D10; a frequency like the rest of
    the band does not; the factor does not depend on how many were read."""
    from coldcase import recur

    rng = np.random.default_rng(3)
    f_e, n_bg = 1500.0, 4000
    freq = list(rng.uniform(f_e - 1.0, f_e + 1.0, n_bg))
    star = [f"HIP{int(i)}" for i in rng.integers(0, 300, n_bg)]
    mjd = list(rng.uniform(57400, 57500, n_bg))
    quiet = recur.read(freq, np.array(star, dtype=object), mjd, f_e + 0.3, seed=1)
    for w in quiet["widths"]:
        assert not recur.meets(w)
    for i in range(20):  # the same line toward 20 stars over 40 days
        freq.append(f_e + rng.uniform(-1e-4, 1e-4))
        star.append(f"HIP9{i:03d}")
        mjd.append(57400 + 2 * i)
    out = recur.read(freq, np.array(star, dtype=object), mjd, f_e, seed=1)
    w = out["widths"][0]
    assert w["stars"] >= 20 and w["days"] >= 2
    assert w["P"] == 1 / (1 + out["draws"]) and recur.meets(w)
    assert not recur.meets(dict(w, stars=4)) and not recur.meets(dict(w, days=1))
    assert recur.star_of("hip42333_off") == "HIP42333"


def test_header_declination_corrected_from_the_catalogue():
    from coldcase import positions

    # -12d32m41s packed with the sign on the degrees only reads back as -12.13
    assert abs(positions.packed_wrong(-12.5447) - (-12.1331)) < 1e-3
    # borrow across the degree: -6d50m36s reads back as -5.83
    assert abs(positions.packed_wrong(-6.8433) - (-5.8345)) < 1e-3
    # between 0 and -1 degree the sign is lost altogether
    assert positions.packed_wrong(-0.726) > 0
    cat = positions.at("Hip100064", 57529.4)[1]
    assert abs(cat - (-12.545)) < 0.01
    # a wrong header is replaced, a right one and an unknown star are kept
    assert positions.true_dec("HIP100064", -12.1331, 57529.4) == (
        cat,
        "sign on the degrees only",
    )
    assert positions.true_dec("HIP100064", -12.5447, 58223.5) == (-12.5447, None)
    assert positions.true_dec("HIP71253", 12.521, 57511.3)[1] == "sign dropped"
    assert positions.true_dec("VOYAGER1", 12.2, 57000.0) == (12.2, None)
    assert positions.true_dec("HIP36357", 23.9, 57000.0) == (23.9, None)
    d = positions.correct(
        {"source_name": "HIP54677", "dec_deg": -13.684, "tstart": 57541.0}
    )
    assert abs(d["dec_deg"] - (-14.99)) < 0.01 and d["dec_header"] == -13.684
    b = {
        "pointing": {"ra_hours": 20.30092, "dec_deg": -12.1331},
        "case": {"target": "HIP100064", "mjd": 57529.4},
    }
    assert abs(positions.pointing(b)[1] - cat) < 1e-9


def test_steady_lines_do_not_use_up_the_search_budget():
    """Many strong lines with no drift (a satellite band) used to fill `top`
    before a weaker drifting tone was reached; with min_drift they mask their
    ghosts but are not counted."""
    scans, cuts = cadence(7)
    c = cuts[0]
    for k in range(300, 3900, 150):  # 24 steady lines, stronger than the tone
        c["data"][:, k] += 30.0
    f0 = chan_mhz(2010)  # its path (32 channels) stays clear of the lines
    inject(scans, cuts, f0, +0.3, 40)
    fo, step = c["foff"] * 1e6, dd.drift_step(c["foff"] * 1e6, c["tsamp"], NT)

    def found(hits):
        return any(abs(investigate._freq(c, h["chan"]) - f0) * 1e6 < 200 for h in hits)

    old = dd.search(c["data"], fo, c["tsamp"], max_drift=1.0, snr_min=15, top=21, examine=None)
    new = dd.search(
        c["data"], fo, c["tsamp"], max_drift=1.0, snr_min=15, top=21, examine=None,
        min_drift=0.5 * step,
    )
    assert not found([h for h in old if abs(h["drift"]) > 0.5 * step])
    assert found(new)
    assert all(abs(h["drift"]) > 0.5 * step for h in new)


# --- R1: back at the Earth-shifted frequency (flags, never closes)


def _day(outcome, off=True, shift=8000.0, on=4.0, mjd=58100.0):
    same = 4.0 if outcome == "same_telescope_frequency" else 0.2
    return {
        "mjd": mjd,
        "usable": True,
        "shift_hz": shift,
        "off_scans_available": off,
        "outcome": outcome,
        "same": {"best_margin": same},
        "shifted": {"best_margin_on": on, "best_margin_off": 0.1},
    }


def test_r1_flags_a_sky_frame_repeat_with_off_scans():
    b = {"lookalikes_10khz": {"other_targets_similar_drift": 0}}
    rp = {"days": [_day("shifted_frequency_on_star_only"), _day("absent")]}
    text, st = triage.sky_repeat_rule(b, rp)
    assert text and text.startswith("R1:")
    assert st["days_counted"] == 2 and st["days_matched"] == 1


def test_r1_does_not_count_a_day_with_on_star_scans_only():
    b = {"lookalikes_10khz": {"other_targets_similar_drift": 0}}
    rp = {"days": [_day("shifted_frequency_on_star_only", off=False)]}
    text, st = triage.sky_repeat_rule(b, rp)
    assert text is None
    assert st["days_matched"] == 0 and st["on_star_only_matches"] == 1


def test_r1_ignores_days_the_earth_barely_moved():
    rp = {"days": [_day("shifted_frequency_on_star_only", shift=1000.0)]}
    assert triage.sky_repeat_rule({}, rp)[0] is None


def test_r1_is_silent_in_a_crowded_band():
    # 40 lookalikes within 10 kHz: a match on 1 of 1 day is likely chance
    b = {"lookalikes_10khz": {"other_targets_similar_drift": 40}}
    rp = {"days": [_day("shifted_frequency_on_star_only")]}
    text, st = triage.sky_repeat_rule(b, rp)
    assert text is None and st["chance_of_this_many_matches"] >= triage.CHANCE_MAX


def test_r1_never_closes_and_d5_still_does():
    local = {"days": [_day("same_telescope_frequency")]}
    sky = {"days": [_day("shifted_frequency_on_star_only")]}
    assert triage.repeat_rule({}, local)[0]
    assert triage.repeat_rule({}, sky)[0] is None
    assert triage.sky_repeat_rule({}, local)[0] is None


# --- D10: satellite Doppler fit

from coldcase import sat_doppler  # noqa: E402


def _tab(f0, tol=5.0, comb=0.0, half=0.0):
    return {k: np.array([x]) for k, x in zip(("f0", "tol", "comb", "half"), (f0, tol, comb, half))}


def _line(f0, v, a):
    """Measured frequency and drift of a carrier f0 (Hz) at range rates v
    (km/s) and range accelerations a (km/s2), one per scan."""
    v, a = np.asarray(v), np.asarray(a)
    return f0 * (1 - v / sat_doppler.C_KMS), -f0 * a / sat_doppler.C_KMS


def test_d10_fits_a_geostationary_carrier():
    v, a = np.array([[0.002, 0.0021, 0.0022]]), np.array([[1e-8, 1e-8, 1e-8]])
    fm, dm = _line(1381.05e6, v[0], a[0])
    m, *_ = sat_doppler.fit(fm + 2, dm, v, a, np.ones_like(v, bool), _tab(1381.05e6))
    assert m[0]


def test_d10_fits_a_navigation_satellite_drifting_a_hertz_a_second():
    # MEO: range rate up to ~0.8 km/s, range acceleration ~2e-4 km/s2 (~1 Hz/s at L2)
    v, a = np.array([[-0.5, -0.3, -0.1]]), np.array([[2.4e-4, 2.4e-4, 2.4e-4]])
    fm, dm = _line(1227.6e6, v[0], a[0])
    assert np.all(np.abs(dm) > 0.9)
    m, *_ = sat_doppler.fit(fm, dm, v, a, np.ones_like(v, bool), _tab(1227.6e6))
    assert m[0]


def test_d10_rejects_a_line_1_khz_off_the_carrier():
    v, a = np.array([[0.002, 0.002, 0.002]]), np.zeros((1, 3))
    fm, dm = _line(1381.05e6, v[0], a[0])
    m, *_ = sat_doppler.fit(fm + 1000, dm, v, a, np.ones_like(v, bool), _tab(1381.05e6))
    assert not m[0]


def test_d10_takes_a_code_line_but_only_the_same_one_in_every_scan():
    v, a = np.array([[0.1, 0.1, 0.1]]), np.zeros((1, 3))
    tab = _tab(1575.42e6, comb=1000.0, half=1.023e6)
    fm, dm = _line(1575.42e6 + 3000, v[0], a[0])
    m, n, *_ = sat_doppler.fit(fm, dm, v, a, np.ones_like(v, bool), tab)
    assert m[0] and n[0] == 3
    fm[1] += 1000  # the next code line in one scan: not one emitter's line
    assert not sat_doppler.fit(fm, dm, v, a, np.ones_like(v, bool), tab)[0][0]


def test_d10_needs_the_satellite_above_the_horizon():
    v, a = np.array([[0.002, 0.002, 0.002]]), np.zeros((1, 3))
    fm, dm = _line(1381.05e6, v[0], a[0])
    up = np.array([[True, False, True]])
    assert not sat_doppler.fit(fm, dm, v, a, up, _tab(1381.05e6))[0][0]


def test_d10_rule_closes_only_on_a_precise_carrier_rarely_matched_by_chance():
    m = {
        "norad": 1,
        "name": "SAT",
        "carrier": "GPS L3",
        "can_close": True,
        "comb_line": 0,
        "freq_residual_hz": [2.0],
    }
    ok = {"matches": [m], "null": {"offsets": 400, "share_closing_match": 0.0, "share_any_match": 0.0}}
    assert triage.doppler_rule(ok)[0].startswith("D10:")
    busy = {"matches": [m], "null": {"offsets": 400, "share_closing_match": 0.1, "share_any_match": 0.1}}
    assert triage.doppler_rule(busy)[0] is None
    rough = {"matches": [dict(m, can_close=False)], "null": ok["null"]}
    text, st = triage.doppler_rule(rough)
    assert text is None and "roughly" in st["flag"]
    band = {"matches": [dict(m, can_close=False)], "null": dict(ok["null"], share_any_match=1.0)}
    assert "flag" not in triage.doppler_rule(band)[1]


def test_d10_needs_the_upper_bound_under_five_percent():
    # 40 tries with none matching cannot close: the bound is 7.2%
    assert triage.binom_upper(0, 40) > triage.CHANCE_MAX
    assert triage.binom_upper(0, 400) < 0.01
    assert triage.binom_upper(12, 400) < triage.CHANCE_MAX < triage.binom_upper(13, 400)
    m = {
        "norad": 1,
        "name": "SAT",
        "carrier": "GPS L1 C/A",
        "can_close": True,
        "comb_line": 0,
        "comb_hz": 0.0,
        "freq_residual_hz": [2.0, 3.0],
    }
    one_in_40 = {"offsets": 40, "share_closing_match": 0.025, "share_any_match": 0.025}
    assert triage.doppler_rule({"matches": [m], "null": one_in_40})[0] is None
    old = dict(one_in_40, share_closing_match=0.0, share_any_match=0.0)
    assert triage.doppler_rule({"matches": [m], "null": old})[0] is None


def test_d10_comb_line_in_one_scan_only_flags():
    m = {
        "norad": 1,
        "name": "SAT",
        "carrier": "BeiDou B3I",
        "can_close": True,
        "comb_line": 4,
        "comb_hz": 1000.0,
        "freq_residual_hz": [2.0],
    }
    null = {"offsets": 400, "share_closing_match": 0.0, "share_any_match": 0.0}
    text, st = triage.doppler_rule({"matches": [m], "null": null})
    assert text is None and "one on-star scan" in st["flag"]
    # the carrier's own line of a comb is a comb line too
    m0 = dict(m, comb_line=0)
    assert triage.doppler_rule({"matches": [m0], "null": null})[0] is None
    two = dict(m, freq_residual_hz=[2.0, -4.0])
    assert triage.doppler_rule({"matches": [two], "null": null})[0].startswith("D10:")
    # a file written before comb_hz was saved
    legacy = {k: v for k, v in m.items() if k != "comb_hz"}
    assert triage.doppler_rule({"matches": [legacy], "null": null})[0] is None


def test_d10_line_wandering_off_the_curve_only_flags():
    m = {
        "norad": 1,
        "name": "SAT",
        "carrier": "GPS L1 C/A",
        "can_close": True,
        "comb_line": 2,
        "comb_hz": 1000.0,
        "freq_residual_hz": [1.0, 4.0, -2.0],
    }
    null = {"offsets": 400, "share_closing_match": 0.0, "share_any_match": 0.0}
    assert triage.doppler_rule({"matches": [m], "null": null})[0].startswith("D10:")
    off = dict(m, freq_residual_hz=[1.0, 17.0])
    text, st = triage.doppler_rule({"matches": [off], "null": null})
    assert text is None and "scan to scan" in st["flag"] and st["residual_spread_hz"] == 16.0


def test_d10_pretend_offsets_avoid_whole_kilohertz():
    offs = sat_doppler.null_offsets()
    assert len(offs) == sat_doppler.N_NULL >= 400
    a = np.abs(offs)
    assert np.all((a >= 8e3) & (a <= 15e3))
    assert (offs > 0).sum() == (offs < 0).sum()
    # off a 1 kHz comb by more than the fit's tolerance (a few channels)
    gap = np.abs(a - np.round(a / 1e3) * 1e3)
    assert np.mean(gap < 3 * sat_doppler.CHAN_HZ + 5) < 0.05
    assert np.array_equal(offs, sat_doppler.null_offsets())


def test_d10_null_track_in_one_scan_is_the_line():
    tf, td = sat_doppler.null_track({}, [58000.0], [1575.42e6 + 300.0], [-0.4])
    assert np.allclose(tf, [1575.42e6 + 300.0]) and np.allclose(td, [-0.4])


def test_d10_null_track_tells_a_satellite_from_a_sky_line():
    """A satellite's line bends with its Doppler curve between scans; a line
    from the sky that matches it in the first scan drifts straight on, and so
    does every pretend line, so a satellite seen twice passes the chance
    test and the mimic does not match."""
    f0 = 1575.42e6 + 3 * 1000.0
    mjds = [58000.0, 58000.0 + 600 / 86400]
    v = np.array([[0.5, 0.5 + (-1.25e-4) * 600]])
    a = np.array([[-1.0e-4, -1.5e-4]])
    fm, dm = _line(f0, v[0], a[0])
    up = np.ones_like(v, bool)
    tab = _tab(1575.42e6, comb=1000.0, half=1.023e6)
    assert sat_doppler.fit(fm, dm, v, a, up, tab)[0][0]
    tf, td = sat_doppler.null_track({}, mjds, fm, dm)
    assert tf[0] == fm[0] and td[0] == dm[0]
    assert not sat_doppler.fit(tf, td, v, a, up, tab)[0][0]
    hits = sum(
        sat_doppler.fit(tf + off, td, v, a, up, tab)[0][0]
        for off in sat_doppler.null_offsets()
    )
    assert hits == 0
    # the old test, the measured track moved as a whole, matched again on
    # whole kilohertz
    moved = sum(
        sat_doppler.fit(fm + off, dm, v, a, up, tab)[0][0]
        for off in np.arange(8e3, 15e3, 10.0)
    )
    assert moved > 0


def test_d10_carrier_names_match_working_payloads():
    import csv
    import re

    import pytest

    try:
        pay = sat_doppler.payloads()
    except FileNotFoundError:
        pytest.skip("satellite catalogue not downloaded")
    with open(sat_doppler.HAND, newline="") as fh:
        rows = list(csv.DictReader(x for x in fh if not x.startswith("#")))
    working = [r["OBJECT_NAME"] for r in pay.values() if r.get("OPS_STATUS_CODE", "") in sat_doppler.OPERATIONAL]
    for system in sorted({r["system"] for r in rows}):
        rx = [re.compile(r["name_regex"]) for r in rows if r["system"] == system]
        assert any(x.search(n) for x in rx for n in working), system
    # SatNOGS rows only flag
    tab = sat_doppler.carriers(pay)
    assert not any(c["close"] for v in tab.values() for c in v if c["source"].startswith("SatNOGS"))


def test_satnogs_precision_is_read_from_trailing_zeros():
    assert sat_doppler._precision_hz(2304100000) == 100000
    assert sat_doppler._precision_hz(1544512345) == 1


def test_desk_model_board_counts_hand_ins_and_people():
    from coldcase import site

    acc = [
        {"github": "a", "model": "M1", "accepted": "2026-12-12"},
        {"github": "a", "model": "M1", "accepted": "2026-12-18"},
        {"github": "b", "model": "M1", "accepted": "2026-12-14"},
        {"github": "b", "model": "M2 (m-2); cross-checks by M3", "accepted": "2026-12-13"},
        {"github": "c", "accepted": "2026-12-11"},
    ]
    assert site.model_board(acc) == [
        ("M1", 3, 2, "2026-12-18"),
        ("M2", 1, 1, "2026-12-13"),
        ("model not named", 1, 1, "2026-12-11"),
    ]


def test_desk_badge_says_the_count():
    from coldcase import site

    assert "Cold Case Desk: 21 cases" in site.badge_svg(21)
    assert "Cold Case Desk: 1 case<" in site.badge_svg(1)


def test_desk_free_lists_units_without_an_accepted_hand_in():
    """One accepted hand-in finishes a scout or refute unit; a read unit
    with one reading waits for a second reader and is not free."""
    from coldcase import site

    units = [
        {"id": "scout-1", "kind": "scout", "title": "a", "issue": 1},
        {"id": "scout-2", "kind": "scout", "title": "b", "issue": 2},
        {"id": "refute-1", "kind": "refute", "title": "c"},
        {"id": "read-1", "kind": "read", "title": "d", "issue": 4},
        {"id": "read-2", "kind": "read", "title": "e", "issue": 5},
    ]
    acc = [
        {"unit": "scout-1", "kind": "scout"},
        {"unit": "read-1", "kind": "read"},
        {"unit": "read-2", "kind": "read"},
        {"unit": "read-2", "kind": "read"},
    ]
    free, second = site.desk_free(units, acc)
    assert [u["id"] for u in free["scout"]] == ["scout-2"]
    assert [u["id"] for u in free["refute"]] == ["refute-1"]
    assert free["read"] == []
    assert [u["id"] for u in second] == ["read-1"]
    txt = site.join_free(free, second)
    assert "scout, 1 free\n  scout-2  issue #2  b\n" in txt
    assert "  refute-1  c\n" in txt
    assert "read, second reader wanted, 1\n" in txt and "read-1  issue #4" in txt
    assert "scout-1" not in txt and "read-2" not in txt


def test_desk_challenges_count_tries_breaks_and_untouched_units():
    from coldcase import site

    units = [
        {"id": "scout-1", "kind": "scout"},
        {"id": "scout-2", "kind": "scout"},
        {"id": "refute-1", "kind": "refute"},
        {"id": "refute-2", "kind": "refute"},
        {"id": "read-1", "kind": "read"},
    ]
    acc = [
        {"unit": "scout-1", "kind": "scout"},
        {"unit": "refute-1", "kind": "refute"},
        {"unit": "refute-2", "kind": "refute", "outcome": "reopened"},
    ]
    c = site.desk_challenges(units, acc, {"scout-1", "refute-1", "refute-2"})
    assert c == {
        "refute_tries": 2,
        "refute_broken": 1,
        "read_units": 1,
        "read_done": 0,
        "untouched": {"scout": 1, "refute": 0, "read": 1, "reproduce": 0},
        "wrong": None,
    }
    assert "2 tries to break a closure. 1 worked." in site.desk_challenge(c)
    assert "they broke: 1." in site.join_challenges(c)
    c["wrong"] = (38, 1395, "2.7")
    assert "wrongly closed 2.7% of the time (38 of 1,395)" in site.join_challenges(c)
    assert "(38 of 1,395)" in site.desk_challenge(c)
    w = site.rules_error_rate()
    assert w is None or (w[0] < w[1] and float(w[2]) < 100)


def _comb_cuts(line_hz, off_comb=True, step_hz=500.0, comb=True):
    """Six scans, ON and OFF in turn, with a comb of still lines and a line of
    the star at line_hz from a tooth."""
    rng = np.random.default_rng(3)
    ch, nf, nt = 2.7939677, 4096, 16
    scans, cuts = [], []
    for pos in range(6):
        on = pos % 2 == 0
        data = 1 + 0.05 * rng.standard_normal((nt, nf))
        hz = (np.arange(nf) - nf // 2) * ch
        if comb and (on or off_comb):
            for tooth in np.arange(-5000, 5001, step_hz):
                data[:, np.argmin(np.abs(hz - tooth))] += 0.3
        if on:
            data[:, np.argmin(np.abs(hz - line_hz))] += 0.4
        scans.append({"pos": pos, "role": "ON" if on else "OFF"})
        cuts.append(
            {
                "data": data,
                "fch1": 1400.0 - nf // 2 * ch * 1e-6,
                "foff": ch * 1e-6,
                "tsamp": 18.254,
                "tstart": 57000.0 + pos * 340 / 86400,
            }
        )
    return scans, cuts, 0, 1400.0 + line_hz * 1e-6, 0.0


def test_finecomb_flags_a_tooth_on_and_off_the_star():
    from coldcase import finecomb

    rec = finecomb.measure_cuts(*_comb_cuts(0.0))
    assert abs(rec["step_hz"] - 500) < 3
    assert finecomb.decide(rec)


def test_finecomb_leaves_a_line_between_teeth_and_a_comb_of_the_star_alone():
    from coldcase import finecomb

    assert not finecomb.decide(finecomb.measure_cuts(*_comb_cuts(170.0)))
    # a comb seen only on the star could come from the star
    assert not finecomb.decide(finecomb.measure_cuts(*_comb_cuts(0.0, off_comb=False)))
    # one line is not a comb
    assert not finecomb.measure_cuts(*_comb_cuts(0.0, comb=False))["step_hz"]


def test_finecomb_flag_alone_closes_nothing():
    from coldcase import finecomb

    rec = {"flag": True, "step_hz": 500.0, "height": 0.9, "share": 0.05, "excess": 1.0}
    rec["scans"] = [{"pos": 1, "role": "OFF", "height": 0.9, "share": 0.02}]
    survives = {"snr": 40.0, "control_max_snr": 5.0, "full_snr": 60.0,
                "full_control_max_snr": 5.0, "share_of_full_snr": 0.67}
    bare = triage.decide(_burst_bundle(survives))
    dec = triage.decide(_burst_bundle(survives), finecomb_rec=rec)
    assert dec["status"] == bare["status"] == "open"
    assert set(dec["flags"]) == {finecomb.rule(rec), *bare["flags"]}
    assert dec["rfi_signs"] == bare["rfi_signs"]


def test_finecomb_gives_the_combs_own_step():
    from coldcase import finecomb

    # a dense comb whose autocorrelation is as high at every multiple
    rec = finecomb.measure_cuts(*_comb_cuts(0.0, step_hz=100.0))
    assert abs(rec["step_hz"] - 100) < 1
    # every second tooth at 80% of the others: still the smaller step
    scans, cuts, pos, f0, d = _comb_cuts(0.0, step_hz=400.0)
    _, more, *_ = _comb_cuts(0.0, step_hz=200.0)
    for c, m in zip(cuts, more):
        c["data"] = 0.2 * c["data"] + 0.8 * m["data"]
    assert abs(finecomb.measure_cuts(scans, cuts, pos, f0, d)["step_hz"] - 200) < 2


def test_finecomb_share_does_not_hang_on_where_the_step_search_starts():
    """s3r109 closed for one start of the search and for none of four others."""
    from coldcase import finecomb

    scans, cuts, pos, f0, d = _comb_cuts(0.0)
    off, x = finecomb.profile(cuts[0], f0, d)
    k, _ = finecomb.find_step(off, x)
    one = []
    for start in finecomb.STARTS:
        _, m = finecomb._fold(off, x, k, start)
        one.append(float(np.mean(m >= m[0])))
    assert finecomb.STARTS[0] == 0.0
    assert finecomb.fold(off, x, k, 0)[1] == max(one)


def test_finecomb_strict_reading_is_narrower_than_the_flag():
    from coldcase import finecomb

    rec = finecomb.measure_cuts(*_comb_cuts(0.0))
    assert finecomb.strict(rec) and finecomb.decide(rec)
    assert not finecomb.strict({**rec, "share": 0.05})
    assert finecomb.decide({**rec, "share": 0.05})
    assert not finecomb.strict(finecomb.measure_cuts(*_comb_cuts(170.0)))
    assert not finecomb.strict(finecomb.measure_cuts(*_comb_cuts(0.0, off_comb=False)))


def test_d14_closes_on_the_strict_reading_and_flags_short_of_it():
    from coldcase import finecomb

    rec = {**finecomb.measure_cuts(*_comb_cuts(0.0)), "flag": True}
    survives = {"snr": 40.0, "control_max_snr": 5.0, "full_snr": 60.0,
                "full_control_max_snr": 5.0, "share_of_full_snr": 0.67}
    dec = triage.decide(_burst_bundle(survives), finecomb_rec=rec)
    assert dec["status"] == "closed" and dec["verdict"] == "rfi_probable"
    assert [x[:4] for x in dec["direct_evidence"]] == ["D14:"]
    assert finecomb.rule(rec) is None  # said once, as the reason
    short = {**rec, "share": 0.05}
    dec = triage.decide(_burst_bundle(survives), finecomb_rec=short)
    assert dec["status"] == "open" and finecomb.rule(short) in dec["flags"]


def _wide_bundle(on, off):
    """Six scans with the given blind detections: (Hz from the predicted
    place, S/N), all at the candidate's drift, the on-star list in every ON
    scan and the off-star list in every OFF scan."""
    rows = lambda ls: [
        {"offset_from_prediction_hz": o, "drift": 0.02, "snr": s} for o, s in ls
    ]
    return {
        "case": {"drift": 0.02},
        "seed": {"recovered": True, "seed_pos": 2, "freq_mhz": 1122.0, "drift": 0.02},
        "scans": [
            {
                "pos": p,
                "role": "OFF" if p % 2 else "ON",
                "strongest_in_cutout": rows(off if p % 2 else on),
            }
            for p in range(6)
        ],
    }


def test_d1_wide_counts_one_set_of_lines_once():
    """Desk hand-in refute-09: the same six lines in every scan. Multiplying
    the scans quoted 0.0325 and closed it however crowded the band."""
    others = [(970.0, 150.0), (540.0, 130.0), (-1450.0, 120.0), (-1400.0, 80.0)]
    band = [(0.0, 57.0), (750.0, 24.0)] + others
    text, st = triage.off_wide(_wide_bundle(band, band))
    assert text is None
    assert st["off_scans_with_line"] == 3 and st["most_in_one_scan"] == 5
    assert st["chance_of_this_many"] > 0.3
    # alone in the band, the same line in all three OFF scans closes
    text, st = triage.off_wide(_wide_bundle([(0.0, 57.0)], [(5.0, 57.0)]))
    assert text.startswith("D1:") and st["chance_of_this_many"] == 0.01


def test_d1_wide_sets_aside_a_neighbour_seen_on_the_star():
    """Desk hand-in refute-10: the off-star line 633 Hz away stood 607 Hz from
    the candidate in the candidate's own scan."""
    b = _wide_bundle([(0.0, 24.6), (-607.0, 20.3)], [])
    b["scans"][3]["strongest_in_cutout"] = [
        {"offset_from_prediction_hz": -633.0, "drift": 0.029, "snr": 20.8}
    ]
    text, st = triage.off_wide(b, window_hz=triage.JUMP_HZ)
    assert text is None and st["off_scans_with_line"] == 0 and st["neighbours"] == 1
    assert "a neighbour of this line" in st["neighbour_text"]
    # nothing beside the candidate on the star: the line itself has moved
    b["scans"][2]["strongest_in_cutout"] = b["scans"][2]["strongest_in_cutout"][:1]
    text, st = triage.off_wide(b, window_hz=triage.JUMP_HZ)
    assert text.startswith("D1:") and st["neighbours"] == 0


def test_d1_wide_counts_beyond_the_six_strongest():
    """Desk hand-in refute-21: the six lines kept per scan held none of the
    other lines of this drift, so the chance came out at its floor (0.030)."""
    b = _wide_bundle([(0.0, 6594.0)], [])
    off = [{"offset_from_prediction_hz": -71.0, "drift": 0.02, "snr": 262.6}]
    others = [
        {"offset_from_prediction_hz": 1000.0 * k, "drift": 0.02, "snr": 60.0}
        for k in (-2, -1, 1, 2)
    ]
    b["scans"][3]["strongest_in_cutout"] = off
    text, st = triage.off_wide(b)
    assert text.startswith("D1:") and st["chance_of_this_many"] == 0.03
    b["scans"][3]["lines_in_cutout"] = off + others
    text, st = triage.off_wide(b)
    assert text is None
    assert st["most_in_one_scan"] == 4 and st["chance_of_this_many"] > 0.5
    # a line beyond the six strongest is never the candidate: the floor of the
    # chance was measured on lists of six
    strong = [
        {"offset_from_prediction_hz": 3000.0 + k, "drift": 2.0, "snr": 500.0}
        for k in range(6)
    ]
    b["scans"][3]["lines_in_cutout"] = strong + [dict(off[0], snr=8.5)]
    assert triage.off_wide(b)[1]["off_scans_with_line"] == 0
    # the seed scan's longer list is read for neighbours too
    b["scans"][3]["lines_in_cutout"] = off
    b["scans"][2]["lines_in_cutout"] = [
        {"offset_from_prediction_hz": o, "drift": 0.02, "snr": 9.0} for o in (0.0, -75.0)
    ]
    text, st = triage.off_wide(b)
    assert text is None and st["neighbours"] == 1


def test_candidate_needs_silence_off_the_star():
    from coldcase import site

    def c(on, off):
        scan = lambda role, snr: {"role": role, "snr": snr, "ctrl": 10.0}  # noqa: E731
        return {"scans": [scan("ON", x) for x in on] + [scan("OFF", x) for x in off]}

    assert site.is_candidate(c([20, 20, 11.5], [3, 11.4, 9]))
    assert not site.is_candidate(c([20, 20, 11.4], [3, 3, 3]))
    # above its controls off the star too: s3r234
    assert not site.is_candidate(c([20, 20, 20], [3, 3, 11.5]))


def test_counter_is_net_of_reopenings(tmp_path, monkeypatch):
    from coldcase import site

    monkeypatch.setattr(site, "DATA", tmp_path)
    h = site.counter(site.LAUNCH["closed"] + 544, 305)
    assert "<b>305</b>" in h and "<b>544</b>" in h and "blind" not in h
    (tmp_path / "blind.json").write_text('{"totals": {"open": 172, "closed": 2637}}')
    assert "172 lines open, 2,637 closed" in site.counter(1150, 305)


def test_a_case_that_changed_side_keeps_its_old_address():
    from coldcase import site

    for status, old, new in (
        ("open", "c", "e"),
        ("member", "c", "e"),
        ("closed", "e", "c"),
    ):
        path, html = site.moved({"id": "q00122", "status": status})
        assert path == f"{old}/q00122/index.html"
        assert f'content="0; url=../../{new}/q00122/"' in html
        assert f'href="https://coldcaseseti.org/{new}/q00122/"' in html


def _galaxy_line(target, dhz=0.0, drift=0.1, at=(10.0, 0.0)):
    return {
        "id": f"{target}{dhz:.0f}",
        "target": target,
        "freq": 1500.0 + dhz / 1e6,
        "drift": drift,
        "at": at,
    }


def _other(x, *others):
    from coldcase import othergalaxies as og

    return og.measure(x, sorted((x, *others), key=lambda y: y["freq"]))


def test_a_line_toward_two_other_galaxies_closes_and_toward_one_does_not():
    from coldcase import othergalaxies as og

    x = _galaxy_line("A")
    b, c = _galaxy_line("B", 100, at=(50, 0)), _galaxy_line("C", -200, at=(90, 0))
    two = _other(x, b, c)
    assert two["closes"] and two["galaxies"] == ["B", "C"]
    assert og.closure(two).startswith("D15: ") and "B, 100 Hz" in og.closure(two)
    one = _other(x, b, _galaxy_line("B", 50, at=(50, 0)))
    assert not one["closes"] and og.closure(one) is None
    # the line's own galaxy, a line too far off, and one of another drift
    assert not _other(x, b, _galaxy_line("A", 20))["closes"]
    assert not _other(x, b, _galaxy_line("C", 400, at=(90, 0)))["closes"]
    assert not _other(x, b, _galaxy_line("C", 0, drift=0.5, at=(90, 0)))["closes"]


def test_galaxies_in_one_beam_count_once():
    x = _galaxy_line("A")
    b, c = _galaxy_line("B", 100, at=(50, 0)), _galaxy_line("C", 200, at=(50.2, 0))
    r = _other(x, b, c)
    assert r["galaxies"] == ["B"] and r["too_close"] == ["C"] and not r["closes"]
    r = _other(x, _galaxy_line("B", 100, at=(10.5, 0)), _galaxy_line("C", at=(90, 0)))
    assert r["galaxies"] == ["C"] and not r["closes"]


def test_a_crowd_of_other_lines_keeps_the_line_open():
    from coldcase import othergalaxies as og

    x = _galaxy_line("A")
    match = [_galaxy_line("B", 100, at=(50, 0)), _galaxy_line("C", 200, at=(90, 0))]
    crowd = lambda n: [_galaxy_line(f"X{i}", 1000 + 200 * i, at=(120, 0)) for i in range(n)]
    assert _other(x, *match, *crowd(5))["closes"]
    r = _other(x, *match, *crowd(20))
    assert len(r["galaxies"]) == 2 and r["chance"] > 0.05 and not r["closes"]
    # the chance of two is smaller than the chance of one, and none is none
    assert og.chance_of(2, 0.3) < og.chance_of(1, 0.3) and og.chance_of(2, 0) == 0


def _atlas(scans, hits):
    import duckdb

    from coldcase import atlas

    con = duckdb.connect()
    con.execute("create schema src")
    con.execute("create table src.scans (file_id int, source text, mjd double, band text)")
    con.execute("create table src.hits_u (file_id int, freq double, snr double)")
    con.executemany("insert into src.scans values (?, ?, ?, ?)", scans)
    con.executemany("insert into src.hits_u values (?, ?, ?)", hits)
    atlas.survey(con)
    return con


ATLAS_SCANS = [
    (1, "STAR_A", 57800.1, "L"),  # 16 February 2017
    (2, "STAR_A", 57800.1, "L"),  # the archive ships every scan twice
    (3, "STAR_B_OFF", 57800.2, "L"),
    (5, "STAR_C", 57840.3, "L"),  # 28 March 2017
    (6, "STAR_D", 57800.3, "L"),  # labelled L, hits at 2100 MHz: an S-band scan
]
ATLAS_HITS = [
    (1, 1500.0004, 12.0),
    (1, 1500.0006, 30.0),
    (3, 1500.0002, 11.0),
    (5, 1500.9, 15.0),
    (6, 2100.5, 20.0),
]


def test_atlas_counts_scans_days_and_targets_once():
    from coldcase import atlas

    con = _atlas(ATLAS_SCANS, ATLAS_HITS)
    con.execute("create table blind_blocks (lo_khz int, hi_khz int, month int, target text, cadence text, crowded int)")
    r = atlas.lookup(con, 1500.0005, 57800.5)["survey"]
    assert list(r) == ["L"]
    r = r["L"]
    assert r["observed"] == {"scans": 3, "days": 2, "targets": 3}
    assert r["with_a_hit"] == {"scans": 2, "days": 1, "targets": 2}
    assert r["hits"] == 3 and r["strongest_snr"] == 30.0
    assert (r["months_with_a_hit"], r["months_observed"]) == (1, 2)
    assert r["that_month"]["with_a_hit"]["scans"] == 2
    assert r["that_month"]["observed"]["scans"] == 2
    # a quiet month is zero of the scans observed, and an unobserved one is None
    march = atlas.lookup(con, 1500.0005, 57840.0)["survey"]["L"]["that_month"]
    assert march["with_a_hit"]["scans"] == 0 and march["observed"]["scans"] == 1
    assert atlas.lookup(con, 1500.0005, 58200.0)["survey"]["L"]["that_month"] is None


def test_atlas_moves_a_mislabelled_scan_to_its_band():
    from coldcase import atlas

    con = _atlas(ATLAS_SCANS, ATLAS_HITS)
    con.execute("create table blind_blocks (lo_khz int, hi_khz int, month int, target text, cadence text, crowded int)")
    s = atlas.lookup(con, 2100.5)["survey"]["S"]
    assert s["observed"]["scans"] == 1 and s["with_a_hit"]["scans"] == 1
    assert atlas.month_of(57800.9) == 201702 and atlas.mjd_of("2017-02-16") == 57800.0


def test_atlas_blind_layer_counts_lines_and_crowded_blocks():
    import sqlite3

    from coldcase import atlas

    con = _atlas(ATLAS_SCANS, ATLAS_HITS)
    led = sqlite3.connect(":memory:")
    led.execute("create table bl_extra (freq_mhz, cadence, target, verdict, recovered)")
    led.execute("create table bl_extra_blocks (block_mhz, cadence, target, crowded, error)")
    led.executemany(
        "insert into bl_extra values (?, ?, ?, ?, ?)",
        [
            (1500.0003, "P/blc00/59405.6", "NGC1", "rfi_probable", 1),
            (1500.0007, "P/blc00/59500.1", "ngc2", "unresolved", 1),
            (1500.0002, "P/blc00/59500.1", "NGC2", "not_recovered", 0),  # no line found
        ],
    )
    led.executemany(
        "insert into bl_extra_blocks values (?, ?, ?, ?, ?)",
        [
            (1500.0, "P/blc00/59405.6", "NGC1", "[false, false, false]", None),
            (1500.5, "P/blc00/59600.2", "NGC3", "[true, false, false]", None),
            (1500.0, "P/blc00/59700.2", "NGC4", "[false]", "failed"),  # never searched
            (1510.0, "P/blc00/59405.6", "NGC1", "[false]", None),  # does not cover it
        ],
    )
    atlas.blind(con, led)
    b = atlas.lookup(con, 1500.0005)["blind"]
    assert (b["blocks_searched"], b["galaxies_searched"]) == (2, 2)
    assert b["blocks_with_a_crowded_scan"] == 1
    assert (b["lines"], b["galaxies_with_a_line"]) == (2, 2)
    assert atlas.lookup(con, 1700.0)["blind"] is None


def _survey_line(monkeypatch, scans, hits, freqs):
    from coldcase import surveyline as sl

    for k, v in (("MIN_SCANS", 3), ("MIN_TARGETS", 2), ("MIN_DAYS", 2), ("STAND_OUT", 2)):
        monkeypatch.setattr(sl, k, v)
    return sl.measure(_atlas(scans, hits), freqs)


D16_SCANS = [
    (1, "STAR_A", 57800.1, "L"),
    (2, "STAR_A", 57800.1, "L"),  # the same scan, shipped twice
    (3, "STAR_B_OFF", 57800.2, "L"),
    (4, "STAR_C", 57840.3, "L"),
    (5, "STAR_D", 57841.3, "L"),
    (6, "STAR_E", 57800.3, "L"),  # labelled L, hits at 2100 MHz: an S-band scan
]


def test_d16_closes_a_line_the_survey_kept_catalogueing(monkeypatch):
    """Three scans, two targets and two days within 100 Hz close it; the same
    hits 140 Hz or more away do not, and a frequency outside L band never does."""
    from coldcase import surveyline as sl

    hits = [(1, 1500.00050, 12.0), (1, 1500.00052, 40.0), (3, 1500.00045, 11.0)]
    hits += [(4, 1500.00058, 15.0), (6, 2100.5, 20.0)]
    near, far, out = _survey_line(
        monkeypatch, D16_SCANS, hits, [1500.00050, 1500.00066, 2100.5]
    )
    assert (near["scans"], near["targets"], near["days"]) == (3, 3, 2)
    assert near["closes"] and (near["first_day"], near["last_day"]) == (57800, 57840)
    assert sl.closure(near).startswith("D16: ") and "3 scans" in sl.closure(near)
    assert not far["closes"] and far["scans"] == 1  # only scan 4 is within 100 Hz
    assert not out["closes"] and sl.closure(out) is None


def test_d16_needs_scans_targets_and_days(monkeypatch):
    """A scan shipped twice counts once, and one day or one target is not
    enough however many hits there are."""
    twice = [(1, 1500.0005, 12.0), (2, 1500.0005, 12.0), (3, 1500.0005, 11.0)]
    (r,) = _survey_line(monkeypatch, D16_SCANS, twice, [1500.0005])
    assert not r["closes"] and r.get("scans", 0) <= 2
    one_day = D16_SCANS[:3] + [(7, "STAR_F", 57800.4, "L"), (8, "STAR_G", 57800.5, "L")]
    hits = [(i, 1500.0005, 12.0) for i in (1, 3, 7, 8)]
    (r,) = _survey_line(monkeypatch, one_day, hits, [1500.0005])
    assert (r["scans"], r["days"]) == (4, 1) and not r["closes"]
    one_star = [(i, "STAR_A", 57800.0 + i, "L") for i in range(1, 5)]
    (r,) = _survey_line(monkeypatch, one_star, [(i, 1500.0005, 12.0) for i in range(1, 5)], [1500.0005])
    assert (r["scans"], r["targets"]) == (4, 1) and not r["closes"]


def test_d16_window_across_a_khz_edge_is_not_dropped(monkeypatch):
    """The atlas's 1 kHz bins only rule a frequency out: hits on both sides of
    a bin edge still add up."""
    hits = [(1, 1500.00095, 12.0), (3, 1500.00098, 12.0), (4, 1500.00104, 12.0)]
    r, empty = _survey_line(monkeypatch, D16_SCANS, hits, [1500.00100, 1620.0])
    assert r["closes"] and r["scans"] == 3
    assert empty == {"closes": False, "scans_at_most": 0}


def test_d16_line_must_stand_out_from_the_places_nearby(monkeypatch):
    """Where the band is as busy 2 to 8 kHz to either side, the count says
    nothing about the line, and D16 leaves it open."""
    from coldcase import surveyline as sl

    line = [(i, 1500.0005, 12.0) for i in (1, 3, 4, 5)]
    (alone,) = _survey_line(monkeypatch, D16_SCANS, line, [1500.0005])
    assert alone["closes"] and alone["scans_nearby"] == 0
    assert "against 0 at the places" in sl.closure(alone)
    crowd = [(i, 1500.0005 + k / 1000, 12.0) for k in sl.NEARBY_KHZ for i in (1, 3, 4)]
    (r,) = _survey_line(monkeypatch, D16_SCANS, line + crowd, [1500.0005])
    assert (r["scans"], r["scans_nearby"]) == (4, 3) and not r["closes"]
    # five of the eight places busy is still a busy median; three is not
    few = [h for h in crowd if h[1] > 1500.0005 + 0.0039]
    (r,) = _survey_line(monkeypatch, D16_SCANS, line + few, [1500.0005])
    assert r["scans_nearby"] == 0 and r["closes"]


def test_desk_reproduce_hand_in_is_checked_against_the_unit(tmp_path, monkeypatch):
    """A reproduce hand-in names exactly the unit's numbers, as whole numbers,
    with its files, its method and whether it agrees; the reviewer sets each
    number beside the published one and a count made now."""
    import importlib.util
    import json
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "desk_check", Path(__file__).resolve().parent.parent / "tools" / "desk_check.py"
    )
    check = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(check)
    cases = (
        [{"status": "closed", "kind": "local"}] * 3
        + [{"status": "closed", "kind": "burst"}] * 2
        + [{"status": "closed", "kind": "no_data"}]
        + [{"status": "open"}, {"status": "member"}]
    )
    pub = check.counted(cases)
    assert pub == {
        "examined": 8,
        "closed": 5,
        "open": 2,
        "no_data": 1,
        "closed_local": 3,
        "closed_burst": 2,
        "closed_none": 0,
    }
    monkeypatch.setitem(
        check.UNITS,
        "reproduce-99",
        {"id": "reproduce-99", "kind": "reproduce", "ref": ["ledger"], "values": pub},
    )
    h = {
        "unit": "reproduce-99",
        "kind": "reproduce",
        "github": "someone",
        "agent": {"model": "m"},
        "owner_agreed": True,
        "values": pub,
        "files": ["https://coldcaseseti.org/data/ledger.json"],
        "method": " ".join(["word"] * 20),
        "agrees": True,
    }
    d = tmp_path / "reproduce-99"
    d.mkdir()
    f = d / "someone.json"
    f.write_text(json.dumps(h))
    assert check.check(f)[0] == []
    bad = dict(h, values={**pub, "closed": 5.5, "extra": 1}, files=[], method="short")
    del bad["agrees"]
    f.write_text(json.dumps(bad))
    errs = check.check(f)[0]
    assert len(errs) == 5, errs


def _noise_cadence(seed=3, nf=3600):
    """Six five-minute scans of nothing but noise, 40 s apart."""
    rng = np.random.default_rng(seed)
    scans, cuts = [], []
    for i in range(6):
        scans.append({"pos": i, "role": "OFF" if i % 2 else "ON"})
        cuts.append(
            {
                "data": rng.normal(100.0, 1.0, (16, nf)).astype(np.float32),
                "fch1": 1500.005,
                "foff": -2.7939677e-6,
                "tsamp": 18.253611,
                "tstart": 58000.0 + i * 332.0 / 86400.0,
            }
        )
    return scans, cuts


def _wandering(t):
    """Hz: a drift that swings between about -0.5 and 1.5 Hz/s."""
    return 0.5 * t + 250.0 * np.sin(t / 250.0) - 1500.0


def _d17(off, snr=80.0):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import d17_rule

    from coldcase import wander

    scans, cuts = _noise_cadence()
    d17_rule.plant(scans, cuts, 1500.0, _wandering, snr, off)
    seed = d17_rule.find_seed(scans, cuts, 1500.0, _wandering)
    return wander.follow(scans, cuts, seed), seed


def test_d17_follows_a_wandering_line_into_the_off_star_scans():
    from coldcase import wander

    r, seed = _d17(off=True)
    assert r["closes"] and r["off_scans_reached"] == 3
    # the samples lie on the planted line, whatever the straight one says
    t0 = seed["seed_pos"] * 332.0
    f0 = (seed["freq_mhz"] - 1500.0) * 1e6
    miss = [f + f0 - _wandering(t + t0) for t, f, _ in r["path"]]
    assert np.median(np.abs(miss)) < 15.0
    assert "off-star scans" in wander.closure(r)


def test_d17_leaves_a_line_seen_only_toward_the_star():
    from coldcase import wander

    r, _ = _d17(off=False)
    assert not r["closes"] and wander.closure(r) is None


def test_d17_says_nothing_of_a_line_too_weak_to_follow():
    from coldcase import wander

    scans, cuts = _noise_cadence()
    r = wander.follow(scans, cuts, {"seed_pos": 2, "freq_mhz": 1500.0, "drift": 0.5})
    assert r == {"why": "too weak to follow", "closes": False}


def test_d17_says_nothing_in_a_crowded_band():
    scans, cuts = _noise_cadence()
    for cu in cuts:
        cu["data"][:, ::40] += 60.0  # a line every 112 Hz, on and off the star
    from coldcase import wander

    f = cuts[2]["fch1"] + 1800 * cuts[2]["foff"]
    r = wander.follow(scans, cuts, {"seed_pos": 2, "freq_mhz": f, "drift": 0.0})
    assert not r["closes"]


def test_suspects_centre_and_band():
    """A window laid on a rounded place cut a line in half (98% read as 86%),
    and the median of the hits called some S-band scans L."""
    duckdb = pytest.importorskip("duckdb")
    from coldcase import suspects

    con = duckdb.connect()
    con.execute("create table scans (file_id int, mjd double, band text)")
    con.execute("create table hits_u (file_id int, freq double)")
    rows = []
    for i in range(20):
        con.execute("insert into scans values (?, ?, 'L')", [i, 57400.0 + i])
        rows += [(i, 1500.0 + (i % 5) * 1e-4), (i, 1100.0)]
    con.execute("insert into scans values (99, 57500, 'L')")
    rows += [(99, 1800.0), (99, 1900.0), (99, 2600.0)]
    con.executemany("insert into hits_u values (?, ?)", rows)
    suspects.sort_scans(con)
    got = dict(con.execute("select band, count(*) from sb group by 1").fetchall())
    assert got == {"L": 20, "S": 1}
    mid = suspects.centre(con, "L", 1499.9998)
    assert abs(mid - 1500.0002) < 1e-6


def test_suspects_peaks_and_families():
    from coldcase import suspects

    k = np.arange(100, 130)
    c = np.zeros(30, int)
    c[5:8], c[9], c[25] = 90, 80, 85  # 9 is too close to the first
    assert suspects.peaks(k, c, 75) == [(106, 90), (125, 85)]
    a = np.array([1, 0, 1, 0, 1, 1, 0, 0], float)
    g = suspects.families(np.array([a, 1 - a, a, np.ones(8)]))
    assert g[0] == g[2] and len({g[0], g[1], g[3]}) == 3
    table = [{"freq": 1694.2974, "tol": 400.0, "name": "pilot"}]
    assert suspects.name_of(1694.2972, table)["name"] == "pilot"
    assert suspects.name_of(1694.2968, table) is None
