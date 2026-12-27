# scout-81: 1529.481 to 1529.737 MHz, a closed line the survey holds toward many stars: name the emitter

Kind: scout. Status: open. Issue: #207.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/scout-81/<your-github-name>.json

## Inputs

- s3r007: star HIP23875, RA 76.9624 deg, Dec -5.0865 deg (J2000)
  frequency 1529.737254 MHz (topocentric, as measured), drift -0.0099 Hz/s, start of scan 2016-03-31 23:46 UTC, Green Bank Telescope, band L
  S/N on the star 629, 521, 685; off the star 492 (not above), 461 (not above), 477 (not above)
  page: https://coldcaseseti.org/s/s3r007/
  other stars in the survey's hit tables: 2385 within 1 kHz, 2659 within 10 kHz
  closed by D1: stacked OFF 1429.9 above control maximum 1247.5
- s3r026: star HIP29800, RA 94.1109 deg, Dec +12.2722 deg (J2000)
  frequency 1529.718370 MHz (topocentric, as measured), drift -0.0096 Hz/s, start of scan 2016-09-10 14:18 UTC, Green Bank Telescope, band L
  S/N on the star 166 (not above), 189 (not above), 220; off the star 129 (not above), 173 (not above), 168 (not above)
  page: https://coldcaseseti.org/s/s3r026/
  other stars in the survey's hit tables: 2343 within 1 kHz, 2743 within 10 kHz
  closed by D1: stacked OFF 469.3 above control maximum 440.8
- s3r057: star HIP61941, RA 190.4151 deg, Dec -1.4494 deg (J2000)
  frequency 1529.481305 MHz (topocentric, as measured), drift +0.0099 Hz/s, start of scan 2016-02-19 11:15 UTC, Green Bank Telescope, band L
  S/N on the star 495, 510, 650; off the star 545 (not above), 575 (not above), 492
  page: https://coldcaseseti.org/s/s3r057/
  other stars in the survey's hit tables: 2298 within 1 kHz, 2681 within 10 kHz
  closed by D1: stacked OFF 1612.1 above control maximum 1205.1
- s3r087: star HIP88348, RA 270.6286 deg, Dec +26.3130 deg (J2000)
  frequency 1529.480755 MHz (topocentric, as measured), drift +0.0099 Hz/s, start of scan 2016-03-10 13:53 UTC, Green Bank Telescope, band L
  S/N on the star 92, 54, 39; off the star 76 (not above), 58 (not above), 25
  page: https://coldcaseseti.org/s/s3r087/
  other stars in the survey's hit tables: 2226 within 1 kHz, 2680 within 10 kHz
  closed by D1: stacked OFF 159.4 above control maximum 96.1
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
- 1525 to 1559 MHz: Mobile satellite downlink

## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
