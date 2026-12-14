from datetime import timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import LibraryCase


@tagged("post_install", "-at_install")
class TestLoans(LibraryCase):
    def test_checkout_sets_due_date_and_copy_state(self):
        loan = self.lend(self.member, self.copy_a)
        self.assertEqual(loan.state, "ongoing")
        self.assertTrue(loan.name.startswith("LOAN/"))
        self.assertEqual(loan.date_due, self.today + timedelta(days=14))
        self.assertEqual(self.copy_a.state, "borrowed")
        self.assertEqual(self.copy_a.current_member_id, self.member)
        self.assertEqual(self.book.available_count, 1)

    def test_member_number_and_membership(self):
        self.assertTrue(self.member.library_member_number.startswith("MBR-"))
        self.assertEqual(self.member.library_membership_state, "active")

    def test_quota_blocks_checkout(self):
        other = self.env["library.book"].create({"name": "Other"})
        copy_c = self.env["library.book.copy"].create({"book_id": other.id})
        self.lend(self.member, self.copy_a)
        self.lend(self.member, self.copy_b)
        with self.assertRaises(UserError):
            self.lend(self.member, copy_c)

    def test_expired_membership_blocks_checkout(self):
        self.member.library_membership_expiry = self.today - timedelta(days=1)
        self.assertEqual(self.member.library_membership_state, "expired")
        with self.assertRaises(UserError):
            self.lend(self.member, self.copy_a)
        self.member.action_library_renew_membership()
        self.assertEqual(self.member.library_membership_state, "active")
        self.lend(self.member, self.copy_a)

    def test_copy_cannot_be_lent_twice(self):
        self.lend(self.member, self.copy_a)
        with self.assertRaises((UserError, ValidationError)):
            self.lend(self.member_two, self.copy_a)

    def test_late_return_fine_with_grace_days(self):
        # Borrowed 20 days ago, due after 14 days: 6 days late, 2 grace days, 4 x 3.0 = 12.0
        loan = self.lend(self.member, self.copy_a, days_ago=20)
        self.assertEqual(loan.late_days, 6)
        self.assertEqual(loan.fine_running, 12.0)
        loan.action_return()
        self.assertEqual(loan.state, "returned")
        self.assertEqual(loan.fine_charged, 12.0)
        self.assertEqual(self.member.library_unpaid_fines, 12.0)
        self.assertEqual(self.copy_a.state, "available")
        loan.action_pay_fine()
        self.assertTrue(loan.fine_paid)
        self.assertEqual(self.member.library_unpaid_fines, 0.0)

    def test_on_time_return_has_no_fine(self):
        loan = self.lend(self.member, self.copy_a, days_ago=5)
        loan.action_return()
        self.assertEqual(loan.fine_charged, 0.0)

    def test_unpaid_fines_block_borrowing(self):
        # 22 days late - 2 grace = 20 days x 3.0 = 60.0 >= 20.0 limit
        loan = self.lend(self.member, self.copy_a, days_ago=36)
        loan.action_return()
        with self.assertRaises(UserError):
            self.lend(self.member, self.copy_b)
        loan.action_pay_fine()
        self.lend(self.member, self.copy_b)

    def test_renewal_rules(self):
        loan = self.lend(self.member, self.copy_a)
        due = loan.date_due
        loan.action_renew()
        self.assertEqual(loan.date_due, due + timedelta(days=14))
        self.assertEqual(loan.renew_count, 1)
        with self.assertRaises(UserError):
            loan.action_renew()

    def test_renewal_blocked_by_waiting_list(self):
        loan_a = self.lend(self.member, self.copy_a)
        self.lend(self.member_two, self.copy_b)
        third = self._make_member("Member Three", "three@example.com")
        self.env["library.reservation"].create({"member_id": third.id, "book_id": self.book.id})
        with self.assertRaises(UserError):
            loan_a.action_renew()

    def test_lost_copy_charges_replacement_cost(self):
        loan = self.lend(self.member, self.copy_a, days_ago=18)
        loan.action_mark_lost()
        # 4 days late - 2 grace = 2 x 3.0 = 6.0, plus 100.0 replacement
        self.assertEqual(loan.fine_charged, 106.0)
        self.assertEqual(self.copy_a.state, "lost")
        self.assertEqual(self.book.copy_count, 1)

    def test_started_loans_cannot_be_deleted(self):
        loan = self.lend(self.member, self.copy_a)
        with self.assertRaises(UserError):
            loan.unlink()

    def test_daily_cron_marks_late_and_sends_mail(self):
        late = self.lend(self.member, self.copy_a, days_ago=15)
        soon = self.lend(self.member_two, self.copy_b, days_ago=13)
        mails_before = self.env["mail.mail"].search_count([])
        self.env["library.loan"]._cron_library_daily()
        self.assertEqual(late.state, "late")
        self.assertTrue(late.overdue_notified)
        self.assertEqual(soon.state, "ongoing")
        self.assertTrue(soon.due_soon_notified)
        self.assertEqual(self.env["mail.mail"].search_count([]), mails_before + 2)
        # Running the cron again does not send the same reminders twice.
        self.env["library.loan"]._cron_library_daily()
        self.assertEqual(self.env["mail.mail"].search_count([]), mails_before + 2)

    def test_return_wizard_by_barcode(self):
        loan = self.lend(self.member, self.copy_a)
        wizard = self.env["library.return.wizard"].create({"barcode": self.copy_a.barcode})
        wizard.action_return()
        self.assertEqual(loan.state, "returned")
        with self.assertRaises(UserError):
            self.env["library.return.wizard"].create({"barcode": "UNKNOWN"}).action_return()
