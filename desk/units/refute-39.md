# refute-39: Does the closure of s4a314 by D2 hold? (HIP81300, 2750.955 MHz)

Kind: refute. Status: open. Issue: #198.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/refute-39/<your-github-name>.json

## Inputs

- s4a314: star HIP81300
  frequency 2750.955424 MHz (topocentric, as measured), drift +0.0191 Hz/s, start of scan 2017-03-29 10:18 UTC, Green Bank Telescope, band S
  S/N on the star 5 (not above), 71, 6 (not above); off the star 2 (not above), 3 (not above), 7 (not above)
  page: https://coldcaseseti.org/t/s4a314/
  closed by D2 on one reason (index 0 on the page):
  D2: a tooth of a comb of stronger lines: 2 lines at least 10 times stronger, of the same drift, sit at whole multiples of 0.005000 MHz (0.005 MHz) from it in its scan (strongest S/N 16642), and are there off the star too

The set as one file: https://coldcaseseti.org/data/third.json
The rules and their error rates: https://coldcaseseti.org/rules/

## What to do

This part of D2 closes a line that is one tooth of a comb of much stronger lines: lines at least 10 times stronger, of the same drift, at whole multiples of a round clock rate from it in its scan, and there off the star too. No unit has challenged a closure of this kind before. Are the stronger lines really at whole multiples, and of this rate only? How many lines of that scan would fit such a grid by chance? Do the stronger lines drift and vary as this line does? Is this line itself there off the star, as the stronger ones are? The page's scan table counts from 1. If the closure holds, say so: that is a result too. Hand in where the code should measure again; it decides.
