"""All the bank's rules. The GUI only reads forms and calls these methods.

The idea from the original OBGUI is kept: nothing runs in the background. Each time
you use the app, catch_up() looks at how many days have passed since interest was
last settled on each account and applies all of them at once.
"""

import hashlib
import hmac
import os
import re
import secrets
import string
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_DOWN, Decimal

from .db import atomic
from .money import BankError, fmt, fmt_date

OPENING_BALANCE = 1_000_000  # 10,000.00 welcome deposit, as in the original
CARD_LIMIT = 1_500_000  # 15,000.00
CARD_GRACE_DAYS = 30
LOAN_MIN, LOAN_MAX = 100_000, 5_000_000  # 1,000.00 to 50,000.00
LOAN_YEARS = range(1, 6)
MIN_AGE = 18


@dataclass(frozen=True)
class Rate:
    """Grows a balance by exactly `percent` every `per_days` days, compounding in between."""

    percent: int
    per_days: int

    def growth(self, days: int) -> Decimal:
        return (1 + Decimal(self.percent) / 100) ** (Decimal(days) / self.per_days)


RATES = {
    "savings": Rate(3, 365),  # 3% a year
    "loan": Rate(12, 365),  # 12% a year: the original's amount * 1.12 ** years
    "card": Rate(3, 30),  # 3% a month, once the interest-free period is over
}
INTEREST_TEXT = {
    "savings": "Interest earned",
    "loan": "Interest charged",
    "card": "Interest charged (past due date)",
}


@dataclass(frozen=True)
class Change:
    """Interest applied by catch_up(), for the "since your last visit" message."""

    kind: str
    amount: int
    days: int


@dataclass(frozen=True)
class Summary:
    today: date
    savings: int
    card_owed: int
    card_due: date | None
    loan_owed: int
    loan_due: date | None

    @property
    def card_available(self) -> int:
        return CARD_LIMIT - self.card_owed

    @property
    def card_overdue(self) -> bool:
        return self.card_owed > 0 and self.card_due is not None and self.today > self.card_due

    @property
    def loan_overdue(self) -> bool:
        return self.loan_owed > 0 and self.loan_due is not None and self.today > self.loan_due


def add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February in a year that doesn't have one
        return d.replace(year=d.year + years, day=28)


def loan_cost(amount: int, years: int) -> int:
    """What a loan grows to if nothing is repaid before the due date."""
    return int((amount * RATES["loan"].growth(365 * years)).to_integral_value())


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def _password_matches(password: str, stored: str) -> bool:
    salt = bytes.fromhex(stored.split("$")[1])
    return hmac.compare_digest(_hash_password(password, salt), stored)


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


class Bank:
    def __init__(self, conn, today: Callable[[], date] = date.today):
        self.conn = conn
        self.today = today  # replaceable, so tests and --date can move time

    # ----------------------------------------------------------------- accounts

    def open_account(self, username: str, password: str, date_of_birth: str, email: str):
        """Returns (user_id, customer_id)."""
        today = self.today()
        username, email = username.strip(), email.strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{3,20}", username):
            raise BankError("Usernames are 3 to 20 letters, numbers or underscores.")
        if len(password) < 8:
            raise BankError("Passwords need at least 8 characters.")
        try:
            dob = date.fromisoformat(date_of_birth.strip())
        except ValueError:
            raise BankError("Enter your date of birth as YYYY-MM-DD, like 2004-07-15.") from None
        if add_years(dob, MIN_AGE) > today:
            raise BankError(f"You need to be at least {MIN_AGE} to open an account.")
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise BankError("That email address doesn't look right.")

        with atomic(self.conn):
            if self.conn.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
                raise BankError("That username is taken. Try another one.")
            customer_id = self._new_customer_id()
            user_id = self.conn.execute(
                "INSERT INTO users (username, password_hash, date_of_birth, email, customer_id,"
                " opened_on) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    username,
                    _hash_password(password),
                    dob.isoformat(),
                    email,
                    customer_id,
                    today.isoformat(),
                ),
            ).lastrowid
            for kind in RATES:
                self.conn.execute(
                    "INSERT INTO accounts (user_id, kind, interest_from) VALUES (?, ?, ?)",
                    (user_id, kind, today.isoformat()),
                )
            self._post(user_id, "savings", "Welcome deposit", OPENING_BALANCE)
        return user_id, customer_id

    def _new_customer_id(self) -> str:
        """Same style as the original (4 digits and letters, like 3K8Q1Z5B), but unique."""
        while True:
            cid = "".join(
                secrets.choice(string.digits) + secrets.choice(string.ascii_uppercase)
                for _ in range(4)
            )
            if not self.conn.execute(
                "SELECT 1 FROM users WHERE customer_id = ?", (cid,)
            ).fetchone():
                return cid

    def log_in(self, username: str, password: str):
        """Returns (user_id, changes): the interest applied since the last visit."""
        row = self.conn.execute(
            "SELECT id, password_hash FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
        if not row or not _password_matches(password, row["password_hash"]):
            raise BankError("Username or password is incorrect.")
        return row["id"], self.catch_up(row["id"])

    def profile(self, user_id: int):
        return self.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()

    def summary(self, user_id: int) -> Summary:
        a = self._accounts(user_id)
        return Summary(
            today=self.today(),
            savings=a["savings"]["balance"],
            card_owed=a["card"]["balance"],
            card_due=_parse_date(a["card"]["due_date"]),
            loan_owed=a["loan"]["balance"],
            loan_due=_parse_date(a["loan"]["due_date"]),
        )

    def history(self, user_id: int, kind: str | None = None, limit: int = -1):
        """Register rows, newest first: one account's, or all three if kind is None."""
        return self.conn.execute(
            "SELECT a.kind, t.on_date, t.description, t.amount, t.balance_after"
            " FROM transactions t JOIN accounts a ON a.id = t.account_id"
            " WHERE a.user_id = ? AND (? IS NULL OR a.kind = ?) ORDER BY t.id DESC LIMIT ?",
            (user_id, kind, kind, limit),
        ).fetchall()

    # ---------------------------------------------------------------- interest

    def catch_up(self, user_id: int) -> list[Change]:
        with atomic(self.conn):
            return self._catch_up(user_id)

    def _catch_up(self, user_id: int) -> list[Change]:
        today = self.today()
        changes = []
        for kind, acct in self._accounts(user_id).items():
            settled_to = date.fromisoformat(acct["interest_from"])
            if today <= settled_to:
                continue
            start = settled_to
            if kind == "card":  # interest only after the interest-free period
                due = _parse_date(acct["due_date"])
                start = max(settled_to, due) if due else today
            days = (today - start).days
            carry = Decimal(acct["carry"])
            if days > 0 and acct["balance"] > 0:
                # The waiting fraction earns interest too, so visiting daily or yearly
                # comes to the same total.
                grown = (acct["balance"] + carry) * RATES[kind].growth(days)
                exact = grown - acct["balance"]
                # Within a billionth of a cent of the next cent counts as reaching it.
                whole = int((exact + Decimal("1e-9")).to_integral_value(rounding=ROUND_DOWN))
                carry = max(exact - whole, Decimal(0)).quantize(Decimal("1e-15"))
                if whole:
                    self._post(user_id, kind, INTEREST_TEXT[kind], whole)
                    changes.append(Change(kind, whole, (today - settled_to).days))
            self.conn.execute(
                "UPDATE accounts SET interest_from = ?, carry = ? WHERE id = ?",
                (today.isoformat(), str(carry), acct["id"]),
            )
        return changes

    # ----------------------------------------------------------------- savings

    def deposit(self, user_id: int, amount: int):
        with atomic(self.conn):
            self._catch_up(user_id)
            self._post(user_id, "savings", "Deposit", amount)

    def withdraw(self, user_id: int, amount: int):
        with atomic(self.conn):
            self._catch_up(user_id)
            self._take_from_savings(user_id, amount, "Withdrawal")

    # ------------------------------------------------------------- credit card

    def card_withdraw(self, user_id: int, amount: int):
        """Cash from the card into savings, as in the original."""
        with atomic(self.conn):
            self._catch_up(user_id)
            card = self._accounts(user_id)["card"]
            if card["balance"] + amount > CARD_LIMIT:
                raise BankError(
                    f"That would go over your {fmt(CARD_LIMIT)} limit. "
                    f"You can take up to {fmt(CARD_LIMIT - card['balance'])}."
                )
            if card["balance"] == 0:  # a new interest-free period starts
                due = self.today() + timedelta(days=CARD_GRACE_DAYS)
                self.conn.execute(
                    "UPDATE accounts SET due_date = ?, carry = '0' WHERE id = ?",
                    (due.isoformat(), card["id"]),
                )
            self._post(user_id, "card", "Cash withdrawal", amount)
            self._post(user_id, "savings", "Cash from credit card", amount)

    def card_repay(self, user_id: int, amount: int):
        self._repay(user_id, "card", amount, "Credit card payment")

    # -------------------------------------------------------------------- loan

    def take_loan(self, user_id: int, amount: int, years: int):
        if not LOAN_MIN <= amount <= LOAN_MAX:
            raise BankError(f"Loans are from {fmt(LOAN_MIN)} to {fmt(LOAN_MAX)}.")
        if years not in LOAN_YEARS:
            raise BankError(f"Loans last {LOAN_YEARS[0]} to {LOAN_YEARS[-1]} years.")
        with atomic(self.conn):
            self._catch_up(user_id)
            loan = self._accounts(user_id)["loan"]
            if loan["balance"] > 0:
                raise BankError("You already have a loan. Pay it off before taking another.")
            due = add_years(self.today(), years)
            self.conn.execute(
                "UPDATE accounts SET due_date = ?, carry = '0' WHERE id = ?",
                (due.isoformat(), loan["id"]),
            )
            plural = "s" if years > 1 else ""
            self._post(
                user_id, "loan", f"Loan taken, due {fmt_date(due)} ({years} year{plural})", amount
            )
            self._post(user_id, "savings", "Loan received", amount)

    def loan_repay(self, user_id: int, amount: int):
        self._repay(user_id, "loan", amount, "Loan payment")

    # ----------------------------------------------------------------- helpers

    def _repay(self, user_id: int, kind: str, amount: int, description: str):
        """Move money from savings to pay down the card or loan."""
        with atomic(self.conn):
            self._catch_up(user_id)
            owed = self._accounts(user_id)[kind]
            if owed["balance"] == 0:
                raise BankError("There's nothing to pay back.")
            if amount > owed["balance"]:
                raise BankError(f"You only owe {fmt(owed['balance'])}.")
            self._take_from_savings(user_id, amount, description)
            if self._post(user_id, kind, "Payment from savings", -amount) == 0:
                self.conn.execute(  # paid off: clear the due date and any fraction of a cent
                    "UPDATE accounts SET due_date = NULL, carry = '0' WHERE id = ?", (owed["id"],)
                )

    def _take_from_savings(self, user_id: int, amount: int, description: str):
        balance = self._accounts(user_id)["savings"]["balance"]
        if amount > balance:
            raise BankError(f"Not enough money in savings. You have {fmt(balance)}.")
        self._post(user_id, "savings", description, -amount)

    def _accounts(self, user_id: int) -> dict:
        rows = self.conn.execute("SELECT * FROM accounts WHERE user_id = ?", (user_id,))
        return {row["kind"]: row for row in rows}

    def _post(self, user_id: int, kind: str, description: str, amount: int) -> int:
        """Change one balance and write the register row. Returns the new balance."""
        acct_id, balance = self.conn.execute(
            "UPDATE accounts SET balance = balance + ? WHERE user_id = ? AND kind = ?"
            " RETURNING id, balance",
            (amount, user_id, kind),
        ).fetchone()
        self.conn.execute(
            "INSERT INTO transactions (account_id, on_date, description, amount, balance_after)"
            " VALUES (?, ?, ?, ?, ?)",
            (acct_id, self.today().isoformat(), description, amount, balance),
        )
        return balance
