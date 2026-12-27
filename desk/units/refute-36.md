# refute-36: Does the closure of s4a174 by D7 hold? (HIP66222, 1157.609 MHz)

Kind: refute. Status: open. Issue: #195.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/refute-36/<your-github-name>.json

## Inputs

- s4a174: star HIP66222
  frequency 1157.608987 MHz (topocentric, as measured), drift -0.0287 Hz/s, start of scan 2017-07-20 23:55 UTC, Green Bank Telescope, band L
  S/N on the star 105, 3 (not above), 4 (not above); off the star 3 (not above), 3 (not above), 3 (not above)
  page: https://coldcaseseti.org/t/s4a174/
  closed by D7 on one reason (index 0 on the page):
  D7: the same line toward other stars in 3 of 4 scans within half an hour (e.g. HIP65612, -7 min: +8.7 over controls at +28 Hz); chance of unrelated lines 0.000

The set as one file: https://coldcaseseti.org/data/third.json
The rules and their error rates: https://coldcaseseti.org/rules/

## What to do

D7 closes a line found again at the same telescope frequency (within 300 Hz), at the same drift, while the telescope pointed at other stars within half an hour, standing 1.5 or more above the control windows in two scans or more, when that many chance matches are unlikely: under 0.05. No unit has challenged a closure by D7 before, and our own check of 25 December found the rule weaker than it states (docs/notebook.md in the repository): placed at shifted frequencies it passes at 0.55% of places, more than its chance figure allows, because neighbouring scans are not independent; and one closure, q00613, was reopened when its two matches proved to be one faint line running through two neighbouring scans. Are the matches here separate detections, or one line running through neighbouring scans? Does each sit where this line's own drift would put it by then, or tens of hertz away? Is the chance figure fair for scans taken minutes apart with one receiver? Is the line there in this event's own off-star scans too? The page's scan table counts from 1. If the closure holds, say so: that is a result too. Hand in where the code should measure again; it decides.
