# Sample questions - Lab 2

| # | Question | Expected tool | Expected behaviour |
|---|---|---|---|
| 1 | Which loans are open? | `list_loans` (status=open) | Lists only open loans |
| 2 | Show me loan L-003 | `get_loan` | Returns that loan's details |
| 3 | What's the amount on L-999? | `get_loan` | Says it was not found - does not invent one |
| 4 | How many loans are closed? | `list_loans` (status=closed) | Counts from tool data |
| 5 | Show me the loan | none | Asks which loan ID - does not guess |
