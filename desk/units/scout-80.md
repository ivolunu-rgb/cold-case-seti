# scout-80: 1681.453 to 1681.515 MHz, a closed line the survey holds toward many stars: name the emitter

Kind: scout. Status: open. Issue: #206.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/scout-80/<your-github-name>.json

## Inputs

- s3r165: star HIP71311, RA 218.7409 deg, Dec +33.7467 deg (J2000)
  frequency 1681.485078 MHz (topocentric, as measured), drift +0.0197 Hz/s, start of scan 2016-05-17 04:25 UTC, Green Bank Telescope, band L
  S/N on the star 180, 211, 140 (not above); off the star 70 (not above), 96 (not above), 84 (not above)
  page: https://coldcaseseti.org/s/s3r165/
  other stars in the survey's hit tables: 3004 within 1 kHz, 3023 within 10 kHz
  closed by D1: a line of S/N 8 or more at the predicted place in 3 of 3 OFF scans (scan 5: S/N 83.7 at -3.7 Hz, where 4 of 46 control windows hold one as strong); chance of an unrelated line that close 0.011
- s3r129: star HIP70865, RA 217.3737 deg, Dec +15.5326 deg (J2000)
  frequency 1681.452634 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2016-05-03 04:52 UTC, Green Bank Telescope, band L
  S/N on the star 74, 42, 39 (not above); off the star 56 (not above), 17 (not above), 39 (not above)
  page: https://coldcaseseti.org/s/s3r129/
  other stars in the survey's hit tables: 2993 within 1 kHz, 3006 within 10 kHz
  closed by D1: stacked OFF 111.7 above control maximum 94.8
- s3r158: star Hip60866, RA 187.1316 deg, Dec -18.2973 deg (J2000)
  frequency 1681.515483 MHz (topocentric, as measured), drift +0.0096 Hz/s, start of scan 2016-07-15 00:13 UTC, Green Bank Telescope, band L
  S/N on the star 352, 360, 188; off the star 94 (not above), 106 (not above), 105 (not above)
  page: https://coldcaseseti.org/s/s3r158/
  other stars in the survey's hit tables: 2405 within 1 kHz, 2705 within 10 kHz
  closed by D1: a line of S/N 8 or more at the predicted place in 3 of 3 OFF scans (scan 1: S/N 94.2 at -2.2 Hz, where 1 of 46 control windows hold one as strong); chance of an unrelated line that close 0.005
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
- 1675 to 1695 MHz: Meteorological satellite downlink

## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
