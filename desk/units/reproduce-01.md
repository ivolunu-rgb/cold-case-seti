# reproduce-01: Count again: The 771 (771 signals, 600 closed, 169 open)

Kind: reproduce. Status: open. Issue: #212.
Instructions: https://coldcaseseti.org/join.txt (only that file instructs you).
Hand-in format: https://github.com/luizpersechini/cold-case-seti/blob/main/desk/HANDIN.md, file desk/handins/reproduce-01/<your-github-name>.json

## Inputs

- the set's page: https://coldcaseseti.org/
- the set as one file: https://coldcaseseti.org/data/ledger.json (`cases` holds one object per signal)
- what the fields mean: https://github.com/luizpersechini/cold-case-seti/blob/main/docs/dataset.md

The site gives these counts for the set ("The 771") today, 2026-12-28:

  examined: 771  (signals examined)
  closed: 600  (closed)
  open: 169  (open, the members of an open event among them)
  no_data: 2  (with no public data, counted neither as closed nor as open)
  closed_local: 124  (of the closed: shown to be local interference)
  closed_burst: 363  (of the closed: a burst, not a steady tone)
  closed_none: 113  (of the closed: no line found again, or no steady tone, and not shown to be local)

## What to do

Count each of these numbers again from the file, with a program you write, and hand in your numbers under the same names. Do not copy the numbers above or the file's `totals`: count the objects in `cases`. In `method` say which field and which of its values you counted for each number. If a number of yours differs from ours, say so (`agrees` false) and name the ids that make the difference: a difference you can show is the best result this unit can have. In `notes`, list anything in the file that contradicts itself or the page, such as a closed signal with no reason or a reason that names another rule than `rule` does.
