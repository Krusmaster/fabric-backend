> 2027-01-01, round COPREAD1.

# Rule Z1: lost leading zeros

An import that reads `001245` as a number writes `1245`. The key then no longer meets the same key in another table, and
the rows look like orphans. Rule Z1 looks for the trace and counts it. It changes nothing.

Z1 is behind the operator switch **`KRUSGRAPH_LOST_ZEROS`**, off by default. Off, no statement runs and no answer changes.
On, `validate_plan` adds `lost_zeros` when there is something to say. The code is in `fabric_backend/lost_zeros.py`, the
tests in `tests/test_copread1_lost_zeros.py`.

## What it looks for

- One side of a link is text, nearly every value of digits has the same width, and some start with a zero.
- The other side is a whole number, or text with shorter values.
- Rows without a match find one when the short side is padded to that width.

The answer is a count: *"312 of 340 orphans match when padded to 6 characters"*. It also gives the distinct values, the
share of the orphans, how many would match by chance, which column lost its zeros, and the statement that counted it.

Only values of digits that are shorter than the width are padded. Letters, a minus sign and a value of zeros only are left
alone. Spaces are trimmed first, so they are never called lost zeros. When the widths vary, the answer says so and pads
nothing. At most three statements run per link and direction, for at most 20 links.

## What the states mean

| State | When | What the answer adds |
| --- | --- | --- |
| `likely` | At least half of the orphans match, and few would by chance | What to do at the source, and an expression |
| `part_of_the_orphans` | Fewer than half match, and few would by chance | The same |
| `may_be_chance` | At least half of the matches are to be expected by chance | Nothing to do: ask someone who knows the numbers |
| `too_few_to_say` | Fewer than five different values match | Nothing to do |

**Two different series can meet when padded.** Invoices `000001` to `000900` and suppliers `1` to `300` match in every row,
and it means nothing. The chance count assumes the numbers are spread evenly in the range where matches were found. That is
an estimate, so read it as a warning and not as proof. A key that really is numbered 1, 2, 3 and has lost its zeros is also
called `may_be_chance`.

## Links that the check says hold

SQL Server turns the text into a number when it compares the two
([Data type precedence](https://learn.microsoft.com/en-us/sql/t-sql/data-types/data-type-precedence-transact-sql), Microsoft, read 1
January 2027), so the check can count no orphans. A Direct Lake model needs the same type on both sides
([Direct Lake overview](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview), Microsoft, read 1 January 2027).
Z1 therefore also looks at links between a number and a text, and compares them as text.

## Tables from an Excel shortcut

Fabric can turn Excel files into tables through a shortcut. Microsoft lists what that does to the values
([Excel limitations](https://learn.microsoft.com/en-us/fabric/onelake/shortcuts/transformations#excel-limitations), in preview, read 1
January 2027): leading zeros are removed from identifiers, a formula gives its saved value, reading starts in cell A1, and a
workbook with more than 25 sheets or a sensitivity label is skipped. The types are always guessed. The page names no
setting to turn that off, and does not say that formatting the cells as text helps.

Krusgraph knows such a table by the two columns the transformation adds, `__filepath__` and `__sheetname__`, and lists
those limits beside the findings. A table where someone removed the columns is not recognised, but Z1 still counts it.

## What to do

1. Fix it where the table is loaded: read the column as text there. For an Excel shortcut, load the file another way, for
   example with a notebook that reads the column as text, or export it as a file whose types you choose.
2. If the file itself has no zeros, no import can bring them back. Ask whoever exports it, or use the expression in the
   layer after.
3. Count again before anything is built on the link.

The expression is T-SQL for a person to review. The answer warns when padding would make two keys of the table the same.

With `fixes=true`, the fix that would put those rows in quarantine gets `before_you_accept`: put the zeros back first, because
the rows do have a match.

Where else a lost zero shows: `validate_plan` already says, for a link with orphans, how many match when zeros are stripped
from both sides. That line is not behind this switch. `lineage` does not read shortcuts.
