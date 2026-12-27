# refute-38: Does the closure of q00707 by D2 hold? (HIP15919, 2258.417 MHz)

Kind: refute. Status: open. Issue: #197.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/refute-38/<your-github-name>.json

## Inputs

- q00707: star HIP15919
  frequency 2258.417228 MHz (topocentric, as measured), drift +0.0861 Hz/s, start of scan 2016-09-30 11:06 UTC, Green Bank Telescope, band S
  S/N on the star 4 (not above), 116, 4 (not above); off the star 3 (not above), 4, 3 (not above)
  page: https://coldcaseseti.org/c/q00707/
  closed by D2 on one reason (index 0 on the page):
  D2: a tooth of a comb of stronger lines: 3 lines at least 10 times stronger, of the same drift, sit at whole multiples of 2.048031 MHz (2.048 MHz (2^11 kHz)) from it in its scan (strongest S/N 55742), and are there off the star too

The set as one file: https://coldcaseseti.org/data/ledger.json
The rules and their error rates: https://coldcaseseti.org/rules/

## What to do

This part of D2 closes a line that is one tooth of a comb of much stronger lines: lines at least 10 times stronger, of the same drift, at whole multiples of a round clock rate from it in its scan, and there off the star too. No unit has challenged a closure of this kind before. Are the stronger lines really at whole multiples, and of this rate only? How many lines of that scan would fit such a grid by chance? Do the stronger lines drift and vary as this line does? Is this line itself there off the star, as the stronger ones are? The page's scan table counts from 1. If the closure holds, say so: that is a result too. Hand in where the code should measure again; it decides.
