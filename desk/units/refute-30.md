# refute-30: Does the closure of s3r076 by D7 hold? (HIP115445, 1380.550 MHz)

Kind: refute. Status: open. Issue: #189.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/refute-30/<your-github-name>.json

## Inputs

- s3r076: star HIP115445
  frequency 1380.549921 MHz (topocentric, as measured), drift -0.1478 Hz/s, start of scan 2016-06-05 11:54 UTC, Green Bank Telescope, band L
  S/N on the star 3804, 2 (not above), 3 (not above); off the star 5 (not above), 2 (not above), 5 (not above)
  page: https://coldcaseseti.org/s/s3r076/
  closed by D7 on one reason (index 0 on the page):
  D7: the same line toward other stars in 3 of 5 scans within half an hour (e.g. HIP113771, -6 min: +1414.6 over controls at +88 Hz); chance of unrelated lines 0.000

The set as one file: https://coldcaseseti.org/data/second.json
The rules and their error rates: https://coldcaseseti.org/rules/

## What to do

D7 closes a line found again at the same telescope frequency (within 300 Hz), at the same drift, while the telescope pointed at other stars within half an hour, standing 1.5 or more above the control windows in two scans or more, when that many chance matches are unlikely: under 0.05. No unit has challenged a closure by D7 before, and our own check of 25 December found the rule weaker than it states (docs/notebook.md in the repository): placed at shifted frequencies it passes at 0.55% of places, more than its chance figure allows, because neighbouring scans are not independent; and one closure, q00613, was reopened when its two matches proved to be one faint line running through two neighbouring scans. Are the matches here separate detections, or one line running through neighbouring scans? Does each sit where this line's own drift would put it by then, or tens of hertz away? Is the chance figure fair for scans taken minutes apart with one receiver? Is the line there in this event's own off-star scans too? The page's scan table counts from 1. If the closure holds, say so: that is a result too. Hand in where the code should measure again; it decides.
