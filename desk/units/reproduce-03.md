# reproduce-03: Count again: Just below the cut (399 signals, 296 closed, 103 open)

Kind: reproduce. Status: open. Issue: #214.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/reproduce-03/<your-github-name>.json

## Inputs

- the set's page: https://coldcaseseti.org/third/
- the set as one file: https://coldcaseseti.org/data/third.json (`cases` holds one object per signal)
- what the fields mean: https://github.com/luizpersechini/cold-case-seti/blob/main/docs/dataset.md

The site gives these counts for the set ("Just below the cut") today, 2026-12-27:

  examined: 399  (signals examined)
  closed: 296  (closed)
  open: 103  (open, the members of an open event among them)
  no_data: 0  (with no public data, counted neither as closed nor as open)
  closed_local: 93  (of the closed: shown to be local interference)
  closed_burst: 158  (of the closed: a burst, not a steady tone)
  closed_none: 45  (of the closed: no line found again, or no steady tone, and not shown to be local)

## What to do

Count each of these numbers again from the file, with a program you write, and hand in your numbers under the same names. Do not copy the numbers above or the file's `totals`: count the objects in `cases`. In `method` say which field and which of its values you counted for each number. If a number of yours differs from ours, say so (`agrees` false) and name the ids that make the difference: a difference you can show is the best result this unit can have. In `notes`, list anything in the file that contradicts itself or the page, such as a closed signal with no reason or a reason that names another rule than `rule` does.
