# OBGUI: Online Bank GUI

A desktop bank simulator with a savings account that earns interest, a credit card and loans. The bank runs on real dates: when you come back after a while, it works out the interest for the time you were away.

![The OBGUI 2 overview: the interest added since the last visit, the savings balance, a chart of savings over time, and all three accounts](docs/screenshots/overview.png)

This repository holds two versions:

| Folder | What it is | Who wrote it |
| --- | --- | --- |
| [`original/`](original/) | OBGUI, my final project for 11th and 12th grade computer science (around 2020). Python, Tkinter and MySQL. | Me, by hand, with no AI. |
| [`banksim/`](banksim/) | OBGUI 2 (2026): the same app rebuilt, with the same features and the same date-based idea, fixing the original's bugs. Python, Tkinter and SQLite. | Written by Claude (Anthropic's AI model) in Claude Code. I directed and tested it. |

## Who did what

**My own work, without AI:**

- **`original/OBGUI.py` and its images:** the idea, the design and all the code. I wrote it in the editor that came with Python, when Python was the only language I knew. The file is kept as I wrote it, with one exception: the MySQL password is now the placeholder `YOUR_MYSQL_PASSWORD`.
- **Commits up to June 2024:** everything in the git history up to then.

**The AI-assisted rebuild (December 2026):**

- **What I did:**
  - Set the brief: refine what I had built rather than turn it into a bigger product. I turned down a web version with payees and credit scores.
  - Decided to rebuild from scratch rather than patch the old file.
  - Asked for a modern banking-app look.
  - Used the app and reported what was broken. After the restyle, the credit card and loan buttons couldn't be reached and screens flickered when switching pages; both were fixed and now have tests.
- **What Claude did:**
  - Read and explained the original, and found its bugs.
  - Wrote all the code in `banksim/`: the banking rules, the interest maths, the database, the interface and the tests.
  - Wrote this README and [`CLAUDE.md`](CLAUDE.md) (notes for Claude Code), made the screen images, and reorganised the repository.
- **In git:** every commit from December 2026 ends with a `Co-Authored-By: Claude` line.

## The original OBGUI

The original is one Python file of about 1,000 lines. Each screen is its own Tkinter window, and the data is kept in a MySQL database. You open an account with your name, age, gender, date of birth, email and a password, and get a customer ID. From the bank menu you can:

- **Savings:** opens with 10,000. You can deposit and withdraw, and it earns 3% interest a year.
- **Credit card:** you can draw cash up to 15,000. Nothing is charged for 30 days; after that, interest is added when you repay.
- **Loan:** you choose the amount and the number of years, at 12% a year.

**The core idea: dates.** Every transaction is stored with the date it happened. When you come back, the app compares today with the last date on record and works out what you owe or have earned. Each user gets three tables, one each for savings, card and loan. Each table is a ledger: a new row for every transaction, and the newest row holds the current balance.

**What went wrong.** Looking back, the idea was right, but some of the arithmetic was not:

- **Savings:** only one day of interest was added however long you were away. Amounts went through `int()`, which discarded the fraction, so a small balance never grew.
- **Credit card:** repaying after 30 days added a flat 35%, though the screen said 3% a month. At exactly 30 days, nothing was charged.
- **Loan:** all the interest was charged the day you took the loan, so repaying early saved nothing.
- **Customer ID:** every account opened in the same session got the same ID.
- **Security:** passwords were stored as typed, and the database password was written into the code. Usernames became part of table names inside SQL statements.
- **Portability:** it ran only on my Windows machine, because the window icon was loaded from a fixed `C:/Users/...` path.

## OBGUI 2

### Screens

| | |
| --- | --- |
| ![Welcome screen, with a drawn credit card](docs/screenshots/home.png) | ![Savings: balance, interest earned so far, deposit and withdraw, and a chart of the balance over time](docs/screenshots/savings.png) |
| **Welcome:** log in or open an account. | **Savings:** the balance, the interest earned so far, and a chart of the balance over time. |
| ![Credit card: amount owed, interest-free date, limit used, withdraw and repay](docs/screenshots/card.png) | ![Loan: amount owed, due date, repaid so far, repay, and the register of interest charged each day](docs/screenshots/loan.png) |
| **Credit card:** what you owe, when interest starts, and how much of the limit is left. | **Loan:** what you owe, the due date, and every interest charge in the register. |

The images show demo data. They were drawn from the running app's layout (each shape, colour and line of text, where Tk placed it), because screen capture wasn't available where they were made.

### Running it

Needs [uv](https://docs.astral.sh/uv/), which installs a Python that includes Tkinter. There is nothing else to install.

```sh
cd banksim
uv run python -m obgui                      # your accounts are kept in banksim/obgui.db
uv run python -m obgui --date 2028-01-01    # pretend it is a later date, to see interest build up
uv run python -m unittest                   # the tests
```

### How the bank works

| Account | Rules |
| --- | --- |
| Savings | Opens with 10,000.00. Earns 3% a year, added daily. |
| Credit card | 15,000.00 limit. Cash goes into savings. Interest-free for 30 days from the first withdrawal, then 3% a month until paid in full. |
| Loan | 1,000.00 to 50,000.00, over 1 to 5 years, one loan at a time. 12% a year, added daily, so repaying early costs less. |

Interest is worked out when you log in, make a transaction or open a page, for every day since it was last worked out. Visiting every day or once a year gives the same result, to the cent. The tests check this.

### What changed and why

| Original | OBGUI 2 | Why it is better |
| --- | --- | --- |
| A MySQL server, with its password in the code | A single SQLite file | Nothing to set up, and no secrets in the code |
| Three new tables for every user, named after the username | Three tables shared by every user | No user input inside SQL statements |
| Passwords stored as typed | Passwords hashed with scrypt | A stolen database doesn't reveal passwords |
| Amounts as decimals passed through `int()` | Whole cents, with fractions of a cent carried forward | No money appears or disappears through rounding |
| One day of interest, however long you were away | Interest for every day you were away | The date-based idea now works as intended |
| Card: a flat 35% after 30 days | Card: 3% a month after 30 days | Matches what the screen says |
| Loan interest charged up front | Loan interest added daily | Early repayment costs less, as with a real loan |
| One customer ID per session | A unique ID for every account | |
| A new full-screen window for every step, Windows only | One window with a sidebar, on any operating system | Easier to use, and runs anywhere |
| Banking rules mixed into the screen code | All rules in `bank.py`; the screens only call it | The rules can be tested on their own |
| No tests | 30 tests: 24 for the banking rules, 6 that click through the screens | Bugs are caught before a user finds them |

### How the code is organised

```text
banksim/obgui/
  bank.py      every banking rule; the only code that changes the database
  db.py        the database tables, and transactions that save completely or not at all
  money.py     reading and formatting amounts
  gui.py       the screens
  __main__.py  starts the app
banksim/tests/
  test_bank.py   the banking rules, including interest over time
  test_gui.py    clicks through the screens
```

## Running the original

The original is kept as a record of the first version, and it needs some setup. You need a MySQL server on `localhost` with a database called `girish` and a `customdet` table for customer details. Put your MySQL password in place of `YOUR_MYSQL_PASSWORD`. Then:

```sh
pip install pillow mysql-connector-python
cd original/images && python3 ../OBGUI.py
```

On anything other than the original Windows machine, the window icon path has to be changed first.
