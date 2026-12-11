import unittest
from datetime import date, timedelta

from obgui.bank import Bank
from obgui.db import connect
from obgui.money import BankError, fmt, parse_amount

START = date(2027, 1, 1)


class Clock:
    """Stands in for date.today, so a test can move time forward."""

    def __init__(self, today):
        self.today = today

    def __call__(self):
        return self.today

    def skip(self, days):
        self.today += timedelta(days=days)


class BankTest(unittest.TestCase):
    def setUp(self):
        self.clock = Clock(START)
        self.bank = Bank(connect(":memory:"), self.clock)
        self.user, _ = self.bank.open_account("girish", "password1", "2004-07-15", "g@example.com")

    def balances(self):
        s = self.bank.summary(self.user)
        return fmt(s.savings), fmt(s.card_owed), fmt(s.loan_owed)


class AccountTests(BankTest):
    def test_new_account_gets_welcome_deposit(self):
        self.assertEqual(self.balances(), ("10,000.00", "0.00", "0.00"))

    def test_customer_ids_are_unique_per_account(self):
        ids = {
            self.bank.open_account(f"user{i}", "password1", "2000-01-01", "a@b.co")[1]
            for i in range(50)
        }
        self.assertEqual(len(ids), 50)

    def test_password_is_not_stored_as_typed(self):
        self.assertNotIn("password1", self.bank.profile(self.user)["password_hash"])

    def test_log_in(self):
        self.assertEqual(self.bank.log_in("GIRISH", "password1")[0], self.user)
        with self.assertRaises(BankError):
            self.bank.log_in("girish", "wrong-password")

    def test_username_must_be_free(self):
        with self.assertRaisesRegex(BankError, "taken"):
            self.bank.open_account("Girish", "password1", "2004-07-15", "g@example.com")

    def test_must_be_an_adult(self):
        with self.assertRaisesRegex(BankError, "18"):
            self.bank.open_account("kid", "password1", "2010-01-01", "k@example.com")


class SavingsTests(BankTest):
    def test_deposit_and_withdraw(self):
        self.bank.deposit(self.user, parse_amount("500"))
        self.bank.withdraw(self.user, parse_amount("1,250.50"))
        self.assertEqual(self.balances()[0], "9,249.50")

    def test_cannot_withdraw_more_than_balance(self):
        with self.assertRaisesRegex(BankError, "Not enough"):
            self.bank.withdraw(self.user, parse_amount("10000.01"))
        self.assertEqual(self.balances()[0], "10,000.00")

    def test_a_year_away_earns_a_year_of_interest(self):
        self.clock.skip(365)
        changes = self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[0], "10,300.00")
        self.assertEqual((changes[0].amount, changes[0].days), (30000, 365))

    def test_daily_visits_earn_the_same_as_one_visit_a_year_later(self):
        for _ in range(365):
            self.clock.skip(1)
            self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[0], "10,300.00")

    def test_small_balances_still_grow(self):
        # The original dropped fractions of interest, so small balances never grew.
        self.bank.withdraw(self.user, parse_amount("9900"))
        for _ in range(365):
            self.clock.skip(1)
            self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[0], "103.00")

    def test_same_day_visits_add_nothing(self):
        self.assertEqual(self.bank.catch_up(self.user), [])
        self.assertEqual(self.balances()[0], "10,000.00")


class CardTests(BankTest):
    def test_withdrawal_goes_into_savings(self):
        self.bank.card_withdraw(self.user, parse_amount("2000"))
        self.assertEqual(self.balances(), ("12,000.00", "2,000.00", "0.00"))
        self.assertEqual(self.bank.summary(self.user).card_due, date(2027, 1, 31))

    def test_limit(self):
        self.bank.card_withdraw(self.user, parse_amount("14000"))
        with self.assertRaisesRegex(BankError, "up to 1,000.00"):
            self.bank.card_withdraw(self.user, parse_amount("1000.01"))

    def test_no_interest_within_30_days(self):
        self.bank.card_withdraw(self.user, parse_amount("1000"))
        self.clock.skip(30)
        self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[1], "1,000.00")

    def test_3_percent_a_month_after_due_date(self):
        self.bank.card_withdraw(self.user, parse_amount("1000"))
        self.clock.skip(60)
        self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[1], "1,030.00")
        self.assertTrue(self.bank.summary(self.user).card_overdue)

    def test_paying_in_full_clears_the_due_date(self):
        self.bank.card_withdraw(self.user, parse_amount("1000"))
        self.bank.card_repay(self.user, parse_amount("1000"))
        s = self.bank.summary(self.user)
        self.assertEqual((s.card_owed, s.card_due, s.savings), (0, None, 1_000_000))

    def test_cannot_repay_more_than_owed(self):
        self.bank.card_withdraw(self.user, parse_amount("100"))
        with self.assertRaisesRegex(BankError, "only owe 100.00"):
            self.bank.card_repay(self.user, parse_amount("150"))


class LoanTests(BankTest):
    def test_loan_grows_12_percent_a_year(self):
        self.bank.take_loan(self.user, parse_amount("10000"), 1)
        self.assertEqual(self.balances(), ("20,000.00", "0.00", "10,000.00"))
        self.clock.skip(365)
        self.bank.catch_up(self.user)
        self.assertEqual(self.balances()[2], "11,200.00")

    def test_one_loan_at_a_time(self):
        self.bank.take_loan(self.user, parse_amount("5000"), 2)
        with self.assertRaisesRegex(BankError, "already have a loan"):
            self.bank.take_loan(self.user, parse_amount("5000"), 2)

    def test_limits(self):
        with self.assertRaises(BankError):
            self.bank.take_loan(self.user, parse_amount("999"), 1)
        with self.assertRaises(BankError):
            self.bank.take_loan(self.user, parse_amount("1000"), 6)

    def test_repaying_early_costs_less(self):
        self.bank.take_loan(self.user, parse_amount("10000"), 1)
        self.clock.skip(30)
        self.bank.loan_repay(self.user, parse_amount("10000"))
        owed = self.bank.summary(self.user).loan_owed
        self.assertEqual(fmt(owed), "93.58")  # 30 days of interest
        self.bank.loan_repay(self.user, owed)
        s = self.bank.summary(self.user)
        self.assertEqual((s.loan_owed, s.loan_due), (0, None))
        self.bank.take_loan(self.user, parse_amount("1000"), 1)  # a new loan is allowed again

    def test_failed_payment_changes_nothing(self):
        self.bank.take_loan(self.user, parse_amount("50000"), 5)
        self.bank.withdraw(self.user, parse_amount("59000"))
        with self.assertRaisesRegex(BankError, "Not enough"):
            self.bank.loan_repay(self.user, parse_amount("5000"))
        self.assertEqual(self.balances(), ("1,000.00", "0.00", "50,000.00"))


class MoneyTests(unittest.TestCase):
    def test_parse_amount(self):
        self.assertEqual(parse_amount(" 1,250.5 "), 125050)
        for bad in ["", "abc", "0", "-5", "1.234", "nan"]:
            with self.subTest(bad), self.assertRaises(BankError):
                parse_amount(bad)


if __name__ == "__main__":
    unittest.main()
