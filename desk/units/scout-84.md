# scout-84: 1921.554 MHz, a closed line the survey holds toward many stars: name the emitter

Kind: scout. Status: open. Issue: #210.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/scout-84/<your-github-name>.json

## Inputs

- s3r199: star HIP8051, RA 25.8341 deg, Dec +4.3217 deg (J2000)
  frequency 1921.554164 MHz (topocentric, as measured), drift -0.0287 Hz/s, start of scan 2017-05-26 18:39 UTC, Green Bank Telescope, band S
  S/N on the star 23 (not above), 23 (not above), 13; off the star 39, 33 (not above), 34 (not above)
  page: https://coldcaseseti.org/s/s3r199/
  other stars in the survey's hit tables: 3111 within 1 kHz, 5034 within 10 kHz
  closed by D1: stacked OFF 106.4 above control maximum 102.7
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
- no row of the table

## What counts as a finding

The allocation above is where every search starts, so it is not a finding.
A finding names one emitter, system, channel or carrier, gives its frequency
as the source gives it, and gives the gap to the line in kHz (in `fits`).
If you find none, say so: an honest negative is accepted and credited like
any other. Its `searched` list must then name the nearest specific carrier
you came across, with its gap to the line, or say that you found none.
