# refute-32: Do the 2 closures by D7 toward HIP14954 hold?

Kind: refute. Status: open. Issue: #191.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/refute-32/<your-github-name>.json

## Inputs

- s3r139: star HIP14954
  frequency 1924.658047 MHz (topocentric, as measured), drift -0.0191 Hz/s, start of scan 2017-08-27 12:08 UTC, Green Bank Telescope, band S
  S/N on the star 75, 57, 97 (not above); off the star 60 (not above), 82 (not above), 64 (not above)
  page: https://coldcaseseti.org/s/s3r139/
  closed by D7 on one reason (index 0 on the page):
  D7: the same line toward other stars in 5 of 5 scans within half an hour (e.g. HIP14614, -28 min: +19.4 over controls at +56 Hz); chance of unrelated lines 0.000
- s3r203: star HIP14954
  frequency 1924.915340 MHz (topocentric, as measured), drift +0.0191 Hz/s, start of scan 2017-08-27 12:08 UTC, Green Bank Telescope, band S
  S/N on the star 70 (not above), 36, 181 (not above); off the star 45 (not above), 52 (not above), 52 (not above)
  page: https://coldcaseseti.org/s/s3r203/
  closed by D7 on one reason (index 0 on the page):
  D7: the same line toward other stars in 5 of 5 scans within half an hour (e.g. HIP14614, -28 min: +5.1 over controls at +160 Hz); chance of unrelated lines 0.000

The set as one file: https://coldcaseseti.org/data/second.json
The rules and their error rates: https://coldcaseseti.org/rules/

## What to do

D7 closes a line found again at the same telescope frequency (within 300 Hz), at the same drift, while the telescope pointed at other stars within half an hour, standing 1.5 or more above the control windows in two scans or more, when that many chance matches are unlikely: under 0.05. No unit has challenged a closure by D7 before, and our own check of 25 December found the rule weaker than it states (docs/notebook.md in the repository): placed at shifted frequencies it passes at 0.55% of places, more than its chance figure allows, because neighbouring scans are not independent; and one closure, q00613, was reopened when its two matches proved to be one faint line running through two neighbouring scans. Are the matches here separate detections, or one line running through neighbouring scans? Does each sit where this line's own drift would put it by then, or tens of hertz away? Is the chance figure fair for scans taken minutes apart with one receiver? Is the line there in this event's own off-star scans too? Name one of the lines above as `case` in your hand-in. The page's scan table counts from 1. If the closure holds, say so: that is a result too. Hand in where the code should measure again; it decides.
