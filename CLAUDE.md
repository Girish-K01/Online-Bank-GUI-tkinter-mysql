# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## banksim/: the rebuild (where new work goes)

`banksim/` is OBGUI 2, a clean rebuild with the same features: Tkinter and SQLite, no dependencies. The root README has the rules and how to run it; run commands from inside `banksim/`.

The README keeps the user's own work (`original/`, written by hand without AI) apart from the AI-assisted rebuild. Keep that split in any doc or commit message you write: say plainly which work is Claude's.

- `uv run python -m unittest` runs the tests; `uvx ruff check obgui tests` and `uvx ruff format obgui tests` lint and format. `uv` supplies a Python with Tk (the asdf one has none).
- `bank.py` holds every rule and is the only code that writes to the database; `gui.py` reads forms and calls it. Money is whole cents throughout.
- Tk has no rounded corners, shadows or gradients, so the top half of `gui.py` draws them on canvases (`Card`, `Button`, `round_corners`, ...); build screens from those, with plain `tk` widgets (`ttk` only for entries) so each widget can take its parent's `bg`. Screenshots are blocked in this environment, so check layout by building screens and comparing `winfo_reqwidth` with `winfo_width`.
- Nothing runs in the background: `Bank.catch_up()` applies interest for the days since each account's `interest_from`, and every operation calls it first. `Bank` takes a `today` callable, which tests and `--date` replace to move time.
- The user asked to refine the original, not turn it into a bigger product. Keep changes in that spirit.

## The original

A simulated online bank: a Tkinter GUI backed by MySQL. The whole application is `original/OBGUI.py`. Treat it as historical and keep it as written; make changes in `banksim/` instead. Its only edit since the author wrote it is the MySQL password, replaced with the placeholder `YOUR_MYSQL_PASSWORD`. Keep the real one out of every file.

## Running

There is no build step, test suite, linter or dependency manifest.

```sh
pip install pillow mysql-connector-python   # plus a Python built with Tk
cd original/images && python3 ../OBGUI.py   # images are opened by bare filename
python3 -c "import ast; ast.parse(open('original/OBGUI.py').read())"   # syntax check only
```

- Needs a MySQL server on localhost. Credentials and database name are hardcoded and repeated at every `x.connect(...)` call, so a change must reach all of them.
- Written for Windows: every window calls `iconbitmap()` with an absolute `C:/Users/...` path, which raises `TclError` on other machines. The icon is in `original/images/`.

## Database

The app assumes the `customdet` table already exists; nothing creates it. Its columns, in positional order (code indexes rows by position): `Name`, age, gender, date of birth, email, `password`, customer ID. Only `Name` and `password` are referenced by name.

Account creation (`gv`) makes three tables per user, named by appending a suffix to the username:

| Table | Global | Columns |
| --- | --- | --- |
| `<name>ss` (savings) | `tab1` | sno, customer_id, debit, credit, interest_percent, balance, date |
| `<name>cc` (credit card) | `tab2` | sno, customer_id, cc_amount, process (`paid`/`taken`), date |
| `<name>ll` (loan) | `tab3` | sno, customer_id, loan_left, date, state (`free`/`taken`), years |

Each is a ledger: the row with the highest `sno` is the current state, and a transaction inserts a new row (the one exception is a further card withdrawal in `ccb`, which updates the latest row). In savings, `debit` records money coming in and `credit` money going out.

Table names are %-interpolated into SQL (parameters can't bind identifiers), so the username becomes part of the query text unvalidated.

## Code structure

Everything is module-level functions sharing state through `global`.

- **Session state:** `lgn` sets `we1` (username) and `tab1`–`tab3`. `conj()` then reloads the latest row of all three ledgers into globals (`sabl` savings balance, `cca` card debt, `dpb` loan left, `nsno`/`xoy`/`taz` next serial numbers, `state`/`estate`). Page and transaction functions call it first.
- **Navigation:** each screen is a `Toplevel` that hides its parent with `withdraw()`; each has a one-off back function (`ww`, `eww`, `lcp`, ...) that destroys it and `deiconify()`s the parent. Widgets use `place()` with fixed pixel coordinates.
- **Name reuse:** the many globals collide. For example, `ccp` is both the credit-card page function and, after its first call, the window it created, so a later `obp()` binds the button to a window. Search for a name before adding or reusing it.
- **Connections:** module-level `c`/`k` are reassigned several times as the file loads, so functions using the globals all get the last one. `lgn` and `gv` open their own.

## Banking rules as implemented

Several differ from the UI text or README. Treat a change to any of them as a behaviour change to confirm with the user.

- Savings: opens with 10000. One day of 3% annual interest is added when the savings page is opened on a new date (the README says on login), however many days have passed.
- Credit card: 15000 limit. Repayment after 30 days adds a flat 35% (the UI says 3% monthly); at exactly 30 days nothing happens.
- Loan: 12% compounded over a user-entered number of years (the UI says 1 year).
- Amounts pass through `int()`, truncating fractions. This discards earlier savings interest at each accrual, so a balance under about 12,170 never grows past one day's interest.
- The customer ID (`dsss`) is generated once per app launch, so accounts created in one run share it.
