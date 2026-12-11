# OBGUI 2

A desktop bank simulator in Python and Tkinter: a savings account that earns interest, a credit card, and loans. It rebuilds OBGUI, my 11th and 12th grade computer science final project, keeping its features and its central idea: the bank uses real dates, so the next time you open the app, interest has been added for every day you were away.

## Running it

Needs [uv](https://docs.astral.sh/uv/). It installs a Python that includes Tkinter; nothing else is required.

```sh
uv run python -m obgui                      # your accounts are kept in obgui.db
uv run python -m obgui --date 2028-01-01    # pretend it's a later date, to see interest build up
uv run python -m unittest                   # tests
```

## How the bank works

| Account | Rules |
| --- | --- |
| Savings | Opens with 10,000.00. Earns 3% a year, compounded daily. |
| Credit card | 15,000.00 limit. Cash goes into savings. Interest-free for 30 days from the first withdrawal, then 3% a month until paid in full. |
| Loan | 1,000.00 to 50,000.00, over 1 to 5 years, one at a time. 12% a year, added daily, so repaying early costs less. |

Interest is worked out when you log in or make a transaction, for all the days since it was last worked out. Visiting every day or once a year gives the same result.

## What changed from the original

| Original (2020) | Now |
| --- | --- |
| MySQL server, password written in the code | SQLite file, nothing to set up |
| Three new tables for every user | Three tables shared by everyone |
| Passwords stored as typed | Passwords hashed with scrypt |
| Amounts as `float` and `int()`, which dropped fractions | Whole cents, with fractions of a cent carried forward |
| Interest for one day, however long you were away | Interest for every day you were away |
| Customer ID shared by every account made in one session | Unique customer IDs |
| A new full-screen window for each step | One window that changes screens |
| No tests | Tests for every rule |
