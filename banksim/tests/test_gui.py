"""Click through the real screens. Opens a window for a few seconds while it runs.

Clicks are only delivered to widgets that are actually on screen, so these tests also
catch buttons that were built but never shown.
"""

import tkinter as tk
import unittest
from datetime import date
from tkinter import messagebox
from unittest import mock

from obgui import gui
from obgui.bank import Bank
from obgui.db import connect

TODAY = date(2026, 12, 11)


class ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # One window for all tests: Tk on macOS crashes if a second one is created.
        try:
            cls.app = gui.App(Bank(connect(":memory:"), lambda: TODAY))
        except tk.TclError as e:
            raise unittest.SkipTest(f"needs a display: {e}") from None

    @classmethod
    def tearDownClass(cls):
        cls.app.destroy()

    def setUp(self):
        self.errors = []
        patches = [
            mock.patch.object(
                messagebox, "showerror", lambda _t, msg, **_: self.errors.append(msg)
            ),
            mock.patch.object(messagebox, "showinfo", lambda *a, **k: None),
            mock.patch.object(messagebox, "askyesno", lambda *a, **k: True),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.bank = Bank(connect(":memory:"), lambda: TODAY)
        self.uid, _ = self.bank.open_account("tester", "password1", "2000-01-01", "t@e.co")
        self.app.bank = self.bank
        self.app.user_id = self.uid

    def settle(self):
        for _ in range(3):
            self.app.update()

    def open(self, page):
        self.app.show(page)
        self.settle()

    def type_amount(self, text):
        entry = next(w for w in gui.descendants(self.app.screen) if w.winfo_class() == "TEntry")
        entry.delete(0, "end")
        entry.insert(0, text)

    def click(self, text):
        button = next(
            w
            for w in gui.descendants(self.app.screen)
            if isinstance(w, gui.Button) and w.text == text
        )
        button.event_generate("<ButtonRelease-1>", x=5, y=5)
        self.settle()

    def balances(self):
        s = self.bank.summary(self.uid)
        return gui.fmt(s.savings), gui.fmt(s.card_owed), gui.fmt(s.loan_owed)

    def test_every_button_is_on_screen(self):
        self.bank.take_loan(self.uid, 500_000, 1)
        self.bank.card_withdraw(self.uid, 100_000)
        for page in gui.NAV_PAGES:
            self.open(page)
            hidden = [
                w.text
                for w in gui.descendants(self.app.screen)
                if isinstance(w, gui.Button) and not w.winfo_ismapped()
            ]
            self.assertEqual(hidden, [], page.__name__)

    def test_no_text_is_cut_off_at_the_smallest_window(self):
        self.bank.take_loan(self.uid, 500_000, 1)
        self.bank.card_withdraw(self.uid, 100_000)
        self.app.geometry("1080x700")  # the window's minimum size
        self.addCleanup(self.app.geometry, "1200x780")
        for page in gui.NAV_PAGES:
            self.open(page)
            cut = [
                w.cget("text")
                for w in gui.descendants(self.app.screen)
                if w.winfo_class() == "Label"
                and w.winfo_ismapped()
                and w.winfo_reqwidth() > w.winfo_width()
            ]
            self.assertEqual(cut, [], page.__name__)

    def test_deposit_and_withdraw(self):
        self.open(gui.SavingsPage)
        self.type_amount("500")
        self.click("Deposit")
        self.type_amount("200")
        self.click("Withdraw")
        self.assertEqual(self.balances(), ("10,300.00", "0.00", "0.00"))

    def test_card_withdraw_and_repay(self):
        self.open(gui.CardPage)
        self.type_amount("1000")
        self.click("Withdraw")
        self.type_amount("400")
        self.click("Repay")
        self.click("Pay in full")
        self.assertEqual(self.balances(), ("10,000.00", "0.00", "0.00"))

    def test_take_and_repay_loan(self):
        self.open(gui.LoanPage)
        self.type_amount("5000")
        self.click("Take loan")
        self.type_amount("1000")
        self.click("Repay")
        self.assertEqual(self.balances(), ("14,000.00", "0.00", "4,000.00"))

    def test_broken_rule_shows_an_error(self):
        self.open(gui.SavingsPage)
        self.type_amount("999999")
        self.click("Withdraw")
        self.assertIn("Not enough money", self.errors[0])


if __name__ == "__main__":
    unittest.main()
