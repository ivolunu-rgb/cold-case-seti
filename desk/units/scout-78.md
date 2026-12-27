# scout-78: 2242.501 MHz, a closed line the survey holds toward many stars: name the emitter

Kind: scout. Status: open. Issue: #204.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/scout-78/<your-github-name>.json

## Inputs

- s3r280: star HIP77760, RA 238.1689 deg, Dec +42.4515 deg (J2000)
  frequency 2242.501163 MHz (topocentric, as measured), drift +0.0099 Hz/s, start of scan 2016-11-22 18:26 UTC, Green Bank Telescope, band S
  S/N on the star 8919, 6797, 5248; off the star 4683 (not above), 5099, 5616
  page: https://coldcaseseti.org/s/s3r280/
  other stars in the survey's hit tables: 3078 within 1 kHz, 4035 within 10 kHz
  closed by D1: stacked OFF 15397.4 above control maximum 7679.4
- s3r227: star HIP116819, RA 355.1577 deg, Dec -18.9889 deg (J2000)
  frequency 2242.502458 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2017-04-24 13:57 UTC, Green Bank Telescope, band S
  S/N on the star 4832, 10094, 2048; off the star 1970 (not above), 1325 (not above), 457 (not above)
  page: https://coldcaseseti.org/s/s3r227/
  other stars in the survey's hit tables: 2675 within 1 kHz, 4035 within 10 kHz
  closed by D1: a line of S/N 8 or more at the predicted place in 3 of 3 OFF scans (scan 5: S/N 456.8 at +2.8 Hz, where 3 of 46 control windows hold one as strong); chance of an unrelated line that close 0.008
- s3r168: star HIP33955, RA 105.6788 deg, Dec -6.7992 deg (J2000)
  frequency 2242.501782 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2016-12-18 06:55 UTC, Green Bank Telescope, band S
  S/N on the star 11780 (not above), 9750 (not above), 12600; off the star 4336 (not above), 3891 (not above), 5202 (not above)
  page: https://coldcaseseti.org/s/s3r168/
  other stars in the survey's hit tables: 2359 within 1 kHz, 4035 within 10 kHz
  closed by D1: a line of S/N 8 or more at the predicted place in 3 of 3 OFF scans (scan 1: S/N 4336.1 at +5.5 Hz, where 2 of 46 control windows hold one as strong); chance of an unrelated line that close 0.010
  the set as one file: https://coldcaseseti.org/data/second.json

## What to do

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

How close is close: a transmitter on the ground shows at its own frequency,
give or take its stability. A satellite's is shifted by its motion, by up to
about 25 parts per million for a low orbit (about 35 kHz at 1.4 GHz, 55 kHz
at 2.2 GHz) and far less for a geostationary one. Report any match within
that, with the size of the gap.

## Already known

Our table of spectrum use (https://github.com/luizpersechini/cold-case-seti/blob/main/coldcase/allocations.csv; its satellite rows were checked against the FCC table of allocations, the rest were written from memory) puts this frequency in:
- 2200 to 2290 MHz: Space operation / space research / Earth exploration downlink

## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
