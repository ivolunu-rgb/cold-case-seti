# scout-79: 1441.947 MHz, a closed line the survey holds toward many stars: name the emitter

Kind: scout. Status: open. Issue: #205.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/scout-79/<your-github-name>.json

## Inputs

- s3r272: star Gj54.1, RA 18.1277 deg, Dec -16.9990 deg (J2000)
  frequency 1441.947148 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2016-07-10 11:38 UTC, Green Bank Telescope, band L
  S/N on the star 129, 1202, 4091; off the star 3375 (not above), 3150 (not above), 1488 (not above)
  page: https://coldcaseseti.org/s/s3r272/
  other stars in the survey's hit tables: 2388 within 1 kHz, 2388 within 10 kHz
  closed by D1: stacked OFF 8013.1 above control maximum 4945.6
- s3r212: star Hip60559, RA 186.2188 deg, Dec -18.2423 deg (J2000)
  frequency 1441.947327 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2016-07-14 23:51 UTC, Green Bank Telescope, band L
  S/N on the star 474, 446, 578; off the star 480 (not above), 642 (not above), 211 (not above)
  page: https://coldcaseseti.org/s/s3r212/
  other stars in the survey's hit tables: 2388 within 1 kHz, 2388 within 10 kHz
  closed by D1: stacked OFF 1332.4 above control maximum 902.0
- s3r173: star Hip1242, RA 3.8671 deg, Dec -16.1338 deg (J2000)
  frequency 1441.946668 MHz (topocentric, as measured), drift +0.0000 Hz/s, start of scan 2016-07-10 12:46 UTC, Green Bank Telescope, band L
  S/N on the star 138, 124, 604; off the star 550 (not above), 282 (not above), 231 (not above)
  page: https://coldcaseseti.org/s/s3r173/
  other stars in the survey's hit tables: 2388 within 1 kHz, 2388 within 10 kHz
  closed by D1: stacked OFF 1063.0 above control maximum 564.1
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
- 1435 to 1525 MHz: Aeronautical mobile telemetry

## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
