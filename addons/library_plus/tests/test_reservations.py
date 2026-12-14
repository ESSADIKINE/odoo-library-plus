from datetime import timedelta

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import LibraryCase


@tagged("post_install", "-at_install")
class TestReservations(LibraryCase):
    def _all_copies_out(self):
        loan_a = self.lend(self.member, self.copy_a)
        loan_b = self.lend(self.member, self.copy_b)
        return loan_a, loan_b

    def test_cannot_reserve_when_copy_on_shelf(self):
        with self.assertRaises(ValidationError):
            self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})

    def test_queue_and_hold_on_return(self):
        loan_a, _loan_b = self._all_copies_out()
        third = self._make_member("Member Three", "three@example.com")
        first = self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})
        second = self.env["library.reservation"].create({"member_id": third.id, "book_id": self.book.id})
        self.assertEqual(first.queue_position, 1)
        self.assertEqual(second.queue_position, 2)
        self.assertEqual(self.book.waiting_count, 2)

        loan_a.action_return()
        self.assertEqual(first.state, "available")
        self.assertEqual(first.copy_id, self.copy_a)
        self.assertEqual(first.hold_until, self.today + timedelta(days=3))
        self.assertEqual(self.copy_a.state, "reserved")
        self.assertEqual(self.copy_a.reserved_for_id, self.member_two)
        self.assertEqual(second.queue_position, 1)

        # Somebody else cannot take the held copy; the member who reserved can.
        with self.assertRaises(UserError):
            self.lend(third, self.copy_a)
        loan = self.lend(self.member_two, self.copy_a)
        self.assertEqual(loan.state, "ongoing")
        self.assertEqual(first.state, "done")

    def test_duplicate_reservation_refused(self):
        self._all_copies_out()
        self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})
        with self.assertRaises(ValidationError):
            self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})

    def test_expired_hold_goes_to_next_member(self):
        loan_a, _loan_b = self._all_copies_out()
        third = self._make_member("Member Three", "three@example.com")
        first = self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})
        second = self.env["library.reservation"].create({"member_id": third.id, "book_id": self.book.id})
        loan_a.action_return()
        first.hold_until = self.today - timedelta(days=1)
        self.env["library.reservation"]._expire_holds()
        self.assertEqual(first.state, "expired")
        self.assertEqual(second.state, "available")
        self.assertEqual(self.copy_a.reserved_for_id, third)

    def test_cancel_hold_frees_copy(self):
        loan_a, _loan_b = self._all_copies_out()
        reservation = self.env["library.reservation"].create({"member_id": self.member_two.id, "book_id": self.book.id})
        loan_a.action_return()
        reservation.action_cancel()
        self.assertEqual(reservation.state, "cancelled")
        self.assertEqual(self.copy_a.state, "available")
